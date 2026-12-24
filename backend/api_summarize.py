"""AI 视频总结相关 API 路由（独立模块，通过 include_router 挂载）"""

import asyncio
import json
import os
from collections.abc import AsyncIterable
from tempfile import TemporaryFile

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent, format_sse_event
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

import transcription
from auth import get_optional_user
from database import check_and_increment_summary, FREE_DAILY_SUMMARY_LIMIT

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
