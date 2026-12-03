import unittest

from app.personas import get_persona, list_personas


class PersonaRegistryTests(unittest.TestCase):
    def test_three_demo_personas_are_publicly_available(self):
        personas = {item["persona_id"]: item for item in list_personas()}
        self.assertTrue({"teacher", "nurse", "jiangnan"}.issubset(personas))
        self.assertNotIn("system_prompt", personas["nurse"])
        self.assertTrue(personas["nurse"]["safety_notice"])
        self.assertFalse(personas["nurse"]["requires_knowledge_base"])
        self.assertIn("糖尿病", personas["nurse"]["knowledge_base_keywords"])
        self.assertLess(get_persona("nurse").speech_rate_multiplier, 1.0)
        self.assertTrue(all(item["web_search_available"] for item in personas.values()))

    def test_jiangnan_search_is_limited_to_official_domains(self):
        persona = get_persona("jiangnan")
        self.assertTrue(persona.web_search_default)
        self.assertEqual(
            persona.allowed_web_domains,
            ("admission.jiangnan.edu.cn",),
        )
        self.assertTrue(persona.web_seed_urls)


if __name__ == "__main__":
    unittest.main()
