"""LangGraph 编排：摘要、思维导图、可选字幕索引和问答。"""

import logging
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph


class SummaryState(TypedDict, total=False):
    subtitle_text: str
    language: str
    summary: str
    mindmap: str
    index_input: tuple[int, str, dict]


class ChatState(TypedDict, total=False):
    subtitle_text: str
    question: str
    answer: str
    url: str
    index_user_id: int
    sources: list[dict]


def _emit(event: dict) -> None:
    get_stream_writer()(event)


def build_summary_graph(summarizer):
    """构建摘要图；模型对象由调用方注入，便于复用现有实现和测试。"""

    def summarize(state: SummaryState):
        parts = []
        for token in summarizer.summarize_stream(
            state["subtitle_text"], state.get("language", "zh")
        ):
            parts.append(token)
            _emit({"event": "summary", "data": token})
        return {"summary": "".join(parts)}

    def mindmap(state: SummaryState):
        result = summarizer.generate_mindmap(
            state["subtitle_text"], state.get("language", "zh")
        )
        _emit({"event": "mindmap", "data": {"markdown": result}})
        return {"mindmap": result}

    def index_video(state: SummaryState):
        from video_index import index_subtitles

        try:
            result = index_subtitles(*state["index_input"])
        except Exception as exc:
            logging.getLogger(__name__).warning("字幕索引失败：%s", type(exc).__name__)
            result = {"status": "failed", "message": "字幕索引未完成，请检查本地 Ollama 和索引存储。"}
        _emit({"event": "video_index", "data": result})
        return {}

    graph = StateGraph(SummaryState)
    graph.add_node("summarize", summarize)
    graph.add_node("mindmap", mindmap)
    graph.add_node("index_video", index_video)
    graph.add_edge(START, "summarize")
    graph.add_edge("summarize", "mindmap")
    graph.add_conditional_edges("mindmap", lambda state: "index_video" if "index_input" in state else END, ["index_video", END])
    graph.add_edge("index_video", END)
    return graph.compile()


def build_chat_graph(summarizer, extract_subtitles):
    """先查私有索引，再按需加载旧版字幕上下文。"""

    def retrieve(state: ChatState):
        from video_index import retrieve_subtitles

        try:
            sources = retrieve_subtitles(state["index_user_id"], state["url"], state["question"])
        except Exception as exc:
            logging.getLogger(__name__).warning("字幕检索失败：%s", type(exc).__name__)
            sources = []
        return {"sources": sources}

    def answer(state: ChatState):
        sources = state.get("sources", [])
        if sources:
            subtitle_text = "\n\n".join(source["text"] for source in sources)
        else:
            subtitle_text = state["subtitle_text"]
            if not subtitle_text.strip():
                subtitle = extract_subtitles(state["url"])
                if not subtitle["has_subtitle"]:
                    _emit({"event": "error", "data": {"message": "该视频没有可用的字幕，无法回答问题"}})
                    return {}
                subtitle_text = subtitle["full_text"]
        parts = []
        for token in summarizer.chat_stream(subtitle_text, state["question"]):
            parts.append(token)
            _emit({"event": "answer", "data": token})
        result = "".join(parts)
        if sources and result.strip():
            _emit({"event": "sources", "data": sources})
        return {"answer": result}

    graph = StateGraph(ChatState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("answer", answer)
    graph.add_conditional_edges(START, lambda state: "retrieve" if "index_user_id" in state else "answer", ["retrieve", "answer"])
    graph.add_edge("retrieve", "answer")
    graph.add_edge("answer", END)
    return graph.compile()
