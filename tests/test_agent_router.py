import unittest

from app.agent_router import AgentToolRouter
from app.models import ToolRouteDecision


class _RoutingLLM:
    def __init__(self, route="direct"):
        self.route = route
        self.calls = []

    def route_tools(self, **kwargs):
        self.calls.append(kwargs)
        return ToolRouteDecision(
            route=self.route,
            reason="测试模型完成判断",
            source="model",
            confidence=0.88,
        )


class AgentToolRouterTests(unittest.TestCase):
    def test_clear_greeting_skips_model(self):
        llm = _RoutingLLM()
        decision = AgentToolRouter(llm).route(
            user_text="你好",
            recent_messages=[],
            persona_id="teacher",
            persona_name="林老师",
            has_knowledge_base=False,
            allow_web=False,
        )

        self.assertEqual(decision.route, "direct")
        self.assertEqual(decision.source, "rule")
        self.assertEqual(llm.calls, [])

    def test_multiple_web_keywords_are_one_unambiguous_category(self):
        llm = _RoutingLLM()
        decision = AgentToolRouter(llm).route(
            user_text="江南大学今年最新的招生计划是什么？",
            recent_messages=[],
            persona_id="jiangnan",
            persona_name="江南小助理",
            has_knowledge_base=False,
            allow_web=True,
        )

        self.assertEqual(decision.route, "official_web")
        self.assertEqual(decision.source, "rule")
        self.assertEqual(llm.calls, [])

    def test_conflicting_categories_use_model(self):
        llm = _RoutingLLM("rag_and_web")
        decision = AgentToolRouter(llm).route(
            user_text="根据我上传的资料，比较今年最新的招生计划。",
            recent_messages=[],
            persona_id="jiangnan",
            persona_name="江南小助理",
            has_knowledge_base=True,
            allow_web=True,
        )

        self.assertEqual(decision.route, "rag_and_web")
        self.assertEqual(decision.source, "model")
        self.assertEqual(len(llm.calls), 1)

    def test_unmatched_question_uses_model(self):
        llm = _RoutingLLM("direct")
        decision = AgentToolRouter(llm).route(
            user_text="什么是梯度下降？",
            recent_messages=[{"role": "assistant", "content": "我们学习机器学习。"}],
            persona_id="teacher",
            persona_name="林老师",
            has_knowledge_base=False,
            allow_web=False,
        )

        self.assertEqual(decision.route, "direct")
        self.assertEqual(decision.source, "model")
        self.assertEqual(len(llm.calls), 1)

    def test_scene_with_knowledge_prefers_its_knowledge_base(self):
        llm = _RoutingLLM("local_rag")
        decision = AgentToolRouter(llm).route(
            user_text="日常饮食要注意什么？",
            recent_messages=[],
            persona_id="nurse",
            persona_name="安宁护士",
            has_knowledge_base=True,
            allow_web=False,
        )

        self.assertEqual(decision.route, "local_rag")
        self.assertEqual(decision.source, "rule")
        self.assertEqual(llm.calls, [])


if __name__ == "__main__":
    unittest.main()
