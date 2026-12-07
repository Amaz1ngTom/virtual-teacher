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

    def test_bundled_persona_preset_is_installed_once_and_stays_deleted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data_dir = root / "data"
            preset_dir = root / "presets"
            preset_dir.mkdir()
            (preset_dir / "demo.png").write_bytes(
                b"\x89PNG\r\n\x1a\n" + b"preset"
            )
            (preset_dir / "demo.json").write_text(
                """{
                  "avatar": "demo.png",
                  "persona": {
                    "persona_id": "demo-friend",
                    "name": "演示朋友",
                    "title": "陪伴角色",
                    "scene": "聊天",
                    "description": "测试预设",
                    "greeting": "你好",
                    "system_prompt": "自然聊天。",
                    "accent": "#168ecb"
                  }
                }""",
                encoding="utf-8",
            )

            configure_persona_store(data_dir, preset_dir)
            avatar_path = Path(get_persona("demo-friend").reference_image or "")
            self.assertTrue(avatar_path.is_file())
            self.assertFalse(get_persona("demo-friend").built_in)

            delete_persona("demo-friend")
            self.assertFalse(avatar_path.exists())
            configure_persona_store(data_dir, preset_dir)
            with self.assertRaisesRegex(ValueError, "Unknown persona"):
                get_persona("demo-friend")


if __name__ == "__main__":
    unittest.main()
