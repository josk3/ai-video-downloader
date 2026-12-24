"""从项目根目录运行：backend/.venv/bin/python backend/test_video_index.py [--ollama]"""

import json
import os
import sys
from socket import socket
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chromadb
import httpx
import uvicorn
from fastapi import FastAPI
from chromadb.config import Settings

import api_summarize as api
import video_index as index


def run():
    subtitle = {"has_subtitle": True, "language": "zh", "full_text": "甲 乙", "segments": [
        {"start": 2, "end": 4, "text": "甲"}, {"start": 65, "end": 70, "text": "乙"},
    ]}
    url = "https://example.test/video"
    payload = {"url": url}
    user = {"id": 1}
    model = Mock()
    model.summarize_stream.side_effect = lambda *_: iter(["摘", "要"])
    model.generate_mindmap.return_value = "# 导图"
    model.chat_stream.side_effect = lambda *_: iter(["答"])
    extractor = Mock()
    extractor.extract.return_value = subtitle
    embed = Mock(wraps=index._embed) if "--ollama" in sys.argv else Mock(
        side_effect=lambda texts: [[1.0, float(i)] for i, _ in enumerate(texts)]
    )

    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_optional_user] = lambda: user or None
    with TemporaryDirectory() as directory, socket() as sock, patch.object(index, "INDEX_PATH", directory), \
            patch.object(index, "_embed", embed), patch.object(api, "_get_summarizer", return_value=model), \
            patch.object(api, "_get_extractor", return_value=extractor), \
            patch.object(api, "check_and_increment_summary", return_value=(True, 2)), \
            patch.dict(os.environ, {"VIDEO_INDEX_ENABLED": "0"}):
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{sock.getsockname()[1]}", timeout=180, trust_env=False) as client:
                def post(path, body):
                    response = client.post(path, json=body)
                    response.raise_for_status()
                    assert response.headers["content-type"].startswith("text/event-stream")
                    events = []
                    for block in response.text.replace("\r\n", "\n").strip().split("\n\n"):
                        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
                        if "event" in fields:
                            data = fields["data"]
                            events.append((fields["event"], data if data == "[DONE]" else json.loads(data)))
                    return events

                def summarize(expected, body=payload):
                    events = post("/api/summarize", body)
                    assert [name for name, _ in events] == ["subtitle", "summary", "summary", "mindmap", *(["video_index"] if expected else []), "quota", "done"], events
                    assert events[1:4] == [("summary", "摘"), ("summary", "要"), ("mindmap", {"markdown": "# 导图"})]
                    if expected:
                        assert events[4][1]["status"] == expected, events
                    return dict(events).get("video_index")

                summarize(None)
                assert embed.call_count == 0
                os.environ["VIDEO_INDEX_ENABLED"] = "1"
                assert summarize("indexed")["chunk_count"] == 2
                summarize("reused")
                assert embed.call_count == 1
                user["id"] = 2
                summarize("indexed")
                user["id"] = 1
                summarize("indexed", {"url": f"{url}/other"})
                with patch.object(index, "_embed", side_effect=RuntimeError("offline")):
                    subtitle["segments"][1]["text"] = "丙"
                    summarize("failed")
                summarize("indexed")
                def chat(url=url, text="浏览器字幕"):
                    return post("/api/chat", {"url": url, "question": "问题", "subtitle_text": text})

                plain = [("answer", "答"), ("done", "[DONE]")]
                extractor.reset_mock()
                events = chat(text="")
                assert [name for name, _ in events] == ["answer", "sources", "done"], events
                sources = events[1][1]
                assert {(item["start"], item["end"], item["language"], item["text"]) for item in sources} == {
                    (2, 4, "zh", "甲"), (65, 70, "zh", "丙"),
                }
                assert model.chat_stream.call_args.args == ("\n\n".join(item["text"] for item in sources), "问题")
                extractor.extract.assert_not_called()
                user["id"] = 3
                assert chat() == plain
                assert model.chat_stream.call_args.args[0] == "浏览器字幕"
                user["id"] = 1
                assert chat(url="https://example.test/missing") == plain
                with patch.object(index, "_embed", side_effect=RuntimeError("offline")):
                    assert chat(text="") == plain
                    extractor.extract.assert_called_once_with(url)
                model.chat_stream.side_effect = RuntimeError("model unavailable")
                try:
                    assert [name for name, _ in chat()] == ["error"]
                finally:
                    model.chat_stream.side_effect = lambda *_: iter(["答"])
                os.environ["VIDEO_INDEX_ENABLED"] = "0"
                assert chat() == plain
                os.environ["VIDEO_INDEX_ENABLED"] = "1"
                user.clear()
                assert chat() == plain
                assert post("/api/summarize", payload)[0][1]["need_login"] is True

            collection = chromadb.PersistentClient(path=directory, settings=Settings(anonymized_telemetry=False)).get_collection(index.COLLECTION, embedding_function=None)
            rows = collection.get(where={"$and": [{"user_id": 1}, {"video_key": index._fingerprint(url)}]}, include=["documents", "metadatas", "embeddings"])
            assert sorted(rows["documents"]) == ["丙", "甲"]
            assert sorted((m["start"], m["end"]) for m in rows["metadatas"]) == [(2, 4), (65, 70)]
            assert collection.count() == 6
            hits = collection.query(query_embeddings=[rows["embeddings"][0].tolist()], n_results=2,
                                    where={"$and": [{"user_id": 1}, {"video_key": index._fingerprint(url)}]})
            assert set(hits["ids"][0]) == set(rows["ids"])
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    print("视频索引验收通过：HTTP/SSE、分块时间戳、持久化检索、复用、隔离、更新、故障降级、问答检索与时间戳来源。")


if __name__ == "__main__":
    run()
