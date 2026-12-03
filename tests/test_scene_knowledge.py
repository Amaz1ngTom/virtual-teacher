import tempfile
import unittest
from pathlib import Path

from app.personas import (
    configure_persona_store,
    create_persona,
    delete_persona,
    get_persona,
    save_persona_avatar,
)
from app.scene_knowledge import SceneKnowledgeStore


class SceneKnowledgeStoreTests(unittest.TestCase):
    def test_existing_material_is_migrated_to_teacher_and_can_be_unbound(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SceneKnowledgeStore(
                Path(directory) / "bindings.json", ["book-a", "book-b"]
            )
            self.assertEqual(store.list("teacher"), ["book-a", "book-b"])
            store.bind("nurse", "guide-a")
            self.assertEqual(store.scenes_for("guide-a"), ["nurse"])
            self.assertTrue(store.unbind("nurse", "guide-a"))
            self.assertEqual(store.list("nurse"), [])

    def test_custom_scene_and_avatar_are_persistent(self):
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory)
            configure_persona_store(data_dir)
            create_persona(
                persona_id="campus-guide",
                name="校园小助理",
                title="讲解员",
                scene="校园参观",
                description="介绍校园信息",
                greeting="你好，欢迎参观校园。",
                system_prompt="你是校园讲解员，依据场景资料可靠地回答问题。",
            )
            content = b"\x89PNG\r\n\x1a\n" + b"demo"
            save_persona_avatar("campus-guide", content, ".png")
            configure_persona_store(data_dir)
            persona = get_persona("campus-guide")
            self.assertFalse(persona.built_in)
            self.assertTrue(Path(persona.reference_image or "").is_file())
            delete_persona("campus-guide")


if __name__ == "__main__":
    unittest.main()
