# Run:  python scripts/eval_retrieval.py
# Requires: pip install fastembed chromadb
import os
from statistics import fmean
from typing import List

import chromadb
from fastembed import TextEmbedding

BATCH = int(os.getenv("EVAL_BATCH", "64"))
MODEL = os.getenv("FASTEMBED_MODEL", "BAAI/bge-small-en-v1.5")

def batched(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i+size]

# --- connect (persistent) ---
client = chromadb.PersistentClient(path="chromadb_store")
col = client.get_or_create_collection("text_embeddings")

# NOTE: ids are always returned; you don't request them in include
store = col.get(include=["documents", "embeddings"])
ids:  List[str]          = store["ids"]
docs: List[str] | None   = store.get("documents")
embs: List[List[float]]  = store.get("embeddings")

N = len(ids)
assert N > 0, "No vectors found in Chroma."
assert embs is not None and len(embs) == N, "Embeddings missing or count mismatch."

# --- 1) Self-retrieval (does each vector retrieve itself?) ---
hits1 = 0
rr5 = []

for i in range(N):
    out = col.query(query_embeddings=[embs[i]], n_results=5)  # ids always included
    top_ids = out["ids"][0]
    if ids[i] in top_ids:
        rank = top_ids.index(ids[i]) + 1
        hits1 += (rank == 1)
        rr5.append(1.0 / rank)
    else:
        rr5.append(0.0)

self_recall1 = hits1 / N
self_mrr5    = fmean(rr5)

# --- 2) Text-query probe (first ~12 words of each chunk) ---
def short_query(t: str, n_words=12) -> str:
    if not t: return ""
    ws = t.split()
    return " ".join(ws[:n_words])

docs = docs or [""] * N
queries = [short_query(t) for t in docs]

embedder = TextEmbedding(model_name=MODEL)

# Embed all queries
qvecs: List[List[float]] = []
for batch in batched(queries, BATCH):
    for v in embedder.embed(batch):
        qvecs.append(v)

# Align lengths (some embed libs may drop empties)
M = min(len(qvecs), N)
qvecs = qvecs[:M]
ids_q = ids[:M]

hits1_q = 0
rr5_q: List[float] = []

processed = 0
for batch in batched(qvecs, BATCH):
    out = col.query(query_embeddings=batch, n_results=5)  # returns ids for each query in batch
    tops = out["ids"]  # list of lists
    for j, top in enumerate(tops):
        idx = processed + j                     # stable offset (fixed bug)
        tgt = ids_q[idx]
        if tgt in top:
            rank = top.index(tgt) + 1
            hits1_q += (rank == 1)
            rr5_q.append(1.0 / rank)
        else:
            rr5_q.append(0.0)
    processed += len(batch)

text_recall1 = hits1_q / M if M else 0.0
text_mrr5    = fmean(rr5_q) if rr5_q else 0.0

print("\n=== Retrieval Eval ===")
print(f"Vectors evaluated   : {N}")
print(f"Self Recall@1       : {self_recall1:.3f}")
print(f"Self MRR@5          : {self_mrr5:.3f}")
print(f"Text Recall@1       : {text_recall1:.3f}")
print(f"Text MRR@5          : {text_mrr5:.3f}")
