"""AI 视频总结相关 API 路由（独立模块，通过 include_router 挂载）"""

import asyncio
import json
import logging
import os
from collections.abc import AsyncIterable
from hashlib import sha256
from tempfile import TemporaryFile

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent, format_sse_event
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

import transcription
import video_visual
from auth import get_optional_user
from database import check_and_increment_summary, consume_summary, get_db, FREE_DAILY_SUMMARY_LIMIT

router = APIRouter(prefix="/api", tags=["AI 总结"])


class SummarizeRequest(BaseModel):
    url: str
    language: str = "zh"


class ChatRequest(BaseModel):
    url: str
    question: str
    subtitle_text: str = ""


def _check_summary_permission(user: dict | None):
    """
    检查 AI 总结权限。
    未登录用户：不允许使用。
    免费用户：每日限制次数。
    VIP 用户：无限制。
    返回 (allowed, remaining, message)
    """
    if not user:
        return False, 0, "请先登录后使用 AI 总结功能"

    allowed, remaining = check_and_increment_summary(user["id"])
    if not allowed:
        return False, 0, f"今日免费 AI 总结次数已用完（每日 {FREE_DAILY_SUMMARY_LIMIT} 次），开通 VIP 可无限使用"

    return True, remaining, None


def _get_summarizer():
    """延迟初始化 VideoSummarizer（仅在首次调用时创建）"""
    from summarizer import VideoSummarizer
    if not hasattr(_get_summarizer, "_instance"):
        try:
            _get_summarizer._instance = VideoSummarizer()
        except ValueError as e:
            raise HTTPException(status_code=500, detail=str(e))
    return _get_summarizer._instance


def _get_extractor():
    """延迟初始化 SubtitleExtractor"""
    from summarizer import SubtitleExtractor
    if not hasattr(_get_extractor, "_instance"):
        _get_extractor._instance = SubtitleExtractor()
    return _get_extractor._instance


def _get_graphs():
    """延迟初始化 LangGraph 图和模型。"""
    from ai_graphs import build_chat_graph, build_summary_graph

    if not hasattr(_get_graphs, "_instances"):
        summarizer = _get_summarizer()
        _get_graphs._instances = (
            build_summary_graph(summarizer),
            build_chat_graph(summarizer, lambda url: _get_extractor().extract(url)),
        )
    return _get_graphs._instances


async def _stream_graph(graph, inputs):
    """把 LangGraph custom 事件转换成现有 SSE 需要的事件。"""
    async for mode, chunk in graph.astream(inputs, stream_mode=["custom"]):
        if mode == "custom" and chunk.get("event"):
            yield chunk


@router.post("/summarize", response_class=EventSourceResponse)
async def summarize_video(req: SummarizeRequest, user: dict | None = Depends(get_optional_user)) -> AsyncIterable[ServerSentEvent]:
    """
    AI 视频总结（SSE 流式）
    事件类型: subtitle / summary / mindmap / video_index（可选） / done / error / quota
    """
    if user is None:
        yield _event("error", {"message": "请先登录后使用 AI 总结功能", "need_login": True})
        return

    try:
        loop = asyncio.get_event_loop()
        extractor = _get_extractor()
        subtitle_data = await loop.run_in_executor(
            None, extractor.extract, req.url
        )

        remaining = 0
        if subtitle_data["has_subtitle"]:
            allowed, remaining, message = _check_summary_permission(user)
            if not allowed:
                yield _event("error", {"message": message, "need_vip": True})
                return
        inputs = {"subtitle_text": subtitle_data["full_text"], "language": req.language}
        if os.getenv("VIDEO_INDEX_ENABLED") == "1":
            inputs["index_input"] = (user["id"], req.url, subtitle_data)
        async for event in _summary_events(subtitle_data, inputs, remaining):
            yield event

    except Exception as e:
        yield ServerSentEvent(
            raw_data=json.dumps({"message": f"总结失败: {str(e)}"}, ensure_ascii=False),
            event="error",
        )


def _event(name, data):
    return ServerSentEvent(event=name, raw_data=json.dumps(data, ensure_ascii=False))


async def _summary_events(subtitle_data, inputs, remaining, *, upload=False):
    yield _event("subtitle", subtitle_data)
    if not subtitle_data["has_subtitle"]:
        yield _event("error", {"message": "未找到可用字幕或可识别语音",
                               "can_transcribe": transcription.enabled() and not upload})
        return
    async for event in _stream_graph(_get_graphs()[0], inputs):
        yield _event(event["event"], event["data"])
    yield _event("quota", {"remaining": remaining, "limit": FREE_DAILY_SUMMARY_LIMIT})
    yield ServerSentEvent(raw_data="[DONE]", event="done")


