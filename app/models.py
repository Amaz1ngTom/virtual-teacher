from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


SUPPORTED_EMOTIONS = {
    "angry",
    "disgust",
    "fear",
    "happy",
    "neutral",
    "sad",
    "surprise",
}

TOOL_ROUTES = {
    "direct",
    "local_rag",
    "official_web",
    "rag_and_web",
}


@dataclass
class ToolRouteDecision:
    route: str
    reason: str
    source: str = "model"
    confidence: float = 1.0
    search_query: str = ""

    def normalized(self, available_routes: set[str] | None = None) -> "ToolRouteDecision":
        allowed = TOOL_ROUTES & set(available_routes or TOOL_ROUTES)
        route = self.route if self.route in allowed else "direct"
        try:
            confidence = float(self.confidence)
        except (TypeError, ValueError):
            confidence = 0.5
        return ToolRouteDecision(
            route=route,
            reason=str(self.reason).strip() or "未发现必须调用工具的依据",
            source=self.source if self.source in {"rule", "model", "fallback"} else "model",
            confidence=min(1.0, max(0.0, confidence)),
            search_query=str(self.search_query).strip(),
        )


@dataclass
class ReplyPlan:
    reply_text: str
    emotion: str = "neutral"
    speech_rate: float = 1.0
    memory_update: dict[str, Any] = field(default_factory=dict)
    web_sources: list[dict[str, Any]] = field(default_factory=list)

    def normalized(self) -> "ReplyPlan":
        emotion = self.emotion if self.emotion in SUPPORTED_EMOTIONS else "neutral"
        speech_rate = min(1.4, max(0.6, float(self.speech_rate)))
        return ReplyPlan(
            reply_text=str(self.reply_text).strip(),
            emotion=emotion,
            speech_rate=speech_rate,
            memory_update=dict(self.memory_update or {}),
            web_sources=list(self.web_sources or []),
        )


@dataclass
class EvaluationPlan:
    correct: bool
    feedback_text: str
    emotion: str = "neutral"
    speech_rate: float = 1.0

    def normalized(self) -> "EvaluationPlan":
        emotion = self.emotion if self.emotion in SUPPORTED_EMOTIONS else "neutral"
        speech_rate = min(1.4, max(0.6, float(self.speech_rate)))
        return EvaluationPlan(
            correct=bool(self.correct),
            feedback_text=str(self.feedback_text).strip(),
            emotion=emotion,
            speech_rate=speech_rate,
        )
