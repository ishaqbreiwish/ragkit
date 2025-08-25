# cli/commands/search.py
import os, typer, chromadb, requests, textwrap
from typing import List
import numpy as np
from dotenv import load_dotenv

# load .env so OPENAI_API_KEY/HF_TOKEN picked up even if only API_KEY is set
load_dotenv()

search_app = typer.Typer(help="Retrieve and answer over the Chroma store")

# ----- config knobs (env) -----
CHROMA_DIR = os.getenv("CHROMA_DIR", "chromadb_store")

# embedding backend (same options as ingest)
EMBED_BACKEND   = os.getenv("EMBED_BACKEND", "fast").lower()
FASTEMBED_MODEL = os.getenv("FASTEMBED_MODEL", "BAAI/bge-small-en-v1.5")
OPENAI_API_KEY  = os.getenv("API_KEY") or os.getenv("API_KEY")
OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
HF_TOKEN        = os.getenv("HF_TOKEN") or os.getenv("API_KEY")
HF_MODEL_ID     = os.getenv("HF_MODEL_ID", "thenlper/gte-small")

# generation backend
GEN_BACKEND        = os.getenv("GEN_BACKEND", "openai").lower()  # "openai" or "hf"
OPENAI_CHAT_MODEL  = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini")
HF_GEN_MODEL_ID    = os.getenv("HF_GEN_MODEL_ID", "microsoft/Phi-3.5-mini-instruct")
MAX_CONTEXT_CHARS  = int(os.getenv("MAX_CONTEXT_CHARS", "12000"))
TOPK_DEFAULT       = int(os.getenv("RAG_TOPK", "5"))
STRICT_CONTEXT     = os.getenv("STRICT_CONTEXT", "1") == "1"   # keep answers grounded

def _q_prefix(t: str) -> str:
    name = (FASTEMBED_MODEL + " " + HF_MODEL_ID).lower()
    if any(k in name for k in ["bge", "e5", "gte"]):
        return f"query: {t}"
    return t

def _embed_query(texts: List[str]) -> List[List[float]]:
    if EMBED_BACKEND == "fast":
        from fastembed import TextEmbedding
        model = TextEmbedding(model_name=FASTEMBED_MODEL)
        return [v for v in model.embed(texts)]
    if EMBED_BACKEND == "openai":
        if not OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY not set for openai embedding backend")
        url = "https://api.openai.com/v1/embeddings"
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
        r = requests.post(url, headers=headers,
                          json={"model": OPENAI_EMBED_MODEL, "input": texts}, timeout=60)
        r.raise_for_status()
        data = r.json()["data"]
        return [item["embedding"] for item in sorted(data, key=lambda x: x["index"])]
    # hf
    if not HF_TOKEN:
        raise RuntimeError("HF_TOKEN required for hf embedding backend")
    headers = {"Authorization": f"Bearer {HF_TOKEN}"}
    payload = {"inputs": texts, "options": {"wait_for_model": True}}
    for url in [
        f"https://api-inference.huggingface.co/pipeline/feature-extraction/{HF_MODEL_ID}",
        f"https://api-inference.huggingface.co/models/{HF_MODEL_ID}",
    ]:
        r = requests.post(url, headers=headers, json=payload, timeout=60)
        if r.status_code == 404:
            continue
        r.raise_for_status()
        out = r.json()
        if isinstance(out, list) and out and isinstance(out[0], list):
            return out
        if isinstance(out, dict) and "embeddings" in out:
            return out["embeddings"]
    raise RuntimeError("HF embeddings failed")

def _generate(prompt: str, system: str | None = None) -> str:
    if GEN_BACKEND == "openai":
        if not OPENAI_API_KEY:
            raise RuntimeError("OPENAI_API_KEY not set for generation")
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": prompt})
        r = requests.post(url, headers=headers, json={
            "model": OPENAI_CHAT_MODEL,
            "messages": msgs,
            "temperature": 0.2,
        }, timeout=120)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()

    # hf generation
    if not HF_TOKEN:
        raise RuntimeError("HF_TOKEN required for hf generation")
    url = f"https://api-inference.huggingface.co/models/{HF_GEN_MODEL_ID}"
    headers = {"Authorization": f"Bearer {HF_TOKEN}", "Content-Type": "application/json"}
    full = f"System: {system}\n\nUser: {prompt}" if system else prompt
    r = requests.post(url, headers=headers, json={
        "inputs": full,
        "parameters": {"max_new_tokens": 500, "temperature": 0.2, "return_full_text": False},
        "options": {"wait_for_model": True}
    }, timeout=180)
    r.raise_for_status()
    out = r.json()
    if isinstance(out, list) and out and "generated_text" in out[0]:
        return out[0]["generated_text"].strip()
    if isinstance(out, dict) and "generated_text" in out:
        return out["generated_text"].strip()
    raise RuntimeError(f"Unexpected HF generation payload: {str(out)[:180]}")

def _dedupe_docs(docs: List[str], dists: List[float], embs: List[List[float]] | None = None):
    """Remove exact duplicate documents, keep the best (lowest distance)."""
    seen = {}
    for d, dist, e in zip(docs, dists, embs or [None]*len(docs)):
        if d not in seen or dist < seen[d][0]:
            seen[d] = (dist, e)
    new_docs = []
    new_dists = []
    new_embs = []
    for d, (dist, e) in seen.items():
        new_docs.append(d)
        new_dists.append(dist)
        if embs is not None:
            new_embs.append(e)
    return new_docs, new_dists, (new_embs if embs is not None else None)

