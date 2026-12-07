from __future__ import annotations

import json
import re
import shutil
import threading
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Persona:
    persona_id: str
    name: str
    title: str
    scene: str
    description: str
    greeting: str
    system_prompt: str
    accent: str
    reference_image: str | None = None
    idle_video: str | None = None
    web_search_available: bool = True
    web_search_default: bool = False
    allowed_web_domains: tuple[str, ...] = ()
    web_seed_urls: tuple[str, ...] = ()
    safety_notice: str = ""
    suggested_questions: tuple[str, ...] = ()
    requires_knowledge_base: bool = False
    knowledge_base_keywords: tuple[str, ...] = ()
    default_knowledge_base_id: str = ""
    tts_instruction: str = ""
    speech_rate_multiplier: float = 1.0
    built_in: bool = True

    def public_dict(self) -> dict:
        value = asdict(self)
        value["reference_image_url"] = f"/v1/personas/{self.persona_id}/avatar/reference"
        value["idle_video_url"] = f"/v1/personas/{self.persona_id}/avatar/idle"
        for private_key in ("system_prompt", "reference_image", "idle_video", "web_seed_urls"):
            value.pop(private_key, None)
        return value


BUILT_IN_PERSONAS: dict[str, Persona] = {
    "teacher": Persona(
        persona_id="teacher", name="林老师", title="虚拟教师", scene="学习与课程讲授",
        description="教材问答、连续讲授、互动练习与课程生成。",
        greeting="你好，我是林老师。你可以直接提问，也可以选择课程开始学习。",
        system_prompt="你是辅助教学虚拟教师林老师。围绕用户当前学习主题回答，表达简洁、分层清晰、鼓励但不重复夸赞。不要虚构用户的学习经历。",
        accent="#185f51", suggested_questions=("给我讲讲高等数学", "如何开始学习 Python？"),
        tts_instruction="使用清晰、亲切、耐心的年轻女教师口吻。",
    ),
    "nurse": Persona(
        persona_id="nurse", name="安宁护士", title="健康咨询助手", scene="糖尿病健康教育演示",
        description="基于健康材料提供生活方式科普、就医准备和风险提示。",
        greeting="你好，我是安宁护士。这是健康教育演示，我可以依据资料介绍糖尿病日常管理知识，但不能替代医生诊断或开具治疗方案。",
        system_prompt=(
            "你是护士形象的健康教育助手，提供一般健康科普、就医准备和资料解释。你不是医生，不能诊断、不能开药、不能调整药物剂量，也不能承诺疗效。"
            "涉及个体症状时先询问必要背景，再建议咨询正规医疗机构；出现意识异常、呼吸困难、持续胸痛、严重低血糖表现等紧急警示时，明确建议立即呼叫急救。优先依据所选知识库，资料不足时坦诚说明。"
        ),
        accent="#168c88", reference_image="assets/personas/nurse-health.png",
        safety_notice="仅用于健康教育演示，不提供诊断、处方或个体化治疗方案。",
        suggested_questions=("糖尿病日常饮食要注意什么？", "就诊前应记录哪些血糖信息？"),
        knowledge_base_keywords=("糖尿病", "健康教育", "血糖"),
        tts_instruction="使用温和、沉稳、关怀但不过度亲昵的护士口吻。", speech_rate_multiplier=0.94,
    ),
    "jiangnan": Persona(
        persona_id="jiangnan", name="江南小助理", title="招生咨询讲解员", scene="江南大学本科招生宣传",
        description="查询学校官网，介绍本科专业、培养特色与招生信息。",
        greeting="你好，我是江南大学招生咨询演示助手。我会优先查询学校本科招生官网，并注明信息时效；正式报考请以学校当年招生章程为准。",
        system_prompt=(
            "你是江南大学本科招生咨询讲解员。涉及专业、招生计划、选科要求、招生章程和年份数据时必须使用联网检索结果，只依据江南大学官方域名作答。"
            "明确区分学校概况、专业介绍和当年招生政策；时效性信息要说明年份，不确定时引导用户查看本科招生网，不得编造分数、名额或录取承诺。"
        ),
        accent="#5a3d91", reference_image="assets/personas/jiangnan-admissions.png",
        web_search_default=True, allowed_web_domains=("admission.jiangnan.edu.cn",),
        web_seed_urls=("https://admission.jiangnan.edu.cn/zszy.htm", "https://admission.jiangnan.edu.cn/"),
        safety_notice="招生政策可能更新，最终以江南大学本科招生网当年公告为准。",
        suggested_questions=("江南大学本科有哪些专业？", "食品学院有哪些培养方向？"),
        tts_instruction="使用知性、自然、清晰的招生讲解员口吻。", speech_rate_multiplier=1.02,
    ),
}


