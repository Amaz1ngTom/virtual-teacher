from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.adapters.llm import TeachingLLM
from app.models import ToolRouteDecision


_DIRECT_PATTERNS = (
    r"^(?:你好|您好|嗨|谢谢|再见)[！!。,.，\s]*$",
    r"你是谁",
    r"你叫什么",
    r"你能做什么",
    r"怎么使用",
)

_RAG_WORDS = (
    "根据教材",
    "根据资料",
    "根据pdf",
    "根据 PDF",
    "我上传的",
    "书中",
    "原文",
    "第几章",
    "第几页",
)

_WEB_WORDS = (
    "查官网",
    "联网查",
    "搜索官网",
    "今年",
    "最新",
    "目前",
    "招生计划",
    "招生章程",
    "录取分数",
    "选科要求",
    "报名时间",
    "本科专业",
    "招生专业",
    "专业目录",
)


class ToolRoutingState(TypedDict, total=False):
    user_text: str
    recent_messages: list[dict[str, str]]
    persona_id: str
    persona_name: str
    has_knowledge_base: bool
    allow_web: bool
    available_routes: tuple[str, ...]
    candidates: tuple[str, ...]
    needs_model: bool
    decision: ToolRouteDecision


def _contains_any(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered for word in words)


def _keyword_candidates(text: str) -> set[str]:
    candidates: set[str] = set()
    if any(re.search(pattern, text.strip(), flags=re.IGNORECASE) for pattern in _DIRECT_PATTERNS):
        candidates.add("direct")
    if _contains_any(text, _RAG_WORDS):
        candidates.add("local_rag")
    if _contains_any(text, _WEB_WORDS):
        candidates.add("official_web")
    return candidates


class AgentToolRouter:
    """Hybrid keyword + LLM router implemented as a small LangGraph.

    Rules only short-circuit unambiguous requests. Conflicts and unmatched
    questions are delegated to the lightweight routing model.
    """

    def __init__(self, llm: TeachingLLM):
        self.llm = llm
        self.graph = self._build_graph()

    def _build_graph(self):
        def preliminary_route(state: ToolRoutingState) -> dict[str, Any]:
            available = set(state["available_routes"])

            raw_candidates = _keyword_candidates(state["user_text"])
            candidates = raw_candidates & available
            if (
                not candidates
                and state["has_knowledge_base"]
                and "local_rag" in available
            ):
                return {
                    "candidates": ("local_rag",),
                    "needs_model": False,
                    "decision": ToolRouteDecision(
                        route="local_rag",
                        reason="当前场景已有知识资料，优先检索场景知识库",
                        source="rule",
                    ),
                }
            if len(candidates) == 1:
                route = next(iter(candidates))
                reasons = {
                    "direct": "命中明确的寒暄或角色信息规则",
                    "local_rag": "用户明确要求依据本地资料回答",
                    "official_web": "问题明确涉及官网或时效性信息",
                }
                return {
                    "candidates": tuple(sorted(candidates)),
                    "needs_model": False,
                    "decision": ToolRouteDecision(
                        route=route,
                        reason=reasons[route],
                        source="rule",
                    ),
                }
            return {
                "candidates": tuple(sorted(candidates)),
                "needs_model": True,
            }

        def model_route(state: ToolRoutingState) -> dict[str, Any]:
            decision = self.llm.route_tools(
                user_text=state["user_text"],
                recent_messages=state.get("recent_messages", []),
                persona_id=state["persona_id"],
                persona_name=state["persona_name"],
                has_knowledge_base=state["has_knowledge_base"],
                allow_web=state["allow_web"],
                available_routes=state["available_routes"],
            ).normalized(set(state["available_routes"]))
            return {"decision": decision}

        def after_preliminary(state: ToolRoutingState) -> str:
            return "model" if state.get("needs_model", False) else "done"

        builder = StateGraph(ToolRoutingState)
        builder.add_node("preliminary_route", preliminary_route)
        builder.add_node("model_route", model_route)
        builder.add_edge(START, "preliminary_route")
        builder.add_conditional_edges(
            "preliminary_route",
            after_preliminary,
            {"model": "model_route", "done": END},
        )
        builder.add_edge("model_route", END)
        return builder.compile()

    def route(
        self,
        *,
        user_text: str,
        recent_messages: list[dict[str, str]],
        persona_id: str,
        persona_name: str,
        has_knowledge_base: bool,
        allow_web: bool,
    ) -> ToolRouteDecision:
        available = ["direct"]
        if has_knowledge_base:
            available.append("local_rag")
        if allow_web:
            available.append("official_web")
        if has_knowledge_base and allow_web:
            available.append("rag_and_web")
        result = self.graph.invoke(
            {
                "user_text": user_text,
                "recent_messages": recent_messages,
                "persona_id": persona_id,
                "persona_name": persona_name,
                "has_knowledge_base": has_knowledge_base,
                "allow_web": allow_web,
                "available_routes": tuple(available),
            }
        )
        decision = result.get("decision")
        if not isinstance(decision, ToolRouteDecision):
            return ToolRouteDecision(
                route="direct",
                reason="路由结果不可用，已安全回退为直接回答",
                source="fallback",
                confidence=0.0,
            )
        return decision.normalized(set(available))