class SummaryTaskRequest(SummarizeRequest):
    retry: bool = False


# ponytail: single Uvicorn worker; use durable leases before running multiple workers.
_active_tasks = set()


@router.post("/summary-task", response_class=EventSourceResponse)
async def summary_task(req: SummaryTaskRequest, user: dict | None = Depends(get_optional_user)) -> AsyncIterable[ServerSentEvent]:
    if not user:
        yield _event("error", {"message": "请先登录后使用 AI 总结功能", "need_login": True})
        return
    url = req.url.strip()
    if not url or len(url) > 4096 or not 1 <= len(req.language) <= 32:
        yield _event("error", {"message": "视频链接或语言参数无效"})
        return
    key = (user["id"], sha256(json.dumps([url, req.language]).encode()).hexdigest())
    if key in _active_tasks:
        yield _event("error", {"message": "此视频正在总结，请稍后重试", "retryable": True})
        return
    _active_tasks.add(key)
    try:
        with get_db() as conn:
            task = conn.execute("SELECT * FROM summary_tasks WHERE user_id=? AND task_key=? AND updated_at >= datetime('now', '-7 days')", key).fetchone()
        if task and task["status"] == "succeeded":
            yield _event("task", {"status": "restored"})
            for name, data in json.loads(task["result"]):
                yield ServerSentEvent(event=name, raw_data=data)
            yield ServerSentEvent(event="done", raw_data="[DONE]")
            return
        if task and not req.retry:
            yield _event("error", {"message": "上次任务未完成，可以手动重试", "retryable": True})
            return
        with get_db() as conn:
            conn.execute("DELETE FROM summary_tasks WHERE user_id=? AND updated_at < datetime('now', '-7 days')", (key[0],))
            conn.execute("""INSERT INTO summary_tasks (user_id, task_key, status) VALUES (?, ?, 'running')
                         ON CONFLICT(user_id, task_key) DO UPDATE SET status='running', updated_at=datetime('now')""", key)
        yield _event("task", {"status": "running"})
        subtitle = json.loads(task["subtitle"]) if task and task["subtitle"] else None
        if subtitle is None:
            subtitle = await run_in_threadpool(_get_extractor().extract, url)
        inputs = {"subtitle_text": subtitle["full_text"], "language": req.language}
        if not subtitle["has_subtitle"]:
            with get_db() as conn:
                conn.execute("DELETE FROM summary_tasks WHERE user_id=? AND task_key=?", key)
            async for event in _summary_events(subtitle, inputs, 0):
                yield event
            return
        with get_db() as conn:
            conn.execute("BEGIN IMMEDIATE")
            remaining = conn.execute("SELECT remaining FROM summary_tasks WHERE user_id=? AND task_key=?", key).fetchone()[0]
            allowed = True
            if remaining is None:
                allowed, remaining = consume_summary(conn, key[0])
            if allowed:
                conn.execute("UPDATE summary_tasks SET subtitle=?, remaining=? WHERE user_id=? AND task_key=?",
                             (json.dumps(subtitle, ensure_ascii=False), remaining, *key))
            else:
                conn.execute("DELETE FROM summary_tasks WHERE user_id=? AND task_key=?", key)
        if not allowed:
            yield _event("error", {"message": "今日免费总结次数已用完", "need_vip": True})
            return
        if os.getenv("VIDEO_INDEX_ENABLED") == "1":
            inputs["index_input"] = (key[0], url, subtitle)
        result, parts = [], []
        async for event in _summary_events(subtitle, inputs, remaining):
            if event.event == "summary":
                parts.append(json.loads(event.raw_data))
            elif event.event == "done":
                with get_db() as conn:
                    conn.execute("""UPDATE summary_tasks SET status='succeeded', result=?, subtitle=NULL,
                                 updated_at=datetime('now') WHERE user_id=? AND task_key=?""",
                                 (json.dumps(result, ensure_ascii=False), *key))
            elif event.event not in ("quota", "error"):
                if event.event == "mindmap":
                    if not "".join(parts).strip():
                        raise ValueError("Empty summary")
                    result.append(("summary", json.dumps("".join(parts), ensure_ascii=False)))
                result.append((event.event, event.raw_data))
            yield event
    except Exception as exc:
        logging.getLogger(__name__).warning("摘要任务失败：%s", type(exc).__name__)
        try:
            with get_db() as conn:
                conn.execute("UPDATE summary_tasks SET status='failed' WHERE user_id=? AND task_key=? AND status='running'", key)
        except Exception:
            logging.getLogger(__name__).exception("无法保存任务失败状态")
        yield _event("error", {"message": "摘要任务未完成，请重试", "retryable": True})
    finally:
        _active_tasks.discard(key)


