# cli/commands/ingest.py
# ─────────────────────────────────────────────
# CLI command for ingesting a file or folder.
# - PDFs: extract text
# - TXT/MD: read as-is (no PDF step)
# - Then chunk + embed into Chroma
# - Collect real metrics and write storage/metrics.json
# ─────────────────────────────────────────────

import os, json, math, uuid, statistics, time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from time import perf_counter
from typing import List, Tuple

from dotenv import load_dotenv
from PyPDF2 import PdfReader
import requests
import chromadb
# from langchain_chroma import Chroma  # optional; kept for future use
from langchain.embeddings.base import Embeddings

load_dotenv()

# Backends: "hf" (Hugging Face), "openai", "fast" (local fastembed)
EMBED_BACKEND = os.getenv("EMBED_BACKEND", "hf").lower()

# HF settings
HF_TOKEN = os.getenv("HF_TOKEN") or os.getenv("API_KEY")
HF_MODEL_ID = os.getenv("HF_MODEL_ID", "thenlper/gte-small")  # good default

# OpenAI fallback
API_KEY = os.getenv("API_KEY")
OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")

# Local fastembed fallback (no Torch needed)
FASTEMBED_MODEL = os.getenv("FASTEMBED_MODEL", "BAAI/bge-small-en-v1.5")  # 384-dim

# Trim to avoid remote 400s on long inputs
MAX_CHARS_PER_CHUNK = int(os.getenv("EMBED_MAX_CHARS", "1200"))

# ─────────────────────────────────────────────
# Metrics
# ─────────────────────────────────────────────
@dataclass
class IngestMetrics:
    docs: int = 0
    pdf_pages: int = 0
    bytes: int = 0
    chunks: int = 0
    tokens: int = 0
    embed_batches: int = 0
    embed_latency_ms: List[float] = field(default_factory=list)
    errors: int = 0
    total_time_s: float = 0.0
    time_per_doc_s: float = 0.0
    time_per_mb_s: float = 0.0
    collection_size_after: int = 0

    def finalize(self, start_t: float):
        self.total_time_s = perf_counter() - start_t
        self.time_per_doc_s = (self.total_time_s / self.docs) if self.docs else 0.0
        mb = (self.bytes / 1_000_000) if self.bytes else 0.0
        self.time_per_mb_s = (self.total_time_s / mb) if mb else 0.0

    def latency_quantiles(self) -> Tuple[float, float, float, float]:
        """Return (p50, p95, mean, max) in ms, or zeros if no data."""
        if not self.embed_latency_ms:
            return (0.0, 0.0, 0.0, 0.0)
        data = sorted(self.embed_latency_ms)
        def pct(data, p):
            if len(data) == 1:
                return data[0]
            k = (len(data) - 1) * (p / 100.0)
            f = math.floor(k)
            c = math.ceil(k)
            if f == c:
                return data[int(k)]
            return data[f] + (data[c] - data[f]) * (k - f)
        p50 = pct(data, 50)
        p95 = pct(data, 95)
        mean = statistics.fmean(data)
        mx = data[-1]
        return (p50, p95, mean, mx)

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────
def _doc_prefix(t: str) -> str:
    """Instruction-style prefix for doc chunks (improves BGE/E5/GTE retrieval)."""
    name = (os.getenv("FASTEMBED_MODEL", "") + " " + os.getenv("HF_MODEL_ID", "")).lower()
    if any(k in name for k in ["bge", "e5", "gte"]):
        return f"passage: {t}"
    return t

def _trim(t: str) -> str:
    return t[:MAX_CHARS_PER_CHUNK] if isinstance(t, str) else t

def serialize_metrics(m: IngestMetrics) -> dict:
    p50, p95, mean, mx = m.latency_quantiles()
    d = asdict(m)
    d["embed_latency_ms"] = {
        "p50": round(p50, 2),
        "p95": round(p95, 2),
        "mean": round(mean, 2),
        "max": round(mx, 2),
        "samples": len(m.embed_latency_ms),
    }
    return d

def batched(seq: List[str], size: int) -> List[List[str]]:
    for i in range(0, len(seq), size):
        yield seq[i:i + size]

def estimate_tokens(text: str) -> int:
    # crude heuristic: ~4 chars per token for English
    return max(1, math.ceil(len(text) / 4))

def safe_collection_count(collection) -> int:
    try:
        return collection.count()
    except Exception:
        return -1

