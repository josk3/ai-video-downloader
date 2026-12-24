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


def build_chat_graph(summarizer):
    """构建视频问答图；保留现有流式输出格式。"""

    def answer(state: ChatState):
        parts = []
        for token in summarizer.chat_stream(
            state["subtitle_text"], state["question"]
        ):
            parts.append(token)
            _emit({"event": "answer", "data": token})
        return {"answer": "".join(parts)}

    graph = StateGraph(ChatState)
    graph.add_node("answer", answer)
    graph.add_edge(START, "answer")
    graph.add_edge("answer", END)
    return graph.compile()