def _upload_error(message, status_code, **flags):
    event = _event("error", {"message": message, **flags})
    return EventSourceResponse(iter([format_sse_event(event=event.event, data_str=event.raw_data)]),
                               status_code=status_code)


@router.post("/summarize-upload", responses={200: {"content": {"text/event-stream": {}}}})
async def summarize_upload(request: Request, user: dict | None = Depends(get_optional_user)):
    # Read the body before returning a streaming response; both must not consume ASGI receive concurrently.
    if not user:
        return _upload_error("请先登录后使用本地转录", 401, need_login=True)
    if not transcription.enabled():
        return _upload_error("本地转录未启用", 503)
    if not transcription.TRANSCRIPTION_SLOT.acquire(blocking=False):
        return _upload_error("已有转录在运行，请稍后重试", 429)
    try:
        with TemporaryFile() as media:
            size = 0
            async with asyncio.timeout(90):
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > transcription.MAX_UPLOAD:
                        return _upload_error("文件不得超过 64 MiB", 413)
                    media.write(chunk)
            if not size:
                return _upload_error("请上传非空音视频文件", 400)
            allowed, remaining, message = _check_summary_permission(user)
            if not allowed:
                return _upload_error(message, 403, need_vip=True)
            media.seek(0)
            subtitle_data = await run_in_threadpool(transcription.transcribe, media)
    except ValueError as exc:
        return _upload_error(str(exc), 422)
    except TimeoutError:
        return _upload_error("上传超时，请重试", 408)
    except Exception:
        return _upload_error("本地转录失败，请检查 FFmpeg、Whisper 模型和依赖配置", 503)
    finally:
        transcription.TRANSCRIPTION_SLOT.release()

    async def stream():
        try:
            async for event in _summary_events(subtitle_data, {"subtitle_text": subtitle_data["full_text"]}, remaining, upload=True):
                yield format_sse_event(event=event.event, data_str=event.raw_data)
        except Exception:
            event = _event("error", {"message": "转录成功，但生成摘要或导图失败"})
            yield format_sse_event(event=event.event, data_str=event.raw_data)

    return EventSourceResponse(stream())


@router.post("/video-visual")
async def video_visual_upload(request: Request, user: dict | None = Depends(get_optional_user)):
    if not user:
        raise HTTPException(401, "请先登录后分析本地视频")
    if os.getenv("VIDEO_VISUAL_ENABLED") != "1":
        raise HTTPException(503, "视觉分析未启用，请在后端配置 VIDEO_VISUAL_ENABLED=1")
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "请上传视频文件")
    if not video_visual.SLOT.acquire(blocking=False):
        raise HTTPException(429, "已有视觉分析在运行，请稍后重试")
    try:
        with TemporaryFile() as media:
            size = 0
            async with asyncio.timeout(90):
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > transcription.MAX_UPLOAD:
                        raise HTTPException(413, "文件不得超过 64 MiB")
                    media.write(chunk)
            if not size:
                raise HTTPException(400, "请上传非空视频文件")
            return await run_in_threadpool(video_visual.analyze, media)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except FileNotFoundError:
        raise HTTPException(503, "未找到 FFmpeg 或 ffprobe") from None
    except TimeoutError:
        raise HTTPException(408, "上传超时，请重试") from None
    finally:
        video_visual.SLOT.release()


@router.post("/chat", response_class=EventSourceResponse)
async def chat_with_video(req: ChatRequest, user: dict | None = Depends(get_optional_user)) -> AsyncIterable[ServerSentEvent]:
    """AI 视频问答（SSE 流式）"""
    try:
        inputs = {"url": req.url, "subtitle_text": req.subtitle_text, "question": req.question}
        if user and req.url and os.getenv("VIDEO_INDEX_ENABLED") == "1" and req.question.strip():
            inputs["index_user_id"] = user["id"]
        async for event in _stream_graph(_get_graphs()[1], inputs):
            yield ServerSentEvent(
                raw_data=json.dumps(event["data"], ensure_ascii=False),
                event=event["event"],
            )
            if event["event"] == "error":
                return

        yield ServerSentEvent(raw_data="[DONE]", event="done")

    except Exception as e:
        yield ServerSentEvent(
            raw_data=json.dumps({"message": f"回答失败: {str(e)}"}, ensure_ascii=False),
            event="error",
        )