def _mmr_select(qvec: List[float], cand_vecs: np.ndarray, lambd=0.7, topk=5):
    """
    Maximal Marginal Relevance: pick diverse-but-relevant items.
    qvec: [dim]; cand_vecs: [N, dim] (assumed cosine space)
    """
    if len(cand_vecs) == 0:
        return []
    q = np.array(qvec, dtype=np.float32)
    q = q / (np.linalg.norm(q) + 1e-12)
    X = cand_vecs / (np.linalg.norm(cand_vecs, axis=1, keepdims=True) + 1e-12)

    sim_q = X @ q  # cosine similarity to query
    selected, remaining = [], list(range(len(X)))
    # pick most relevant first
    i0 = int(np.argmax(sim_q))
    selected.append(i0)
    remaining.remove(i0)

    while remaining and len(selected) < topk:
        # max sim to any selected
        max_sim_to_sel = []
        for j in remaining:
            sims = X[j:j+1] @ X[selected].T
            max_sim_to_sel.append(float(np.max(sims)))
        max_sim_to_sel = np.array(max_sim_to_sel)
        gain = lambd * sim_q[remaining] - (1.0 - lambd) * max_sim_to_sel
        j_best = int(np.argmax(gain))
        selected.append(remaining[j_best])
        remaining.pop(j_best)

    return selected

@search_app.command()
def search(q: str, k: int = TOPK_DEFAULT, mmr: bool = True, mmr_lambda: float = 0.7):
    """Retrieve top-k chunks with cosine scores (deduped + optional MMR)."""
    qp = _q_prefix(q)
    qvec = _embed_query([qp])[0]
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    col = client.get_or_create_collection("text_embeddings")

    # over-fetch, then dedupe + MMR
    over = max(k * 4, k)
    out = col.query(query_embeddings=[qvec], n_results=over,
                    include=["documents", "distances", "embeddings"])
    docs  = out["documents"][0]
    dists = out["distances"][0]
    embs  = np.array(out["embeddings"][0], dtype=np.float32)

    docs, dists, embs_list = _dedupe_docs(docs, dists, embs.tolist())
    embs = np.array(embs_list, dtype=np.float32)

    if mmr and len(docs) > k:
        sel = _mmr_select(qvec, embs, lambd=mmr_lambda, topk=k)
        docs  = [docs[i] for i in sel]
        dists = [dists[i] for i in sel]
    else:
        # just take best k by distance
        order = np.argsort(dists)[:k]
        docs  = [docs[i] for i in order]
        dists = [dists[i] for i in order]

    for i, (doc, dist) in enumerate(zip(docs, dists), 1):
        score = 1.0 - dist
        print(f"\n#{i}  score={score:.4f}")
        print(textwrap.shorten(doc.replace("\n", " "), width=500))

@search_app.command()
def answer(q: str,
           k: int = TOPK_DEFAULT,
           max_context_chars: int = MAX_CONTEXT_CHARS,
           mmr: bool = True,
           mmr_lambda: float = 0.7):
    """RAG: retrieve + generate an answer with inline [#] citations (dedup + MMR)."""
    qp = _q_prefix(q)
    qvec = _embed_query([qp])[0]
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    col = client.get_or_create_collection("text_embeddings")

    over = max(k * 4, k)
    out = col.query(query_embeddings=[qvec], n_results=over,
                    include=["documents", "distances", "embeddings"])
    docs  = out["documents"][0]
    dists = out["distances"][0]
    embs  = np.array(out["embeddings"][0], dtype=np.float32)

    # dedupe exact matches
    docs, dists, embs_list = _dedupe_docs(docs, dists, embs.tolist())
    embs = np.array(embs_list, dtype=np.float32)

    # MMR diversify
    if mmr and len(docs) > k:
        sel = _mmr_select(qvec, embs, lambd=mmr_lambda, topk=k)
        docs  = [docs[i] for i in sel]
        dists = [dists[i] for i in sel]
    else:
        order = np.argsort(dists)[:k]
        docs  = [docs[i] for i in order]
        dists = [dists[i] for i in order]

    # Build context
    numbered, total = [], 0
    for i, (doc, dist) in enumerate(zip(docs, dists), 1):
        piece = f"[{i}] {doc.strip()}\n"
        if total + len(piece) > max_context_chars:
            break
        numbered.append(piece)
        total += len(piece)
    context = "".join(numbered)

    system = (
        "You are a careful assistant. Answer ONLY using the provided context snippets. "
        "Cite sources inline with bracket numbers like [1], [2]. "
        + ("If the answer is not in the context, say you don't know."
           if STRICT_CONTEXT else
           "If the context seems insufficient, you may answer briefly without citations as a general definition.")
    )
    prompt = f"Question: {q}\n\nContext snippets:\n{context}\n---\nAnswer with citations:"

    completion = _generate(prompt, system=system)
    print("\n=== Answer ===")
    print(completion)

    print("\n=== Sources ===")
    for i, (doc, dist) in enumerate(zip(docs, dists), 1):
        score = 1.0 - dist
        print(f"[{i}] score={score:.4f}  {textwrap.shorten(doc.replace('\\n',' '), width=200)}")