def extract_text_from_path(path: Path, metrics: IngestMetrics) -> str:
    """Collect text based on extension. PDFs use PyPDF2; txt/md read raw.
    Also updates metrics for docs, bytes, pdf_pages.
    """
    if path.is_file():
        text = read_file_and_update_metrics(path, metrics)
        return text
    else:
        buf = []
        for name in os.listdir(path):
            p = path / name
            if p.is_file() and p.suffix.lower() in {".pdf", ".txt", ".md"}:
                t = read_file_and_update_metrics(p, metrics)
                if t:
                    buf.append(t)
        return "\n\n".join(buf)

def read_file_and_update_metrics(p: Path, metrics: IngestMetrics) -> str:
    try:
        st = os.stat(p)
        metrics.bytes += st.st_size
        metrics.docs += 1
    except Exception:
        metrics.errors += 1

    ext = p.suffix.lower()
    if ext == ".pdf":
        try:
            with open(p, "rb") as pdf_file:
                reader = PdfReader(pdf_file)
                metrics.pdf_pages += len(reader.pages)
                out = []
                for i in range(len(reader.pages)):
                    page = reader.pages[i]
                    out.append((page.extract_text() or ""))
                return "\n".join(out)
        except Exception:
            metrics.errors += 1
            return ""
    elif ext in {".txt", ".md"}:
        try:
            return p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            metrics.errors += 1
            return ""
    else:
        return ""

# ─────────────────────────────────────────────
# Public CLI entry (Typer wires this up in main.py)
# ─────────────────────────────────────────────
def ingest(
    path_string: str,
    chunk_size: int = 5,
    batch_size: int = 32,
    metrics_out: str = "storage/metrics.json",
):
    """
    Build text corpus from file/folder, chunk, embed → Chroma.
    Collects metrics and writes to storage/metrics.json.
    """
    if EMBED_BACKEND == "hf" and not HF_TOKEN:
        raise RuntimeError("Set HF_TOKEN or use EMBED_BACKEND=openai/fast.")

    start_t = perf_counter()
    path = Path(path_string)
    metrics = IngestMetrics()

    # Build corpus + file stats
    text = extract_text_from_path(path, metrics)

    # Write combined corpus (keeps flow intact)
    output_file = Path("output.txt")
    output_file.write_text(text, encoding="utf-8", errors="ignore")

    # Chunk
    chunks = process_text_file(output_file, chunk_size=chunk_size)
    metrics.chunks = len(chunks)
    metrics.tokens = sum(estimate_tokens(c) for c in chunks)

    # Embed + persist
    client = chromadb.PersistentClient(path="chromadb_store")
    collection = client.get_or_create_collection(name="text_embeddings")

    add_count = 0
    for batch in batched(chunks, batch_size):
        if not batch:
            continue

        # Keep stored docs human-readable; prefix only the embedding inputs
        docs_trimmed = [_trim(t) for t in batch]
        embed_texts = [_doc_prefix(t) for t in docs_trimmed]

        t0 = perf_counter()
        vectors = query(embed_texts)
        latency_ms = (perf_counter() - t0) * 1000.0
        metrics.embed_latency_ms.append(latency_ms)
        metrics.embed_batches += 1

        ids = [f"doc_{uuid.uuid4().hex}" for _ in docs_trimmed]
        collection.add(documents=docs_trimmed, embeddings=vectors, ids=ids)
        add_count += len(docs_trimmed)

    metrics.collection_size_after = safe_collection_count(collection)
    metrics.finalize(start_t)

    # Persist metrics
    metrics_path = Path(metrics_out)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(serialize_metrics(metrics), indent=2), encoding="utf-8")

    # Summary
    p50, p95, mean, mx = metrics.latency_quantiles()
    print("\n=== Ingest Summary ===")
    print(f"Files processed     : {metrics.docs}  (PDF pages: {metrics.pdf_pages})")
    print(f"Bytes read          : {metrics.bytes:,}  (~{metrics.bytes/1_000_000:.2f} MB)")
    print(f"Chunks / ~tokens    : {metrics.chunks} / ~{metrics.tokens:,}")
    print(f"Embedding batches   : {metrics.embed_batches}  (p50/p95/mean/max: {p50:.1f}/{p95:.1f}/{mean:.1f}/{mx:.1f} ms)")
    print(f"Errors              : {metrics.errors}")
    print(f"Total time          : {metrics.total_time_s:.2f} s  "
          f"(per doc: {metrics.time_per_doc_s:.2f} s, per MB: {metrics.time_per_mb_s:.2f} s)")
    print(f"Chroma collection   : 'text_embeddings' (size after: {metrics.collection_size_after})")
    print(f"Added to Chroma     : {add_count} new vectors")
    print(f"Metrics written to  : {metrics_path.resolve()}")

