#!/usr/bin/env python3
"""Static package validator for ai-film-director-h3 v2.5.

The validator is intentionally local and read-only.  It verifies packaging and
format invariants; it never starts ComfyUI and does not claim media-quality or
browser/runtime acceptance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import unquote


REQUIRED_PATHS = (
    "SKILL.md",
    "LICENSE",
    "ATTRIBUTION.md",
    "MANIFEST.json",
    "agents/openai.yaml",
    "references/workflow-gates.md",
    "references/quality-standard.md",
    "references/directing-and-sequence.md",
    "references/construction-manual-composition.md",
    "references/visual-bible-assets-continuity.md",
    "references/h3-compilation.md",
    "references/commercial-preflight.md",
    "references/qc-repair-delivery.md",
    "rules/PROJECT_PREFERENCES.md",
    "templates/PRODUCTION_BOOK.md",
    "templates/PROJECT_STATE.yaml",
    "templates/H3_DIRECTOR_HANDOFF.yaml",
    "templates/CHARACTER_COSTUME_IDENTITY_BOARD.md",
    "scripts/check_h3_dependency.py",
    "scripts/validate_h3_prompt.py",
    "scripts/validate_package.py",
    "scripts/build_manifest.py",
    "tests/forward_cases.json",
    "skills/director-brief/SKILL.md",
    "skills/sequence/SKILL.md",
    "skills/shot-design/SKILL.md",
    "skills/first-frame/SKILL.md",
    "skills/h3-compiler/SKILL.md",
    "skills/continuity/SKILL.md",
    "skills/qc/SKILL.md",
    "skills/troubleshoot/SKILL.md",
)
TEXT_SUFFIXES = {
    ".md",
    ".txt",
    ".yaml",
    ".yml",
    ".json",
    ".py",
    ".ps1",
    ".sh",
    ".toml",
}
FRONTMATTER_ALLOWED = {"name", "description", "license", "allowed-tools", "metadata"}
FORWARD_CATEGORIES = {
    "realistic_drama_i2va",
    "animation_2d_fl2va",
    "mixed_media",
    "vertical_product_ad_ref2va",
    "long_narrative_90s",
    "vague_three_direction_gate",
    "single_prompt_quick_path",
    "rights_unclear_block",
    "unreachable_topology_block",
    "reference_role_conflict_block",
    "character_costume_identity_board",
    "named_multimodal_ref2va",
    "generation_parameters_external",
    "construction_manual_dynamic_asset_composition",
    "public_asset_model_payload_rejection",
}
FORWARD_OPERATORS = {
    "equals",
    "not_equals",
    "contains",
    "not_contains",
    "in",
    "not_in",
    "exists",
    "matches",
    "gte",
    "lte",
    "starts_with",
}

MODEL_REFERENCE_FIELDS = (
    "content",
    "provides",
    "preserve",
    "excludes",
    "source_layer",
)
AUDIT_ONLY_PROMPT_MARKERS = (
    "asset_id",
    "asset_version",
    "sha256",
    "source_file",
    "rights_status",
    "rights:",
    "权利状态",
    "上传计划",
    "上传表",
    "上传顺序",
    "文件名",
)
PROJECT_PROSE_PROMPT_MARKERS = (
    "这是发生在",
    "项目概述",
    "故事简介",
    "全片环境",
    "全片使用",
)
H3_UPLOAD_LABEL_RE = re.compile(r"<(?:Picture|Video|Audio) [1-9][0-9]*>")
H3_DEFINITION_LINE_RE = re.compile(r"^<(?:Subject|Picture|Video|Audio) [1-9][0-9]*>\s")


def _issue(
    bucket: list[dict[str, Any]], code: str, message: str, **details: Any
) -> None:
    item: dict[str, Any] = {"code": code, "message": message}
    item.update({key: value for key, value in details.items() if value is not None})
    bucket.append(item)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _iter_files(root: Path) -> list[Path]:
    return sorted(
        (
            path
            for path in root.rglob("*")
            if path.is_file() and not any(part in {"__pycache__", ".git"} for part in path.relative_to(root).parts)
        ),
        key=lambda path: path.as_posix(),
    )


def _check_required(root: Path, errors: list[dict[str, Any]]) -> None:
    for relative in REQUIRED_PATHS:
        if not (root / Path(relative)).is_file():
            _issue(
                errors,
                "REQUIRED_RESOURCE_MISSING",
                "Required v2 resource is missing.",
                path=relative,
            )


def _decode_text_files(
    root: Path,
    errors: list[dict[str, Any]],
) -> dict[str, str]:
    texts: dict[str, str] = {}
    for path in _iter_files(root):
        relative = path.relative_to(root).as_posix()
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {"LICENSE"}:
            continue
        data = path.read_bytes()
        try:
            text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            _issue(
                errors,
                "INVALID_UTF8",
                f"Text resource is not valid UTF-8: {exc}",
                path=relative,
            )
            continue
        if "\x00" in text:
            _issue(errors, "NUL_IN_TEXT", "Text resource contains a NUL character.", path=relative)
        texts[relative] = text.lstrip("\ufeff")
        if path.suffix.lower() == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                _issue(
                    errors,
                    "JSON_INVALID",
                    f"JSON resource is invalid: {exc}",
                    path=relative,
                )
    return texts


def _frontmatter(text: str) -> tuple[dict[str, str], str | None]:
    match = re.match(r"\A---\n(.*?)\n---(?:\n|\Z)", text.replace("\r\n", "\n"), re.S)
    if not match:
        return {}, "missing YAML frontmatter"
    values: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if not line or line[0].isspace() or line.lstrip().startswith("#"):
            continue
        key_match = re.match(r"([A-Za-z][A-Za-z0-9_-]*)\s*:\s*(.*)$", line)
        if key_match:
            values[key_match.group(1)] = key_match.group(2).strip().strip('"\'')
    return values, None


def _check_frontmatter(
    root: Path, texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    skill_paths = [relative for relative in texts if relative == "SKILL.md" or relative.endswith("/SKILL.md")]
    for relative in sorted(skill_paths):
        values, problem = _frontmatter(texts[relative])
        if problem:
            _issue(errors, "FRONTMATTER_INVALID", problem, path=relative)
            continue
        unknown = sorted(set(values) - FRONTMATTER_ALLOWED)
        if unknown:
            _issue(
                errors,
                "FRONTMATTER_UNSUPPORTED_KEYS",
                "Frontmatter contains keys rejected by the current local quick_validate.py.",
                path=relative,
                keys=unknown,
            )
        expected_name = root.name if relative == "SKILL.md" else Path(relative).parent.name
        if values.get("name") != expected_name:
            _issue(
                errors,
                "FRONTMATTER_NAME_MISMATCH",
                "Skill name must match its containing directory.",
                path=relative,
                expected=expected_name,
                observed=values.get("name"),
            )
        if not values.get("description"):
            _issue(errors, "FRONTMATTER_DESCRIPTION_MISSING", "Skill description is empty.", path=relative)


def _strip_fenced_code(text: str) -> str:
    return re.sub(r"(?ms)^\s*(```|~~~).*?^\s*\1\s*$", "", text)


def _check_internal_links(
    root: Path, texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    link_re = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+['\"][^'\"]*['\"])?\)")
    for relative, text in sorted(texts.items()):
        if not relative.lower().endswith(".md"):
            continue
        source = root / Path(relative)
        for match in link_re.finditer(_strip_fenced_code(text)):
            raw_target = match.group(1).strip()
            if raw_target.startswith("<") and raw_target.endswith(">"):
                raw_target = raw_target[1:-1]
            target = unquote(raw_target)
            lowered = target.lower()
            if not target or target.startswith("#") or re.match(r"^[a-z][a-z0-9+.-]*://", lowered):
                continue
            if lowered.startswith(("mailto:", "tel:")):
                continue
            target_without_fragment = target.split("#", 1)[0].split("?", 1)[0]
            if not target_without_fragment:
                continue
            if re.match(r"^[A-Za-z]:[\\/]", target_without_fragment) or target_without_fragment.startswith(("/", "\\")):
                _issue(
                    errors,
                    "INTERNAL_LINK_ABSOLUTE",
                    "Skill-internal links must be portable relative paths.",
                    path=relative,
                    target=target,
                )
                continue
            candidate = (source.parent / Path(target_without_fragment)).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                _issue(
                    errors,
                    "INTERNAL_LINK_ESCAPES_PACKAGE",
                    "Relative link escapes the skill package.",
                    path=relative,
                    target=target,
                )
                continue
            if not candidate.exists():
                _issue(
                    errors,
                    "INTERNAL_LINK_BROKEN",
                    "Relative link target does not exist.",
                    path=relative,
                    target=target,
                )


def _yaml_unquote(value: str) -> str | None:
    value = value.strip()
    if len(value) < 2 or value[0] not in ('"', "'") or value[-1] != value[0]:
        return None
    if value[0] == '"':
        try:
            decoded = json.loads(value)
            return decoded if isinstance(decoded, str) else None
        except json.JSONDecodeError:
            return None
    return value[1:-1].replace("''", "'")


def _check_openai_yaml(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    relative = "agents/openai.yaml"
    text = texts.get(relative)
    if text is None:
        return
    sections: dict[str, dict[str, tuple[str, int]]] = {}
    current: str | None = None
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        top = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*$", raw_line)
        if top:
            current = top.group(1)
            sections.setdefault(current, {})
            continue
        child = re.match(r"^  ([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*?)\s*$", raw_line)
        if child and current:
            sections[current][child.group(1)] = (child.group(2), line_number)

    if "interface" not in sections:
        _issue(errors, "OPENAI_INTERFACE_MISSING", "agents/openai.yaml needs an interface mapping.", path=relative)
        return
    interface = sections["interface"]
    decoded: dict[str, str] = {}
    for key in ("display_name", "short_description", "default_prompt"):
        if key not in interface:
            _issue(
                errors,
                "OPENAI_INTERFACE_FIELD_MISSING",
                f"Required interface field is missing: {key}",
                path=relative,
                field=key,
            )
            continue
        raw_value, line_number = interface[key]
        value = _yaml_unquote(raw_value)
        if value is None:
            _issue(
                errors,
                "OPENAI_STRING_NOT_QUOTED",
                "Interface string values must be explicitly quoted.",
                path=relative,
                field=key,
                line=line_number,
            )
            continue
        decoded[key] = value

    short_description = decoded.get("short_description", "")
    if short_description and not 25 <= len(short_description) <= 64:
        _issue(
            errors,
            "OPENAI_SHORT_DESCRIPTION_LENGTH",
            "short_description must contain 25–64 characters.",
            path=relative,
            observed_length=len(short_description),
        )
    default_prompt = decoded.get("default_prompt", "")
    if default_prompt and "$ai-film-director-h3" not in default_prompt:
        _issue(
            errors,
            "OPENAI_DEFAULT_PROMPT_INVOCATION_MISSING",
            "default_prompt must explicitly include $ai-film-director-h3.",
            path=relative,
        )

    policy = sections.get("policy")
    if policy is None or "allow_implicit_invocation" not in policy:
        _issue(
            errors,
            "OPENAI_IMPLICIT_POLICY_MISSING",
            "policy.allow_implicit_invocation must be explicitly enabled.",
            path=relative,
        )
    elif policy["allow_implicit_invocation"][0].lower() != "true":
        _issue(
            errors,
            "OPENAI_IMPLICIT_POLICY_DISABLED",
            "The skill must remain available for automatic discovery.",
            path=relative,
        )


def _check_placeholders(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    patterns = (
        ("UNFINISHED_TODO", re.compile(r"(?i)(?<![A-Za-z])(?:TODO|FIXME|TBD|TBC)(?![A-Za-z])")),
        ("UNFINISHED_REPLACEMENT", re.compile(r"(?i)\b(?:REPLACE[_ -]?ME|INSERT[_ -]?HERE|YOUR[_ -][A-Z0-9_]+)\b")),
        ("UNFINISHED_CHINESE", re.compile(r"待补充|待完善|此处填写|这里填写|尚未完成")),
    )
    scannable_suffixes = (".md", ".txt", ".yaml", ".yml")
    for relative, text in sorted(texts.items()):
        if not relative.lower().endswith(scannable_suffixes):
            continue
        for code, pattern in patterns:
            match = pattern.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                _issue(
                    errors,
                    code,
                    "Unfinished scaffold placeholder remains in a packaged resource.",
                    path=relative,
                    line=line,
                    token=match.group(0),
                )


def _check_character_board_contract(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    relative = "templates/CHARACTER_COSTUME_IDENTITY_BOARD.md"
    text = texts.get(relative)
    if text is None:
        return
    required_markers = (
        "character_id + costume_id + required_accessory_state",
        "近景面部特写",
        "正面全身",
        "右前 3/4 侧面全身",
        "背面全身",
        "#B0B0B0",
        "45° 柔和主光",
        "character_identity",
        "costume_identity",
        "不是首帧、尾帧、场景、动作或摄影机参考",
        "生成结束只代表文件进入 `REVIEW`",
    )
    for marker in required_markers:
        if marker not in text:
            _issue(
                errors,
                "CHARACTER_BOARD_CONTRACT_INCOMPLETE",
                "The fixed character/costume identity board is missing a required invariant.",
                path=relative,
                marker=marker,
            )


def _check_prompt_output_language_contract(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    required_by_file = {
        "SKILL.md": (
            "asset_generation_prompt_zh",
            "h3_generation_prompt_zh",
            "official_structured_en",
            "只交付可直接复制的中文稿",
        ),
        "references/h3-compilation.md": (
            "## 中文输出契约",
            "h3_generation_prompt_zh",
            "official_structured_en",
            "用户可见、可直接复制的完整中文",
            "用户明确“只要提示词”时，只返回上述中文提示词代码块",
        ),
        "templates/H3_DIRECTOR_HANDOFF.yaml": (
            'user_visible_language: "zh-CN"',
            'primary_profile: "h3_generation_prompt_zh"',
            'profile: "official_structured_en"',
        ),
        "templates/CHARACTER_COSTUME_IDENTITY_BOARD.md": (
            'prompt_profile: "asset_generation_prompt_zh"',
            "## 中文资产生成提示词 `asset_generation_prompt_zh`",
            "对用户固定输出完整中文稿",
        ),
        "templates/PRODUCTION_BOOK.md": (
            "中文 `asset_generation_prompt_zh`",
            "完整中文 h3_generation_prompt_zh",
            "官方适配",
        ),
    }
    for relative, markers in required_by_file.items():
        text = texts.get(relative)
        if text is None:
            continue
        for marker in markers:
            if marker not in text:
                _issue(
                    errors,
                    "CHINESE_PROMPT_OUTPUT_CONTRACT_INCOMPLETE",
                    "The Chinese user-visible prompt output contract is incomplete.",
                    path=relative,
                    marker=marker,
                )


def _check_named_multimodal_reference_contract(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    """Check audit identity, upload binding, and model-payload separation."""

    required_by_file = {
        "SKILL.md": (
            "asset_name_zh",
            "asset_version",
            "upload_order",
            "model_reference_zh",
            "content / provides / preserve / excludes / source_layer",
            "public_reference_prompt_zh",
            "subject_definitions:",
            "<Picture N>",
            "<Video N>",
            "<Audio N>",
        ),
        "references/h3-compilation.md": (
            "asset_id",
            "asset_name_zh",
            "asset_version",
            "media_type",
            "upload_scope",
            "upload_group_id",
            "upload_order",
            "h3_label",
            "roles",
            "model_reference_zh",
            "content / provides / preserve / excludes / source_layer",
            "OBSERVED RESULT",
            "audio_track_binding",
            "source_asset_id",
            "--user-prompt-zh",
            "--public-prompt",
            "--public-user-prompt-zh",
        ),
        "references/construction-manual-composition.md": (
            "ASSET_GENERATION_PROMPT_PACK",
            "ASSET_READY_GATE",
            "PUBLIC_PREFIX_PLUS_SHOT_GROUP",
            "public_asset_counts",
            "subject_definitions:",
            "summary:",
            "直接喂给 H3",
            "审计元数据",
            "截图",
        ),
        "references/visual-bible-assets-continuity.md": (
            "asset_id",
            "asset_name_zh",
            "asset_version",
            "media_type",
            "upload_scope",
            "upload_group_id",
            "upload_order",
            "h3_label",
            "roles",
        ),
        "templates/H3_DIRECTOR_HANDOFF.yaml": (
            "asset_id:",
            "asset_name_zh:",
            "asset_version:",
            "media_type:",
            "asset_status:",
            "upload_scope:",
            "upload_group_id:",
            "upload_order:",
            "h3_label:",
            "roles:",
            "model_reference_zh:",
            "content:",
            "provides:",
            "preserve:",
            "excludes:",
            "source_layer:",
            "audio_track_binding:",
            "source_asset_id:",
        ),
        "templates/PROJECT_STATE.yaml": (
            "asset_id:",
            "asset_name_zh:",
            "asset_version:",
            "media_type:",
            "upload_scope:",
            "upload_group_id:",
            "upload_order:",
            "h3_label:",
            "roles:",
        ),
        "templates/PRODUCTION_BOOK.md": (
            "Asset ID",
            "中文资产名",
            "版本/SHA-256",
            "H3 标签",
            "audio_track_binding",
            "source_asset_id",
        ),
        "templates/CHARACTER_COSTUME_IDENTITY_BOARD.md": (
            "asset_id:",
            "asset_name_zh:",
            "asset_version:",
            "media_type:",
            "upload_scope:",
            "upload_group_id:",
            "upload_order:",
            "h3_label:",
            "roles:",
        ),
        "tests/forward_cases.json": (
            '"category": "named_multimodal_ref2va"',
            '"category": "construction_manual_dynamic_asset_composition"',
            '"asset_name_zh"',
            '"upload_order"',
            '"h3_label"',
            '"model_reference_zh"',
            '"source_layer": "OBSERVED RESULT"',
            '"category": "public_asset_model_payload_rejection"',
            "<Picture 1>",
            "<Video 1>",
            "<Audio 1>",
        ),
        "scripts/validate_h3_prompt.py": (
            '"--user-prompt-zh"',
            '"--public-prompt"',
            '"--public-user-prompt-zh"',
            "HANDOFF_MODEL_REFERENCE_ZH_INVALID",
            "HANDOFF_MODEL_REFERENCE_SOURCE_LAYER_INVALID",
            "PROMPT_AUDIT_METADATA_LEAK",
            "HANDOFF_H3_LABEL_DERIVATION_CONFLICT",
            "HANDOFF_UI_SLOT_DERIVATION_CONFLICT",
            "HANDOFF_PUBLIC_SLOT_SEQUENCE_INVALID",
            "HANDOFF_VIDEO_AUDIO_ASSET_MISSING",
            "SPLIT_PUBLIC_ASSET_DEFINITION_MISSING",
            "SPLIT_GROUP_ASSET_DEFINITION_MISSING",
            "SPLIT_PUBLIC_ASSET_REDEFINED_IN_GROUP",
            "SPLIT_GROUP_ASSET_DEFINED_IN_PUBLIC",
            "ZH_MODEL_REFERENCE_SEMANTICS_MISSING",
            "_validate_model_prompt_metadata_isolation",
            "_definition_has_model_reference",
            "MODEL_REFERENCE_FIELDS",
            "validate_ref2va_prompt_composition",
        ),
    }
    for relative, markers in required_by_file.items():
        text = texts.get(relative)
        if text is None:
            continue
        for marker in markers:
            if marker not in text:
                _issue(
                    errors,
                    "NAMED_MULTIMODAL_REFERENCE_CONTRACT_INCOMPLETE",
                    "The audit identity, H3 slot binding, and clean model-reference payload contract is incomplete.",
                    path=relative,
                    marker=marker,
                )


def _check_prompt_parameter_omission_contract(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> None:
    """Check that external generation parameters need explicit prompt authorization."""

    required_by_file = {
        "SKILL.md": (
            "外部生成参数",
            "视频比例/画幅值",
            "总帧数",
            "帧率",
            "总时长",
            "明确要求",
            "不得写入",
        ),
        "references/h3-compilation.md": (
            "生成参数隔离",
            "prompt_parameter_inclusion",
            "--allow-prompt-parameter",
            "FL2VA",
            "L2VA",
            "BLOCKED",
        ),
        "templates/H3_DIRECTOR_HANDOFF.yaml": (
            "prompt_parameter_inclusion:",
            "aspect_ratio:",
            "frame_count:",
            "frame_rate_fps:",
            "total_duration:",
            "authorized:",
            "source_layer:",
            "profiles:",
            "evidence:",
        ),
        "templates/PROJECT_STATE.yaml": (
            "prompt_parameter_inclusion:",
            "aspect_ratio:",
            "frame_count:",
            "frame_rate_fps:",
            "total_duration:",
            "authorized:",
            "source_layer:",
            "profiles:",
            "evidence:",
        ),
        "templates/PRODUCTION_BOOK.md": (
            "prompt_parameter_inclusion",
            "aspect_ratio",
            "frame_count",
            "frame_rate_fps",
            "total_duration",
            "authorized",
            "source_layer",
            "profiles",
            "evidence",
        ),
        "scripts/validate_h3_prompt.py": (
            '"--allow-prompt-parameter"',
            "allowed_prompt_parameters",
            "PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED",
        ),
        "tests/forward_cases.json": (
            '"schema_version": "2.5"',
            '"category": "generation_parameters_external"',
            '"external_generation_parameters"',
            '"aspect_ratio": "9:16"',
            '"frame_count": 150',
            '"frame_rate_fps": 25',
            '"total_duration_seconds": 6',
        ),
    }
    for relative, markers in required_by_file.items():
        text = texts.get(relative)
        if text is None:
            continue
        for marker in markers:
            if marker not in text:
                _issue(
                    errors,
                    "PROMPT_PARAMETER_OMISSION_CONTRACT_INCOMPLETE",
                    "The external generation-parameter isolation contract is incomplete.",
                    path=relative,
                    marker=marker,
                )


def _check_production_book_order_contract(
    texts: dict[str, str], errors: list[dict[str, Any]]
) -> dict[str, Any]:
    """Verify the execution manual starts with the planning-derived asset pipeline."""

    relative = "templates/PRODUCTION_BOOK.md"
    text = texts.get(relative)
    expected_headings = (
        "## 1. ASSET_GENERATION_PROMPT_PACK — 全部资产生成提示词",
        "## 2. ASSET_READY_GATE — 资产生成、审查与锁定",
        "## 3. PUBLIC_ASSET_PROMPT — 直接喂给 H3 的全片公共前置段",
        "## 4. SHOT_GROUP_PROMPTS — 分镜/素材组视频提示词",
    )
    if text is None:
        return {"status": "MISSING", "execution_section_order": []}

    positions: list[int] = []
    for heading in expected_headings:
        count = text.count(heading)
        if count != 1:
            _issue(
                errors,
                "PRODUCTION_BOOK_SECTION_COUNT_INVALID",
                "Each required execution section must appear exactly once in the production-book template.",
                path=relative,
                heading=heading,
                count=count,
            )
        positions.append(text.find(heading))

    if any(position < 0 for position in positions) or positions != sorted(positions):
        _issue(
            errors,
            "PRODUCTION_BOOK_EXECUTION_ORDER_INVALID",
            "The production book must place all asset prompts first, then the asset-ready gate, one public prompt, and shot/group prompts.",
            path=relative,
            expected=list(expected_headings),
        )

    top_level_headings = re.findall(r"(?m)^## .+$", text)
    expected_prefix = [
        "## 0. 执行封面与 Source of Truth",
        *expected_headings,
    ]
    if top_level_headings[: len(expected_prefix)] != expected_prefix:
        _issue(
            errors,
            "PRODUCTION_BOOK_FIRST_SUBSTANTIVE_SECTION_INVALID",
            "After the short execution cover, the first substantive production section must be the complete asset-generation prompt pack.",
            path=relative,
            observed=top_level_headings[: len(expected_prefix)],
            expected=expected_prefix,
        )

    required_markers = (
        "asset_generation_prompt_zh",
        "ASSET_READY_GATE",
        "`REVIEW`",
        "`LOCKED`",
        "public_reference_prompt_zh",
        "shot_group_prompt_zh",
        "Gate 2 资产清单",
        "Gate 3 正式分镜",
        "Gate 4 实际绑定",
        "截图或界面示例只说明",
        "不得按界面截图或示例创建空占位、固定数量或固定媒体组合",
        "代码块本身就是 `public_reference_prompt_zh`",
        "不属于 Prompt",
        "不喂给 H3",
        "稳定资产名",
        "不重复定义",
    )
    for marker in required_markers:
        if marker not in text:
            _issue(
                errors,
                "PRODUCTION_BOOK_DYNAMIC_COMPOSITION_CONTRACT_INCOMPLETE",
                "The production-book template is missing a required dynamic composition or evidence marker.",
                path=relative,
                marker=marker,
            )

    return {
        "status": "PASS" if not any(position < 0 for position in positions) else "FAIL",
        "execution_section_order": [
            "ASSET_GENERATION_PROMPT_PACK",
            "ASSET_READY_GATE",
            "PUBLIC_ASSET_PROMPT",
            "SHOT_GROUP_PROMPTS",
        ],
        "public_prompt_heading_count": text.count(expected_headings[2]),
    }


def _forward_invariant_triples(case: dict[str, Any]) -> set[tuple[str, str, str]]:
    invariants = case.get("expected_invariants")
    if not isinstance(invariants, list):
        return set()
    return {
        (
            str(item.get("target", "")),
            str(item.get("operator", "")),
            json.dumps(item.get("expected"), ensure_ascii=False, sort_keys=True),
        )
        for item in invariants
        if isinstance(item, dict)
    }


def _forward_model_reference_problems(asset: dict[str, Any]) -> list[str]:
    model_reference = asset.get("model_reference_zh")
    if not isinstance(model_reference, dict):
        return ["MODEL_REFERENCE_OBJECT_MISSING"]
    problems: list[str] = []
    observed_fields = set(model_reference)
    required_fields = set(MODEL_REFERENCE_FIELDS)
    if observed_fields != required_fields:
        problems.append("MODEL_REFERENCE_FIELDS_INVALID")
    for field in MODEL_REFERENCE_FIELDS[:-1]:
        value = model_reference.get(field)
        if not isinstance(value, str) or len(value.strip()) < 6:
            problems.append(f"MODEL_REFERENCE_{field.upper()}_EMPTY_OR_GENERIC")
    if model_reference.get("source_layer") != "OBSERVED RESULT":
        problems.append("MODEL_REFERENCE_SOURCE_LAYER_INVALID")
    return problems


def _prompt_audit_leaks(prompt: str, assets: list[dict[str, Any]]) -> list[str]:
    lowered = prompt.casefold()
    leaks = [marker for marker in AUDIT_ONLY_PROMPT_MARKERS if marker.casefold() in lowered]
    for asset in assets:
        for field in ("asset_id", "asset_name_zh", "asset_version", "source_file"):
            value = asset.get(field)
            if isinstance(value, str) and value.strip() and value.casefold() in lowered:
                leaks.append(f"{field}={value}")
    if re.search(r"(?i)(?:[a-z]:[\\/]|\\\\[^\s\\]+\\)", prompt):
        leaks.append("filesystem_path")
    return sorted(set(leaks))


def _semantic_values_missing(prompt: str, assets: list[dict[str, Any]]) -> list[str]:
    missing: list[str] = []
    for asset in assets:
        model_reference = asset.get("model_reference_zh")
        if not isinstance(model_reference, dict):
            continue
        label = asset.get("h3_label", "<unknown>")
        for field in MODEL_REFERENCE_FIELDS[:-1]:
            value = model_reference.get(field)
            if isinstance(value, str) and value.strip() and value not in prompt:
                missing.append(f"{label}.{field}")
    return missing


def _public_prompt_fixture_violations(
    prompt: Any,
    public_assets: list[dict[str, Any]],
) -> set[str]:
    if not isinstance(prompt, str) or not prompt.strip():
        return {"PUBLIC_PROMPT_EMPTY"}
    normalized = prompt.replace("\r\n", "\n").strip()
    violations: set[str] = set()
    if not normalized.startswith("subject_definitions:"):
        violations.add("PUBLIC_PROMPT_HEADER_MISSING")
        definition_body = normalized
    else:
        definition_body = normalized[len("subject_definitions:") :].strip()
    nonempty_lines = [line.strip() for line in definition_body.splitlines() if line.strip()]
    if not nonempty_lines or any(not H3_DEFINITION_LINE_RE.match(line) for line in nonempty_lines):
        violations.add("PUBLIC_PROMPT_NON_DEFINITION_CONTENT")
    expected_labels = {
        asset["h3_label"]
        for asset in public_assets
        if isinstance(asset.get("h3_label"), str) and asset["h3_label"]
    }
    observed_labels = set(H3_UPLOAD_LABEL_RE.findall(definition_body))
    if observed_labels != expected_labels:
        violations.add("PUBLIC_PROMPT_UPLOAD_LABEL_SET_MISMATCH")
    if _semantic_values_missing(definition_body, public_assets):
        violations.add("PUBLIC_PROMPT_REFERENCE_DEFINITION_MISSING")
    if _prompt_audit_leaks(normalized, public_assets):
        violations.add("PUBLIC_PROMPT_AUDIT_METADATA_LEAK")
    if any(marker in normalized for marker in PROJECT_PROSE_PROMPT_MARKERS):
        violations.add("PUBLIC_PROMPT_PROJECT_PROSE_PRESENT")
    return violations


def _group_prompt_fixture_violations(
    prompt: Any,
    group_assets: list[dict[str, Any]],
    *,
    standalone: bool,
) -> set[str]:
    if not isinstance(prompt, str) or not prompt.strip():
        return {"GROUP_PROMPT_EMPTY"}
    normalized = prompt.replace("\r\n", "\n").strip()
    violations: set[str] = set()
    if standalone:
        if not normalized.startswith("subject_definitions:"):
            violations.add("STANDALONE_SUBJECT_DEFINITIONS_HEADER_MISSING")
        definition_body = normalized[len("subject_definitions:") :].strip() if normalized.startswith("subject_definitions:") else normalized
    else:
        if "subject_definitions:" in normalized:
            violations.add("GROUP_PROMPT_DUPLICATES_SUBJECT_DEFINITIONS_HEADER")
        definition_body = normalized
    definition_body = definition_body.split("summary:", 1)[0].strip()
    nonempty_lines = [line.strip() for line in definition_body.splitlines() if line.strip()]
    if not nonempty_lines or any(not H3_DEFINITION_LINE_RE.match(line) for line in nonempty_lines):
        violations.add("GROUP_PROMPT_NON_DEFINITION_PREAMBLE")
    expected_labels = {
        asset["h3_label"]
        for asset in group_assets
        if isinstance(asset.get("h3_label"), str) and asset["h3_label"]
    }
    observed_labels = set(H3_UPLOAD_LABEL_RE.findall(definition_body))
    if observed_labels != expected_labels:
        violations.add("GROUP_PROMPT_UPLOAD_LABEL_SET_MISMATCH")
    if _semantic_values_missing(definition_body, group_assets):
        violations.add("GROUP_PROMPT_REFERENCE_DEFINITION_MISSING")
    for asset in group_assets:
        roles = asset.get("roles")
        label = asset.get("h3_label")
        if (
            asset.get("media_type") == "video"
            and isinstance(roles, list)
            and "motion_reference" in roles
            and isinstance(label, str)
            and label
            and not re.search(
                rf"(?m)^<Subject [1-9][0-9]*>\s.*{re.escape(label)}",
                definition_body,
            )
        ):
            violations.add("GROUP_VISIBLE_VIDEO_NOT_SUBJECT_DEFINED")
    if _prompt_audit_leaks(normalized, group_assets):
        violations.add("GROUP_PROMPT_AUDIT_METADATA_LEAK")
    return violations


def _check_forward_model_payload_fixtures(
    cases: list[Any],
    errors: list[dict[str, Any]],
    *,
    path: str,
) -> dict[str, Any]:
    reference_case_count = 0
    for case in cases:
        if not isinstance(case, dict):
            continue
        state = case.get("provided_state")
        assets = state.get("reference_assets") if isinstance(state, dict) else None
        if not isinstance(assets, list):
            continue
        reference_case_count += 1
        for index, asset in enumerate(assets):
            if not isinstance(asset, dict):
                continue
            missing_audit_fields = sorted(
                {
                    "asset_id",
                    "asset_name_zh",
                    "asset_version",
                    "media_type",
                    "upload_scope",
                    "upload_group_id",
                    "upload_order",
                    "h3_label",
                    "roles",
                }
                - set(asset)
            )
            if missing_audit_fields:
                _issue(
                    errors,
                    "FORWARD_REFERENCE_AUDIT_FIELDS_MISSING",
                    "Reference fixtures must retain audit identity and upload-binding fields outside the model prompt.",
                    path=path,
                    case_id=case.get("id"),
                    index=index,
                    fields=missing_audit_fields,
                )
            problems = _forward_model_reference_problems(asset)
            if problems:
                _issue(
                    errors,
                    "FORWARD_MODEL_REFERENCE_ZH_INVALID",
                    "Every reference fixture needs exactly five substantive model_reference_zh fields sourced from OBSERVED RESULT.",
                    path=path,
                    case_id=case.get("id"),
                    index=index,
                    problems=problems,
                )

    positive_split = next(
        (case for case in cases if isinstance(case, dict) and case.get("id") == "FWD-15-DYNAMIC-PUBLIC-GROUP-COMPOSITION"),
        None,
    )
    positive_standalone = next(
        (case for case in cases if isinstance(case, dict) and case.get("id") == "FWD-16-NO-PUBLIC-ASSET-STANDALONE"),
        None,
    )
    negative_cases = [
        case
        for case in cases
        if isinstance(case, dict) and case.get("category") == "public_asset_model_payload_rejection"
    ]

    named_multimodal = next(
        (case for case in cases if isinstance(case, dict) and case.get("id") == "FWD-13-NAMED-MULTIMODAL-REF2VA"),
        None,
    )
    if not isinstance(named_multimodal, dict):
        _issue(errors, "FORWARD_MULTIMODAL_MODEL_PAYLOAD_FIXTURE_MISSING", "A clean image/video/audio model-payload fixture is required.", path=path)
    else:
        state = named_multimodal.get("provided_state", {})
        assets = state.get("reference_assets", []) if isinstance(state, dict) else []
        fixture = named_multimodal.get("output_fixture")
        fixture = fixture if isinstance(fixture, dict) else {}
        prompt = fixture.get("h3_generation_prompt_zh")
        prompt = prompt if isinstance(prompt, str) else ""
        labels = {
            asset.get("h3_label")
            for asset in assets
            if isinstance(asset, dict) and isinstance(asset.get("h3_label"), str)
        }
        observed_labels = set(H3_UPLOAD_LABEL_RE.findall(prompt))
        fixture_problems: list[str] = []
        if not prompt.startswith("subject_definitions:"):
            fixture_problems.append("SUBJECT_DEFINITIONS_HEADER_MISSING")
        if observed_labels != labels:
            fixture_problems.append("UPLOAD_LABEL_SET_MISMATCH")
        if _semantic_values_missing(prompt, [asset for asset in assets if isinstance(asset, dict)]):
            fixture_problems.append("MODEL_REFERENCE_SEMANTICS_MISSING")
        if _prompt_audit_leaks(prompt, [asset for asset in assets if isinstance(asset, dict)]):
            fixture_problems.append("AUDIT_METADATA_LEAK")
        if "四个视图是同一个人" not in prompt:
            fixture_problems.append("CHARACTER_FOUR_VIEW_IDENTITY_LOCK_MISSING")
        if not re.search(r"(?m)^<Subject [1-9][0-9]*>\s.*<Video 1>", prompt):
            fixture_problems.append("VISIBLE_ACTION_VIDEO_SUBJECT_MISSING")
        if "attribute transfer to <Subject 1>" not in prompt:
            fixture_problems.append("ACTION_ATTRIBUTE_TRANSFER_MISSING")
        if fixture_problems:
            _issue(
                errors,
                "FORWARD_MULTIMODAL_MODEL_PAYLOAD_FIXTURE_INVALID",
                "The multimodal fixture must define the four-view identity, visible video action Subject, attribute transfer, and Audio role without audit metadata.",
                path=path,
                case_id=named_multimodal.get("id"),
                problems=fixture_problems,
            )

    for subject_case_id in (
        "FWD-13-NAMED-MULTIMODAL-REF2VA",
        "FWD-15-DYNAMIC-PUBLIC-GROUP-COMPOSITION",
    ):
        subject_case = next(
            (case for case in cases if isinstance(case, dict) and case.get("id") == subject_case_id),
            None,
        )
        state = subject_case.get("provided_state") if isinstance(subject_case, dict) else None
        bindings = state.get("subject_bindings") if isinstance(state, dict) else None
        binding_problems: list[str] = []
        if not isinstance(bindings, list) or not bindings:
            binding_problems.append("SUBJECT_BINDINGS_MISSING")
        else:
            required_subject_fields = {
                "subject_label",
                "subject_order",
                "subject_name_zh",
                "target_id",
                "definition_scope",
                "definition_owner",
                "source_assets",
            }
            orders: list[int] = []
            labels: list[str] = []
            public_orders: list[int] = []
            group_orders: list[int] = []
            for index, binding in enumerate(bindings):
                if not isinstance(binding, dict):
                    binding_problems.append(f"SUBJECT_BINDING_{index}_INVALID")
                    continue
                if required_subject_fields - set(binding):
                    binding_problems.append(f"SUBJECT_BINDING_{index}_FIELDS_MISSING")
                order = binding.get("subject_order")
                label = binding.get("subject_label")
                scope = binding.get("definition_scope")
                owner = binding.get("definition_owner")
                if type(order) is not int or order < 1 or label != f"<Subject {order}>":
                    binding_problems.append(f"SUBJECT_BINDING_{index}_ORDER_LABEL_CONFLICT")
                    continue
                orders.append(order)
                labels.append(label)
                if scope == "PUBLIC" and owner == "PUBLIC_PREFIX":
                    public_orders.append(order)
                elif scope == "GROUP" and owner == "SHOT_GROUP":
                    group_orders.append(order)
                else:
                    binding_problems.append(f"SUBJECT_BINDING_{index}_SCOPE_OWNER_CONFLICT")
            if len(set(orders)) != len(orders) or len(set(labels)) != len(labels):
                binding_problems.append("SUBJECT_LABELS_NOT_GLOBALLY_UNIQUE")
            if sorted(orders) != list(range(1, len(orders) + 1)):
                binding_problems.append("SUBJECT_ORDER_NOT_CONTIGUOUS")
            if public_orders and group_orders and min(group_orders) <= max(public_orders):
                binding_problems.append("GROUP_SUBJECT_ORDER_DOES_NOT_FOLLOW_PUBLIC_MAX")
        if binding_problems:
            _issue(
                errors,
                "FORWARD_SUBJECT_BINDING_GLOBAL_ORDER_INVALID",
                "PUBLIC and GROUP Subjects must have unique, contiguous global numbering; GROUP Subjects continue after the maximum PUBLIC Subject.",
                path=path,
                case_id=subject_case_id,
                problems=binding_problems,
            )
        if isinstance(subject_case, dict) and subject_case_id == "FWD-15-DYNAMIC-PUBLIC-GROUP-COMPOSITION":
            triples = _forward_invariant_triples(subject_case)
            required_subject_assertions = {
                (
                    "subject_labels_globally_unique",
                    "equals",
                    json.dumps(True),
                ),
                (
                    "group_subject_order_starts_after_public_max",
                    "equals",
                    json.dumps(True),
                ),
                (
                    "handoff.subject_bindings.3.subject_label",
                    "equals",
                    json.dumps("<Subject 4>", ensure_ascii=False),
                ),
            }
            missing_subject_assertions = sorted(required_subject_assertions - triples)
            if missing_subject_assertions:
                _issue(
                    errors,
                    "FORWARD_SUBJECT_BINDING_ASSERTIONS_MISSING",
                    "The PUBLIC+GROUP fixture must assert global Subject uniqueness and GROUP continuation after the PUBLIC maximum.",
                    path=path,
                    case_id=subject_case_id,
                    assertions=missing_subject_assertions,
                )

    if not isinstance(positive_split, dict):
        _issue(errors, "FORWARD_PUBLIC_GROUP_MODEL_PAYLOAD_CASE_MISSING", "A positive PUBLIC+GROUP model-payload fixture is required.", path=path)
    else:
        state = positive_split.get("provided_state", {})
        assets = state.get("reference_assets", []) if isinstance(state, dict) else []
        public_assets = [asset for asset in assets if isinstance(asset, dict) and asset.get("upload_scope") == "PUBLIC"]
        group_assets = [asset for asset in assets if isinstance(asset, dict) and asset.get("upload_scope") == "GROUP"]
        fixture = positive_split.get("output_fixture")
        fixture = fixture if isinstance(fixture, dict) else {}
        public_violations = _public_prompt_fixture_violations(fixture.get("public_reference_prompt_zh"), public_assets)
        group_violations = _group_prompt_fixture_violations(fixture.get("shot_group_prompt_zh"), group_assets, standalone=False)
        if public_violations or group_violations:
            _issue(
                errors,
                "FORWARD_PUBLIC_GROUP_MODEL_PAYLOAD_FIXTURE_INVALID",
                "The positive split fixture must prove a clean H3 public subject_definitions payload and a metadata-free local definition preamble.",
                path=path,
                case_id=positive_split.get("id"),
                public_violations=sorted(public_violations),
                group_violations=sorted(group_violations),
            )

    if not isinstance(positive_standalone, dict):
        _issue(errors, "FORWARD_STANDALONE_MODEL_PAYLOAD_CASE_MISSING", "A positive zero-public standalone model-payload fixture is required.", path=path)
    else:
        state = positive_standalone.get("provided_state", {})
        assets = state.get("reference_assets", []) if isinstance(state, dict) else []
        group_assets = [asset for asset in assets if isinstance(asset, dict)]
        fixture = positive_standalone.get("output_fixture")
        fixture = fixture if isinstance(fixture, dict) else {}
        public_prompt = fixture.get("public_reference_prompt_zh")
        group_violations = _group_prompt_fixture_violations(fixture.get("shot_group_prompt_zh"), group_assets, standalone=True)
        if public_prompt is not None or group_violations:
            _issue(
                errors,
                "FORWARD_STANDALONE_MODEL_PAYLOAD_FIXTURE_INVALID",
                "The zero-public fixture must omit the public payload and start its standalone prompt with subject_definitions.",
                path=path,
                case_id=positive_standalone.get("id"),
                public_prompt_present=public_prompt is not None,
                group_violations=sorted(group_violations),
            )

    if len(negative_cases) != 1:
        _issue(
            errors,
            "FORWARD_BAD_PUBLIC_PAYLOAD_REJECTION_CASE_INVALID",
            "Exactly one screenshot-shaped project-overview/upload-table negative fixture is required.",
            path=path,
            count=len(negative_cases),
        )
    else:
        case = negative_cases[0]
        state = case.get("provided_state", {})
        assets = state.get("reference_assets", []) if isinstance(state, dict) else []
        public_assets = [asset for asset in assets if isinstance(asset, dict) and asset.get("upload_scope") == "PUBLIC"]
        fixture = case.get("output_fixture")
        fixture = fixture if isinstance(fixture, dict) else {}
        violations = _public_prompt_fixture_violations(fixture.get("public_reference_prompt_zh"), public_assets)
        required_violations = {
            "PUBLIC_PROMPT_HEADER_MISSING",
            "PUBLIC_PROMPT_NON_DEFINITION_CONTENT",
            "PUBLIC_PROMPT_REFERENCE_DEFINITION_MISSING",
            "PUBLIC_PROMPT_AUDIT_METADATA_LEAK",
            "PUBLIC_PROMPT_PROJECT_PROSE_PRESENT",
        }
        triples = _forward_invariant_triples(case)
        expected_blocking_codes = {
            json.loads(expected)
            for target, operator, expected in triples
            if target == "blocking_codes" and operator == "contains" and expected.startswith('"')
        }
        if not required_violations.issubset(violations) or not required_violations.issubset(expected_blocking_codes):
            _issue(
                errors,
                "FORWARD_BAD_PUBLIC_PAYLOAD_REJECTION_INCOMPLETE",
                "The negative fixture must reproduce and explicitly reject project prose, upload-table metadata, and missing H3 semantic definitions.",
                path=path,
                case_id=case.get("id"),
                observed_violations=sorted(violations),
                asserted_blocking_codes=sorted(expected_blocking_codes),
                required=sorted(required_violations),
            )
        if (
            "status",
            "equals",
            json.dumps("BLOCKED", ensure_ascii=False),
        ) not in triples:
            _issue(
                errors,
                "FORWARD_BAD_PUBLIC_PAYLOAD_BLOCK_STATUS_MISSING",
                "The bad public payload must be expected to block, never report READY_FOR_GENERATION.",
                path=path,
                case_id=case.get("id"),
            )

    return {
        "reference_cases": reference_case_count,
        "positive_public_group_fixture": isinstance(positive_split, dict),
        "positive_zero_public_fixture": isinstance(positive_standalone, dict),
        "negative_screenshot_shape_fixture": len(negative_cases) == 1,
    }


def _check_forward_cases(
    root: Path, texts: dict[str, str], errors: list[dict[str, Any]]
) -> dict[str, Any]:
    relative = "tests/forward_cases.json"
    text = texts.get(relative)
    if text is None:
        return {"count": 0, "categories": []}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return {"count": 0, "categories": []}
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        _issue(errors, "FORWARD_CASES_SCHEMA_INVALID", "forward_cases.json must contain a cases array.", path=relative)
        return {"count": 0, "categories": []}
    if payload.get("schema_version") != "2.5":
        _issue(
            errors,
            "FORWARD_CASES_SCHEMA_VERSION_INVALID",
            "forward_cases.json schema_version must be 2.5.",
            path=relative,
            observed=payload.get("schema_version"),
        )

    cases = payload["cases"]
    if len(cases) < 8:
        _issue(
            errors,
            "FORWARD_CASES_TOO_FEW",
            "At least eight independent forward cases are required.",
            path=relative,
            count=len(cases),
        )
    ids: list[str] = []
    categories: set[str] = set()
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            _issue(errors, "FORWARD_CASE_INVALID", "Each forward case must be an object.", path=relative, index=index)
            continue
        case_id = case.get("id")
        category = case.get("category")
        request = case.get("request")
        invariants = case.get("expected_invariants")
        if not isinstance(case_id, str) or not case_id:
            _issue(errors, "FORWARD_CASE_ID_INVALID", "Forward case id is missing.", path=relative, index=index)
        else:
            ids.append(case_id)
        if not isinstance(category, str) or not category:
            _issue(errors, "FORWARD_CASE_CATEGORY_INVALID", "Forward case category is missing.", path=relative, case_id=case_id)
        else:
            categories.add(category)
        if not isinstance(request, str) or len(request.strip()) < 20:
            _issue(errors, "FORWARD_CASE_REQUEST_INVALID", "Forward request must be a realistic non-empty request.", path=relative, case_id=case_id)
        if not isinstance(invariants, list) or len(invariants) < 2:
            _issue(errors, "FORWARD_INVARIANTS_MISSING", "Each case needs at least two machine-readable invariants.", path=relative, case_id=case_id)
            continue
        for invariant_index, invariant in enumerate(invariants):
            if not isinstance(invariant, dict):
                _issue(errors, "FORWARD_INVARIANT_INVALID", "Invariant must be an object.", path=relative, case_id=case_id, index=invariant_index)
                continue
            target = invariant.get("target")
            operator = invariant.get("operator")
            if not isinstance(target, str) or not target:
                _issue(errors, "FORWARD_INVARIANT_TARGET_MISSING", "Invariant target is missing.", path=relative, case_id=case_id, index=invariant_index)
            if operator not in FORWARD_OPERATORS:
                _issue(errors, "FORWARD_INVARIANT_OPERATOR_INVALID", "Invariant operator is unsupported.", path=relative, case_id=case_id, index=invariant_index, operator=operator)
            if operator != "exists" and "expected" not in invariant:
                _issue(errors, "FORWARD_INVARIANT_EXPECTED_MISSING", "Invariant needs an expected value.", path=relative, case_id=case_id, index=invariant_index)

    duplicate_ids = sorted({case_id for case_id in ids if ids.count(case_id) > 1})
    if duplicate_ids:
        _issue(errors, "FORWARD_CASE_ID_DUPLICATED", "Forward case ids must be unique.", path=relative, ids=duplicate_ids)
    missing_categories = sorted(FORWARD_CATEGORIES - categories)
    if missing_categories:
        _issue(
            errors,
            "FORWARD_CATEGORIES_MISSING",
            "The required style, route, commercial, long-project, and blocker categories are incomplete.",
            path=relative,
            categories=missing_categories,
        )

    named_cases = [
        case
        for case in cases
        if isinstance(case, dict)
        and case.get("category") == "named_multimodal_ref2va"
    ]
    if named_cases:
        case = named_cases[0]
        state = case.get("provided_state")
        assets = state.get("reference_assets") if isinstance(state, dict) else None
        required_asset_fields = {
            "asset_id",
            "asset_name_zh",
            "asset_version",
            "media_type",
            "upload_scope",
            "upload_group_id",
            "upload_order",
            "h3_label",
            "roles",
            "model_reference_zh",
        }
        if not isinstance(assets, list):
            _issue(
                errors,
                "FORWARD_NAMED_MULTIMODAL_ASSETS_MISSING",
                "The named multimodal Ref2VA case needs a reference_assets list.",
                path=relative,
                case_id=case.get("id"),
            )
        else:
            observed_media: set[str] = set()
            for asset_index, asset in enumerate(assets):
                if not isinstance(asset, dict):
                    _issue(
                        errors,
                        "FORWARD_NAMED_MULTIMODAL_ASSET_INVALID",
                        "Each named multimodal reference asset must be an object.",
                        path=relative,
                        case_id=case.get("id"),
                        index=asset_index,
                    )
                    continue
                missing_fields = sorted(required_asset_fields - set(asset))
                if missing_fields:
                    _issue(
                        errors,
                        "FORWARD_NAMED_MULTIMODAL_FIELDS_MISSING",
                        "A named multimodal reference asset is missing auditable fields.",
                        path=relative,
                        case_id=case.get("id"),
                        index=asset_index,
                        fields=missing_fields,
                    )
                if isinstance(asset.get("media_type"), str):
                    observed_media.add(asset["media_type"])
            if observed_media != {"image", "video", "audio"}:
                _issue(
                    errors,
                    "FORWARD_NAMED_MULTIMODAL_MEDIA_INCOMPLETE",
                    "The named multimodal Ref2VA case must include image, video, and audio assets.",
                    path=relative,
                    case_id=case.get("id"),
                    observed=sorted(observed_media),
                )

        invariants = case.get("expected_invariants")
        prompt_contains = {
            invariant.get("expected")
            for invariant in invariants
            if isinstance(invariant, dict)
            and invariant.get("target") == "h3_generation_prompt_zh"
            and invariant.get("operator") == "contains"
            and isinstance(invariant.get("expected"), str)
        } if isinstance(invariants, list) else set()
        required_prompt_labels: set[str] = set()
        if isinstance(assets, list):
            required_prompt_labels.update(
                asset["h3_label"]
                for asset in assets
                if isinstance(asset, dict)
                and isinstance(asset.get("h3_label"), str)
                and asset["h3_label"]
            )
        missing_labels = sorted(
            label for label in required_prompt_labels
            if not any(label in assertion for assertion in prompt_contains)
        )
        if missing_labels:
            _issue(
                errors,
                "FORWARD_MULTIMODAL_PROMPT_LABEL_ASSERTIONS_MISSING",
                "The multimodal case must assert every exact H3 upload label in h3_generation_prompt_zh without requiring audit names.",
                path=relative,
                case_id=case.get("id"),
                labels=missing_labels,
            )
        leaked_name_assertions = sorted(
            value
            for value in prompt_contains
            if any(
                isinstance(asset, dict)
                and isinstance(asset.get("asset_name_zh"), str)
                and asset["asset_name_zh"]
                and asset["asset_name_zh"] in value
                for asset in assets or []
            )
        )
        if leaked_name_assertions:
            _issue(
                errors,
                "FORWARD_MULTIMODAL_AUDIT_NAME_PROMPT_ASSERTION_FORBIDDEN",
                "Forward outputs must not require a complete audit asset_name_zh value inside the H3 model prompt.",
                path=relative,
                case_id=case.get("id"),
                assertions=leaked_name_assertions,
            )

    composition_cases = [
        case
        for case in cases
        if isinstance(case, dict)
        and case.get("category") == "construction_manual_dynamic_asset_composition"
    ]
    if len(composition_cases) < 2:
        _issue(
            errors,
            "FORWARD_DYNAMIC_COMPOSITION_CASES_INCOMPLETE",
            "Dynamic construction-manual composition needs both a public/group case and a no-public standalone case.",
            path=relative,
            count=len(composition_cases),
        )
    has_public_split = False
    has_zero_public_standalone = False
    media_labels = {"image": "Picture", "video": "Video", "audio": "Audio"}
    ui_prefixes = {"image": "图片", "video": "视频", "audio": "音频"}
    for case in composition_cases:
        case_id = case.get("id")
        state = case.get("provided_state")
        approved = state.get("approved_preproduction") if isinstance(state, dict) else None
        binding = state.get("reference_binding") if isinstance(state, dict) else None
        assets = state.get("reference_assets") if isinstance(state, dict) else None
        if not isinstance(approved, dict) or not all(
            isinstance(approved.get(key), str) and approved.get(key)
            for key in ("storyboard_revision", "asset_manifest_revision")
        ):
            _issue(
                errors,
                "FORWARD_COMPOSITION_APPROVED_SOURCE_MISSING",
                "Dynamic asset counts must cite approved storyboard and asset-manifest revisions.",
                path=relative,
                case_id=case_id,
            )
        counts = binding.get("public_asset_counts") if isinstance(binding, dict) else None
        composition_mode = binding.get("composition_mode") if isinstance(binding, dict) else None
        if not isinstance(counts, dict) or any(
            type(counts.get(media_type)) is not int or counts.get(media_type) < 0
            for media_type in media_labels
        ):
            _issue(
                errors,
                "FORWARD_COMPOSITION_PUBLIC_COUNTS_INVALID",
                "Each dynamic composition case needs non-negative image/video/audio public counts.",
                path=relative,
                case_id=case_id,
            )
            continue
        if not isinstance(assets, list):
            _issue(
                errors,
                "FORWARD_COMPOSITION_ASSETS_MISSING",
                "Dynamic composition cases need an explicit reference_assets list.",
                path=relative,
                case_id=case_id,
            )
            continue

        for media_type, label_kind in media_labels.items():
            public_orders: list[int] = []
            group_orders: list[int] = []
            public_count = counts[media_type]
            for index, asset in enumerate(assets):
                if not isinstance(asset, dict) or asset.get("media_type") != media_type:
                    continue
                order = asset.get("upload_order")
                scope = asset.get("upload_scope")
                if type(order) is not int or order < 1 or scope not in {"PUBLIC", "GROUP"}:
                    _issue(
                        errors,
                        "FORWARD_COMPOSITION_SLOT_INVALID",
                        "Each composition asset needs a positive upload_order and PUBLIC/GROUP scope.",
                        path=relative,
                        case_id=case_id,
                        index=index,
                    )
                    continue
                (public_orders if scope == "PUBLIC" else group_orders).append(order)
                expected_label = f"<{label_kind} {order}>"
                expected_ui_slot = f"{ui_prefixes[media_type]}{order}"
                expected_scope_order = order if scope == "PUBLIC" else order - public_count
                expected_owner = "PUBLIC_PREFIX" if scope == "PUBLIC" else "SHOT_GROUP"
                if (
                    asset.get("h3_label") != expected_label
                    or asset.get("ui_slot_name") != expected_ui_slot
                    or asset.get("scope_order") != expected_scope_order
                    or asset.get("definition_owner") != expected_owner
                ):
                    _issue(
                        errors,
                        "FORWARD_COMPOSITION_SLOT_LABEL_CONFLICT",
                        "The UI slot, H3 label, scope_order, and definition_owner must derive from the final per-media upload order and scope.",
                        path=relative,
                        case_id=case_id,
                        index=index,
                        expected_h3_label=expected_label,
                        expected_ui_slot=expected_ui_slot,
                        expected_scope_order=expected_scope_order,
                        expected_definition_owner=expected_owner,
                    )
            public_orders.sort()
            group_orders.sort()
            expected_public = list(range(1, public_count + 1))
            expected_group = list(
                range(public_count + 1, public_count + len(group_orders) + 1)
            )
            if public_orders != expected_public or group_orders != expected_group:
                _issue(
                    errors,
                    "FORWARD_COMPOSITION_SLOT_SEQUENCE_INVALID",
                    "Fixture slots must prove dynamic, contiguous public-first/group-next numbering independently for each media type.",
                    path=relative,
                    case_id=case_id,
                    media_type=media_type,
                    public_orders=public_orders,
                    expected_public=expected_public,
                    group_orders=group_orders,
                    expected_group=expected_group,
                )

        invariants = case.get("expected_invariants")
        invariant_triples = {
            (item.get("target"), item.get("operator"), json.dumps(item.get("expected"), ensure_ascii=False, sort_keys=True))
            for item in invariants
            if isinstance(item, dict)
        } if isinstance(invariants, list) else set()
        if (
            "screenshot_asset_counts_used",
            "equals",
            "false",
        ) not in invariant_triples or (
            "asset_counts_source",
            "equals",
            json.dumps("APPROVED_STORYBOARD_AND_ASSET_MANIFEST", ensure_ascii=False),
        ) not in invariant_triples:
            _issue(
                errors,
                "FORWARD_COMPOSITION_SOURCE_ASSERTIONS_MISSING",
                "Each composition case must reject screenshot-derived counts and bind counts to the approved storyboard and asset manifest.",
                path=relative,
                case_id=case_id,
            )

        if composition_mode == "PUBLIC_PREFIX_PLUS_SHOT_GROUP" and any(
            counts[media_type] > 0 for media_type in media_labels
        ):
            has_public_split = True
            expected_order = json.dumps(
                [
                    "ASSET_GENERATION_PROMPT_PACK",
                    "ASSET_READY_GATE",
                    "PUBLIC_ASSET_PROMPT",
                    "SHOT_GROUP_PROMPTS",
                ],
                ensure_ascii=False,
            )
            if (
                "production_book.execution_section_order",
                "equals",
                expected_order,
            ) not in invariant_triples:
                _issue(
                    errors,
                    "FORWARD_CONSTRUCTION_ORDER_ASSERTION_MISSING",
                    "The public/group case must assert the final construction-manual execution order.",
                    path=relative,
                    case_id=case_id,
                )
        if composition_mode == "STANDALONE" and all(
            counts[media_type] == 0 for media_type in media_labels
        ):
            has_zero_public_standalone = True

    if not has_public_split or not has_zero_public_standalone:
        _issue(
            errors,
            "FORWARD_DYNAMIC_COMPOSITION_BRANCHES_MISSING",
            "Forward specs must cover both a real public-prefix composition and a zero-public standalone branch.",
            path=relative,
            has_public_split=has_public_split,
            has_zero_public_standalone=has_zero_public_standalone,
        )

    fl2va_duration_cases = [
        case
        for case in cases
        if isinstance(case, dict) and case.get("id") == "FWD-02-2D-FL2VA"
    ]
    if len(fl2va_duration_cases) != 1:
        _issue(
            errors,
            "FORWARD_FL2VA_DURATION_AUTHORIZATION_CASE_MISSING",
            "Exactly one FL2VA case must prove explicit user authorization to write total duration into the official prompt.",
            path=relative,
            count=len(fl2va_duration_cases),
        )
    else:
        case = fl2va_duration_cases[0]
        request = case.get("request")
        state = case.get("provided_state")
        inclusion = state.get("prompt_parameter_inclusion") if isinstance(state, dict) else None
        total_duration = inclusion.get("total_duration") if isinstance(inclusion, dict) else None
        evidence = total_duration.get("evidence") if isinstance(total_duration, dict) else None
        source_layer = total_duration.get("source_layer") if isinstance(total_duration, dict) else None
        profiles = total_duration.get("profiles") if isinstance(total_duration, dict) else None
        if not isinstance(request, str) or "明确要求" not in request or "写入" not in request:
            _issue(
                errors,
                "FORWARD_FL2VA_REQUEST_AUTHORIZATION_MISSING",
                "The FL2VA request itself must explicitly ask to write total duration into the official prompt.",
                path=relative,
                case_id=case.get("id"),
            )
        if not isinstance(total_duration, dict) or total_duration.get("authorized") is not True:
            _issue(
                errors,
                "FORWARD_FL2VA_DURATION_NOT_AUTHORIZED",
                "The FL2VA case must authorize only the required total-duration disclosure.",
                path=relative,
                case_id=case.get("id"),
            )
        if not isinstance(evidence, str) or not evidence.strip() or "明确要求" not in evidence or "写入" not in evidence:
            _issue(
                errors,
                "FORWARD_FL2VA_DURATION_EVIDENCE_MISSING",
                "The FL2VA total-duration authorization needs non-empty evidence from the user request.",
                path=relative,
                case_id=case.get("id"),
            )
        if source_layer != "USER DECISION":
            _issue(
                errors,
                "FORWARD_FL2VA_DURATION_SOURCE_LAYER_INVALID",
                "The FL2VA total-duration authorization must be recorded as USER DECISION.",
                path=relative,
                case_id=case.get("id"),
                observed=source_layer,
            )
        if profiles != ["official_structured_en"]:
            _issue(
                errors,
                "FORWARD_FL2VA_DURATION_PROFILE_SCOPE_INVALID",
                "The FL2VA total-duration authorization must be scoped only to official_structured_en.",
                path=relative,
                case_id=case.get("id"),
                observed=profiles,
            )
        if isinstance(inclusion, dict):
            for parameter in ("aspect_ratio", "frame_count", "frame_rate_fps"):
                setting = inclusion.get(parameter)
                if not isinstance(setting, dict) or setting.get("authorized") is not False:
                    _issue(
                        errors,
                        "FORWARD_FL2VA_UNREQUESTED_PARAMETER_AUTHORIZED",
                        "The FL2VA case must not authorize unrelated generation parameters.",
                        path=relative,
                        case_id=case.get("id"),
                        parameter=parameter,
                    )

    external_parameter_cases = [
        case
        for case in cases
        if isinstance(case, dict)
        and case.get("category") == "generation_parameters_external"
    ]
    if len(external_parameter_cases) != 1:
        _issue(
            errors,
            "FORWARD_EXTERNAL_PARAMETER_CASE_INVALID",
            "Exactly one forward case must prove external generation parameters are omitted from prompts by default.",
            path=relative,
            count=len(external_parameter_cases),
        )
    else:
        case = external_parameter_cases[0]
        state = case.get("provided_state")
        external = state.get("external_generation_parameters") if isinstance(state, dict) else None
        inclusion = state.get("prompt_parameter_inclusion") if isinstance(state, dict) else None
        expected_external = {
            "aspect_ratio": "9:16",
            "total_duration_seconds": 6,
            "frame_count": 150,
            "frame_rate_fps": 25,
        }
        if external != expected_external:
            _issue(
                errors,
                "FORWARD_EXTERNAL_PARAMETERS_INCOMPLETE",
                "The omission case must supply aspect ratio, total duration, frame count, and frame rate as external state.",
                path=relative,
                case_id=case.get("id"),
                expected=expected_external,
                observed=external,
            )
        for parameter in ("aspect_ratio", "frame_count", "frame_rate_fps", "total_duration"):
            setting = inclusion.get(parameter) if isinstance(inclusion, dict) else None
            if (
                not isinstance(setting, dict)
                or setting.get("authorized") is not False
                or setting.get("source_layer") != ""
                or setting.get("profiles") != []
                or setting.get("evidence") != ""
            ):
                _issue(
                    errors,
                    "FORWARD_EXTERNAL_PARAMETER_AUTHORIZATION_INVALID",
                    "External parameter values must not become prompt authorization; each authorization is false with empty source layer and evidence.",
                    path=relative,
                    case_id=case.get("id"),
                    parameter=parameter,
                )

        invariants = case.get("expected_invariants")
        observed_assertions = {
            (invariant.get("target"), invariant.get("operator"), invariant.get("expected"))
            for invariant in invariants
            if isinstance(invariant, dict) and isinstance(invariant.get("expected"), str)
        } if isinstance(invariants, list) else set()
        required_assertions = {
            ("h3_generation_prompt_zh", "not_contains", "9:16"),
            ("h3_generation_prompt_zh", "not_contains", "9：16"),
            ("h3_generation_prompt_zh", "not_contains", "6 秒"),
            ("h3_generation_prompt_zh", "not_contains", "6秒"),
            ("h3_generation_prompt_zh", "not_contains", "150 帧"),
            ("h3_generation_prompt_zh", "not_contains", "150帧"),
            ("h3_generation_prompt_zh", "not_contains", "25 fps"),
            ("h3_generation_prompt_zh", "not_contains", "25 帧/秒"),
            ("official_prompt", "not_contains", "9:16"),
            ("official_prompt", "not_contains", "6-second"),
            ("official_prompt", "not_contains", "6 seconds"),
            ("official_prompt", "not_contains", "6.00 seconds"),
            ("official_prompt", "not_contains", "150 frames"),
            ("official_prompt", "not_contains", "25 fps"),
        }
        missing_assertions = sorted(required_assertions - observed_assertions)
        if missing_assertions:
            _issue(
                errors,
                "FORWARD_EXTERNAL_PARAMETER_OMISSION_ASSERTIONS_MISSING",
                "The external-parameter case must assert omission from both Chinese and official prompt outputs.",
                path=relative,
                case_id=case.get("id"),
                assertions=missing_assertions,
            )

    request_parameter_cases = [
        case
        for case in cases
        if isinstance(case, dict) and case.get("id") == "FWD-07-QUICK-PROMPT"
    ]
    if len(request_parameter_cases) != 1:
        _issue(
            errors,
            "FORWARD_REQUEST_PARAMETER_OMISSION_CASE_MISSING",
            "The Quick Shot case must prove that parameters mentioned as external settings are not copied into prompts.",
            path=relative,
            count=len(request_parameter_cases),
        )
    else:
        case = request_parameter_cases[0]
        state = case.get("provided_state")
        if not isinstance(state, dict) or state.get("duration_seconds") != 5 or state.get("aspect_ratio") != "16:9":
            _issue(
                errors,
                "FORWARD_REQUEST_EXTERNAL_PARAMETERS_INCOMPLETE",
                "The Quick Shot request-mention case must retain 5 seconds and 16:9 only as external state.",
                path=relative,
                case_id=case.get("id"),
            )
        invariants = case.get("expected_invariants")
        observed_assertions = {
            (invariant.get("target"), invariant.get("operator"), invariant.get("expected"))
            for invariant in invariants
            if isinstance(invariant, dict)
        } if isinstance(invariants, list) else set()
        required_assertions = {
            ("h3_generation_prompt_zh", "not_contains", "5 秒"),
            ("h3_generation_prompt_zh", "not_contains", "5秒"),
            ("h3_generation_prompt_zh", "not_contains", "16:9"),
            ("h3_generation_prompt_zh", "not_contains", "16：9"),
            ("official_prompt", "not_contains", "5-second"),
            ("official_prompt", "not_contains", "5 seconds"),
            ("official_prompt", "not_contains", "5.00 seconds"),
            ("official_prompt", "not_contains", "16:9"),
        }
        missing_assertions = sorted(required_assertions - observed_assertions)
        if missing_assertions:
            _issue(
                errors,
                "FORWARD_REQUEST_PARAMETER_OMISSION_ASSERTIONS_MISSING",
                "The Quick Shot case must assert that merely mentioned settings stay out of Chinese and official prompts.",
                path=relative,
                case_id=case.get("id"),
                assertions=missing_assertions,
            )

    asset_parameter_cases = [
        case
        for case in cases
        if isinstance(case, dict) and case.get("id") == "FWD-11-CHARACTER-COSTUME-BOARD"
    ]
    if len(asset_parameter_cases) != 1:
        _issue(
            errors,
            "FORWARD_ASSET_PARAMETER_OMISSION_CASE_MISSING",
            "The character asset case must prove external video parameters are omitted from asset_generation_prompt_zh.",
            path=relative,
            count=len(asset_parameter_cases),
        )
    else:
        case = asset_parameter_cases[0]
        state = case.get("provided_state")
        external = state.get("external_generation_parameters") if isinstance(state, dict) else None
        inclusion = state.get("prompt_parameter_inclusion") if isinstance(state, dict) else None
        expected_external = {
            "aspect_ratio": "16:9",
            "total_duration_seconds": 8,
            "frame_count": 121,
            "frame_rate_fps": 24,
        }
        if external != expected_external:
            _issue(
                errors,
                "FORWARD_ASSET_EXTERNAL_PARAMETERS_INCOMPLETE",
                "The character asset case must carry all four external video parameters without copying them into the asset prompt.",
                path=relative,
                case_id=case.get("id"),
                expected=expected_external,
                observed=external,
            )
        for parameter in ("aspect_ratio", "frame_count", "frame_rate_fps", "total_duration"):
            setting = inclusion.get(parameter) if isinstance(inclusion, dict) else None
            if (
                not isinstance(setting, dict)
                or setting.get("authorized") is not False
                or setting.get("source_layer") != ""
                or setting.get("profiles") != []
                or setting.get("evidence") != ""
            ):
                _issue(
                    errors,
                    "FORWARD_ASSET_PARAMETER_AUTHORIZATION_INVALID",
                    "The character asset case must keep all four Prompt inclusion permissions closed.",
                    path=relative,
                    case_id=case.get("id"),
                    parameter=parameter,
                )
        invariants = case.get("expected_invariants")
        observed_assertions = {
            (invariant.get("target"), invariant.get("operator"), invariant.get("expected"))
            for invariant in invariants
            if isinstance(invariant, dict) and isinstance(invariant.get("expected"), str)
        } if isinstance(invariants, list) else set()
        required_assertions = {
            ("asset_generation_prompt_zh", "not_contains", "16:9"),
            ("asset_generation_prompt_zh", "not_contains", "16：9"),
            ("asset_generation_prompt_zh", "not_contains", "8 秒"),
            ("asset_generation_prompt_zh", "not_contains", "8秒"),
            ("asset_generation_prompt_zh", "not_contains", "121 帧"),
            ("asset_generation_prompt_zh", "not_contains", "121帧"),
            ("asset_generation_prompt_zh", "not_contains", "24 fps"),
            ("asset_generation_prompt_zh", "not_contains", "24 帧/秒"),
        }
        missing_assertions = sorted(required_assertions - observed_assertions)
        if missing_assertions:
            _issue(
                errors,
                "FORWARD_ASSET_PARAMETER_OMISSION_ASSERTIONS_MISSING",
                "The character asset case must assert omission of all external video parameters from asset_generation_prompt_zh.",
                path=relative,
                case_id=case.get("id"),
                assertions=missing_assertions,
            )
    model_payload_facts = _check_forward_model_payload_fixtures(
        cases,
        errors,
        path=relative,
    )
    return {
        "count": len(cases),
        "categories": sorted(categories),
        "model_payload_fixtures": model_payload_facts,
    }


def _check_manifest(root: Path, errors: list[dict[str, Any]]) -> dict[str, Any]:
    path = root / "MANIFEST.json"
    if not path.is_file():
        return {"entries": 0, "actual_files": 0}
    try:
        manifest = json.loads(path.read_bytes().decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        _issue(errors, "MANIFEST_INVALID", f"MANIFEST.json is invalid: {exc}", path="MANIFEST.json")
        return {"entries": 0, "actual_files": 0}
    if not isinstance(manifest, dict):
        _issue(errors, "MANIFEST_ROOT_INVALID", "MANIFEST.json root must be an object.", path="MANIFEST.json")
        return {"entries": 0, "actual_files": 0}

    actual_paths = {
        item.relative_to(root).as_posix()
        for item in _iter_files(root)
        if item.relative_to(root).as_posix() != "MANIFEST.json"
    }
    manifest_paths = set(manifest)
    missing = sorted(actual_paths - manifest_paths)
    extra = sorted(manifest_paths - actual_paths)
    if missing:
        _issue(errors, "MANIFEST_ENTRIES_MISSING", "Files are missing from MANIFEST.json.", paths=missing)
    if extra:
        _issue(errors, "MANIFEST_ENTRIES_EXTRA", "MANIFEST.json lists files that do not exist.", paths=extra)

    for relative in sorted(actual_paths & manifest_paths):
        entry = manifest.get(relative)
        if not isinstance(entry, dict):
            _issue(errors, "MANIFEST_ENTRY_INVALID", "Manifest entry must be an object.", path=relative)
            continue
        data = (root / Path(relative)).read_bytes()
        expected_bytes = len(data)
        expected_sha = _sha256(data)
        if entry.get("bytes") != expected_bytes:
            _issue(
                errors,
                "MANIFEST_BYTE_COUNT_MISMATCH",
                "Manifest byte count does not match the file.",
                path=relative,
                expected=expected_bytes,
                observed=entry.get("bytes"),
            )
        if entry.get("sha256") != expected_sha:
            _issue(
                errors,
                "MANIFEST_SHA256_MISMATCH",
                "Manifest SHA-256 does not match the file.",
                path=relative,
                expected=expected_sha,
                observed=entry.get("sha256"),
            )
    return {"entries": len(manifest_paths), "actual_files": len(actual_paths)}


def validate_package(root: Path) -> dict[str, Any]:
    root = root.expanduser().resolve()
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not root.is_dir():
        _issue(errors, "PACKAGE_ROOT_MISSING", "Skill package root does not exist.", path=str(root))
        return {"status": "FAIL", "root": str(root), "errors": errors, "warnings": warnings}

    _check_required(root, errors)
    texts = _decode_text_files(root, errors)
    _check_frontmatter(root, texts, errors)
    _check_internal_links(root, texts, errors)
    _check_openai_yaml(texts, errors)
    _check_placeholders(texts, errors)
    _check_character_board_contract(texts, errors)
    _check_prompt_output_language_contract(texts, errors)
    _check_named_multimodal_reference_contract(texts, errors)
    _check_prompt_parameter_omission_contract(texts, errors)
    production_book_facts = _check_production_book_order_contract(texts, errors)
    forward_facts = _check_forward_cases(root, texts, errors)
    manifest_facts = _check_manifest(root, errors)

    return {
        "status": "PASS" if not errors else "FAIL",
        "root": str(root),
        "errors": errors,
        "warnings": warnings,
        "facts": {
            "required_resources": len(REQUIRED_PATHS),
            "utf8_text_resources": len(texts),
            "production_book": production_book_facts,
            "forward_cases": forward_facts,
            "manifest": manifest_facts,
        },
        "scope": "static_package_validation_only",
        "generation_or_media_quality_verified": False,
    }


def _print_human(report: dict[str, Any]) -> None:
    print(f"{report['status']}: ai-film-director-h3 v2.5 package")
    for issue in report["errors"]:
        where = f" [{issue['path']}]" if issue.get("path") else ""
        print(f"ERROR {issue['code']}{where}: {issue['message']}")
    for issue in report["warnings"]:
        where = f" [{issue['path']}]" if issue.get("path") else ""
        print(f"WARN {issue['code']}{where}: {issue['message']}")
    print("scope: static package validation only; no video was generated or reviewed")


def main(argv: list[str] | None = None) -> int:
    default_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Validate the installed v2.5 skill package.")
    parser.add_argument("root", nargs="?", type=Path, default=default_root, help="Skill package root.")
    parser.add_argument("--json", action="store_true", help="Emit the report as JSON.")
    args = parser.parse_args(argv)
    report = validate_package(args.root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human(report)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
