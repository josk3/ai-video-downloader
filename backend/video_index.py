"""本地字幕向量索引；不参与现有问答。"""

import hashlib
import json
import math
from pathlib import Path
from threading import Lock

import httpx

INDEX_PATH = Path(__file__).resolve().parent / "data" / "video_index"
EMBED_MODEL = "qwen3-embedding:4b"
COLLECTION = "video_subtitles_qwen3_4b_v1"
# ponytail: 单进程串行建库；多 worker 部署前改用独立索引 worker。
_index_lock = Lock()


def chunk_subtitles(segments):
    cues = []
    for segment in segments:
        start, end = segment["start"], segment["end"]
        text = " ".join(segment["text"].split())
        if text and math.isfinite(start) and math.isfinite(end) and 0 <= start <= end:
            cues.append((start, end, text))

    chunks = []
    parts = []
    for start, end, text in sorted(cues):
        if parts and (max(end, chunk_end) - chunk_start > 60 or length + len(text) + 1 > 600):
            chunks.append({"start": chunk_start, "end": chunk_end, "text": " ".join(parts)})
            parts = []
        if not parts:
            chunk_start, chunk_end, length = start, end, 0
        parts.append(text)
        chunk_end = max(chunk_end, end)
        length += len(text) + 1
    if parts:
        chunks.append({"start": chunk_start, "end": chunk_end, "text": " ".join(parts)})
    return chunks


def _fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def _embed(texts):
    vectors = []
    with httpx.Client(base_url="http://127.0.0.1:11434", timeout=60, trust_env=False) as client:
        for offset in range(0, len(texts), 16):
            batch = texts[offset:offset + 16]
            response = client.post("/api/embed", json={"model": EMBED_MODEL, "input": batch, "truncate": False})
            response.raise_for_status()
            embeddings = response.json()["embeddings"]
            if len(embeddings) != len(batch):
                raise ValueError("Ollama 返回的向量数量与字幕片段不一致")
            vectors.extend(embeddings)
    return vectors


def index_subtitles(user_id: int, url: str, subtitle_data: dict) -> dict:
    chunks = chunk_subtitles(subtitle_data["segments"])
    if not chunks:
        return {"status": "skipped", "chunk_count": 0}
    if len(chunks) > 512:
        raise ValueError("字幕片段超过单次索引上限")

    scope = {
        "user_id": user_id,
        "video_key": _fingerprint(url.strip()),
        "language": subtitle_data["language"],
    }
    where = {"$and": [{key: value} for key, value in scope.items()]}
    revision = _fingerprint([scope, chunks])
    ids = [f"{revision}:{i}" for i in range(len(chunks))]
    with _index_lock:
        collection = _collection(create=True)
        existing = set(collection.get(where=where, include=[])["ids"])
        if existing == set(ids):
            return {"status": "reused", "chunk_count": len(chunks)}
        if not set(ids).issubset(existing):
            texts = [chunk["text"] for chunk in chunks]
            collection.upsert(
                ids=ids,
                documents=texts,
                embeddings=_embed(texts),
                metadatas=[{**scope, "start": chunk["start"], "end": chunk["end"]} for chunk in chunks],
            )
        if stale := existing.difference(ids):
            collection.delete(ids=sorted(stale))
    return {"status": "indexed", "chunk_count": len(chunks)}


def _collection(*, create=False):
    import chromadb
    from chromadb.config import Settings

    client = chromadb.PersistentClient(path=str(INDEX_PATH), settings=Settings(anonymized_telemetry=False))
    open_collection = client.get_or_create_collection if create else client.get_collection
    return open_collection(COLLECTION, embedding_function=None)


def retrieve_subtitles(user_id: int, url: str, question: str) -> list[dict]:
    from chromadb.errors import NotFoundError

    if not (Path(INDEX_PATH) / "chroma.sqlite3").is_file():
        return []
    where = {"$and": [{"user_id": user_id}, {"video_key": _fingerprint(url.strip())}]}
    with _index_lock:
        try:
            collection = _collection()
        except NotFoundError:
            return []
        if not collection.get(where=where, limit=1, include=[])["ids"]:
            return []
    query_embedding = _embed([question])
    with _index_lock:
        hits = collection.query(query_embeddings=query_embedding, where=where, n_results=5,
                                include=["documents", "metadatas"])
    # ponytail: 最多 5 条，每条取 1200 字，确保来源文本都进入现有问答上下文。
    return [
        {"start": meta["start"], "end": meta["end"], "language": meta["language"], "text": text[:1200]}
        for text, meta in zip(hits["documents"][0], hits["metadatas"][0], strict=True)
    ]