# ── your existing chunker (kept)
def process_text_file(filename: Path, chunk_size: int = 5) -> List[str]:
    with open(filename, "r", encoding="utf-8") as file:
        lines = [line.strip() for line in file.readlines() if line.strip()]

    chunks = []
    for i in range(0, len(lines), chunk_size):
        chunk = " ".join(lines[i:i + chunk_size])
        if chunk:
            chunks.append(chunk)
    return chunks

# ── HF embeddings wrapper (unchanged API)
class HuggingFaceEmbeddings(Embeddings):
    def __init__(self, api_url, headers):
        self.api_url = api_url
        self.headers = headers

    def embed_documents(self, texts):
        try:
            return query(texts)
        except Exception as e:
            print(f"Error embedding documents: {e}")
            return None

    def embed_query(self, text):
        try:
            return query([text])[0]
        except Exception as e:
            print(f"Error embedding query: {e}")
            return None

# ─────────────────────────────────────────────
# Embedding backends
# ─────────────────────────────────────────────
def query(texts: List[str]):
    """
    Embeddings with 3 backends:
    - EMBED_BACKEND=fast   -> local fastembed (no tokens, pip install fastembed)
    - EMBED_BACKEND=openai -> OpenAI embeddings (API_KEY)
    - default (hf)         -> Hugging Face Inference API (HF_TOKEN + HF_MODEL_ID)
    Falls back to OpenAI or fastembed if HF fails and keys/models are available.
    """
    # 1) Local fastembed
    if EMBED_BACKEND == "fast":
        try:
            from fastembed import TextEmbedding
        except ImportError as e:
            raise RuntimeError("fastembed not installed. Run: pip install fastembed") from e
        model = TextEmbedding(model_name=FASTEMBED_MODEL)
        return [vec for vec in model.embed(texts)]

    # 2) OpenAI
    if EMBED_BACKEND == "openai":
        if not API_KEY:
            raise RuntimeError("API_KEY not set for openai backend")
        return _openai_embed(texts)

    # 3) Default: Hugging Face Inference with retries and dual endpoints
    headers = {"Authorization": f"Bearer {HF_TOKEN}"} if HF_TOKEN else {}
    payload = {"inputs": texts, "options": {"wait_for_model": True}}
    endpoints = [
        f"https://api-inference.huggingface.co/pipeline/feature-extraction/{HF_MODEL_ID}",
        f"https://api-inference.huggingface.co/models/{HF_MODEL_ID}",
    ]
    last_err = None
    for url in endpoints:
        for attempt in range(3):
            try:
                r = requests.post(url, headers=headers, json=payload, timeout=60)
                if r.status_code == 404:
                    break  # try next endpoint
                if r.status_code in (429, 503):
                    time.sleep(1.0 * (attempt + 1))
                    continue
                if r.status_code == 400:
                    raise RuntimeError(f"HF 400 Bad Request: {r.text[:180]}")
                r.raise_for_status()
                data = r.json()
                if isinstance(data, list) and data and isinstance(data[0], list):
                    return data
                if isinstance(data, dict) and "embeddings" in data:
                    return data["embeddings"]
                raise RuntimeError(f"Unexpected HF embeddings payload: {str(data)[:180]}")
            except requests.RequestException as e:
                last_err = e
                time.sleep(0.5 * (attempt + 1))
                continue

    # Fallbacks if HF failed
    if API_KEY:
        return _openai_embed(texts)
    if os.getenv("EMBED_FALLBACK_FAST", "0") == "1":
        try:
            from fastembed import TextEmbedding
            model = TextEmbedding(model_name=FASTEMBED_MODEL)
            return [vec for vec in model.embed(texts)]
        except Exception as e:
            last_err = e

    raise RuntimeError(f"Embedding failed. Last error: {last_err}")

def _openai_embed(texts: List[str]) -> List[List[float]]:
    url = "https://api.openai.com/v1/embeddings"
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    payload = {"model": OPENAI_EMBED_MODEL, "input": texts}
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    r.raise_for_status()
    data = r.json()["data"]
    return [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