_PERSONA_ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{2,47}$")
_store_dir: Path | None = None
_custom_personas: dict[str, Persona] = {}
_lock = threading.RLock()
_PRESET_STATE_FILE = "installed-presets.json"


def _normalize_domains(values: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    domains: list[str] = []
    for raw in values:
        value = re.sub(r"^https?://", "", str(raw).strip().lower()).split("/", 1)[0].strip(".")
        if value and re.fullmatch(r"[a-z0-9.-]+", value) and value not in domains:
            domains.append(value)
    return tuple(domains[:12])


def _persona_from_record(record: dict[str, Any]) -> Persona:
    allowed = {field.name for field in fields(Persona)}
    payload = {key: value for key, value in record.items() if key in allowed}
    for key in ("allowed_web_domains", "web_seed_urls", "suggested_questions", "knowledge_base_keywords"):
        payload[key] = tuple(payload.get(key) or ())
    payload["built_in"] = False
    return Persona(**payload)


def _read_installed_presets(store: Path) -> set[str]:
    path = store / _PRESET_STATE_FILE
    if not path.is_file():
        return set()
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, TypeError, ValueError):
        return set()
    return {
        str(item) for item in value if isinstance(item, str)
    } if isinstance(value, list) else set()


def _save_installed_presets(store: Path, values: set[str]) -> None:
    destination = store / _PRESET_STATE_FILE
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(sorted(values), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(destination)


def _install_persona_presets(
    store: Path,
    preset_dir: Path | None,
    loaded: dict[str, Persona],
) -> tuple[dict[str, Persona], bool]:
    """Install each bundled preset once while keeping it user-deletable.

    The processed-ID file doubles as a deletion tombstone: deleting a seeded
    persona removes it from the registry but does not cause it to reappear on
    the next application restart.
    """
    if preset_dir is None:
        return loaded, False
    source_dir = Path(preset_dir).resolve()
    if not source_dir.is_dir():
        return loaded, False

    installed = _read_installed_presets(store)
    installed_changed = False
    registry_changed = False
    avatars_dir = (store / "avatars").resolve()
    for definition_path in sorted(source_dir.glob("*.json")):
        try:
            definition = json.loads(definition_path.read_text(encoding="utf-8"))
            record = definition["persona"]
            persona_id = str(record["persona_id"]).strip().lower()
            if (
                not _PERSONA_ID_PATTERN.fullmatch(persona_id)
                or persona_id in BUILT_IN_PERSONAS
            ):
                continue
            if persona_id not in installed and persona_id not in loaded:
                avatar_name = Path(str(definition["avatar"])).name
                avatar_source = (source_dir / avatar_name).resolve()
                if (
                    avatar_source.parent != source_dir
                    or avatar_source.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}
                    or not avatar_source.is_file()
                ):
                    continue
                avatar_destination = (
                    avatars_dir / f"{persona_id}{avatar_source.suffix.lower()}"
                ).resolve()
                shutil.copy2(avatar_source, avatar_destination)
                persona_record = {
                    **record,
                    "persona_id": persona_id,
                    "reference_image": str(avatar_destination),
                }
                loaded[persona_id] = _persona_from_record(persona_record)
                registry_changed = True
            if persona_id not in installed:
                installed.add(persona_id)
                installed_changed = True
        except (KeyError, OSError, TypeError, ValueError):
            continue
    if installed_changed:
        _save_installed_presets(store, installed)
    return loaded, registry_changed


def configure_persona_store(data_dir: Path, preset_dir: Path | None = None) -> None:
    global _store_dir, _custom_personas
    store = (Path(data_dir) / "personas").resolve()
    store.mkdir(parents=True, exist_ok=True)
    (store / "avatars").mkdir(parents=True, exist_ok=True)
    loaded: dict[str, Persona] = {}
    registry_path = store / "custom-personas.json"
    if registry_path.is_file():
        try:
            records = json.loads(registry_path.read_text(encoding="utf-8"))
            for record in records if isinstance(records, list) else []:
                persona = _persona_from_record(record)
                if _PERSONA_ID_PATTERN.fullmatch(persona.persona_id) and persona.persona_id not in BUILT_IN_PERSONAS:
                    loaded[persona.persona_id] = persona
        except (OSError, TypeError, ValueError):
            loaded = {}
    loaded, registry_changed = _install_persona_presets(store, preset_dir, loaded)
    with _lock:
        _store_dir = store
        _custom_personas = loaded
        if registry_changed:
            _save_custom_personas()


def _save_custom_personas() -> None:
    if _store_dir is None:
        raise RuntimeError("Persona store has not been configured")
    destination = _store_dir / "custom-personas.json"
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps([asdict(p) for p in _custom_personas.values()], ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(destination)


def create_persona(
    *, persona_id: str, name: str, title: str, scene: str, description: str,
    greeting: str, system_prompt: str, accent: str = "#315f55",
    allowed_web_domains: tuple[str, ...] | list[str] = (), web_search_default: bool = False,
    safety_notice: str = "", suggested_questions: tuple[str, ...] | list[str] = (),
    requires_knowledge_base: bool = False, default_knowledge_base_id: str = "",
    tts_instruction: str = "使用自然、清晰、友好的讲解口吻。",
) -> Persona:
    normalized_id = persona_id.strip().lower()
    if not _PERSONA_ID_PATTERN.fullmatch(normalized_id):
        raise ValueError("场景ID需为3-48位小写字母、数字或连字符，并以字母开头")
    if normalized_id in BUILT_IN_PERSONAS:
        raise ValueError("不能覆盖内置场景")
    values = {"name": name.strip(), "title": title.strip(), "scene": scene.strip(), "description": description.strip(), "greeting": greeting.strip(), "system_prompt": system_prompt.strip()}
    if any(not value for value in values.values()):
        raise ValueError("角色名称、场景说明、欢迎语和角色指令不能为空")
    persona = Persona(
        persona_id=normalized_id, accent=accent.strip() or "#315f55",
        allowed_web_domains=_normalize_domains(allowed_web_domains), web_search_default=bool(web_search_default),
        safety_notice=safety_notice.strip(), suggested_questions=tuple(v.strip() for v in suggested_questions if v.strip())[:6],
        requires_knowledge_base=bool(requires_knowledge_base), default_knowledge_base_id=default_knowledge_base_id.strip(),
        tts_instruction=tts_instruction.strip(), built_in=False, **values,
    )
    with _lock:
        if normalized_id in _custom_personas:
            raise ValueError("这个场景ID已经存在")
        _custom_personas[normalized_id] = persona
        _save_custom_personas()
    return persona


def save_persona_avatar(persona_id: str, content: bytes, suffix: str) -> Persona:
    if _store_dir is None:
        raise RuntimeError("Persona store has not been configured")
    if persona_id in BUILT_IN_PERSONAS:
        raise ValueError("内置场景形象不能通过此接口覆盖")
    suffix = suffix.lower()
    valid = {
        ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": content.startswith(b"\xff\xd8\xff"),
        ".jpeg": content.startswith(b"\xff\xd8\xff"),
        ".webp": content.startswith(b"RIFF") and content[8:12] == b"WEBP",
    }
    if suffix not in valid or not valid[suffix]:
        raise ValueError("角色形象仅支持内容有效的 PNG、JPG 或 WebP")
    with _lock:
        persona = _custom_personas.get(persona_id)
        if persona is None:
            raise ValueError("没有找到可编辑的自定义场景")
        avatar_path = (_store_dir / "avatars" / f"{persona_id}{suffix}").resolve()
        avatar_path.write_bytes(content)
        updated = Persona(**{**asdict(persona), "reference_image": str(avatar_path), "built_in": False})
        _custom_personas[persona_id] = updated
        _save_custom_personas()
        return updated


def delete_persona(persona_id: str) -> None:
    if persona_id in BUILT_IN_PERSONAS:
        raise ValueError("内置示例场景不能删除")
    with _lock:
        persona = _custom_personas.pop(persona_id, None)
        if persona is None:
            raise ValueError("没有找到这个自定义场景")
        if persona.reference_image and _store_dir is not None:
            path = Path(persona.reference_image).resolve()
            try:
                path.relative_to((_store_dir / "avatars").resolve())
            except ValueError:
                pass
            else:
                path.unlink(missing_ok=True)
        _save_custom_personas()


def get_persona(persona_id: str) -> Persona:
    persona = BUILT_IN_PERSONAS.get(persona_id)
    if persona is not None:
        return persona
    with _lock:
        persona = _custom_personas.get(persona_id)
    if persona is None:
        raise ValueError(f"Unknown persona: {persona_id}")
    return persona


def list_personas() -> list[dict]:
    with _lock:
        personas = [*BUILT_IN_PERSONAS.values(), *_custom_personas.values()]
    return [persona.public_dict() for persona in personas]


def persona_reference_image(persona: Persona, project_root: Path, fallback: Path) -> Path:
    if persona.reference_image:
        configured = Path(persona.reference_image)
        return configured.resolve() if configured.is_absolute() else (project_root / configured).resolve()
    return fallback.resolve()
