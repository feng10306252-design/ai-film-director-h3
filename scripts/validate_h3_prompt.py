#!/usr/bin/env python3
"""Validate a MiniMax H3 prompt and model-facing reference contract without generation."""

from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import math
from pathlib import Path
import re
import sys
from typing import Any, Iterable
import unicodedata


MODES = ("T2VA", "I2VA", "FL2VA", "L2VA", "Ref2VA")
BASE_FIELDS = (
    "integrated_multimodal_description",
    "overall_soundscape",
    "non_diegetic_music",
)
REF_FIELDS = (
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
)
ALL_PROTOCOL_FIELDS = frozenset(BASE_FIELDS + REF_FIELDS)
LABEL_RE = re.compile(r"<(Subject|Picture|Video|Audio)\s+([1-9][0-9]*)>")
ASSET_VERSION_RE = re.compile(r"v[0-9]{3}")
GENERIC_ASSET_NAME_RE = re.compile(r"^(?:图片|图|视频|音频)\s*[0-9]+$")
MEDIA_LABEL_KINDS = {"image": "Picture", "video": "Video", "audio": "Audio"}
MEDIA_UI_SLOT_PREFIXES = {"image": "图片", "video": "视频", "audio": "音频"}
SHOT_RE = re.compile(
    r"\[Shot ([1-9][0-9]*)\](?:\s+At\s+([0-9]{2}):([0-9]{2})\.([0-9]{3}),?)?"
)
DIALOGUE_RE = re.compile(r"<d>\[([^\]\r\n]+)\][ \t]+(.+?)</d>", re.S)
PROMPT_PARAMETER_KEYS = (
    "aspect_ratio",
    "frame_count",
    "frame_rate_fps",
    "total_duration",
)
PROMPT_PARAMETER_EXTERNAL_KEYS = {
    "aspect_ratio": ("aspect_ratio", "video_aspect_ratio", "video_ratio"),
    "frame_count": ("frame_count", "total_frame_count", "total_frames"),
    "frame_rate_fps": ("frame_rate_fps", "frame_rate", "fps"),
    "total_duration": (
        "effective_duration_seconds",
        "effective_duration",
        "total_duration_seconds",
        "total_duration",
        "duration_seconds",
    ),
}
def _issue(
    bucket: list[dict[str, Any]], code: str, message: str, **details: Any
) -> None:
    item: dict[str, Any] = {"code": code, "message": message}
    item.update({key: value for key, value in details.items() if value is not None})
    bucket.append(item)


def _normalize_mode(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    compact = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    mapping = {
        "T2VA": "T2VA",
        "I2VA": "I2VA",
        "FL2VA": "FL2VA",
        "L2VA": "L2VA",
        "REF2VA": "Ref2VA",
    }
    return mapping.get(compact)


def _parse_duration(value: Any) -> Decimal | None:
    try:
        duration = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not duration.is_finite():
        return None
    return duration


def _duration_two_places(duration: Decimal) -> str:
    return str(duration.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _read_utf8(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="strict").lstrip("\ufeff")


def _decimal_text(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _normalize_prompt_parameter_value(parameter: str, value: Any) -> str | None:
    if value in (None, ""):
        return None
    if parameter == "aspect_ratio":
        compact = re.sub(r"\s+", "", str(value)).replace("：", ":").lower()
        orientation_aliases = {
            "vertical": "portrait",
            "portrait": "portrait",
            "竖屏": "portrait",
            "竖版": "portrait",
            "horizontal": "landscape",
            "landscape": "landscape",
            "横屏": "landscape",
            "横版": "landscape",
            "square": "square",
            "方形": "square",
        }
        if compact in orientation_aliases:
            return orientation_aliases[compact]
        match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?):([0-9]+(?:\.[0-9]+)?)", compact)
        if not match:
            return None
        left = _parse_duration(match.group(1))
        right = _parse_duration(match.group(2))
        if left is None or right is None or left <= 0 or right <= 0:
            return None
        return f"{_decimal_text(left)}:{_decimal_text(right)}"

    number = _parse_duration(value)
    if number is None or number <= 0:
        return None
    if parameter == "frame_count":
        integral = number.to_integral_value()
        if number != integral:
            return None
        return str(int(integral))
    if parameter in {"frame_rate_fps", "total_duration"}:
        return _decimal_text(number)
    return None


def _aspect_orientation(value: str) -> str | None:
    if value in {"portrait", "landscape", "square"}:
        return value
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?):([0-9]+(?:\.[0-9]+)?)", value)
    if not match:
        return None
    left, right = Decimal(match.group(1)), Decimal(match.group(2))
    if left == right:
        return "square"
    return "landscape" if left > right else "portrait"


def _prompt_parameter_values_match(parameter: str, observed: str, external: str) -> bool:
    if parameter == "aspect_ratio":
        if observed in {"portrait", "landscape", "square"}:
            return observed == _aspect_orientation(external)
        if external in {"portrait", "landscape", "square"}:
            return external == _aspect_orientation(observed)
        observed_match = re.fullmatch(r"([0-9.]+):([0-9.]+)", observed)
        external_match = re.fullmatch(r"([0-9.]+):([0-9.]+)", external)
        if observed_match is None or external_match is None:
            return observed == external
        observed_ratio = Decimal(observed_match.group(1)) / Decimal(observed_match.group(2))
        external_ratio = Decimal(external_match.group(1)) / Decimal(external_match.group(2))
        return abs(observed_ratio - external_ratio) <= Decimal("0.002")
    observed_number = _parse_duration(observed)
    external_number = _parse_duration(external)
    if observed_number is None or external_number is None:
        return observed == external
    tolerance = Decimal(0) if parameter == "frame_count" else Decimal("0.005")
    return abs(observed_number - external_number) <= tolerance


def _parameter_scalar(container: Any, aliases: Iterable[str]) -> tuple[Any, str] | None:
    if not isinstance(container, dict):
        return None
    lowered = {str(key).lower(): key for key in container}
    for alias in aliases:
        source_key = lowered.get(alias)
        if source_key is not None and container[source_key] not in (None, ""):
            return container[source_key], str(source_key)
    return None


def _handoff_external_prompt_parameters(handoff: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    if handoff is None:
        return {}
    values: dict[str, dict[str, Any]] = {}
    preferred_containers: list[tuple[str, Any]] = [("", handoff)]
    for container_name in (
        "external_generation_parameters",
        "generation_parameters",
        "target_generation_parameters",
        "workflow_parameters",
        "target_platform",
    ):
        container = handoff.get(container_name)
        if isinstance(container, dict):
            preferred_containers.append((container_name, container))

    for parameter in PROMPT_PARAMETER_KEYS:
        aliases = PROMPT_PARAMETER_EXTERNAL_KEYS[parameter]
        for container_name, container in preferred_containers:
            scalar = _parameter_scalar(container, aliases)
            if scalar is None:
                continue
            raw_value, source_key = scalar
            normalized = _normalize_prompt_parameter_value(parameter, raw_value)
            if normalized is not None:
                path = f"{container_name}.{source_key}".strip(".")
                values[parameter] = {
                    "raw": raw_value,
                    "normalized": normalized,
                    "path": path,
                }
                break

    raw_text = handoff.get("_raw_text")
    if isinstance(raw_text, str) and len(values) < len(PROMPT_PARAMETER_KEYS):
        without_authorization = re.sub(
            r"(?ms)^prompt_parameter_inclusion\s*:\s*$.*?(?=^[A-Za-z_][A-Za-z0-9_-]*\s*:|\Z)",
            "",
            raw_text,
        )
        for parameter in PROMPT_PARAMETER_KEYS:
            if parameter in values:
                continue
            for alias in PROMPT_PARAMETER_EXTERNAL_KEYS[parameter]:
                match = re.search(
                    rf"(?m)^\s*{re.escape(alias)}\s*:\s*(.+?)\s*$",
                    without_authorization,
                )
                if match:
                    raw_value = _parse_scalar(match.group(1))
                    normalized = _normalize_prompt_parameter_value(parameter, raw_value)
                    if normalized is not None:
                        values[parameter] = {
                            "raw": raw_value,
                            "normalized": normalized,
                            "path": f"raw_yaml.{alias}",
                        }
                        break
    return values


def _raw_yaml_prompt_parameter_rule(handoff: dict[str, Any], parameter: str) -> dict[str, Any] | None:
    raw_text = handoff.get("_raw_text")
    if not isinstance(raw_text, str):
        return None
    root_match = re.search(
        r"(?ms)^prompt_parameter_inclusion\s*:\s*$"
        r"(?P<body>.*?)(?=^[A-Za-z_][A-Za-z0-9_-]*\s*:|\Z)",
        raw_text,
    )
    if root_match is None:
        return None
    item_match = re.search(
        rf"(?ms)^\s{{2}}{re.escape(parameter)}\s*:\s*$"
        rf"(?P<body>.*?)(?=^\s{{2}}[A-Za-z_][A-Za-z0-9_-]*\s*:|\Z)",
        root_match.group("body"),
    )
    if item_match is None:
        return None
    rule: dict[str, Any] = {}
    for field in ("authorized", "source_layer", "evidence", "profiles"):
        field_match = re.search(
            rf"(?m)^\s{{4,}}{field}\s*:\s*(.*?)\s*$", item_match.group("body")
        )
        if field_match:
            rule[field] = _parse_scalar(field_match.group(1))
    if rule.get("profiles") is None:
        profiles_match = re.search(
            r"(?ms)^\s{4,}profiles\s*:\s*$"
            r"(?P<body>.*?)(?=^\s{4,}[A-Za-z_][A-Za-z0-9_-]*\s*:|\Z)",
            item_match.group("body"),
        )
        if profiles_match:
            rule["profiles"] = [
                str(_parse_scalar(match.group(1))).strip()
                for match in re.finditer(
                    r"(?m)^\s{6,}-\s*(.+?)\s*$", profiles_match.group("body")
                )
                if str(_parse_scalar(match.group(1))).strip()
            ]
    return rule


def _handoff_prompt_parameter_rule(
    handoff: dict[str, Any] | None, parameter: str
) -> dict[str, Any] | None:
    if handoff is None:
        return None
    inclusion = handoff.get("prompt_parameter_inclusion")
    if isinstance(inclusion, dict) and isinstance(inclusion.get(parameter), dict):
        return inclusion[parameter]
    return _raw_yaml_prompt_parameter_rule(handoff, parameter)


def _evidence_explicitly_authorizes_prompt_inclusion(
    parameter: str, evidence: Any, external_value: str | None
) -> bool:
    if not isinstance(evidence, str) or not evidence.strip():
        return False
    text = evidence.strip()
    if re.search(
        r"(?i)\b(?:do\s+not|don't|must\s+not|never|omit|exclude|without)\b"
        r"|(?:不要|不应|禁止|别|无需|无须|不能|不得).{0,16}(?:提示词|写|加|放|包含|体现)",
        text,
    ):
        return False

    relevance_patterns = {
        "aspect_ratio": r"(?i)aspect\s*ratio|video\s*ratio|画幅|视频比例|宽高比|竖屏|横屏|竖版|横版",
        "frame_count": r"(?i)frame\s*count|total\s*frames?|总帧数|帧数",
        "frame_rate_fps": r"(?i)frame\s*rate|frames?\s*per\s*second|fps|帧率|帧\s*(?:/|每)\s*秒",
        "total_duration": r"(?i)total\s*duration|video\s*duration|duration|总时长|视频时长|成片时长",
    }
    prompt_context_re = re.compile(r"(?i)\bprompts?\b|提示词")
    inclusion_intent_re = re.compile(
        r"(?i)\b(?:include|add|write|put|insert|mention|place|embed)\b"
        r"|\bprompt.{0,8}\buse\b|\buse.{0,8}(?:in|within).{0,8}\bprompt\b"
        r"|(?:写入|写进|写到|加入|加进|加到|放入|放进|放到|包含|体现|注明|写明)"
        r"|(?:在|于).{0,8}提示词.{0,8}使用|提示词.{0,8}使用"
    )

    for clause in re.split(r"[。！？!?;；\r\n]+", text):
        clause = clause.strip()
        if not clause or not prompt_context_re.search(clause) or not inclusion_intent_re.search(clause):
            continue
        if re.search(relevance_patterns[parameter], clause):
            return True
        if not external_value:
            continue
        compact = re.sub(r"\s+", "", clause).lower().replace("：", ":")
        external_compact = re.sub(r"\s+", "", external_value).lower().replace("：", ":")
        if parameter == "aspect_ratio" and external_compact in compact:
            return True
        if parameter == "frame_count" and re.search(
            rf"(?<![0-9]){re.escape(external_compact)}\s*(?:帧|frames?\b)", clause, re.I
        ):
            return True
        if parameter == "frame_rate_fps" and re.search(
            rf"(?<![0-9]){re.escape(external_compact)}\s*(?:fps\b|帧\s*(?:/|每)\s*秒)",
            clause,
            re.I,
        ):
            return True
        if parameter == "total_duration" and re.search(
            rf"(?<![0-9]){re.escape(external_compact)}\s*(?:seconds?\b|秒)",
            clause,
            re.I,
        ):
            return True
    return False


def _mask_prompt_parameter_exemptions(text: str) -> str:
    spans: list[tuple[int, int]] = []
    protected_patterns = (
        re.compile(r"(?is)<d>.*?</d>"),
        re.compile(r"(?is)<lyrics?>.*?</lyrics?>"),
        LABEL_RE,
        re.compile(r"(?i)\bAt\s+[0-9]{2}:[0-9]{2}\.[0-9]{3}\b"),
        re.compile(
            r"(?i)For the target video, at 0\.00 seconds into the target video, "
            r"<Picture 1> \(from \[Shot 1\]\) is fully referenced\."
        ),
        re.compile(r"(?i)\b(?:reused|copied|retained|preserved)\s+1\s*[:：]\s*1\b"),
        re.compile(r"(?i)\b1\s*[:：]\s*1\s+(?:reuse|reused|copy|copied|retention|preservation)\b"),
        re.compile(r"(?:1\s*[:：]\s*1|一比一)\s*(?:复用|复制|保留|保持)"),
        re.compile(r"(?:复用|复制|保留|保持)\s*(?:1\s*[:：]\s*1|一比一)"),
    )
    for pattern in protected_patterns:
        spans.extend((match.start(), match.end()) for match in pattern.finditer(text))
    if not spans:
        return text
    masked = list(text)
    for start, end in spans:
        for index in range(start, end):
            if masked[index] not in "\r\n":
                masked[index] = " "
    return "".join(masked)


def _prompt_context(text: str, start: int, end: int) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    context = re.sub(r"\s+", " ", text[line_start:line_end]).strip()
    return context[:240]


def _detect_prompt_generation_parameters(text: str) -> dict[str, list[dict[str, Any]]]:
    masked = _mask_prompt_parameter_exemptions(text)
    observations: dict[str, list[dict[str, Any]]] = {
        parameter: [] for parameter in PROMPT_PARAMETER_KEYS
    }

    def add(parameter: str, match: re.Match[str], raw_value: str, kind: str) -> None:
        normalized = _normalize_prompt_parameter_value(parameter, raw_value)
        if normalized is None:
            return
        value_start, value_end = match.span("value") if "value" in match.re.groupindex else match.span()
        for existing in observations[parameter]:
            if existing["start"] == value_start and existing["normalized_value"] == normalized:
                return
        observations[parameter].append(
            {
                "raw_value": raw_value,
                "normalized_value": normalized,
                "kind": kind,
                "start": value_start,
                "end": value_end,
                "line": masked.count("\n", 0, value_start) + 1,
                "context": _prompt_context(text, match.start(), match.end()),
            }
        )

    explicit_aspect = re.compile(
        r"(?i)(?:aspect\s+ratio|video\s+ratio|frame\s+format|视频比例|画幅比例|视频画幅|画幅)"
        r"\s*(?:is|of|为|[:：=])?\s*"
        r"(?P<value>[0-9]+(?:\.[0-9]+)?\s*[:：]\s*[0-9]+(?:\.[0-9]+)?)"
    )
    for match in explicit_aspect.finditer(masked):
        add("aspect_ratio", match, match.group("value"), "explicit_aspect_ratio")
    postfix_aspect = re.compile(
        r"(?i)(?P<value>[0-9]+(?:\.[0-9]+)?\s*[:：]\s*[0-9]+(?:\.[0-9]+)?)"
        r"\s*(?:(?:video(?:\s+format)?|format|aspect(?:\s+ratio)?)\b|"
        r"(?:画幅|视频比例)(?![0-9.:：]))"
    )
    for match in postfix_aspect.finditer(masked):
        add("aspect_ratio", match, match.group("value"), "postfix_aspect_ratio")
    numeric_aspect = re.compile(
        r"(?<![\w.:])(?P<value>[0-9]+(?:\.[0-9]+)?\s*[:：]\s*[0-9]+(?:\.[0-9]+)?)(?![\w.:])"
    )
    for match in numeric_aspect.finditer(masked):
        add("aspect_ratio", match, match.group("value"), "numeric_aspect_ratio")
    orientation_patterns = (
        (
            re.compile(r"(?i)\b(?P<value>vertical|portrait)\s+(?:video|format|aspect|composition)\b"),
            "portrait",
        ),
        (
            re.compile(r"(?i)\b(?P<value>horizontal|landscape)\s+(?:video|format|aspect|composition)\b"),
            "landscape",
        ),
        (re.compile(r"(?P<value>竖屏|竖版)(?:视频|画幅)?"), "portrait"),
        (re.compile(r"(?P<value>横屏|横版)(?:视频|画幅)?"), "landscape"),
    )
    for pattern, normalized_orientation in orientation_patterns:
        for match in pattern.finditer(masked):
            add("aspect_ratio", match, normalized_orientation, "video_orientation")
    generation_parameter_aspect_patterns = (
        re.compile(
            r"(?im)^(?=[^\r\n]*(?:生成参数|generation\s+parameters?))"
            r"[^\r\n]*?(?P<value>[0-9]+(?:\.[0-9]+)?\s*[:：]\s*[0-9]+(?:\.[0-9]+)?)[^\r\n]*$"
        ),
        re.compile(
            r"(?im)^(?=[^\r\n]*(?:生成参数|generation\s+parameters?))"
            r"[^\r\n]*?(?P<value>竖屏|竖版|vertical|portrait)[^\r\n]*$"
        ),
        re.compile(
            r"(?im)^(?=[^\r\n]*(?:生成参数|generation\s+parameters?))"
            r"[^\r\n]*?(?P<value>横屏|横版|horizontal|landscape)[^\r\n]*$"
        ),
    )
    for index, pattern in enumerate(generation_parameter_aspect_patterns):
        for match in pattern.finditer(masked):
            raw_value = match.group("value")
            if index == 1:
                raw_value = "portrait"
            elif index == 2:
                raw_value = "landscape"
            add("aspect_ratio", match, raw_value, "generation_parameter_aspect")

    frame_rate_patterns = (
        re.compile(r"(?i)(?P<value>[0-9]+(?:\.[0-9]+)?)\s*fps\b"),
        re.compile(r"(?i)(?P<value>[0-9]+(?:\.[0-9]+)?)\s*frames?\s+per\s+second\b"),
        re.compile(r"(?P<value>[0-9]+(?:\.[0-9]+)?)\s*帧\s*(?:/|每)\s*秒"),
        re.compile(r"(?i)(?:frame\s+rate|帧率)\s*(?:is|为|[:：=])?\s*(?P<value>[0-9]+(?:\.[0-9]+)?)"),
    )
    for pattern in frame_rate_patterns:
        for match in pattern.finditer(masked):
            add("frame_rate_fps", match, match.group("value"), "frame_rate")

    frame_count_patterns = (
        re.compile(r"(?i)(?:total\s+frame\s+count|frame\s+count)\s*(?:is|of|[:=])?\s*(?P<value>[0-9]+)"),
        re.compile(r"(?i)(?P<value>[0-9]+)\s*total\s+frames\b"),
        re.compile(r"(?i)(?:target\s+video|video|output)[^\r\n]{0,40}?(?P<value>[0-9]+)\s*frames\b"),
        re.compile(r"(?i)(?P<value>[0-9]+)\s*frames\s*(?:in|for|of)\s+(?:the\s+)?(?:target\s+)?video\b"),
        re.compile(r"总帧数\s*(?:为|[:：=])?\s*(?P<value>[0-9]+)\s*帧?"),
        re.compile(r"(?:总共|共计|总计|共)\s*(?P<value>[0-9]+)\s*帧"),
        re.compile(r"(?:目标视频|视频|成片)[^\r\n]{0,30}?(?P<value>[0-9]+)\s*帧"),
        re.compile(
            r"(?im)^(?=[^\r\n]*(?:生成参数|generation\s+parameters?))"
            r"[^\r\n]*?(?P<value>[0-9]+)\s*(?:frames?\b|帧)[^\r\n]*$"
        ),
    )
    for pattern in frame_count_patterns:
        for match in pattern.finditer(masked):
            following = masked[match.end() : match.end() + 20]
            if re.match(r"(?i)\s*(?:per\s+second|/\s*秒|每\s*秒)", following):
                continue
            add("frame_count", match, match.group("value"), "frame_count")

    duration_patterns = (
        # Match whole-output declarations, leaving "the reference clip" and action timing alone.
        re.compile(
            r"(?i)\b(?:the|this)\s+(?:(?:target|generated|output|entire|final)\s+)?clip\s+"
            r"(?:is|runs|lasts)\s+(?:for\s+)?(?P<value>[0-9]+(?:\.[0-9]+)?)\s*seconds?\b"
        ),
        re.compile(r"(?i)(?P<value>[0-9]+(?:\.[0-9]+)?)\s*[- ]\s*seconds?\s+(?:target\s+)?video\b"),
        re.compile(r"(?i)(?:target\s+)?video(?:'s)?\s+(?:total\s+|effective\s+)?duration\s*(?:is|of|[:=])?\s*(?P<value>[0-9]+(?:\.[0-9]+)?)\s*seconds?\b"),
        re.compile(r"(?i)(?:total|overall|effective|target)\s+duration\s*(?:is|of|[:=])?\s*(?P<value>[0-9]+(?:\.[0-9]+)?)\s*seconds?\b"),
        re.compile(r"(?i)(?:target\s+)?video\s+(?:is|runs|lasts)\s*(?P<value>[0-9]+(?:\.[0-9]+)?)\s*seconds?\b"),
        re.compile(r"(?i)(?P<value>[0-9]+(?:\.[0-9]+)?)\s*seconds?\s+(?:in|of)\s+total\b"),
        re.compile(r"(?i)(?P<value>[0-9]+(?:\.[0-9]+)?)-second\s+mark\s+of\s+the\s+target\s+video\b"),
        re.compile(r"(?P<value>[0-9]+(?:\.[0-9]+)?)\s*秒(?:钟)?(?:的)?(?:目标)?视频"),
        re.compile(r"(?:目标视频|视频|成片)?(?:总|有效|整体)?时长\s*(?:为|是|[:：=])?\s*(?P<value>[0-9]+(?:\.[0-9]+)?)\s*秒"),
        re.compile(r"(?:全片|总共|共计|总计)\s*(?:时长)?\s*(?:为|是|[:：=])?\s*(?P<value>[0-9]+(?:\.[0-9]+)?)\s*秒"),
        re.compile(r"(?P<value>[0-9]+(?:\.[0-9]+)?)\s*秒(?:钟)?成片"),
        re.compile(
            r"(?m)^(?=[^\r\n]*(?:生成参数|generation\s+parameters?))"
            r"[^\r\n]*?(?P<value>[0-9]+(?:\.[0-9]+)?)\s*(?:秒|seconds?\b)[^\r\n]*$",
            re.I,
        ),
    )
    for pattern in duration_patterns:
        for match in pattern.finditer(masked):
            normalized = _normalize_prompt_parameter_value("total_duration", match.group("value"))
            if (
                normalized == "0"
                and re.search(r"(?i)0\.00-second\s+mark\s+of\s+the\s+target\s+video", match.group(0))
            ):
                continue
            add("total_duration", match, match.group("value"), "total_duration")

    return observations


def _validate_prompt_generation_parameter_policy(
    prompt: str,
    user_prompt_zh: str | None,
    handoff: dict[str, Any] | None,
    duration: Decimal,
    allowed_prompt_parameters: Iterable[str] | None,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    cli_allowed = {
        str(value).strip() for value in (allowed_prompt_parameters or ()) if str(value).strip()
    }
    unknown_allowed = sorted(cli_allowed - set(PROMPT_PARAMETER_KEYS))
    if unknown_allowed:
        _issue(
            errors,
            "PROMPT_GENERATION_PARAMETER_ALLOWLIST_INVALID",
            "The explicit prompt-parameter allowlist contains unsupported keys.",
            observed=unknown_allowed,
            allowed=list(PROMPT_PARAMETER_KEYS),
        )
    cli_allowed &= set(PROMPT_PARAMETER_KEYS)

    handoff_external = _handoff_external_prompt_parameters(handoff)
    validation_external = dict(handoff_external)
    validation_external.setdefault(
        "total_duration",
        {
            "raw": float(duration),
            "normalized": _normalize_prompt_parameter_value("total_duration", duration),
            "path": "validation.duration",
        },
    )
    authorization: dict[str, dict[str, Any]] = {}
    for parameter in PROMPT_PARAMETER_KEYS:
        rule = _handoff_prompt_parameter_rule(handoff, parameter)
        rule_authorized = isinstance(rule, dict) and rule.get("authorized") is True
        source_layer = rule.get("source_layer") if isinstance(rule, dict) else None
        evidence = rule.get("evidence") if isinstance(rule, dict) else None
        raw_profiles = rule.get("profiles") if isinstance(rule, dict) else None
        authorized_profiles = (
            [value.strip() for value in raw_profiles if isinstance(value, str) and value.strip()]
            if isinstance(raw_profiles, list)
            else []
        )
        profile_scope_valid = bool(
            isinstance(raw_profiles, list)
            and raw_profiles
            and len(authorized_profiles) == len(raw_profiles)
        )
        external_normalized = (
            handoff_external[parameter]["normalized"]
            if parameter in handoff_external
            else None
        )
        evidence_explicit = _evidence_explicitly_authorizes_prompt_inclusion(
            parameter, evidence, external_normalized
        )
        metadata_valid = bool(
            rule_authorized
            and isinstance(source_layer, str)
            and re.sub(r"[\s-]+", "_", source_layer.strip().upper()) == "USER_DECISION"
            and isinstance(evidence, str)
            and evidence.strip()
            and evidence_explicit
            and parameter in handoff_external
            and profile_scope_valid
        )
        authorization[parameter] = {
            "cli_explicit": parameter in cli_allowed,
            "handoff_rule_present": rule is not None,
            "handoff_authorized": rule_authorized,
            "source_layer": source_layer,
            "evidence_present": bool(isinstance(evidence, str) and evidence.strip()),
            "evidence_explicit_prompt_inclusion": evidence_explicit,
            "profiles": authorized_profiles,
            "profile_scope_valid": profile_scope_valid,
            "external_value": handoff_external.get(parameter),
            "handoff_metadata_valid": metadata_valid,
        }

    profiles = {"official_structured_en": prompt}
    if user_prompt_zh is not None:
        profiles["h3_generation_prompt_zh"] = user_prompt_zh.lstrip("\ufeff")
    observed_profiles: dict[str, Any] = {}
    unauthorized_count = 0
    for profile, profile_text in profiles.items():
        detected = _detect_prompt_generation_parameters(profile_text)
        observed_profiles[profile] = detected
        for parameter, observations in detected.items():
            if not observations:
                continue
            auth = authorization[parameter]
            authorized_source: str | None = None
            if auth["cli_explicit"] and profile == "official_structured_en":
                authorized_source = "cli_explicit"
            elif auth["handoff_metadata_valid"] and profile in auth["profiles"]:
                authorized_source = "handoff_user_decision"

            external = validation_external.get(parameter)
            mismatch = external is None
            if external is not None:
                external_normalized = external.get("normalized")
                mismatch = any(
                    not _prompt_parameter_values_match(
                        parameter, observation["normalized_value"], external_normalized
                    )
                    for observation in observations
                    if external_normalized is not None
                )

            if authorized_source is not None and not mismatch:
                for observation in observations:
                    observation["authorization_source"] = authorized_source
                continue

            unauthorized_count += 1
            if authorized_source is None:
                if auth["handoff_metadata_valid"] and profile not in auth["profiles"]:
                    reason = "prompt_profile_not_listed_in_handoff_authorization"
                elif auth["cli_explicit"] and profile != "official_structured_en":
                    reason = "cli_authorization_applies_only_to_official_structured_en"
                elif auth["handoff_authorized"] and not auth["handoff_metadata_valid"]:
                    reason = (
                        "handoff_authorization_missing_USER_DECISION_explicit_prompt_inclusion_"
                        "evidence_external_value_or_profiles"
                    )
                else:
                    reason = "no_explicit_user_authorization"
            else:
                reason = (
                    "external_generation_parameter_value_missing"
                    if external is None
                    else "prompt_value_conflicts_with_external_generation_parameter"
                )
            _issue(
                errors,
                "PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED",
                "A generation parameter was written into a prompt without valid explicit user authorization.",
                parameter=parameter,
                profile=profile,
                observed_values=sorted(
                    {observation["normalized_value"] for observation in observations}
                ),
                external_value=external.get("normalized") if external else None,
                reason=reason,
                lines=sorted({observation["line"] for observation in observations}),
            )

    return {
        "status": "PASS" if unauthorized_count == 0 and not unknown_allowed else "BLOCKED",
        "default_policy": "omit_unless_user_explicitly_requests_prompt_inclusion",
        "external_duration_is_authorization": False,
        "allowed_prompt_parameters": sorted(cli_allowed),
        "authorization": authorization,
        "observed": observed_profiles,
        "unauthorized_parameter_profile_count": unauthorized_count,
    }


def _protocol_declarations(text: str) -> list[tuple[str, int, int]]:
    matches: list[tuple[str, int, int]] = []
    for match in re.finditer(r"(?m)^([a-z][a-z0-9_]*)\s*:\s*", text):
        field = match.group(1)
        if field in ALL_PROTOCOL_FIELDS:
            matches.append((field, match.start(), match.end()))
    return matches


def _extract_sections(
    text: str, declarations: list[tuple[str, int, int]]
) -> dict[str, str]:
    sections: dict[str, str] = {}
    for index, (field, _, body_start) in enumerate(declarations):
        body_end = declarations[index + 1][1] if index + 1 < len(declarations) else len(text)
        sections.setdefault(field, text[body_start:body_end].strip())
    return sections


def _validate_fields(
    text: str,
    expected: tuple[str, ...],
    errors: list[dict[str, Any]],
) -> tuple[list[tuple[str, int, int]], dict[str, str]]:
    declarations = _protocol_declarations(text)
    names = [field for field, _, _ in declarations]

    for field in expected:
        count = names.count(field)
        if count == 0:
            _issue(errors, "FIELD_MISSING", f"Required field is missing: {field}", field=field)
        elif count > 1:
            _issue(
                errors,
                "FIELD_DUPLICATED",
                f"Field occurs more than once: {field}",
                field=field,
                count=count,
            )

    unexpected = [field for field in names if field not in expected]
    if unexpected:
        _issue(
            errors,
            "FIELD_FROM_WRONG_PROTOCOL",
            "Prompt contains fields from a different H3 protocol.",
            fields=unexpected,
        )

    if names != list(expected):
        _issue(
            errors,
            "FIELD_ORDER_INVALID",
            "Top-level fields do not exactly match the official order.",
            expected=list(expected),
            observed=names,
        )
    return declarations, _extract_sections(text, declarations)


def _timestamp_seconds(minutes: str, seconds: str, millis: str) -> Decimal:
    return Decimal(int(minutes) * 60 + int(seconds)) + Decimal(int(millis)) / Decimal(1000)


def _validate_shots(
    main_body: str,
    duration: Decimal,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    matches = list(SHOT_RE.finditer(main_body))
    generic_count = len(re.findall(r"\[\s*Shot\s+[^\]]+\]", main_body, re.I))
    if not matches:
        _issue(errors, "SHOT_1_MISSING", "The main description has no [Shot 1].")
        return {"count": 0, "numbers": [], "cut_times_seconds": []}
    if generic_count != len(matches):
        _issue(
            errors,
            "SHOT_MARKER_INVALID",
            "One or more shot markers do not use the exact [Shot N] syntax.",
            generic_count=generic_count,
            parsed_count=len(matches),
        )

    numbers = [int(match.group(1)) for match in matches]
    expected_numbers = list(range(1, len(numbers) + 1))
    if numbers != expected_numbers:
        _issue(
            errors,
            "SHOT_NUMBER_SEQUENCE_INVALID",
            "Shot numbers must start at 1 and increase consecutively.",
            expected=expected_numbers,
            observed=numbers,
        )

    cut_times: list[Decimal] = []
    for index, match in enumerate(matches):
        number = int(match.group(1))
        has_timestamp = match.group(2) is not None
        following = main_body[match.end() : match.end() + 24]
        if number == 1 and has_timestamp:
            _issue(errors, "SHOT_1_HAS_TIMESTAMP", "[Shot 1] must not carry a cut timestamp.")
        elif number > 1 and not has_timestamp:
            _issue(
                errors,
                "SHOT_TIMESTAMP_MISSING",
                f"[Shot {number}] must begin with an At MM:SS.mmm cut time.",
                shot=number,
            )
            if re.match(r"\s*At\b", following):
                _issue(
                    errors,
                    "SHOT_TIMESTAMP_FORMAT_INVALID",
                    f"[Shot {number}] has a malformed timestamp; expected MM:SS.mmm.",
                    shot=number,
                )

        if not has_timestamp:
            continue
        seconds_component = int(match.group(3))
        if seconds_component >= 60:
            _issue(
                errors,
                "SHOT_TIMESTAMP_SECONDS_INVALID",
                f"[Shot {number}] uses a seconds component >= 60.",
                shot=number,
            )
        cut_time = _timestamp_seconds(match.group(2), match.group(3), match.group(4))
        cut_times.append(cut_time)
        if cut_time <= Decimal(0):
            _issue(
                errors,
                "SHOT_TIME_NOT_POSITIVE",
                f"[Shot {number}] cut time must be greater than zero.",
                shot=number,
                seconds=float(cut_time),
            )
        if cut_time >= duration:
            _issue(
                errors,
                "SHOT_TIME_OUT_OF_RANGE",
                f"[Shot {number}] cut time must be earlier than the effective duration.",
                shot=number,
                seconds=float(cut_time),
                duration_seconds=float(duration),
            )
        if len(cut_times) > 1 and cut_times[-1] <= cut_times[-2]:
            _issue(
                errors,
                "SHOT_TIMES_NOT_STRICTLY_INCREASING",
                "Cut times must be strictly increasing.",
                shot=number,
                previous_seconds=float(cut_times[-2]),
                seconds=float(cut_time),
            )

    return {
        "count": len(matches),
        "numbers": numbers,
        "cut_times_seconds": [float(value) for value in cut_times],
    }


def _first_two_lines(text: str) -> tuple[str, str | None]:
    lines = text.lstrip("\ufeff").splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    return (lines[0].strip() if lines else "", lines[1] if len(lines) > 1 else None)


def _validate_keyframe_alignment(
    text: str,
    mode: str,
    duration: Decimal,
    shot_facts: dict[str, Any],
    main_body: str,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    first_line, second_line = _first_two_lines(text)
    duration_text = _duration_two_places(duration)
    final_shot = shot_facts["numbers"][-1] if shot_facts["numbers"] else None
    facts: dict[str, Any] = {"header": first_line, "first_anchor": None, "last_anchor": None}

    if mode == "T2VA":
        if first_line != "integrated_multimodal_description:" and not first_line.startswith(
            "integrated_multimodal_description:"
        ):
            _issue(
                errors,
                "T2VA_HEADER_INVALID",
                "T2VA must begin directly with integrated_multimodal_description.",
            )
        if "How the reference pictures align with the target video" in text or re.search(
            r"For the target video, at\s+0\.00 seconds", text
        ):
            _issue(errors, "T2VA_KEYFRAME_HEADER_FORBIDDEN", "T2VA cannot use a keyframe alignment header.")
        return facts

    if mode == "Ref2VA":
        return facts

    if second_line is not None and second_line.strip() != "":
        _issue(
            errors,
            "KEYFRAME_HEADER_BLANK_LINE_MISSING",
            "The keyframe instruction must be followed by one blank line.",
        )

    if mode == "I2VA":
        expected = (
            "For the target video, at 0.00 seconds into the target video, "
            "<Picture 1> (from [Shot 1]) is fully referenced."
        )
        if first_line != expected:
            _issue(
                errors,
                "I2VA_ALIGNMENT_INVALID",
                "I2VA must use the exact 0.00-second Picture 1 / Shot 1 instruction.",
                expected=expected,
                observed=first_line,
            )
        if "<Picture 1>" not in main_body:
            _issue(
                errors,
                "I2VA_FIRST_FRAME_NOT_IN_BODY",
                "I2VA main description must explicitly develop from <Picture 1>.",
            )
        facts["first_anchor"] = "<Picture 1>"

    elif mode == "FL2VA":
        pattern = re.compile(
            r"\AHow the reference pictures align with the target video — "
            r"Picture 1 \(from Shot ([1-9][0-9]*)\) aligns with the 0\.00-second mark of the target video; "
            r"Picture 2 \(from Shot ([1-9][0-9]*)\) aligns with the ([0-9]+\.[0-9]{2})-second mark of the target video\.\Z"
        )
        match = pattern.match(first_line)
        if not match:
            _issue(
                errors,
                "FL2VA_ALIGNMENT_INVALID",
                "FL2VA must use the official first/last-picture alignment instruction.",
                observed=first_line,
            )
        else:
            first_shot, last_shot, aligned_duration = int(match.group(1)), int(match.group(2)), match.group(3)
            if first_shot != 1:
                _issue(errors, "FL2VA_FIRST_SHOT_MISMATCH", "Picture 1 must align with Shot 1.")
            if final_shot is not None and last_shot != final_shot:
                _issue(
                    errors,
                    "FL2VA_LAST_SHOT_MISMATCH",
                    "Picture 2 must align with the actual final shot.",
                    expected=final_shot,
                    observed=last_shot,
                )
            if aligned_duration != duration_text:
                _issue(
                    errors,
                    "FL2VA_DURATION_ALIGNMENT_MISMATCH",
                    "Picture 2 alignment must equal the exact effective duration with two decimals.",
                    expected=duration_text,
                    observed=aligned_duration,
                )
        if "Picture 1" not in main_body or "Picture 2" not in main_body:
            _issue(
                errors,
                "FL2VA_ANCHORS_NOT_IN_BODY",
                "FL2VA main description must describe the path from Picture 1 to Picture 2.",
            )
        facts.update({"first_anchor": "<Picture 1>", "last_anchor": "<Picture 2>"})

    elif mode == "L2VA":
        pattern = re.compile(
            r"\AHow the reference pictures align with the target video — "
            r"<Picture 1> \(from \[Shot ([1-9][0-9]*)\]\) aligns with the "
            r"([0-9]+\.[0-9]{2})-second mark of the target video\.\Z"
        )
        match = pattern.match(first_line)
        if not match:
            _issue(
                errors,
                "L2VA_ALIGNMENT_INVALID",
                "L2VA must use the official last-picture alignment instruction.",
                observed=first_line,
            )
        else:
            last_shot, aligned_duration = int(match.group(1)), match.group(2)
            if final_shot is not None and last_shot != final_shot:
                _issue(
                    errors,
                    "L2VA_LAST_SHOT_MISMATCH",
                    "Picture 1 must align with the actual final shot, not automatically Shot 1.",
                    expected=final_shot,
                    observed=last_shot,
                )
            if aligned_duration != duration_text:
                _issue(
                    errors,
                    "L2VA_DURATION_ALIGNMENT_MISMATCH",
                    "Picture 1 alignment must equal the exact effective duration with two decimals.",
                    expected=duration_text,
                    observed=aligned_duration,
                )
        if "<Picture 1>" not in main_body:
            _issue(
                errors,
                "L2VA_LAST_FRAME_NOT_IN_BODY",
                "L2VA main description must explicitly converge on <Picture 1>.",
            )
        facts["last_anchor"] = "<Picture 1>"

    return facts


def _validate_dialogue(text: str, errors: list[dict[str, Any]]) -> dict[str, Any]:
    open_count = text.count("<d>")
    close_count = text.count("</d>")
    matches = list(DIALOGUE_RE.finditer(text))
    if open_count != close_count:
        _issue(
            errors,
            "DIALOGUE_TAG_UNBALANCED",
            "The number of <d> and </d> tags differs.",
            open_count=open_count,
            close_count=close_count,
        )
    if len(matches) != open_count or len(matches) != close_count:
        _issue(
            errors,
            "DIALOGUE_FORMAT_INVALID",
            "Every dialogue block must use <d>[Language] original text</d>.",
            dialogue_blocks=len(matches),
            open_count=open_count,
        )

    languages: list[str] = []
    for match in matches:
        language = match.group(1).strip()
        content = match.group(2).strip()
        languages.append(language)
        if not language:
            _issue(errors, "DIALOGUE_LANGUAGE_EMPTY", "A dialogue language tag is empty.")
        if not content:
            _issue(errors, "DIALOGUE_CONTENT_EMPTY", "A dialogue block has no spoken content.")
        if "[" in language or "]" in language:
            _issue(
                errors,
                "DIALOGUE_LANGUAGE_INVALID",
                "Dialogue language must be one bracketed language label.",
                language=language,
            )
    return {"count": len(matches), "languages": languages}


def _labels(text: str) -> list[str]:
    return [f"<{kind} {number}>" for kind, number in LABEL_RE.findall(text)]


def _label_sort_key(label: str) -> tuple[str, int]:
    match = LABEL_RE.fullmatch(label)
    assert match is not None
    return match.group(1), int(match.group(2))


def _validate_ref_labels(
    sections: dict[str, str],
    errors: list[dict[str, Any]],
    shared_context_labels: set[str] | None = None,
) -> dict[str, Any]:
    definitions_text = sections.get("subject_definitions", "")
    later_text = "\n".join(sections.get(field, "") for field in REF_FIELDS[1:])
    all_known = set(_labels(definitions_text))
    primary_matches = re.findall(
        r"(?m)^\s*(<(?:Subject|Picture|Video|Audio) [1-9][0-9]*>)\s+is\b",
        definitions_text,
    )
    primary = set(primary_matches)

    if not primary:
        _issue(
            errors,
            "REF_DEFINITIONS_EMPTY",
            "Ref2VA subject_definitions must contain at least one '<Label N> is ...' definition.",
        )
    duplicates = sorted({label for label in primary_matches if primary_matches.count(label) > 1}, key=_label_sort_key)
    if duplicates:
        _issue(
            errors,
            "REF_DEFINITION_DUPLICATED",
            "A Ref2VA label is defined more than once.",
            labels=duplicates,
        )

    later_labels = set(_labels(later_text))
    undefined = sorted(later_labels - all_known, key=_label_sort_key)
    if undefined:
        _issue(
            errors,
            "REF_LABEL_UNDEFINED",
            "Labels used after subject_definitions must first appear in subject_definitions.",
            labels=undefined,
        )

    shared_context_labels = shared_context_labels or set()
    shared_primary = primary & shared_context_labels
    unused_primary = sorted(primary - later_labels - shared_primary, key=_label_sort_key)
    if unused_primary:
        _issue(
            errors,
            "REF_DEFINITION_UNUSED",
            "Standalone definitions must be referenced by later Ref2VA sections.",
            labels=unused_primary,
        )

    for kind in ("Subject", "Picture", "Video", "Audio"):
        numbers = sorted(
            {
                int(match.group(2))
                for label in all_known
                if (match := LABEL_RE.fullmatch(label)) and match.group(1) == kind
            }
        )
        if numbers and numbers != list(range(1, numbers[-1] + 1)):
            _issue(
                errors,
                "REF_LABEL_NUMBER_GAP",
                f"{kind} labels must be numbered consecutively from 1.",
                label_type=kind,
                observed=numbers,
            )

    retention_text = sections.get("retention_analysis", "")
    retention_entries = re.findall(
        r"(?m)^\s*(<(?:Subject|Picture|Video|Audio) [1-9][0-9]*>)\s*([^\r\n]*)",
        retention_text,
    )
    retained_labels = {label for label, _ in retention_entries}
    required_retention = (primary - shared_primary) | (shared_primary & later_labels)
    missing_retention = sorted(
        required_retention - retained_labels, key=_label_sort_key
    )
    if missing_retention:
        _issue(
            errors,
            "REF_RETENTION_ENTRY_MISSING",
            "Every standalone reference definition needs a retention_analysis entry.",
            labels=missing_retention,
        )

    visible_markers = {"fully_preserved", "partially_preserved", "attribute_transfer", "weak_reference"}
    audio_markers = {"fully_copy", "partially_copy", "reference", "weak_reference"}
    for label, tail in retention_entries:
        marker_match = re.search(r":\s*([a-z_]+)\s*-", tail)
        if not marker_match:
            _issue(
                errors,
                "REF_RETENTION_MARKER_MISSING",
                "Retention entries must use the official ': marker -' syntax.",
                label=label,
            )
            continue
        marker = marker_match.group(1)
        allowed = audio_markers if label.startswith("<Audio ") else visible_markers
        if marker not in allowed:
            _issue(
                errors,
                "REF_RETENTION_MARKER_INVALID",
                "Retention marker is invalid for this label type.",
                label=label,
                marker=marker,
                allowed=sorted(allowed),
            )

    return {
        "known_labels": sorted(all_known, key=_label_sort_key),
        "standalone_definitions": sorted(primary, key=_label_sort_key),
        "later_references": sorted(later_labels, key=_label_sort_key),
        "shared_context_definitions": sorted(shared_primary, key=_label_sort_key),
        "shared_context_unused_in_current_group": sorted(
            shared_primary - later_labels, key=_label_sort_key
        ),
    }


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value in ("", "null", "Null", "NULL", "~"):
        return None
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in inner.split(",")]
    if value.startswith(('"', "'")) and value.endswith(value[0]):
        if value[0] == '"':
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value[1:-1]
        return value[1:-1].replace("''", "'")
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def _fallback_yaml(text: str) -> dict[str, Any]:
    """Parse the top-level fields and simple reference lists used by handoffs."""

    data: dict[str, Any] = {"_fallback_yaml": True, "_raw_text": text}
    current_list: list[dict[str, Any]] | None = None
    current_item: dict[str, Any] | None = None
    current_nested: dict[str, Any] | None = None
    nested_indent = -1
    list_indent = -1
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()
        if indent == 0:
            current_item = None
            current_nested = None
            match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$", stripped)
            if not match:
                continue
            key, raw_value = match.groups()
            if raw_value:
                data[key] = _parse_scalar(raw_value)
                current_list = None
            elif key in {"references", "reference_assets", "assets"}:
                current_list = []
                data[key] = current_list
                list_indent = indent
            else:
                data[key] = {}
                current_list = None
            continue
        if current_list is None or indent <= list_indent:
            continue
        if stripped.startswith("-"):
            current_item = {}
            current_nested = None
            current_list.append(current_item)
            remainder = stripped[1:].strip()
            if remainder:
                match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$", remainder)
                if match:
                    current_item[match.group(1)] = _parse_scalar(match.group(2))
        elif current_item is not None:
            match = re.match(r"([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$", stripped)
            if match:
                key, raw_value = match.groups()
                if current_nested is not None and indent > nested_indent:
                    current_nested[key] = _parse_scalar(raw_value)
                elif not raw_value and key == "audio_track_binding":
                    current_nested = {}
                    current_item[key] = current_nested
                    nested_indent = indent
                else:
                    current_nested = None
                    current_item[key] = _parse_scalar(raw_value)
    return data


def _load_handoff(path: Path) -> tuple[dict[str, Any], bool]:
    text = _read_utf8(path)
    try:
        value = json.loads(text)
        if not isinstance(value, dict):
            raise ValueError("handoff root must be an object")
        return value, False
    except json.JSONDecodeError:
        pass

    try:
        import yaml  # type: ignore

        value = yaml.safe_load(text)
        if not isinstance(value, dict):
            raise ValueError("handoff root must be a mapping")
        return value, False
    except ImportError:
        return _fallback_yaml(text), True


def _walk(value: Any) -> Iterable[Any]:
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _deep_first(mapping: dict[str, Any], keys: set[str]) -> Any:
    for value in _walk(mapping):
        if isinstance(value, dict):
            for key, child in value.items():
                if str(key).lower() in keys and child not in (None, ""):
                    return child
    return None


def _canonical_label(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    match = re.fullmatch(
        r"\s*<?\s*(Subject|Picture|Video|Audio)\s+([1-9][0-9]*)\s*>?\s*",
        value,
        re.I,
    )
    if not match:
        return None
    kind = match.group(1).capitalize()
    return f"<{kind} {int(match.group(2))}>"


def _handoff_anchor(handoff: dict[str, Any], position: str) -> str | None:
    for container_key in ("frame_anchors", "keyframe_anchors"):
        container = handoff.get(container_key)
        if not isinstance(container, dict):
            continue
        node = container.get(position)
        if isinstance(node, dict):
            for key in ("reference_label", "h3_label", "label"):
                label = _canonical_label(node.get(key))
                if label:
                    return label
        else:
            label = _canonical_label(node)
            if label:
                return label

    direct_keys = (
        {"first_frame_anchor", "first_anchor", "start_frame_anchor"}
        if position == "first"
        else {"last_frame_anchor", "last_anchor", "end_frame_anchor"}
    )
    direct = _canonical_label(_deep_first(handoff, direct_keys))
    if direct:
        return direct

    raw_text = handoff.get("_raw_text")
    if isinstance(raw_text, str):
        match = re.search(
            rf"(?ms)^frame_anchors\s*:\s*$.*?^\s{{2}}{position}\s*:\s*$"
            rf"(?P<body>(?:\n(?:\s{{4,}}.*|\s*))*)",
            raw_text,
        )
        if match:
            label_match = re.search(
                r"(?m)^\s{4,}(?:reference_label|h3_label|label)\s*:\s*(.+?)\s*$",
                match.group("body"),
            )
            if label_match:
                return _canonical_label(_parse_scalar(label_match.group(1)))
    return None


ROLE_ALIASES = {
    "first": "first_frame",
    "first_frame_anchor": "first_frame",
    "opening_frame": "first_frame",
    "start_frame": "first_frame",
    "首帧": "first_frame",
    "尾帧": "last_frame",
    "last_frame_anchor": "last_frame",
    "ending_frame": "last_frame",
    "end_frame": "last_frame",
    "character": "character_identity",
    "identity": "subject_identity",
    "角色身份": "character_identity",
    "人物身份": "character_identity",
    "场景": "scene_identity",
    "服装": "costume_identity",
    "风格": "style_reference",
    "动作": "motion_reference",
    "运镜": "camera_reference",
    "声音": "audio_reference",
    "配音": "voice_reference",
    "音乐": "music_reference",
    "源视频": "video_source",
}


def _canonical_role(value: Any) -> str:
    role = str(value).strip().lower()
    role = re.sub(r"[\s\-/]+", "_", role)
    return ROLE_ALIASES.get(role, role)


def _reference_entries(handoff: dict[str, Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    label_keys = ("h3_label", "reference_label", "label")
    role_keys = ("roles", "role", "reference_role", "asset_role", "purposes", "purpose")
    for value in _walk(handoff):
        if not isinstance(value, dict):
            continue
        raw_label = next((value[key] for key in label_keys if key in value), None)
        label = _canonical_label(raw_label)
        raw_roles = next((value[key] for key in role_keys if key in value), None)
        if label is None or raw_roles is None:
            continue
        roles_source = raw_roles if isinstance(raw_roles, list) else [raw_roles]
        roles = sorted({_canonical_role(role) for role in roles_source if str(role).strip()})
        media_type = value.get("media_type", value.get("type", value.get("asset_type")))
        entries.append(
            {
                "label": label,
                "roles": roles,
                "media_type": str(media_type).strip().lower() if media_type is not None else None,
                "asset_id": value.get("asset_id", value.get("id")),
                "asset_name_zh": value.get("asset_name_zh"),
                "asset_version": value.get("asset_version"),
                "upload_scope": value.get("upload_scope"),
                "upload_group_id": value.get("upload_group_id"),
                "upload_order": value.get("upload_order"),
                "source_asset_id": value.get("source_asset_id"),
                "audio_track_binding": value.get("audio_track_binding"),
            }
        )
    return entries


def _role_is(role: str, *parts: str) -> bool:
    return any(part in role for part in parts)


def _explicit_reference_assets(handoff: dict[str, Any]) -> list[Any] | None:
    """Return the auditable Ref2VA asset list, if the handoff declares one."""

    value = _deep_first(handoff, {"reference_assets"})
    return value if isinstance(value, list) else None


MODEL_REFERENCE_FIELDS = ("content", "provides", "preserve", "excludes")
AUDIT_KEY_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?:asset_id|asset_name_zh|asset_version|asset_status|"
    r"source_asset_id|source_file|sha256|upload_scope|upload_group_id|upload_order|"
    r"scope_order|group_local_order|ui_slot_name|definition_owner|rights_status|"
    r"audio_track_binding)(?![A-Za-z0-9_])"
)
HEX_SHA256_RE = re.compile(r"(?i)(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
WINDOWS_PATH_RE = re.compile(
    r"(?i)(?:\b[A-Z]:[\\/][^\s\"'<>|\r\n]+|\\\\[^\s\\/]+[\\/][^\s\"'<>|\r\n]+|"
    r"\bfile:///?[^\s\"'<>|\r\n]+)"
)
MEDIA_FILENAME_RE = re.compile(
    r"(?i)(?<![\w.])[^\s\\/\"'<>|:]+\."
    r"(?:png|jpe?g|webp|gif|bmp|tiff?|exr|mp4|mov|mkv|avi|webm|m4v|mp3|wav|flac|aac|m4a|ogg)"
    r"(?![A-Za-z0-9])"
)
GENERIC_MODEL_REFERENCE_RE = re.compile(
    r"^(?:这个|该|本|上传的?)?(?:参考)?(?:素材|文件|图片|图像|照片|视频|音频|声音|资源)"
    r"(?:[一二三四五六七八九十0-9]+)?(?:内容|参考|说明|如图|见图)?$"
)


def _normalize_semantic_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(
        character
        for character in normalized
        if character.isalnum() or "\u3400" <= character <= "\u9fff"
    )


def _is_substantive_model_reference(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    normalized = _normalize_semantic_text(value)
    if len(normalized) < 4:
        return False
    compact = re.sub(r"[\s，。；：、,.!！?？:;()（）【】\[\]<>《》\"'“”‘’_-]+", "", value)
    return GENERIC_MODEL_REFERENCE_RE.fullmatch(compact) is None


def _model_reference_zh(raw: dict[str, Any]) -> dict[str, str] | None:
    value = raw.get("model_reference_zh")
    if not isinstance(value, dict):
        return None
    result: dict[str, str] = {}
    for field in (*MODEL_REFERENCE_FIELDS, "source_layer"):
        field_value = value.get(field)
        result[field] = field_value.strip() if isinstance(field_value, str) else ""
    return result


def _definition_units(text: str) -> list[str]:
    """Split one definitions block into label-led semantic units.

    One Subject unit may legitimately bind several Picture/Video/Audio inputs.
    Continuation lines remain with the preceding label-led unit.
    """

    units: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^<(?:Subject|Picture|Video|Audio)\s+[1-9][0-9]*>", stripped):
            if current:
                units.append(current)
            current = [stripped]
        elif current and stripped:
            current.append(stripped)
    if current:
        units.append(current)
    return ["\n".join(unit) for unit in units]


def _definition_units_for_label(text: str, label: str) -> list[str]:
    return [unit for unit in _definition_units(text) if label in unit]


def _leading_subject_labels(text: str) -> list[str]:
    return re.findall(r"(?m)^\s*(<Subject\s+[1-9][0-9]*>)(?=\s)", text)


def _definition_has_model_reference(
    text: str, label: str, model_reference: dict[str, str]
) -> bool:
    expected = [
        _normalize_semantic_text(model_reference[field])
        for field in MODEL_REFERENCE_FIELDS
    ]
    if not all(expected):
        return False
    for unit in _definition_units_for_label(text, label):
        normalized_unit = _normalize_semantic_text(unit)
        if all(segment in normalized_unit for segment in expected):
            return True
    return False


def _extract_definition_region(text: str) -> str:
    declarations = _protocol_declarations(text)
    fields = [field for field, _, _ in declarations]
    if fields and fields[0] == "subject_definitions":
        return _extract_sections(text, declarations).get("subject_definitions", "")

    marker = re.search(r"(?im)^\s*(?:【参考资产定义】|subject_definitions\s*:)[ \t]*$", text)
    if marker is None:
        return ""
    remainder = text[marker.end() :]
    end = re.search(
        r"(?im)^\s*(?:summary\s*:|【任务摘要】|【保留与允许变化】|【详细画面与时间线】|"
        r"【整体声场】|【非画内音乐】)",
        remainder,
    )
    return remainder[: end.start()] if end else remainder


def _validate_model_prompt_metadata_isolation(
    text: str,
    handoff: dict[str, Any] | None,
    errors: list[dict[str, Any]],
    *,
    profile: str,
) -> dict[str, Any]:
    """Block audit identifiers, paths, hashes, and filenames from H3 payloads."""

    leak_kinds: set[str] = set()
    if AUDIT_KEY_RE.search(text):
        leak_kinds.add("audit_key")
    if HEX_SHA256_RE.search(text):
        leak_kinds.add("sha256")
    if WINDOWS_PATH_RE.search(text):
        leak_kinds.add("filesystem_path")
    if MEDIA_FILENAME_RE.search(text):
        leak_kinds.add("media_filename")

    assets = _explicit_reference_assets(handoff) if handoff is not None else None
    for index, raw in enumerate(assets or []):
        if not isinstance(raw, dict):
            continue
        for key, kind in (
            ("asset_id", "asset_id"),
            ("asset_name_zh", "asset_name_zh"),
            ("asset_version", "asset_version"),
            ("sha256", "sha256"),
        ):
            value = raw.get(key)
            if isinstance(value, str) and value.strip() and value.strip() in text:
                leak_kinds.add(kind)
        source_file = raw.get("source_file")
        if isinstance(source_file, str) and source_file.strip():
            source = source_file.strip()
            basename = re.split(r"[\\/]", source)[-1]
            if source in text or (basename and basename.casefold() in text.casefold()):
                leak_kinds.add("source_file")

    for kind in sorted(leak_kinds):
        _issue(
            errors,
            "PROMPT_AUDIT_METADATA_LEAK",
            "The H3 model prompt contains audit-only metadata, a filesystem path, hash, or media filename; keep it only in the handoff/audit layer.",
            profile=profile,
            leak_kind=kind,
        )
    return {"status": "PASS" if not leak_kinds else "BLOCKED", "leak_kinds": sorted(leak_kinds)}


def _validate_ref2va_split_composition(
    public_prompt: str,
    shot_group_prompt: str,
    handoff: dict[str, Any] | None,
    errors: list[dict[str, Any]],
    *,
    profile: str,
) -> tuple[str, set[str], dict[str, Any]]:
    """Validate and assemble one shared Ref2VA prefix plus one shot/group suffix.

    Asset counts and media types are read from the handoff.  No screenshot or UI
    capacity is encoded here.  A public prefix is optional at the CLI level; when
    it is supplied it owns the only ``subject_definitions`` declaration, while
    the shot/group block owns the remaining five official sections.
    """

    public_prompt = public_prompt.lstrip("\ufeff").strip()
    shot_group_prompt = shot_group_prompt.lstrip("\ufeff").strip()
    public_declarations = _protocol_declarations(public_prompt)
    group_declarations = _protocol_declarations(shot_group_prompt)
    public_fields = [field for field, _, _ in public_declarations]
    group_fields = [field for field, _, _ in group_declarations]

    if not public_prompt:
        _issue(
            errors,
            "SPLIT_PUBLIC_PROMPT_EMPTY",
            "A split composition must not provide an empty public prompt; omit it and validate a standalone full prompt instead.",
            profile=profile,
        )
    if public_fields != ["subject_definitions"]:
        _issue(
            errors,
            "SPLIT_PUBLIC_FIELDS_INVALID",
            "The public Ref2VA block must contain only one subject_definitions section.",
            profile=profile,
            observed=public_fields,
        )
    elif public_prompt[: public_declarations[0][1]].strip():
        _issue(
            errors,
            "SPLIT_PUBLIC_CONTENT_BEFORE_FIELD",
            "The public Ref2VA block cannot contain content before subject_definitions.",
            profile=profile,
        )

    expected_group_fields = list(REF_FIELDS[1:])
    if group_fields != expected_group_fields:
        _issue(
            errors,
            "SPLIT_GROUP_FIELDS_INVALID",
            "The shot/group Ref2VA block must omit subject_definitions and contain the remaining five sections in official order.",
            profile=profile,
            observed=group_fields,
            expected=expected_group_fields,
        )

    group_preamble_end = group_declarations[0][1] if group_declarations else len(shot_group_prompt)
    group_definition_preamble = shot_group_prompt[:group_preamble_end].strip()
    public_definition_labels = set(_labels(public_prompt))
    public_subject_labels = _leading_subject_labels(public_prompt)
    group_subject_labels = _leading_subject_labels(group_definition_preamble)

    duplicated_subjects = sorted(
        {
            label
            for labels in (public_subject_labels, group_subject_labels)
            for label in labels
            if labels.count(label) > 1
        },
        key=_label_sort_key,
    )
    if duplicated_subjects:
        _issue(
            errors,
            "SPLIT_SUBJECT_DEFINITION_DUPLICATED",
            "Each Subject label must be defined only once within its owning block.",
            profile=profile,
            labels=duplicated_subjects,
        )
    cross_block_subjects = sorted(
        set(public_subject_labels) & set(group_subject_labels), key=_label_sort_key
    )
    if cross_block_subjects:
        _issue(
            errors,
            "SPLIT_SUBJECT_REDEFINED_ACROSS_BLOCKS",
            "A GROUP block must not redefine a Subject already owned by the PUBLIC prefix.",
            profile=profile,
            labels=cross_block_subjects,
        )

    if handoff is not None:
        binding = handoff.get("reference_binding")
        composition_mode = binding.get("composition_mode") if isinstance(binding, dict) else None
        if composition_mode != "PUBLIC_PREFIX_PLUS_SHOT_GROUP":
            _issue(
                errors,
                "HANDOFF_COMPOSITION_MODE_CONFLICT",
                "A supplied public prefix requires PUBLIC_PREFIX_PLUS_SHOT_GROUP composition mode.",
                profile=profile,
                observed=composition_mode,
            )

    ownership_facts: list[dict[str, Any]] = []
    assets = _explicit_reference_assets(handoff) if handoff is not None else None
    for index, raw in enumerate(assets or []):
        if not isinstance(raw, dict):
            continue
        label = _canonical_label(
            next(
                (raw[key] for key in ("h3_label", "reference_label", "label") if key in raw),
                None,
            )
        )
        scope = raw.get("upload_scope")
        if not all(isinstance(value, str) and value for value in (label, scope)):
            continue
        public_present = bool(_definition_units_for_label(public_prompt, label))
        group_present = bool(_definition_units_for_label(group_definition_preamble, label))
        model_reference = _model_reference_zh(raw)
        semantic_match = None
        if profile == "h3_generation_prompt_zh" and model_reference is not None:
            owner_text = public_prompt if scope == "PUBLIC" else group_definition_preamble
            semantic_match = _definition_has_model_reference(owner_text, label, model_reference)
        ownership_facts.append(
            {
                "index": index,
                "h3_label": label,
                "scope": scope,
                "public_definition_present": public_present,
                "group_definition_present": group_present,
                "model_reference_zh_matched": semantic_match,
            }
        )
        if scope == "PUBLIC":
            if not public_present:
                _issue(
                    errors,
                    "SPLIT_PUBLIC_ASSET_DEFINITION_MISSING",
                    "Each PUBLIC asset label must appear in a definition unit in the public block.",
                    profile=profile,
                    index=index,
                    label=label,
                )
            if group_present:
                _issue(
                    errors,
                    "SPLIT_PUBLIC_ASSET_REDEFINED_IN_GROUP",
                    "A shot/group definition preamble must not redefine a PUBLIC asset label.",
                    profile=profile,
                    index=index,
                    label=label,
                )
        elif scope == "GROUP":
            if public_present:
                _issue(
                    errors,
                    "SPLIT_GROUP_ASSET_DEFINED_IN_PUBLIC",
                    "A GROUP asset must not be defined in the shared public block.",
                    profile=profile,
                    index=index,
                    label=label,
                )
            if not group_present:
                _issue(
                    errors,
                    "SPLIT_GROUP_ASSET_DEFINITION_MISSING",
                    "Each current GROUP asset label must appear before summary in its own group block.",
                    profile=profile,
                    index=index,
                    label=label,
                )
        if profile == "h3_generation_prompt_zh" and model_reference is not None and semantic_match is False:
            _issue(
                errors,
                "ZH_MODEL_REFERENCE_SEMANTICS_MISSING",
                "The Chinese definition must bind the asset label to content, provides, preserve, and excludes.",
                profile=profile,
                index=index,
                label=label,
            )

    subject_bindings = handoff.get("subject_bindings") if handoff is not None else None
    active_subject_bindings = [
        item
        for item in (subject_bindings if isinstance(subject_bindings, list) else [])
        if isinstance(item, dict)
        and any(item.get(key) not in (None, "") for key in ("subject_label", "subject_order", "target_id"))
    ]
    binding_orders: list[int] = []
    binding_labels: list[str] = []
    for index, binding in enumerate(active_subject_bindings):
        label = _canonical_label(binding.get("subject_label"))
        order = binding.get("subject_order")
        scope = binding.get("definition_scope")
        owner = binding.get("definition_owner")
        if label is None or not label.startswith("<Subject "):
            _issue(
                errors,
                "HANDOFF_SUBJECT_BINDING_INVALID",
                "Each active subject_binding requires a canonical <Subject N> label.",
                profile=profile,
                index=index,
            )
            continue
        binding_labels.append(label)
        match = LABEL_RE.fullmatch(label)
        expected_order = int(match.group(2)) if match else None
        if type(order) is not int or order != expected_order:
            _issue(
                errors,
                "HANDOFF_SUBJECT_ORDER_CONFLICT",
                "subject_order must equal the globally unique number in subject_label.",
                profile=profile,
                index=index,
                label=label,
            )
        else:
            binding_orders.append(order)
        expected_owner = "PUBLIC_PREFIX" if scope == "PUBLIC" else "SHOT_GROUP" if scope == "GROUP" else None
        if expected_owner is None or owner != expected_owner:
            _issue(
                errors,
                "HANDOFF_SUBJECT_DEFINITION_OWNER_CONFLICT",
                "Subject scope/owner must be PUBLIC/PUBLIC_PREFIX or GROUP/SHOT_GROUP.",
                profile=profile,
                index=index,
                label=label,
            )
        public_present = label in public_subject_labels
        group_present = label in group_subject_labels
        if scope == "PUBLIC" and (not public_present or group_present):
            _issue(
                errors,
                "HANDOFF_PUBLIC_SUBJECT_BINDING_MISMATCH",
                "A PUBLIC subject_binding must be defined only in the PUBLIC prefix.",
                profile=profile,
                index=index,
                label=label,
            )
        if scope == "GROUP" and (public_present or not group_present):
            _issue(
                errors,
                "HANDOFF_GROUP_SUBJECT_BINDING_MISMATCH",
                "A GROUP subject_binding must be defined only in the group preamble.",
                profile=profile,
                index=index,
                label=label,
            )

    if profile == "official_structured_en" and active_subject_bindings:
        if len(binding_labels) != len(set(binding_labels)) or len(binding_orders) != len(set(binding_orders)):
            _issue(
                errors,
                "HANDOFF_SUBJECT_BINDING_DUPLICATED",
                "Subject labels and orders must be globally unique across PUBLIC and GROUP.",
            )
        if sorted(binding_orders) != list(range(1, len(binding_orders) + 1)):
            _issue(
                errors,
                "HANDOFF_SUBJECT_ORDER_SEQUENCE_INVALID",
                "Active subject_order values must form one global contiguous 1..N sequence.",
                observed=sorted(binding_orders),
            )

    assembled = public_prompt.rstrip() + "\n" + shot_group_prompt.lstrip()
    return (
        assembled,
        public_definition_labels,
        {
            "mode": "PUBLIC_PREFIX_PLUS_SHOT_GROUP",
            "profile": profile,
            "public_fields": public_fields,
            "shot_group_fields": group_fields,
            "public_definition_labels": sorted(public_definition_labels, key=_label_sort_key),
            "public_subject_labels": sorted(set(public_subject_labels), key=_label_sort_key),
            "group_subject_labels": sorted(set(group_subject_labels), key=_label_sort_key),
            "asset_definition_ownership": ownership_facts,
        },
    )


def _validate_named_reference_assets(
    assets: list[Any],
    prompt: str,
    ref_facts: dict[str, Any] | None,
    reference_binding: dict[str, Any] | None,
    errors: list[dict[str, Any]],
    *,
    strict_model_reference: bool,
) -> dict[str, Any]:
    """Validate stable asset identity and per-call H3 slot bindings.

    `upload_order` is scoped to one H3 call and one media type.  No workflow
    quantity limit is encoded here.
    """

    declarations = _protocol_declarations(prompt)
    subject_definitions = _extract_sections(prompt, declarations).get(
        "subject_definitions", ""
    )
    validated: list[dict[str, Any]] = []
    assets_by_id: dict[str, dict[str, Any]] = {}
    slots_seen: dict[tuple[str, int], int] = {}
    labels_seen: dict[tuple[str, str], int] = {}
    public_asset_counts: dict[str, int] = {}
    binding_group_id = ""
    composition_mode = ""
    orders_by_scope: dict[str, dict[str, list[int]]] = {
        media_type: {"PUBLIC": [], "GROUP": []}
        for media_type in MEDIA_LABEL_KINDS
    }

    if reference_binding is not None:
        counts_raw = reference_binding.get("public_asset_counts")
        if not isinstance(counts_raw, dict):
            _issue(
                errors,
                "HANDOFF_PUBLIC_ASSET_COUNTS_INVALID",
                "reference_binding.public_asset_counts must map image, video, and audio to non-negative integers.",
            )
        else:
            for media_type in MEDIA_LABEL_KINDS:
                count = counts_raw.get(media_type)
                if type(count) is not int or count < 0:
                    _issue(
                        errors,
                        "HANDOFF_PUBLIC_ASSET_COUNT_INVALID",
                        "Each public asset count must be a non-negative integer.",
                        media_type=media_type,
                        observed=count,
                    )
                else:
                    public_asset_counts[media_type] = count

        binding_group_raw = reference_binding.get("upload_group_id")
        binding_group_id = (
            binding_group_raw.strip()
            if isinstance(binding_group_raw, str)
            else ""
        )
        composition_mode_raw = reference_binding.get("composition_mode")
        composition_mode = (
            composition_mode_raw.strip()
            if isinstance(composition_mode_raw, str)
            else ""
        )

    for index, raw in enumerate(assets):
        if not isinstance(raw, dict):
            _issue(
                errors,
                "HANDOFF_REFERENCE_ASSET_INVALID",
                "Each reference_assets entry must be a mapping.",
                index=index,
            )
            continue

        asset_id_raw = raw.get("asset_id", raw.get("id"))
        asset_id = asset_id_raw.strip() if isinstance(asset_id_raw, str) else ""
        if not asset_id:
            _issue(
                errors,
                "HANDOFF_ASSET_ID_INVALID",
                "Each Ref2VA reference asset needs a non-empty stable asset_id.",
                index=index,
            )
        elif asset_id in assets_by_id:
            _issue(
                errors,
                "HANDOFF_ASSET_ID_DUPLICATED",
                "Stable asset_id values must be unique within a handoff.",
                index=index,
                asset_id=asset_id,
            )

        name_raw = raw.get("asset_name_zh")
        asset_name_zh = name_raw.strip() if isinstance(name_raw, str) else ""
        if (
            not asset_name_zh
            or not re.search(r"[\u3400-\u9fff]", asset_name_zh)
            or GENERIC_ASSET_NAME_RE.fullmatch(asset_name_zh)
        ):
            _issue(
                errors,
                "HANDOFF_ASSET_NAME_ZH_INVALID",
                "asset_name_zh must be a descriptive Chinese name, not a generic slot name such as 图片1/图1/视频1/音频1.",
                index=index,
                asset_name_zh=name_raw,
            )

        version_raw = raw.get("asset_version")
        asset_version = version_raw.strip() if isinstance(version_raw, str) else ""
        if ASSET_VERSION_RE.fullmatch(asset_version) is None:
            _issue(
                errors,
                "HANDOFF_ASSET_VERSION_INVALID",
                "asset_version must use the auditable vNNN form.",
                index=index,
                asset_version=version_raw,
            )

        model_reference = _model_reference_zh(raw)
        if model_reference is None:
            if strict_model_reference:
                _issue(
                    errors,
                    "HANDOFF_MODEL_REFERENCE_ZH_INVALID",
                    "Each v2.5 reference asset requires a model_reference_zh mapping with content, provides, preserve, excludes, and source_layer.",
                    index=index,
                )
        else:
            for field in MODEL_REFERENCE_FIELDS:
                if not _is_substantive_model_reference(model_reference.get(field)):
                    _issue(
                        errors,
                        "HANDOFF_MODEL_REFERENCE_ZH_INVALID",
                        "Each model_reference_zh semantic field must be non-empty and substantive.",
                        index=index,
                        field=field,
                    )
            if (
                strict_model_reference
                and raw.get("asset_status") == "LOCKED"
                and model_reference.get("source_layer") != "OBSERVED RESULT"
            ):
                _issue(
                    errors,
                    "HANDOFF_MODEL_REFERENCE_SOURCE_LAYER_INVALID",
                    "A LOCKED v2.5 reference asset must derive model-facing semantics from OBSERVED RESULT.",
                    index=index,
                )

        media_raw = raw.get("media_type", raw.get("type", raw.get("asset_type")))
        media_type = media_raw.strip() if isinstance(media_raw, str) else ""
        if media_type not in MEDIA_LABEL_KINDS:
            _issue(
                errors,
                "HANDOFF_ASSET_MEDIA_TYPE_INVALID",
                "media_type must be exactly image, video, or audio.",
                index=index,
                media_type=media_raw,
            )

        scope_raw = raw.get("upload_scope")
        upload_scope = scope_raw.strip() if isinstance(scope_raw, str) else ""
        if upload_scope not in {"PUBLIC", "GROUP"}:
            _issue(
                errors,
                "HANDOFF_UPLOAD_SCOPE_INVALID",
                "upload_scope must be PUBLIC or GROUP.",
                index=index,
                upload_scope=scope_raw,
            )
        group_raw = raw.get("upload_group_id")
        upload_group_id = group_raw.strip() if isinstance(group_raw, str) else ""
        if upload_scope == "GROUP" and not upload_group_id:
            _issue(
                errors,
                "HANDOFF_UPLOAD_GROUP_ID_REQUIRED",
                "GROUP-scoped assets require a non-empty upload_group_id.",
                index=index,
                asset_id=asset_id or None,
            )
        if upload_scope == "PUBLIC" and upload_group_id:
            _issue(
                errors,
                "HANDOFF_PUBLIC_ASSET_GROUP_FORBIDDEN",
                "PUBLIC assets must not carry an upload_group_id.",
                index=index,
                asset_id=asset_id or None,
                upload_group_id=upload_group_id,
            )
        if (
            upload_scope == "GROUP"
            and binding_group_id
            and upload_group_id
            and upload_group_id != binding_group_id
        ):
            _issue(
                errors,
                "HANDOFF_UPLOAD_GROUP_ID_CONFLICT",
                "GROUP asset upload_group_id must match reference_binding.upload_group_id.",
                index=index,
                asset_id=asset_id or None,
                observed=upload_group_id,
                expected=binding_group_id,
            )

        order_raw = raw.get("upload_order")
        upload_order = order_raw if type(order_raw) is int and order_raw > 0 else None
        if upload_order is None:
            _issue(
                errors,
                "HANDOFF_UPLOAD_ORDER_INVALID",
                "upload_order must be a positive integer within its media type for this H3 call.",
                index=index,
                upload_order=order_raw,
            )

        ui_slot_raw = raw.get("ui_slot_name")
        ui_slot_name = ui_slot_raw.strip() if isinstance(ui_slot_raw, str) else ""
        if media_type in MEDIA_UI_SLOT_PREFIXES and upload_order is not None:
            expected_ui_slot = f"{MEDIA_UI_SLOT_PREFIXES[media_type]}{upload_order}"
            if ui_slot_name and ui_slot_name != expected_ui_slot:
                _issue(
                    errors,
                    "HANDOFF_UI_SLOT_DERIVATION_CONFLICT",
                    "ui_slot_name must be derived exactly from media_type and final upload_order.",
                    index=index,
                    observed=ui_slot_name,
                    expected=expected_ui_slot,
                )
            if (
                composition_mode == "PUBLIC_PREFIX_PLUS_SHOT_GROUP"
                and not ui_slot_name
            ):
                _issue(
                    errors,
                    "HANDOFF_UI_SLOT_REQUIRED",
                    "Split public/group composition requires an explicit ui_slot_name for every reference asset.",
                    index=index,
                    expected=expected_ui_slot,
                )

        raw_roles = next(
            (
                raw[key]
                for key in ("roles", "role", "reference_role", "asset_role", "purposes", "purpose")
                if key in raw
            ),
            None,
        )
        roles_shape_valid = isinstance(raw_roles, str) or (
            isinstance(raw_roles, list)
            and all(isinstance(role, str) for role in raw_roles)
        )
        roles_source = raw_roles if isinstance(raw_roles, list) else [raw_roles]
        roles = [
            _canonical_role(role)
            for role in roles_source
            if isinstance(role, str) and role.strip()
        ]
        if not roles_shape_valid or not roles:
            _issue(
                errors,
                "HANDOFF_ASSET_ROLES_INVALID",
                "Each reference asset needs at least one explicit string role (or a list of string roles).",
                index=index,
                asset_id=asset_id or None,
            )

        raw_label = next(
            (raw[key] for key in ("h3_label", "reference_label", "label") if key in raw),
            None,
        )
        label = _canonical_label(raw_label)
        if label is None:
            _issue(
                errors,
                "HANDOFF_H3_LABEL_INVALID",
                "Each reference asset needs a valid h3_label; legacy reference_label/label aliases remain accepted.",
                index=index,
                label=raw_label,
            )

        expected_label = None
        if media_type in MEDIA_LABEL_KINDS and upload_order is not None:
            public_count = public_asset_counts.get(media_type)
            if public_count is not None:
                scope_matches_order = (
                    upload_scope == "PUBLIC" and upload_order <= public_count
                ) or (
                    upload_scope == "GROUP" and upload_order > public_count
                )
                if upload_scope in {"PUBLIC", "GROUP"} and not scope_matches_order:
                    _issue(
                        errors,
                        "HANDOFF_PUBLIC_GROUP_SLOT_CONFLICT",
                        "PUBLIC assets occupy the first slots of each media type; GROUP assets must continue after that media type's public count.",
                        index=index,
                        media_type=media_type,
                        upload_scope=upload_scope,
                        upload_order=upload_order,
                        public_asset_count=public_count,
                    )
            if composition_mode == "PUBLIC_PREFIX_PLUS_SHOT_GROUP":
                scope_order_raw = raw.get("scope_order")
                expected_scope_order = (
                    upload_order
                    if upload_scope == "PUBLIC"
                    else (
                        upload_order - public_count
                        if upload_scope == "GROUP" and public_count is not None
                        else None
                    )
                )
                if (
                    expected_scope_order is not None
                    and scope_order_raw != expected_scope_order
                ):
                    _issue(
                        errors,
                        "HANDOFF_SCOPE_ORDER_DERIVATION_CONFLICT",
                        "scope_order must be the 1-based order inside PUBLIC or the current GROUP for its media type.",
                        index=index,
                        observed=scope_order_raw,
                        expected=expected_scope_order,
                    )
                group_local_order_raw = raw.get("group_local_order")
                if (
                    upload_scope == "GROUP"
                    and group_local_order_raw is not None
                    and group_local_order_raw != expected_scope_order
                ):
                    _issue(
                        errors,
                        "HANDOFF_GROUP_LOCAL_ORDER_CONFLICT",
                        "group_local_order, when supplied, must equal the GROUP asset's per-media scope_order.",
                        index=index,
                        observed=group_local_order_raw,
                        expected=expected_scope_order,
                    )
                if upload_scope == "PUBLIC" and group_local_order_raw not in (None, ""):
                    _issue(
                        errors,
                        "HANDOFF_PUBLIC_GROUP_LOCAL_ORDER_FORBIDDEN",
                        "PUBLIC assets must not declare a group_local_order.",
                        index=index,
                        observed=group_local_order_raw,
                    )
                definition_owner_raw = raw.get("definition_owner")
                expected_owner = (
                    "PUBLIC_PREFIX" if upload_scope == "PUBLIC" else "SHOT_GROUP"
                )
                if definition_owner_raw != expected_owner:
                    _issue(
                        errors,
                        "HANDOFF_DEFINITION_OWNER_CONFLICT",
                        "definition_owner must be PUBLIC_PREFIX for PUBLIC assets and SHOT_GROUP for GROUP assets.",
                        index=index,
                        observed=definition_owner_raw,
                        expected=expected_owner,
                    )
            expected_label = f"<{MEDIA_LABEL_KINDS[media_type]} {upload_order}>"
            if label != expected_label:
                _issue(
                    errors,
                    "HANDOFF_H3_LABEL_DERIVATION_CONFLICT",
                    "h3_label must be derived exactly from media_type and upload_order for this H3 call.",
                    index=index,
                    observed=label or raw_label,
                    expected=expected_label,
                )
            if "h3_label" in raw and raw.get("h3_label") != expected_label:
                _issue(
                    errors,
                    "HANDOFF_H3_LABEL_NOT_CANONICAL",
                    "The h3_label field must use the exact canonical '<Picture N>/<Video N>/<Audio N>' spelling.",
                    index=index,
                    observed=raw.get("h3_label"),
                    expected=expected_label,
                )

            slot_key = (media_type, upload_order)
            if slot_key in slots_seen:
                _issue(
                    errors,
                    "HANDOFF_UPLOAD_ORDER_DUPLICATED",
                    "upload_order must be unique within each media type for one H3 call.",
                    index=index,
                    media_type=media_type,
                    upload_order=upload_order,
                    first_index=slots_seen[slot_key],
                )
            else:
                slots_seen[slot_key] = index
            if upload_scope in {"PUBLIC", "GROUP"}:
                orders_by_scope[media_type][upload_scope].append(upload_order)

        if label is not None and media_type in MEDIA_LABEL_KINDS:
            label_key = (media_type, label)
            if label_key in labels_seen:
                _issue(
                    errors,
                    "HANDOFF_H3_LABEL_DUPLICATED",
                    "h3_label must be unique within each media type for one H3 call.",
                    index=index,
                    label=label,
                    first_index=labels_seen[label_key],
                )
            else:
                labels_seen[label_key] = index

        source_asset_id_raw = raw.get("source_asset_id")
        source_asset_id = (
            source_asset_id_raw.strip()
            if isinstance(source_asset_id_raw, str)
            else ""
        )
        if source_asset_id_raw not in (None, "") and not source_asset_id:
            _issue(
                errors,
                "HANDOFF_SOURCE_ASSET_ID_INVALID",
                "source_asset_id must be a non-empty string when declared.",
                index=index,
                source_asset_id=source_asset_id_raw,
            )
        item = {
            "index": index,
            "asset_id": asset_id,
            "asset_name_zh": asset_name_zh,
            "asset_version": asset_version,
            "media_type": media_type,
            "upload_scope": upload_scope,
            "upload_group_id": upload_group_id,
            "upload_order": upload_order,
            "ui_slot_name": ui_slot_name,
            "h3_label": label,
            "roles": roles,
            "source_asset_id": source_asset_id,
            "audio_track_binding": raw.get("audio_track_binding"),
            "model_reference_zh": model_reference,
        }
        validated.append(item)
        if asset_id and asset_id not in assets_by_id:
            assets_by_id[asset_id] = item

        if media_type == "video" and label is not None:
            visible_content_roles = [
                role
                for role in roles
                if _role_is(
                    role,
                    "motion",
                    "action",
                    "performance",
                    "expression",
                    "gesture",
                    "pose",
                    "effect",
                )
            ]
            if visible_content_roles:
                units = _definition_units_for_label(subject_definitions, label)
                subject_units = [
                    unit
                    for unit in units
                    if re.match(r"^<Subject\s+[1-9][0-9]*>", unit)
                ]
                standalone_video_units = [
                    unit for unit in units if unit.startswith(label)
                ]
                if not subject_units or standalone_video_units:
                    _issue(
                        errors,
                        "HANDOFF_VIDEO_VISIBLE_CONTENT_REQUIRES_SUBJECT",
                        "Visible action, performance, expression, pose, or effect from a reference video must be defined as a Subject that cites the Video label; the Video label cannot be the standalone visible-content definition.",
                        index=index,
                        label=label,
                    )

    if reference_binding is not None:
        for media_type in MEDIA_LABEL_KINDS:
            declared_public_count = public_asset_counts.get(media_type)
            if declared_public_count is None:
                continue
            public_orders = sorted(orders_by_scope[media_type]["PUBLIC"])
            group_orders = sorted(orders_by_scope[media_type]["GROUP"])
            expected_public_orders = list(range(1, declared_public_count + 1))
            if public_orders != expected_public_orders:
                _issue(
                    errors,
                    "HANDOFF_PUBLIC_SLOT_SEQUENCE_INVALID",
                    "PUBLIC assets must exactly occupy slots 1..public_count for each media type; the count comes from the actual locked public inventory.",
                    media_type=media_type,
                    observed=public_orders,
                    expected=expected_public_orders,
                )
            expected_group_orders = list(
                range(
                    declared_public_count + 1,
                    declared_public_count + len(group_orders) + 1,
                )
            )
            if group_orders != expected_group_orders:
                _issue(
                    errors,
                    "HANDOFF_GROUP_SLOT_SEQUENCE_INVALID",
                    "GROUP assets must occupy the next contiguous slots after the actual public count for each media type.",
                    media_type=media_type,
                    observed=group_orders,
                    expected=expected_group_orders,
                )

    mapped_labels = {
        item["h3_label"] for item in validated if item.get("h3_label") is not None
    }
    known_labels = set((ref_facts or {}).get("known_labels", []))
    unmapped = sorted(
        {
            label
            for label in known_labels
            if not label.startswith("<Subject ") and label not in mapped_labels
        },
        key=_label_sort_key,
    )
    if unmapped:
        _issue(
            errors,
            "HANDOFF_PROMPT_REFERENCE_ASSET_UNMAPPED",
            "Picture/Video/Audio labels in subject_definitions must map to explicit reference_assets; reference video sound cannot create an implicit Audio label.",
            labels=unmapped,
        )

    for video in (item for item in validated if item["media_type"] == "video"):
        binding = video.get("audio_track_binding")
        if binding in (None, ""):
            continue
        if not isinstance(binding, dict) or type(binding.get("enabled")) is not bool:
            _issue(
                errors,
                "HANDOFF_VIDEO_AUDIO_BINDING_INVALID",
                "audio_track_binding must contain an explicit boolean enabled value.",
                asset_id=video["asset_id"],
            )
            continue
        audio_asset_id_raw = binding.get("audio_asset_id")
        audio_asset_id = (
            audio_asset_id_raw.strip()
            if isinstance(audio_asset_id_raw, str)
            else ""
        )
        if not binding["enabled"]:
            if audio_asset_id:
                _issue(
                    errors,
                    "HANDOFF_VIDEO_AUDIO_BINDING_DISABLED_WITH_TARGET",
                    "A disabled video audio_track_binding cannot point to an Audio asset.",
                    asset_id=video["asset_id"],
                    audio_asset_id=audio_asset_id,
                )
            continue
        if not audio_asset_id:
            _issue(
                errors,
                "HANDOFF_VIDEO_AUDIO_ASSET_REQUIRED",
                "Enabled video audio_track_binding must point to an independent Audio reference asset.",
                asset_id=video["asset_id"],
            )
            continue
        audio_asset = assets_by_id.get(audio_asset_id)
        if audio_asset is None or audio_asset.get("media_type") != "audio":
            _issue(
                errors,
                "HANDOFF_VIDEO_AUDIO_ASSET_MISSING",
                "Enabled video audio_track_binding must resolve to an independent media_type=audio asset.",
                asset_id=video["asset_id"],
                audio_asset_id=audio_asset_id,
            )
        elif audio_asset.get("source_asset_id") != video["asset_id"]:
            _issue(
                errors,
                "HANDOFF_VIDEO_AUDIO_SOURCE_MISMATCH",
                "The bound Audio asset must point back to its source video with source_asset_id.",
                asset_id=video["asset_id"],
                audio_asset_id=audio_asset_id,
                observed_source_asset_id=audio_asset.get("source_asset_id"),
            )

    for audio in (item for item in validated if item["media_type"] == "audio"):
        source_asset_id = audio.get("source_asset_id")
        if not source_asset_id:
            continue
        source = assets_by_id.get(source_asset_id)
        if source is None or source.get("media_type") != "video":
            _issue(
                errors,
                "HANDOFF_AUDIO_SOURCE_ASSET_INVALID",
                "Audio source_asset_id must resolve to a Video reference asset when declared.",
                asset_id=audio["asset_id"],
                source_asset_id=source_asset_id,
            )
            continue
        binding = source.get("audio_track_binding")
        if (
            not isinstance(binding, dict)
            or binding.get("enabled") is not True
            or binding.get("audio_asset_id") != audio["asset_id"]
        ):
            _issue(
                errors,
                "HANDOFF_AUDIO_SOURCE_VIDEO_BINDING_REQUIRED",
                "Audio sourced from a Video asset is valid only when that video explicitly enables audio_track_binding and points to this independent Audio asset.",
                asset_id=audio["asset_id"],
                source_asset_id=source_asset_id,
            )

    return {
        "count": len(validated),
        "asset_ids": sorted(assets_by_id),
        "h3_labels": sorted(mapped_labels, key=_label_sort_key),
        "public_asset_counts": public_asset_counts,
        "upload_group_id": binding_group_id or None,
        "composition_mode": composition_mode or None,
        "slot_orders": orders_by_scope,
    }


def _validate_user_prompt_asset_pairs(
    user_prompt_zh: str,
    handoff: dict[str, Any],
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify Chinese model-facing semantic bindings without audit metadata."""

    assets = _explicit_reference_assets(handoff) or []
    matched: list[str] = []
    definition_region = _extract_definition_region(user_prompt_zh)
    if assets and not definition_region.strip():
        _issue(
            errors,
            "ZH_REFERENCE_DEFINITIONS_MISSING",
            "The Chinese H3 prompt must contain a model-facing reference-definition region when reference assets are used.",
        )
    for index, raw in enumerate(assets):
        if not isinstance(raw, dict):
            continue
        raw_label = next(
            (raw[key] for key in ("h3_label", "reference_label", "label") if key in raw),
            None,
        )
        label = _canonical_label(raw_label)
        if label is None:
            continue
        model_reference = _model_reference_zh(raw)
        if model_reference is None:
            continue
        if not _definition_has_model_reference(
            definition_region, label, model_reference
        ):
            _issue(
                errors,
                "ZH_MODEL_REFERENCE_SEMANTICS_MISSING",
                "The Chinese model-facing definition must bind the actual H3 label to all four approved semantic segments: content, provides, preserve, and excludes.",
                index=index,
                label=label,
            )
        else:
            matched.append(label)
    return {"count": len(matched), "h3_labels": sorted(set(matched), key=_label_sort_key)}


def _validate_handoff_asset_readiness(
    handoff: dict[str, Any], mode: str, errors: list[dict[str, Any]]
) -> dict[str, Any]:
    """Enforce the v2.4+ asset-production gate before prompt compilation."""

    binding = handoff.get("reference_binding")
    composition_mode = (
        binding.get("composition_mode") if isinstance(binding, dict) else None
    )
    schema_version = str(handoff.get("schema_version", "")).strip()
    strict = schema_version.startswith(("2.4", "2.5")) or composition_mode == "PUBLIC_PREFIX_PLUS_SHOT_GROUP"

    assets = _explicit_reference_assets(handoff)
    actual_assets = [
        item
        for item in (assets or [])
        if isinstance(item, dict)
        and any(item.get(key) not in (None, "") for key in ("asset_id", "h3_label", "source_file"))
    ]
    frame_anchors = handoff.get("frame_anchors")
    required_anchor_positions = {
        "I2VA": ("first",),
        "FL2VA": ("first", "last"),
        "L2VA": ("last",),
    }.get(mode, ())
    required_anchors: list[tuple[str, dict[str, Any]]] = []
    if isinstance(frame_anchors, dict):
        for position in required_anchor_positions:
            anchor = frame_anchors.get(position)
            if isinstance(anchor, dict):
                required_anchors.append((position, anchor))

    gate_required = bool(actual_assets or required_anchor_positions)
    planning_sources = handoff.get("planning_sources")
    gate_status = (
        planning_sources.get("asset_ready_gate_status")
        if isinstance(planning_sources, dict)
        else None
    )
    if strict and gate_required and gate_status != "READY":
        _issue(
            errors,
            "HANDOFF_ASSET_READY_GATE_NOT_READY",
            "A v2.4+ prompt with reference or keyframe assets requires planning_sources.asset_ready_gate_status to be READY.",
            observed=gate_status,
        )

    unlocked_assets: list[str] = []
    for index, asset in enumerate(actual_assets):
        status = asset.get("asset_status")
        if strict and status != "LOCKED":
            asset_id = asset.get("asset_id")
            unlocked_assets.append(str(asset_id or f"reference_assets[{index}]"))
            _issue(
                errors,
                "HANDOFF_REFERENCE_ASSET_NOT_LOCKED",
                "Every v2.4+ reference asset must be actually reviewed and LOCKED before H3 prompt compilation.",
                index=index,
                asset_id=asset_id,
                observed=status,
            )

    unlocked_anchors: list[str] = []
    if strict:
        for position in required_anchor_positions:
            anchor = frame_anchors.get(position) if isinstance(frame_anchors, dict) else None
            status = anchor.get("asset_status") if isinstance(anchor, dict) else None
            if status != "LOCKED":
                unlocked_anchors.append(position)
                _issue(
                    errors,
                    "HANDOFF_FRAME_ANCHOR_ASSET_NOT_LOCKED",
                    "Each required v2.4+ first/last-frame asset must be reviewed and LOCKED before compilation.",
                    position=position,
                    observed=status,
                )

    return {
        "strict_asset_gate_contract": strict,
        "gate_required": gate_required,
        "asset_ready_gate_status": gate_status,
        "reference_asset_count": len(actual_assets),
        "unlocked_reference_assets": unlocked_assets,
        "unlocked_required_anchors": unlocked_anchors,
    }


def _validate_handoff(
    handoff: dict[str, Any],
    mode: str,
    duration: Decimal,
    prompt: str,
    alignment: dict[str, Any],
    ref_facts: dict[str, Any] | None,
    errors: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    asset_readiness_facts = _validate_handoff_asset_readiness(handoff, mode, errors)
    handoff_mode_raw = _deep_first(handoff, {"mode", "h3_mode"})
    handoff_mode = _normalize_mode(handoff_mode_raw)
    if handoff_mode_raw is not None and handoff_mode is None:
        _issue(errors, "HANDOFF_MODE_INVALID", "Handoff mode is not a supported H3 mode.", observed=handoff_mode_raw)
    elif handoff_mode is not None and handoff_mode != mode:
        _issue(
            errors,
            "HANDOFF_MODE_CONFLICT",
            "Handoff mode conflicts with the prompt validation mode.",
            prompt_mode=mode,
            handoff_mode=handoff_mode,
        )

    handoff_duration_raw = _deep_first(
        handoff,
        {"effective_duration_seconds", "effective_duration", "duration_seconds", "duration"},
    )
    handoff_duration = _parse_duration(handoff_duration_raw)
    if handoff_duration_raw is not None and handoff_duration is None:
        _issue(errors, "HANDOFF_DURATION_INVALID", "Handoff effective duration is not numeric.")
    elif handoff_duration is not None and abs(handoff_duration - duration) > Decimal("0.0005"):
        _issue(
            errors,
            "HANDOFF_DURATION_CONFLICT",
            "Handoff effective duration conflicts with the validation duration.",
            prompt_duration_seconds=float(duration),
            handoff_duration_seconds=float(handoff_duration),
        )

    first_anchor = _handoff_anchor(handoff, "first")
    last_anchor = _handoff_anchor(handoff, "last")
    if first_anchor and alignment.get("first_anchor") and first_anchor != alignment["first_anchor"]:
        _issue(
            errors,
            "HANDOFF_FIRST_ANCHOR_CONFLICT",
            "Handoff first-frame anchor conflicts with the official alignment header.",
            prompt_anchor=alignment["first_anchor"],
            handoff_anchor=first_anchor,
        )
    if last_anchor and alignment.get("last_anchor") and last_anchor != alignment["last_anchor"]:
        _issue(
            errors,
            "HANDOFF_LAST_ANCHOR_CONFLICT",
            "Handoff last-frame anchor conflicts with the official alignment header.",
            prompt_anchor=alignment["last_anchor"],
            handoff_anchor=last_anchor,
        )

    entries = _reference_entries(handoff)
    named_reference_facts: dict[str, Any] | None = None
    declared_reference_assets = _deep_first(handoff, {"reference_assets"})
    declared_reference_binding = _deep_first(handoff, {"reference_binding"})
    reference_binding: dict[str, Any] | None = None
    if declared_reference_binding is not None:
        if isinstance(declared_reference_binding, dict):
            reference_binding = declared_reference_binding
        else:
            _issue(
                errors,
                "HANDOFF_REFERENCE_BINDING_INVALID",
                "reference_binding must be a mapping when provided.",
            )
    if mode == "Ref2VA" and declared_reference_assets is not None:
        assets = _explicit_reference_assets(handoff)
        if assets is None:
            _issue(
                errors,
                "HANDOFF_REFERENCE_ASSETS_INVALID",
                "reference_assets must be a list when provided for Ref2VA.",
            )
        else:
            schema_version = str(handoff.get("schema_version", "")).strip()
            named_reference_facts = _validate_named_reference_assets(
                assets,
                prompt,
                ref_facts,
                reference_binding,
                errors,
                strict_model_reference=schema_version.startswith("2.5"),
            )
    by_label: dict[str, dict[str, set[str]]] = {}
    first_role_labels: set[str] = set()
    last_role_labels: set[str] = set()
    for entry in entries:
        label = entry["label"]
        bucket = by_label.setdefault(label, {"roles": set(), "media_types": set()})
        bucket["roles"].update(entry["roles"])
        if entry["media_type"]:
            bucket["media_types"].add(entry["media_type"])
        for role in entry["roles"]:
            if role == "first_frame":
                first_role_labels.add(label)
            if role == "last_frame":
                last_role_labels.add(label)

    if len(first_role_labels) > 1:
        _issue(
            errors,
            "HANDOFF_MULTIPLE_FIRST_FRAME_ROLES",
            "More than one reference claims the exclusive first-frame role.",
            labels=sorted(first_role_labels),
        )
    if len(last_role_labels) > 1:
        _issue(
            errors,
            "HANDOFF_MULTIPLE_LAST_FRAME_ROLES",
            "More than one reference claims the exclusive last-frame role.",
            labels=sorted(last_role_labels),
        )
    if first_anchor and first_role_labels and first_anchor not in first_role_labels:
        _issue(
            errors,
            "HANDOFF_FIRST_FRAME_ROLE_CONFLICT",
            "The first-frame anchor and first-frame reference role name different labels.",
            anchor=first_anchor,
            role_labels=sorted(first_role_labels),
        )
    if last_anchor and last_role_labels and last_anchor not in last_role_labels:
        _issue(
            errors,
            "HANDOFF_LAST_FRAME_ROLE_CONFLICT",
            "The last-frame anchor and last-frame reference role name different labels.",
            anchor=last_anchor,
            role_labels=sorted(last_role_labels),
        )

    for label, data in sorted(by_label.items()):
        label_kind = LABEL_RE.fullmatch(label).group(1)  # type: ignore[union-attr]
        media_types = data["media_types"]
        if len(media_types) > 1:
            _issue(
                errors,
                "HANDOFF_REFERENCE_MEDIA_CONFLICT",
                "One H3 label is assigned multiple media types.",
                label=label,
                media_types=sorted(media_types),
            )
        if media_types:
            media = next(iter(media_types))
            expected_token = label_kind.lower()
            aliases = {
                "subject": {"subject", "character", "person", "object", "scene"},
                "picture": {"picture", "image", "still", "photo"},
                "video": {"video", "clip"},
                "audio": {"audio", "voice", "music", "sound"},
            }
            if not any(token in media for token in aliases[expected_token]):
                _issue(
                    errors,
                    "HANDOFF_LABEL_MEDIA_TYPE_CONFLICT",
                    "H3 label category conflicts with the handoff media type.",
                    label=label,
                    media_type=media,
                )

        for role in data["roles"]:
            if label_kind == "Audio" and _role_is(
                role, "frame", "character", "subject", "scene", "costume", "style", "camera", "motion", "video_source"
            ):
                _issue(
                    errors,
                    "HANDOFF_REFERENCE_ROLE_CONFLICT",
                    "An Audio label cannot carry a visual/frame/video role.",
                    label=label,
                    role=role,
                )
            elif label_kind == "Picture" and _role_is(
                role, "audio", "voice", "music", "dialogue", "video_source", "edit_source", "continuation_source", "motion_reference", "camera_reference"
            ):
                _issue(
                    errors,
                    "HANDOFF_REFERENCE_ROLE_CONFLICT",
                    "A Picture label cannot carry an audio, source-video, or motion role.",
                    label=label,
                    role=role,
                )
            elif label_kind == "Video" and _role_is(role, "first_frame", "last_frame", "audio", "voice", "music"):
                _issue(
                    errors,
                    "HANDOFF_REFERENCE_ROLE_CONFLICT",
                    "A Video label cannot replace a Picture frame anchor or an Audio label.",
                    label=label,
                    role=role,
                )
            elif label_kind == "Subject" and _role_is(
                role, "first_frame", "last_frame", "audio", "voice", "music", "video_source", "edit_source", "continuation_source"
            ):
                _issue(
                    errors,
                    "HANDOFF_REFERENCE_ROLE_CONFLICT",
                    "A Subject label cannot replace a frame, audio, or source-video label.",
                    label=label,
                    role=role,
                )

    if mode == "T2VA" and (first_anchor or last_anchor or first_role_labels or last_role_labels):
        _issue(errors, "HANDOFF_T2VA_KEYFRAME_CONFLICT", "T2VA handoff cannot declare frame anchors.")
    if mode == "I2VA" and last_anchor:
        _issue(errors, "HANDOFF_I2VA_LAST_FRAME_CONFLICT", "I2VA has no last-frame anchor.")
    if mode == "FL2VA" and (not first_anchor or not last_anchor):
        _issue(
            warnings,
            "HANDOFF_FL2VA_ANCHORS_INCOMPLETE",
            "FL2VA handoff should explicitly record both first- and last-frame anchors.",
        )
    if mode == "L2VA" and first_anchor:
        _issue(errors, "HANDOFF_L2VA_FIRST_FRAME_CONFLICT", "L2VA has no supplied first-frame anchor.")

    if mode != "Ref2VA":
        non_picture = sorted(label for label in by_label if not label.startswith("<Picture "))
        if non_picture:
            _issue(
                errors,
                "HANDOFF_BASE_MODE_REFERENCE_CONFLICT",
                "Base keyframe modes cannot carry Ref2VA Subject/Video/Audio labels.",
                labels=non_picture,
            )
    elif ref_facts is not None:
        known = set(ref_facts.get("known_labels", []))
        missing = sorted(set(by_label) - known, key=_label_sort_key)
        if missing:
            _issue(
                errors,
                "HANDOFF_REFERENCE_NOT_IN_PROMPT",
                "Handoff H3 labels must appear in Ref2VA subject_definitions.",
                labels=missing,
            )

    return {
        "mode": handoff_mode,
        "duration_seconds": float(handoff_duration) if handoff_duration is not None else None,
        "first_anchor": first_anchor,
        "last_anchor": last_anchor,
        "reference_entries": entries,
        "named_reference_assets": named_reference_facts,
        "asset_readiness": asset_readiness_facts,
    }


def validate_prompt(
    prompt: str,
    mode_value: Any,
    duration_value: Any,
    handoff: dict[str, Any] | None = None,
    handoff_fallback: bool = False,
    user_prompt_zh: str | None = None,
    allowed_prompt_parameters: Iterable[str] | None = None,
    public_prompt: str | None = None,
    public_user_prompt_zh: str | None = None,
) -> dict[str, Any]:
    prompt = prompt.lstrip("\ufeff")
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    mode = _normalize_mode(mode_value)
    duration = _parse_duration(duration_value)
    shared_context_labels: set[str] = set()
    composition_facts: dict[str, Any] | None = None
    user_composition_facts: dict[str, Any] | None = None

    if public_prompt is not None:
        if mode != "Ref2VA":
            _issue(
                errors,
                "SPLIT_COMPOSITION_MODE_INVALID",
                "A public-prefix plus shot/group composition is only valid for Ref2VA.",
                observed_mode=mode,
            )
        else:
            prompt, shared_context_labels, composition_facts = (
                _validate_ref2va_split_composition(
                    public_prompt,
                    prompt,
                    handoff,
                    errors,
                    profile="official_structured_en",
                )
            )

    if public_user_prompt_zh is not None:
        if user_prompt_zh is None:
            _issue(
                errors,
                "SPLIT_ZH_GROUP_PROMPT_MISSING",
                "--public-user-prompt-zh requires the current Chinese shot/group block in --user-prompt-zh.",
            )
        elif mode != "Ref2VA":
            _issue(
                errors,
                "SPLIT_ZH_COMPOSITION_MODE_INVALID",
                "A Chinese public-prefix plus shot/group composition is only valid for Ref2VA.",
                observed_mode=mode,
            )
        else:
            user_prompt_zh, _, user_composition_facts = (
                _validate_ref2va_split_composition(
                    public_user_prompt_zh,
                    user_prompt_zh,
                    handoff,
                    errors,
                    profile="h3_generation_prompt_zh",
                )
            )

    if mode is None:
        _issue(
            errors,
            "MODE_INVALID",
            "Mode must be one of T2VA, I2VA, FL2VA, L2VA, or Ref2VA.",
            observed=mode_value,
        )
    if duration is None:
        _issue(errors, "DURATION_INVALID", "Effective duration must be a finite number.", observed=duration_value)
    elif duration < Decimal(4) or duration > Decimal(15):
        _issue(
            errors,
            "DURATION_OUT_OF_RANGE",
            "Effective H3 duration must be between 4 and 15 seconds inclusive.",
            duration_seconds=float(duration),
        )

    if not prompt.strip():
        _issue(errors, "PROMPT_EMPTY", "Prompt is empty.")

    metadata_isolation: dict[str, Any] = {
        "official_structured_en": _validate_model_prompt_metadata_isolation(
            prompt,
            handoff,
            errors,
            profile="official_structured_en",
        )
    }
    if user_prompt_zh is not None or public_user_prompt_zh is not None:
        zh_payload = user_prompt_zh or public_user_prompt_zh or ""
        metadata_isolation["h3_generation_prompt_zh"] = (
            _validate_model_prompt_metadata_isolation(
                zh_payload,
                handoff,
                errors,
                profile="h3_generation_prompt_zh",
            )
        )

    facts: dict[str, Any] = {
        "mode": mode,
        "duration_seconds": float(duration) if duration is not None else None,
        "model_prompt_metadata_isolation": metadata_isolation,
    }
    if composition_facts is not None:
        facts["prompt_composition"] = composition_facts
    if user_composition_facts is not None:
        facts["user_prompt_composition"] = user_composition_facts
    if mode is None or duration is None or not prompt.strip():
        return {"status": "FAIL", "errors": errors, "warnings": warnings, "facts": facts}

    expected_fields = REF_FIELDS if mode == "Ref2VA" else BASE_FIELDS
    declarations, sections = _validate_fields(prompt, expected_fields, errors)
    facts["fields"] = [field for field, _, _ in declarations]

    main_field = "detailed_description" if mode == "Ref2VA" else "integrated_multimodal_description"
    main_body = sections.get(main_field, "")
    shot_facts = _validate_shots(main_body, duration, errors)
    facts["shots"] = shot_facts

    alignment = _validate_keyframe_alignment(
        prompt, mode, duration, shot_facts, main_body, errors
    )
    facts["keyframe_alignment"] = alignment
    facts["dialogue"] = _validate_dialogue(prompt, errors)

    ref_facts: dict[str, Any] | None = None
    if mode == "Ref2VA":
        if "How the reference pictures align with the target video" in prompt or re.search(
            r"For the target video, at\s+0\.00 seconds", prompt
        ):
            _issue(
                errors,
                "REF2VA_BASE_ALIGNMENT_HEADER_FORBIDDEN",
                "Ref2VA uses subject_definitions, not a base-mode alignment header.",
            )
        ref_facts = _validate_ref_labels(
            sections, errors, shared_context_labels=shared_context_labels
        )
        facts["references"] = ref_facts

    if handoff is not None:
        if handoff_fallback:
            _issue(
                warnings,
                "HANDOFF_YAML_FALLBACK",
                "PyYAML is unavailable; only top-level fields and simple reference lists were parsed.",
            )
        facts["handoff"] = _validate_handoff(
            handoff,
            mode,
            duration,
            prompt,
            alignment,
            ref_facts,
            errors,
            warnings,
        )
        if user_prompt_zh is not None:
            facts["user_prompt_asset_bindings"] = _validate_user_prompt_asset_pairs(
                user_prompt_zh.lstrip("\ufeff"), handoff, errors
            )

    structural_status = "PASS" if not errors else "FAIL"
    structural_error_count = len(errors)
    parameter_policy = _validate_prompt_generation_parameter_policy(
        prompt,
        user_prompt_zh,
        handoff,
        duration,
        allowed_prompt_parameters,
        errors,
    )
    facts["prompt_generation_parameter_policy"] = parameter_policy
    parameter_policy_error_count = len(errors) - structural_error_count
    facts["validation_layers"] = {
        "h3_structure": structural_status,
        "prompt_generation_parameter_authorization": parameter_policy["status"],
        "official_adapter_readiness": (
            "BLOCKED"
            if parameter_policy["status"] == "BLOCKED"
            else ("READY" if structural_status == "PASS" else "STRUCTURE_INVALID")
        ),
    }

    return {
        "status": "PASS" if not errors else "FAIL",
        "structural_status": structural_status,
        "prompt_parameter_authorization_status": parameter_policy["status"],
        "prompt_parameter_authorization_error_count": parameter_policy_error_count,
        "errors": errors,
        "warnings": warnings,
        "facts": facts,
        "scope": "prompt_structure_reference_semantics_metadata_isolation_and_parameter_authorization_only",
        "generation_or_media_quality_verified": False,
    }


def validate_ref2va_prompt_composition(
    public_prompt: str,
    shot_group_prompt: str,
    duration_value: Any,
    handoff: dict[str, Any] | None = None,
    *,
    public_user_prompt_zh: str | None = None,
    shot_group_prompt_zh: str | None = None,
    allowed_prompt_parameters: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Validate one dynamic public-prefix/current-group Ref2VA composition.

    This is a read-only structural interface.  It deliberately accepts any
    project-derived image, video, and audio counts represented by the handoff;
    it does not encode a screenshot layout or target-node capacity.
    """

    return validate_prompt(
        shot_group_prompt,
        "Ref2VA",
        duration_value,
        handoff,
        user_prompt_zh=shot_group_prompt_zh,
        allowed_prompt_parameters=allowed_prompt_parameters,
        public_prompt=public_prompt,
        public_user_prompt_zh=public_user_prompt_zh,
    )


def _self_test() -> tuple[bool, list[dict[str, Any]]]:
    named_multimedia_prompt = """subject_definitions:
<Subject 1> is the same woman shown in <Picture 1>, with an oval face, warm skin, dark almond eyes, shoulder-length black hair, and a navy commuting suit; use it for identity and current wardrobe, preserve face, hair, body proportions, suit silhouette and material, and do not use its neutral studio background or reference-board layout as the scene.
<Subject 2> is the measured right-arm toast shown in <Video 1>, moving from waist height to chest height; use only the hand path and restrained tempo, preserve the natural elbow and wrist articulation, and do not copy its performer identity, wardrobe, setting, framing, or source frames.
<Audio 1> is a recording containing a restrained jazz trio with brushed drums, upright bass and sparse piano; use only instrumentation, pulse and subdued energy, preserve the measured musical character, and do not copy the recording signal, melody, vocals, noise, or duration.

summary:
[reference generation + audio reference] The target video preserves <Subject 1>, transfers the measured toast attributes from <Subject 2>, and references <Audio 1>.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - identity and wardrobe remain locked to <Picture 1>.
<Subject 2> (toast attributes in [Shot 1]): partially_preserved - the arm path and timing are transferred without copying source frames or source identity.
<Audio 1>: reference - instrumentation and tempo are referenced without copying the signal.

detailed_description:
The target video uses a restrained hotel-bar style.
[Shot 1] <Subject 1> stands at the bar in the identity and wardrobe of <Picture 1>, then receives the arm path and restrained timing attributes from <Subject 2> while keeping her own identity and wardrobe; <Audio 1> guides the subdued audience-only score.

overall_soundscape:
Quiet hotel-bar room tone and a soft glass contact.

non_diegetic_music:
The instrumentation and restrained tempo of <Audio 1> are referenced without copying its signal.
"""
    named_multimedia_handoff = {
        "schema_version": "2.5",
        "mode": "Ref2VA",
        "effective_duration_seconds": 6,
        "planning_sources": {"asset_ready_gate_status": "READY"},
        "reference_binding": {
            "target_workflow": "grouped_ref2va",
            "upload_group_id": "GROUP-01",
            "public_asset_counts": {"image": 1, "video": 0, "audio": 0},
            "binding_status": "READY",
        },
        "reference_assets": [
            {
                "asset_id": "AST-CHAR-LINXIA",
                "asset_name_zh": "林夏深蓝通勤造型标准板",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "source_file": r"C:\test-fixtures\character-board.png",
                "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
                "media_type": "image",
                "upload_scope": "PUBLIC",
                "upload_group_id": None,
                "upload_order": 1,
                "h3_label": "<Picture 1>",
                "roles": ["character_identity", "costume_identity"],
                "model_reference_zh": {
                    "content": "同一名椭圆脸、暖象牙肤色、深棕杏眼、齐肩黑发的女性，穿深海军蓝通勤西装",
                    "provides": "只提供人物身份与当前服装",
                    "preserve": "保持脸部、发型、身材比例、西装轮廓和材质",
                    "excludes": "不提供中性棚拍背景和参考板排版",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-MOTION-TOAST",
                "asset_name_zh": "林夏举杯动作参考视频",
                "asset_version": "v002",
                "asset_status": "LOCKED",
                "media_type": "video",
                "upload_scope": "GROUP",
                "upload_group_id": "GROUP-01",
                "upload_order": 1,
                "h3_label": "<Video 1>",
                "roles": ["motion_reference"],
                "audio_track_binding": {
                    "enabled": False,
                    "audio_asset_id": None,
                },
                "model_reference_zh": {
                    "content": "右臂从腰部缓慢举杯至胸前的一次完整动作",
                    "provides": "只提供手臂路径和克制节奏",
                    "preserve": "保持肘部与手腕的自然关节运动",
                    "excludes": "不提供表演者身份、服装、场景、构图和源视频画面",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-AUDIO-JAZZ",
                "asset_name_zh": "克制爵士酒吧配乐",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "media_type": "audio",
                "upload_scope": "GROUP",
                "upload_group_id": "GROUP-01",
                "upload_order": 1,
                "h3_label": "<Audio 1>",
                "roles": ["music_reference"],
                "source_asset_id": None,
                "model_reference_zh": {
                    "content": "由刷镲、低音提琴和稀疏钢琴组成的克制爵士三重奏",
                    "provides": "只提供配器、节拍和低调能量",
                    "preserve": "保持克制舒缓的音乐气质",
                    "excludes": "不复制录音信号、旋律、人声、噪声和原始时长",
                    "source_layer": "OBSERVED RESULT",
                },
            },
        ],
    }
    split_public_prompt = """subject_definitions:
<Subject 1> is the same lead woman shown in <Picture 1>; use it for identity and navy wardrobe, preserve face, hair, proportions and clothing, and exclude its studio background and board layout.
<Subject 2> is the rain-wet blue rooftop shown in <Picture 2>; use it for spatial identity and material palette, preserve parapet, wet glass and distant light distribution, and exclude any people or temporary props.
<Video 1> is a clip showing a restrained slow push with steady height and no pan; use only the camera path and acceleration profile, preserve its calm rhythm, and exclude source subjects, wardrobe, location, framing and audio.
"""
    standalone_zero_public_prompt = """subject_definitions:
<Subject 1> is the compact silver player shown in <Picture 1>, with a rounded rectangular shell, black display and one knurled side dial; use it for product identity, preserve silhouette, finish, proportions and controls, and exclude the white sweep background and board layout.

summary:
[reference generation] The target video presents <Subject 1> as a clean product hero.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - the silhouette and silver finish remain locked to <Picture 1>.

detailed_description:
The target video uses restrained product staging.
[Shot 1] <Subject 1> remains stable while a soft highlight moves across its surface.

overall_soundscape:
Quiet room tone and a soft button click.

non_diegetic_music:
N/A
"""
    standalone_zero_public_handoff = {
        "schema_version": "2.5",
        "mode": "Ref2VA",
        "effective_duration_seconds": 6,
        "planning_sources": {"asset_ready_gate_status": "READY"},
        "reference_binding": {
            "target_workflow": "grouped_ref2va",
            "upload_group_id": "SHOT-018",
            "composition_mode": "STANDALONE",
            "public_asset_counts": {"image": 0, "video": 0, "audio": 0},
            "binding_status": "READY",
        },
        "reference_assets": [
            {
                "asset_id": "AST-PRODUCT-PLAYER",
                "asset_name_zh": "银色便携播放器产品标准板",
                "asset_version": "v002",
                "asset_status": "LOCKED",
                "media_type": "image",
                "upload_scope": "GROUP",
                "upload_group_id": "SHOT-018",
                "upload_order": 1,
                "scope_order": 1,
                "ui_slot_name": "图片1",
                "h3_label": "<Picture 1>",
                "definition_owner": "SHOT_GROUP",
                "roles": ["product_identity"],
                "model_reference_zh": {
                    "content": "银色圆角矩形便携播放器，黑色显示屏和一枚滚花侧旋钮",
                    "provides": "只提供产品身份与外观结构",
                    "preserve": "保持轮廓、银色表面、比例和控件位置",
                    "excludes": "不提供白色无缝背景和参考板排版",
                    "source_layer": "OBSERVED RESULT",
                },
            }
        ],
    }
    split_group_prompt = """<Subject 3> is the compact silver player shown in <Picture 3>, with a rounded rectangular shell, black display and one knurled side dial; use it for product identity, preserve silhouette, finish, proportions and controls, and exclude the white sweep background and board layout.
<Subject 4> is the right-hand lift shown in <Video 2>, moving a compact object from a table to chest height; use only the hand path and measured lift, preserve natural finger closure and wrist articulation, and exclude source identity, object appearance, location, framing and audio.
<Audio 1> is a recording containing a sparse low electronic pulse without vocals; use only its pulse spacing and restrained energy, preserve the minimal rhythmic character, and exclude its waveform, melody, noise and source duration.

summary:
[reference generation + audio reference] The target video shows <Subject 1> presenting <Subject 3>, transfers measured hand-action attributes from <Subject 4>, and references <Audio 1> for the audience-only score.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - identity and wardrobe remain locked to <Picture 1>.
<Subject 3> (appears in [Shot 1]): fully_preserved - the product shape and silver finish remain locked to <Picture 3>.
<Subject 4> (hand-action attributes in [Shot 1]): partially_preserved - the hand path and measured lift are transferred without copying source frames or source identity.
<Audio 1>: reference - the sparse pulse instrumentation is referenced without copying the signal.

detailed_description:
The target video uses restrained stylized product staging.
[Shot 1] <Subject 1> holds <Subject 3> at chest height and receives the hand path and measured-lift attributes from <Subject 4>; her identity and wardrobe replace the source performer, while product proportions and hand anatomy remain stable.

overall_soundscape:
Quiet room tone and a soft button click.

non_diegetic_music:
The sparse electronic pulse from <Audio 1> is referenced without copying its signal.
"""
    split_public_prompt_zh = """subject_definitions:
<Subject 1> 是 <Picture 1> 中同一名椭圆脸、暖象牙肤色、深棕杏眼、齐肩黑发的女性，穿深海军蓝通勤西装；只提供人物身份与当前服装；保持脸部、发型、身材比例、西装轮廓和材质；不提供中性棚拍背景和参考板排版。
<Subject 2> 是 <Picture 2> 中雨后湿润的蓝色城市屋顶，包含玻璃护栏、低矮女儿墙和远处柔化灯海；只提供场景空间身份与材质色彩；保持女儿墙、湿玻璃和远景灯光分布；不提供人物、临时道具和拍摄现场元素。
<Video 1> 展示稳定机位高度下无摇移的缓慢前推；只提供摄影机路径和加速度曲线；保持平稳克制的运镜节奏；不提供源视频人物、服装、地点、构图和声音。
"""
    split_group_prompt_zh = """<Subject 3> 是 <Picture 3> 中银色圆角矩形便携播放器，带黑色显示屏和一枚滚花侧旋钮；只提供产品身份与外观结构；保持轮廓、银色表面、比例和控件位置；不提供白色无缝背景和参考板排版。
<Subject 4> 是 <Video 2> 中右手把一个紧凑物体从桌面拿起至胸前的动作；只提供手部路径和克制抬升节奏；保持手指自然闭合与手腕关节运动；不提供源人物身份、物体外观、地点、构图和声音。
<Audio 1> 是无歌词的稀疏低频电子脉冲；只提供脉冲间距和克制能量；保持极简节奏气质；不复制波形、旋律、噪声和源音频时长。

summary:
参考生成与音频参考；<Subject 1> 展示 <Subject 3>，转移 <Subject 4> 的手部动作属性，配乐风格引用 <Audio 1>。

retention_analysis:
<Subject 1> 完整保持身份与服装；<Subject 3> 完整保持产品造型；<Subject 4> 只转移动作路径与节奏；<Audio 1> 只参考配器。

detailed_description:
[Shot 1] <Subject 1> 接收 <Subject 4> 的手部路径与克制抬升节奏来拿起 <Subject 3>，源人物身份不转移，人物身份、服装、产品比例和手部结构保持稳定。

overall_soundscape:
安静室内底噪与轻微按键声。

non_diegetic_music:
参考 <Audio 1> 的极简电子脉冲配器，不复制原信号。
"""
    split_dynamic_handoff = {
        "schema_version": "2.5",
        "mode": "Ref2VA",
        "effective_duration_seconds": 6,
        "planning_sources": {"asset_ready_gate_status": "READY"},
        "reference_binding": {
            "target_workflow": "grouped_ref2va",
            "upload_group_id": "SHOT-017",
            "composition_mode": "PUBLIC_PREFIX_PLUS_SHOT_GROUP",
            "public_asset_counts": {"image": 2, "video": 1, "audio": 0},
            "binding_status": "READY",
        },
        "reference_assets": [
            {
                "asset_id": "AST-CHAR-LINXIA",
                "asset_name_zh": "林夏深蓝通勤造型标准板",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "media_type": "image",
                "upload_scope": "PUBLIC",
                "upload_group_id": None,
                "upload_order": 1,
                "scope_order": 1,
                "ui_slot_name": "图片1",
                "h3_label": "<Picture 1>",
                "definition_owner": "PUBLIC_PREFIX",
                "roles": ["character_identity", "costume_identity"],
                "model_reference_zh": {
                    "content": "同一名椭圆脸、暖象牙肤色、深棕杏眼、齐肩黑发的女性，穿深海军蓝通勤西装",
                    "provides": "只提供人物身份与当前服装",
                    "preserve": "保持脸部、发型、身材比例、西装轮廓和材质",
                    "excludes": "不提供中性棚拍背景和参考板排版",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-SCENE-ROOFTOP",
                "asset_name_zh": "蓝色屋顶夜景纯场景板",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "media_type": "image",
                "upload_scope": "PUBLIC",
                "upload_group_id": None,
                "upload_order": 2,
                "scope_order": 2,
                "ui_slot_name": "图片2",
                "h3_label": "<Picture 2>",
                "definition_owner": "PUBLIC_PREFIX",
                "roles": ["scene_reference"],
                "model_reference_zh": {
                    "content": "雨后湿润的蓝色城市屋顶，包含玻璃护栏、低矮女儿墙和远处柔化灯海",
                    "provides": "只提供场景空间身份与材质色彩",
                    "preserve": "保持女儿墙、湿玻璃和远景灯光分布",
                    "excludes": "不提供人物、临时道具和拍摄现场元素",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-VIDEO-CAMERA",
                "asset_name_zh": "克制缓推全片运镜参考",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "media_type": "video",
                "upload_scope": "PUBLIC",
                "upload_group_id": None,
                "upload_order": 1,
                "scope_order": 1,
                "ui_slot_name": "视频1",
                "h3_label": "<Video 1>",
                "definition_owner": "PUBLIC_PREFIX",
                "roles": ["camera_reference"],
                "audio_track_binding": {"enabled": False, "audio_asset_id": None},
                "model_reference_zh": {
                    "content": "稳定机位高度下无摇移的缓慢前推",
                    "provides": "只提供摄影机路径和加速度曲线",
                    "preserve": "保持平稳克制的运镜节奏",
                    "excludes": "不提供源视频人物、服装、地点、构图和声音",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-PRODUCT-PLAYER",
                "asset_name_zh": "银色便携播放器产品标准板",
                "asset_version": "v002",
                "asset_status": "LOCKED",
                "media_type": "image",
                "upload_scope": "GROUP",
                "upload_group_id": "SHOT-017",
                "upload_order": 3,
                "scope_order": 1,
                "ui_slot_name": "图片3",
                "h3_label": "<Picture 3>",
                "definition_owner": "SHOT_GROUP",
                "roles": ["product_identity"],
                "model_reference_zh": {
                    "content": "银色圆角矩形便携播放器，带黑色显示屏和一枚滚花侧旋钮",
                    "provides": "只提供产品身份与外观结构",
                    "preserve": "保持轮廓、银色表面、比例和控件位置",
                    "excludes": "不提供白色无缝背景和参考板排版",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-VIDEO-HAND",
                "asset_name_zh": "右手拿起播放器动作参考",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "media_type": "video",
                "upload_scope": "GROUP",
                "upload_group_id": "SHOT-017",
                "upload_order": 2,
                "scope_order": 1,
                "ui_slot_name": "视频2",
                "h3_label": "<Video 2>",
                "definition_owner": "SHOT_GROUP",
                "roles": ["motion_reference"],
                "audio_track_binding": {"enabled": False, "audio_asset_id": None},
                "model_reference_zh": {
                    "content": "右手把一个紧凑物体从桌面拿起至胸前",
                    "provides": "只提供手部路径和克制抬升节奏",
                    "preserve": "保持手指自然闭合与手腕关节运动",
                    "excludes": "不提供源人物身份、物体外观、地点、构图和声音",
                    "source_layer": "OBSERVED RESULT",
                },
            },
            {
                "asset_id": "AST-AUDIO-PULSE",
                "asset_name_zh": "极简电子脉冲配乐参考",
                "asset_version": "v001",
                "asset_status": "LOCKED",
                "media_type": "audio",
                "upload_scope": "GROUP",
                "upload_group_id": "SHOT-017",
                "upload_order": 1,
                "scope_order": 1,
                "ui_slot_name": "音频1",
                "h3_label": "<Audio 1>",
                "definition_owner": "SHOT_GROUP",
                "roles": ["music_reference"],
                "source_asset_id": None,
                "model_reference_zh": {
                    "content": "无歌词的稀疏低频电子脉冲",
                    "provides": "只提供脉冲间距和克制能量",
                    "preserve": "保持极简节奏气质",
                    "excludes": "不复制波形、旋律、噪声和源音频时长",
                    "source_layer": "OBSERVED RESULT",
                },
            },
        ],
        "subject_bindings": [
            {
                "subject_label": "<Subject 1>",
                "subject_order": 1,
                "subject_name_zh": "女主角身份与服装",
                "target_id": "CHAR-LEAD",
                "definition_scope": "PUBLIC",
                "definition_owner": "PUBLIC_PREFIX",
                "model_subject_definition_zh": "<Picture 1> 中同一名女性的人物身份与当前服装",
                "source_assets": [{"asset_id": "AST-CHAR-LINXIA", "asset_version": "v001", "h3_label": "<Picture 1>", "provides": ["人物身份", "当前服装"]}],
            },
            {
                "subject_label": "<Subject 2>",
                "subject_order": 2,
                "subject_name_zh": "蓝色屋顶空间",
                "target_id": "SCENE-ROOFTOP",
                "definition_scope": "PUBLIC",
                "definition_owner": "PUBLIC_PREFIX",
                "model_subject_definition_zh": "<Picture 2> 中雨后湿润的蓝色城市屋顶空间",
                "source_assets": [{"asset_id": "AST-SCENE-ROOFTOP", "asset_version": "v001", "h3_label": "<Picture 2>", "provides": ["空间身份", "材质色彩"]}],
            },
            {
                "subject_label": "<Subject 3>",
                "subject_order": 3,
                "subject_name_zh": "银色播放器",
                "target_id": "PRODUCT-PLAYER",
                "definition_scope": "GROUP",
                "definition_owner": "SHOT_GROUP",
                "model_subject_definition_zh": "<Picture 3> 中银色播放器的产品身份与结构",
                "source_assets": [{"asset_id": "AST-PRODUCT-PLAYER", "asset_version": "v002", "h3_label": "<Picture 3>", "provides": ["产品身份", "结构"]}],
            },
            {
                "subject_label": "<Subject 4>",
                "subject_order": 4,
                "subject_name_zh": "右手拿起动作属性",
                "target_id": "ACTION-HAND-LIFT",
                "definition_scope": "GROUP",
                "definition_owner": "SHOT_GROUP",
                "model_subject_definition_zh": "<Video 2> 中右手拿起动作的路径与节奏属性",
                "source_assets": [{"asset_id": "AST-VIDEO-HAND", "asset_version": "v001", "h3_label": "<Video 2>", "provides": ["手部路径", "动作节奏"]}],
            },
        ],
    }
    split_repeated_public_group_prompt = (
        "<Subject 1> is the same lead woman shown in <Picture 1>; use it for identity and navy wardrobe, preserve face, hair, proportions and clothing, and exclude its studio background and board layout.\n"
        + split_group_prompt
    )
    split_stale_count_handoff = json.loads(
        json.dumps(split_dynamic_handoff, ensure_ascii=False)
    )
    split_stale_count_handoff["reference_binding"]["public_asset_counts"][
        "image"
    ] = 3
    split_unready_handoff = json.loads(
        json.dumps(split_dynamic_handoff, ensure_ascii=False)
    )
    split_unready_handoff["planning_sources"]["asset_ready_gate_status"] = "BLOCKED"
    split_unready_handoff["reference_assets"][3]["asset_status"] = "REVIEW"
    split_wrong_composition_handoff = json.loads(
        json.dumps(split_dynamic_handoff, ensure_ascii=False)
    )
    split_wrong_composition_handoff["reference_binding"]["composition_mode"] = (
        "STANDALONE"
    )
    split_missing_used_public_retention_prompt = split_group_prompt.replace(
        "<Subject 1> (appears in [Shot 1]): fully_preserved - identity and wardrobe remain locked to <Picture 1>.\n",
        "",
    )
    missing_name_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    missing_name_handoff["reference_assets"][0]["asset_name_zh"] = "图片1"
    wrong_slot_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    wrong_slot_handoff["reference_assets"][0]["h3_label"] = "<Picture 2>"
    wrong_public_group_offset_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    wrong_public_group_offset_handoff["reference_binding"]["public_asset_counts"][
        "image"
    ] = 3
    wrong_public_group_offset_handoff["reference_assets"][0][
        "upload_scope"
    ] = "GROUP"
    wrong_public_group_offset_handoff["reference_assets"][0][
        "upload_group_id"
    ] = "GROUP-01"
    legacy_label_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    legacy_picture_label = legacy_label_handoff["reference_assets"][0].pop(
        "h3_label"
    )
    legacy_label_handoff["reference_assets"][0][
        "reference_label"
    ] = legacy_picture_label
    enabled_video_audio_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    enabled_video_audio_handoff["reference_assets"][1]["audio_track_binding"] = {
        "enabled": True,
        "audio_asset_id": "AST-AUDIO-JAZZ",
    }
    enabled_video_audio_handoff["reference_assets"][2][
        "source_asset_id"
    ] = "AST-MOTION-TOAST"
    video_audio_without_asset_handoff = {
        "mode": "Ref2VA",
        "effective_duration_seconds": 6,
        "reference_assets": [
            {
                "asset_id": "AST-VIDEO-WALK",
                "asset_name_zh": "林夏走入酒吧运镜参考视频",
                "asset_version": "v001",
                "media_type": "video",
                "upload_scope": "PUBLIC",
                "upload_group_id": None,
                "upload_order": 1,
                "h3_label": "<Video 1>",
                "roles": ["motion_reference", "camera_reference"],
                "audio_track_binding": {
                    "enabled": True,
                    "audio_asset_id": "AST-AUDIO-WALK",
                },
            }
        ],
    }
    video_only_prompt = """subject_definitions:
<Video 1> is a clip showing a woman entering a quiet bar while a steady camera follows at walking pace; use only the camera path and entrance timing, preserve the measured acceleration, and exclude source identity, wardrobe, location, framing and audio.

summary:
[reference generation] The target video follows the movement in <Video 1>.

retention_analysis:
<Video 1> (camera and motion): partially_preserved - its measured path is reused.

detailed_description:
The target video uses restrained live-action staging.
[Shot 1] A woman enters a quiet bar while the camera follows the measured path from <Video 1>.

overall_soundscape:
Quiet room tone and footsteps generated for the target video.

non_diegetic_music:
N/A
"""
    named_multimedia_prompt_zh = """【模式】Ref2VA
【参考资产定义】
<Subject 1> 是 <Picture 1> 中同一名椭圆脸、暖象牙肤色、深棕杏眼、齐肩黑发的女性，穿深海军蓝通勤西装；只提供人物身份与当前服装；保持脸部、发型、身材比例、西装轮廓和材质；不提供中性棚拍背景和参考板排版。
<Subject 2> 是 <Video 1> 中右臂从腰部缓慢举杯至胸前的一次完整动作；只提供手臂路径和克制节奏；保持肘部与手腕的自然关节运动；不提供表演者身份、服装、场景、构图和源视频画面。
<Audio 1> 是由刷镲、低音提琴和稀疏钢琴组成的克制爵士三重奏；只提供配器、节拍和低调能量；保持克制舒缓的音乐气质；不复制录音信号、旋律、人声、噪声和原始时长。
【任务摘要】参考生成与音频参考。
【保留与允许变化】身份和服装完整保持，动作与音乐只参考节奏。
【详细画面与时间线】<Subject 1> 接收 <Subject 2> 的手臂路径和克制节奏来举杯，源人物身份不转移。
【整体声场】安静酒吧环境声。
【非画内音乐】参考 <Audio 1> 的配器和克制速度，不复制原信号。
"""
    missing_model_reference_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    missing_model_reference_handoff["reference_assets"][0].pop(
        "model_reference_zh"
    )
    invalid_model_reference_layer_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    invalid_model_reference_layer_handoff["reference_assets"][0][
        "model_reference_zh"
    ]["source_layer"] = "USER DECISION"
    generic_model_reference_handoff = json.loads(
        json.dumps(named_multimedia_handoff, ensure_ascii=False)
    )
    generic_model_reference_handoff["reference_assets"][0]["model_reference_zh"][
        "content"
    ] = "参考图片"

    character_board_prompt = """subject_definitions:
<Subject 1> is the same single woman shown across the facial close-up, front full body, three-quarter full body and back full body views in <Picture 1>; use the board only for face, hairstyle, body proportions, current wardrobe and required accessory state, preserve one identity and one unchanged outfit across all views with the three full-body views complete from head to toe, and exclude props, action poses, environmental scenery, text, watermarks and logos.

summary:
[reference generation] The target video preserves <Subject 1> as one consistent character.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - face, hair, proportions, current wardrobe and required accessories remain locked to <Picture 1>.

detailed_description:
The target video uses restrained character staging.
[Shot 1] <Subject 1> stands naturally and turns her gaze slightly while identity, hair, body proportions, wardrobe and accessories remain unchanged.

overall_soundscape:
Quiet room tone and natural cloth movement.

non_diegetic_music:
N/A
"""
    character_board_prompt_zh = """subject_definitions:
<Subject 1> 是 <Picture 1> 中同一名女性在同一张中灰背景板上的近景面部特写、正面全身、三分之四侧面全身和背面全身四个视图；只提供脸部、发型、身材比例、当前服装和必要配件状态；保持四视图同一人同一张脸同一发型同一身材比例同一套服装，三个全身视图从头到脚完整；不提供道具、动作姿势、环境场景、文字、水印和标志。

summary:
参考生成；保持 <Subject 1> 的同一人物身份。

retention_analysis:
<Subject 1> 完整保持脸部、发型、身材比例、当前服装和必要配件。

detailed_description:
[Shot 1] <Subject 1> 自然站立并轻微转动视线，身份、发型、身材比例、服装和配件不变。

overall_soundscape:
安静室内底噪与自然衣料声。

non_diegetic_music:
N/A
"""
    character_board_handoff = {
        "schema_version": "2.5",
        "mode": "Ref2VA",
        "effective_duration_seconds": 6,
        "planning_sources": {"asset_ready_gate_status": "READY"},
        "reference_binding": {
            "target_workflow": "grouped_ref2va",
            "upload_group_id": "SHOT-CHAR",
            "composition_mode": "STANDALONE",
            "public_asset_counts": {"image": 0, "video": 0, "audio": 0},
            "binding_status": "READY",
        },
        "reference_assets": [
            {
                "asset_id": "AST-CHAR-BOARD",
                "asset_name_zh": "女主角身份服装标准通用参考板",
                "asset_version": "v003",
                "asset_status": "LOCKED",
                "media_type": "image",
                "upload_scope": "GROUP",
                "upload_group_id": "SHOT-CHAR",
                "upload_order": 1,
                "scope_order": 1,
                "ui_slot_name": "图片1",
                "h3_label": "<Picture 1>",
                "definition_owner": "SHOT_GROUP",
                "roles": ["character_identity", "costume_identity"],
                "model_reference_zh": {
                    "content": "同一名女性在同一张中灰背景板上的近景面部特写、正面全身、三分之四侧面全身和背面全身四个视图",
                    "provides": "只提供脸部、发型、身材比例、当前服装和必要配件状态",
                    "preserve": "保持四视图同一人同一张脸同一发型同一身材比例同一套服装，三个全身视图从头到脚完整",
                    "excludes": "不提供道具、动作姿势、环境场景、文字、水印和标志",
                    "source_layer": "OBSERVED RESULT",
                },
            }
        ],
    }
    plain_t2va_prompt = """integrated_multimodal_description: [Shot 1] A restrained static view shows a paper boat drifting across still water.

overall_soundscape: Soft water movement in a quiet space.

non_diegetic_music: N/A
"""
    parameterized_t2va_prompt = """integrated_multimodal_description: The target video has a 16:9 aspect ratio, 120 total frames, a 24 fps frame rate, and a total duration of 5 seconds. [Shot 1] A restrained static view shows a paper boat drifting across still water.

overall_soundscape: Soft water movement in a quiet space.

non_diegetic_music: N/A
"""
    parameterized_prompt_zh = """【模式】T2VA
【生成参数】视频比例为 16:9，总帧数为 120 帧，帧率为 24 fps，视频总时长为 5 秒。
【详细画面与动作顺序】纸船缓慢漂过平静水面。
【整体声场】轻柔水声。
【非画内音乐】N/A
"""
    duration_t2va_prompt = """integrated_multimodal_description: The target video has a total duration of 5 seconds. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
"""
    duration_prompt_zh = """【模式】T2VA
【生成参数】视频总时长为 5 秒。
【详细画面与动作顺序】纸船缓慢漂过平静水面。
【整体声场】轻柔水声。
【非画内音乐】N/A
"""
    external_parameter_handoff = {
        "mode": "T2VA",
        "effective_duration_seconds": 5,
        "target_platform": {"aspect_ratio": "16:9"},
        "external_generation_parameters": {
            "frame_count": 120,
            "frame_rate_fps": 24,
        },
        "prompt_parameter_inclusion": {
            parameter: {
                "authorized": False,
                "source_layer": "",
                "evidence": "",
                "profiles": [],
            }
            for parameter in PROMPT_PARAMETER_KEYS
        },
    }
    authorized_parameter_handoff = json.loads(
        json.dumps(external_parameter_handoff, ensure_ascii=False)
    )
    parameter_evidence = {
        "aspect_ratio": "请把 16:9 写进提示词。",
        "frame_count": "请把总帧数 120 帧写进提示词。",
        "frame_rate_fps": "请把 24 fps 写进提示词。",
        "total_duration": "请把总时长 5 秒写进提示词。",
    }
    for parameter in PROMPT_PARAMETER_KEYS:
        authorized_parameter_handoff["prompt_parameter_inclusion"][parameter] = {
            "authorized": True,
            "source_layer": "USER DECISION",
            "evidence": parameter_evidence[parameter],
            "profiles": ["official_structured_en", "h3_generation_prompt_zh"],
        }
    invalid_layer_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    invalid_layer_handoff["prompt_parameter_inclusion"]["total_duration"][
        "source_layer"
    ] = "PRODUCTION SOLUTION"
    missing_evidence_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    missing_evidence_handoff["prompt_parameter_inclusion"]["total_duration"][
        "evidence"
    ] = ""
    workflow_only_evidence_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    workflow_only_evidence_handoff["prompt_parameter_inclusion"]["total_duration"][
        "evidence"
    ] = "用户说：工作流里把生成时长设置为 5 秒。"
    generic_usage_evidence_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    generic_usage_evidence_handoff["prompt_parameter_inclusion"]["total_duration"][
        "evidence"
    ] = "提示词使用中文；工作流总时长 5 秒。"
    directed_prompt_usage_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    directed_prompt_usage_handoff["prompt_parameter_inclusion"]["total_duration"][
        "evidence"
    ] = "请在提示词中使用总时长 5 秒。"
    official_only_duration_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    official_only_duration_handoff["prompt_parameter_inclusion"]["total_duration"][
        "profiles"
    ] = ["official_structured_en"]
    chinese_only_duration_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    chinese_only_duration_handoff["prompt_parameter_inclusion"]["total_duration"][
        "profiles"
    ] = ["h3_generation_prompt_zh"]
    missing_profiles_handoff = json.loads(
        json.dumps(authorized_parameter_handoff, ensure_ascii=False)
    )
    missing_profiles_handoff["prompt_parameter_inclusion"]["total_duration"][
        "profiles"
    ] = []
    fallback_authorized_handoff = _fallback_yaml(
        """mode: T2VA
effective_duration_seconds: 5
target_platform:
  aspect_ratio: "16:9"
generation_parameters:
  frame_count: 120
  frame_rate_fps: 24
prompt_parameter_inclusion:
  aspect_ratio:
    authorized: true
    source_layer: "USER DECISION"
    evidence: "请把 16:9 写进提示词。"
    profiles: [official_structured_en, h3_generation_prompt_zh]
  frame_count:
    authorized: true
    source_layer: "USER DECISION"
    evidence: "请把总帧数 120 帧写进提示词。"
    profiles: [official_structured_en, h3_generation_prompt_zh]
  frame_rate_fps:
    authorized: true
    source_layer: "USER DECISION"
    evidence: "请把 24 fps 写进提示词。"
    profiles: [official_structured_en, h3_generation_prompt_zh]
  total_duration:
    authorized: true
    source_layer: "USER DECISION"
    evidence: "请把总时长 5 秒写进提示词。"
    profiles: [official_structured_en, h3_generation_prompt_zh]
"""
    )
    cases = [
        {
            "name": "valid_t2va",
            "mode": "T2VA",
            "duration": 4,
            "expect": "PASS",
            "prompt": """integrated_multimodal_description: [Shot 1] 2D-animated, a static wide shot shows a paper bird unfolding its wings. Its maker (S1) says: <d>[Chinese] 飞吧。</d>\n\n\
overall_soundscape: Soft paper rustle in a quiet room.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "valid_i2va",
            "mode": "I2VA",
            "duration": 6,
            "expect": "PASS",
            "prompt": """For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n\
integrated_multimodal_description: [Shot 1] The clay figure in <Picture 1> keeps its form as it slowly raises one hand.\n\n\
overall_soundscape: Quiet room tone and a faint clay scrape.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "valid_fl2va",
            "mode": "FL2VA",
            "duration": 8,
            "expect": "PASS",
            "allowed_prompt_parameters": ["total_duration"],
            "prompt": """How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; Picture 2 (from Shot 1) aligns with the 8.00-second mark of the target video.\n\n\
integrated_multimodal_description: [Shot 1] A 2D ink character begins from Picture 1, walks three steps, and settles into Picture 2.\n\n\
overall_soundscape: Three soft footsteps.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "valid_l2va_multishot",
            "mode": "L2VA",
            "duration": 6,
            "expect": "PASS",
            "allowed_prompt_parameters": ["total_duration"],
            "prompt": """How the reference pictures align with the target video — <Picture 1> (from [Shot 2]) aligns with the 6.00-second mark of the target video.\n\n\
integrated_multimodal_description: [Shot 1] A glass rolls across a table. [Shot 2] At 00:03.000, the shot cuts closer as the glass stops in the exact final arrangement of <Picture 1>.\n\n\
overall_soundscape: Glass rolls and settles.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "valid_ref2va",
            "mode": "Ref2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": """subject_definitions:\n<Subject 1> is the red paper fox whose design comes from <Picture 1>.\n\n\
summary:\n[reference generation] The target video shows <Subject 1> turning toward camera.\n\n\
retention_analysis:\n<Subject 1> (appears in [Shot 1]): fully_preserved - the red paper construction is retained.\n\n\
detailed_description:\nThe target video uses a stop-motion paper style.\n[Shot 1] <Subject 1> turns slowly toward camera while its folded geometry remains stable.\n\n\
overall_soundscape:\nSoft paper movement in a quiet room.\n\n\
non_diegetic_music:\nN/A\n""",
        },
        {
            "name": "valid_ref2va_public_prefix_dynamic_slots",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "public_prompt": split_public_prompt,
            "prompt": split_group_prompt,
            "handoff": split_dynamic_handoff,
            "public_user_prompt_zh": split_public_prompt_zh,
            "user_prompt_zh": split_group_prompt_zh,
        },
        {
            "name": "valid_ref2va_zero_public_standalone_picture_one",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "prompt": standalone_zero_public_prompt,
            "handoff": standalone_zero_public_handoff,
        },
        {
            "name": "reject_ref2va_used_public_asset_without_retention",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["REF_RETENTION_ENTRY_MISSING"],
            "public_prompt": split_public_prompt,
            "prompt": split_missing_used_public_retention_prompt,
            "handoff": split_dynamic_handoff,
        },
        {
            "name": "reject_ref2va_unready_asset_gate",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": [
                "HANDOFF_ASSET_READY_GATE_NOT_READY",
                "HANDOFF_REFERENCE_ASSET_NOT_LOCKED",
            ],
            "public_prompt": split_public_prompt,
            "prompt": split_group_prompt,
            "handoff": split_unready_handoff,
        },
        {
            "name": "reject_ref2va_public_prefix_with_standalone_handoff",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["HANDOFF_COMPOSITION_MODE_CONFLICT"],
            "public_prompt": split_public_prompt,
            "prompt": split_group_prompt,
            "handoff": split_wrong_composition_handoff,
        },
        {
            "name": "reject_ref2va_public_asset_redefined_in_group",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": [
                "SPLIT_PUBLIC_ASSET_REDEFINED_IN_GROUP",
                "SPLIT_SUBJECT_REDEFINED_ACROSS_BLOCKS",
            ],
            "public_prompt": split_public_prompt,
            "prompt": split_repeated_public_group_prompt,
            "handoff": split_dynamic_handoff,
        },
        {
            "name": "reject_ref2va_stale_public_count",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["HANDOFF_PUBLIC_SLOT_SEQUENCE_INVALID"],
            "public_prompt": split_public_prompt,
            "prompt": split_group_prompt,
            "handoff": split_stale_count_handoff,
        },
        {
            "name": "reject_bad_time_and_dialogue",
            "mode": "T2VA",
            "duration": 4,
            "expect": "FAIL",
            "prompt": """integrated_multimodal_description: [Shot 1] A person speaks <d>Hello</d>. [Shot 2] At 00:04.000, the shot cuts away.\n\n\
overall_soundscape: Room tone.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "reject_duration_below_four",
            "mode": "T2VA",
            "duration": 3.99,
            "expect": "FAIL",
            "prompt": """integrated_multimodal_description: [Shot 1] A static view of a closed door.\n\n\
overall_soundscape: Quiet room tone.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "reject_field_order",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "prompt": """overall_soundscape: Quiet room tone.\n\n\
integrated_multimodal_description: [Shot 1] A static view of a closed door.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "reject_nonincreasing_cut_times",
            "mode": "T2VA",
            "duration": 8,
            "expect": "FAIL",
            "prompt": """integrated_multimodal_description: [Shot 1] A wide view. [Shot 2] At 00:04.000, the shot cuts closer. [Shot 3] At 00:04.000, the shot cuts to the object.\n\n\
overall_soundscape: Quiet room tone.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "reject_undefined_ref_label",
            "mode": "Ref2VA",
            "duration": 5,
            "expect": "FAIL",
            "prompt": """subject_definitions:\n<Subject 1> is the red paper fox whose design comes from <Picture 1>.\n\n\
summary:\n[reference generation] The target video shows <Subject 1> beside <Subject 2>.\n\n\
retention_analysis:\n<Subject 1> (appears in [Shot 1]): fully_preserved - the red paper construction is retained.\n\n\
detailed_description:\nThe target video uses a stop-motion paper style.\n[Shot 1] <Subject 1> turns slowly toward camera.\n\n\
overall_soundscape:\nSoft paper movement.\n\n\
non_diegetic_music:\nN/A\n""",
        },
        {
            "name": "reject_handoff_role_conflict",
            "mode": "Ref2VA",
            "duration": 5,
            "expect": "FAIL",
            "handoff": {
                "mode": "Ref2VA",
                "effective_duration_seconds": 5,
                "reference_assets": [
                    {"label": "<Audio 1>", "media_type": "audio", "roles": ["character_identity"]}
                ],
            },
            "prompt": """subject_definitions:\n<Audio 1> is a voice-timbre reference.\n\n\
summary:\n[audio reference] The target video references <Audio 1>.\n\n\
retention_analysis:\n<Audio 1>: reference - its timbre is referenced without copying the signal.\n\n\
detailed_description:\nThe target video uses a flat 2D style.\n[Shot 1] A blue circle remains centered while <Audio 1> guides an off-screen hum.\n\n\
overall_soundscape:\nThe timbre of <Audio 1> guides a quiet hum.\n\n\
non_diegetic_music:\nN/A\n""",
        },
        {
            "name": "reject_nested_handoff_anchor_conflict",
            "mode": "I2VA",
            "duration": 6,
            "expect": "FAIL",
            "handoff": {
                "mode": "I2VA",
                "effective_duration_seconds": 6,
                "frame_anchors": {
                    "first": {"reference_label": "<Picture 2>"},
                    "last": {"reference_label": ""},
                },
            },
            "prompt": """For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n\
integrated_multimodal_description: [Shot 1] The paper figure in <Picture 1> slowly lifts one hand.\n\n\
overall_soundscape: Soft paper movement.\n\n\
non_diegetic_music: N/A\n""",
        },
        {
            "name": "valid_named_multimedia_ref2va",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "valid_chinese_model_facing_asset_semantics_without_audit_metadata",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt,
            "user_prompt_zh": named_multimedia_prompt_zh,
        },
        {
            "name": "valid_character_four_view_board_model_semantics",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "handoff": character_board_handoff,
            "prompt": character_board_prompt,
            "user_prompt_zh": character_board_prompt_zh,
        },
        {
            "name": "reject_v25_handoff_missing_model_reference_zh",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["HANDOFF_MODEL_REFERENCE_ZH_INVALID"],
            "handoff": missing_model_reference_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_locked_v25_model_reference_wrong_source_layer",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["HANDOFF_MODEL_REFERENCE_SOURCE_LAYER_INVALID"],
            "handoff": invalid_model_reference_layer_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_generic_model_reference_semantics",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["HANDOFF_MODEL_REFERENCE_ZH_INVALID"],
            "handoff": generic_model_reference_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_chinese_semantics_bound_to_wrong_label",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["ZH_MODEL_REFERENCE_SEMANTICS_MISSING"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt,
            "user_prompt_zh": named_multimedia_prompt_zh.replace(
                "右臂从腰部缓慢举杯至胸前的一次完整动作",
                "由刷镲、低音提琴和稀疏钢琴组成的克制爵士三重奏",
            ),
        },
        {
            "name": "reject_prompt_actual_asset_id_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown", "AST-CHAR-LINXIA, the same woman shown"
            ),
        },
        {
            "name": "reject_prompt_literal_audit_key_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown", "asset_id is omitted here; the same woman shown"
            ),
        },
        {
            "name": "reject_prompt_actual_asset_version_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown", "v001, the same woman shown"
            ),
        },
        {
            "name": "reject_prompt_sha256_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown",
                "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef, the same woman shown",
            ),
        },
        {
            "name": "reject_prompt_windows_path_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown", r"C:\test-fixtures\character-board.png, the same woman shown"
            ),
        },
        {
            "name": "reject_prompt_common_media_filename_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown", "foo.png, the same woman shown"
            ),
        },
        {
            "name": "reject_prompt_full_asset_name_leak",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "the same woman shown", "林夏深蓝通勤造型标准板, the same woman shown"
            ),
        },
        {
            "name": "reject_definition_with_only_filename_id_and_version",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_AUDIT_METADATA_LEAK"],
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt.replace(
                "<Subject 1> is the same woman shown in <Picture 1>, with an oval face, warm skin, dark almond eyes, shoulder-length black hair, and a navy commuting suit; use it for identity and current wardrobe, preserve face, hair, body proportions, suit silhouette and material, and do not use its neutral studio background or reference-board layout as the scene.",
                "<Subject 1> is <Picture 1>, character-board.png, AST-CHAR-LINXIA, v001.",
            ),
        },
        {
            "name": "reject_chinese_prompt_missing_model_reference_segment",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt,
            "user_prompt_zh": named_multimedia_prompt_zh.replace(
                "只提供手臂路径和克制节奏", "只提供动作参考"
            ),
            "expected_error_codes": ["ZH_MODEL_REFERENCE_SEMANTICS_MISSING"],
        },
        {
            "name": "valid_legacy_reference_label_alias",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "handoff": legacy_label_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "valid_explicit_video_audio_asset_binding",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "handoff": enabled_video_audio_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_generic_asset_name",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "handoff": missing_name_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "valid_model_prompt_omits_full_asset_name",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "PASS",
            "handoff": named_multimedia_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_h3_slot_derivation_conflict",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "handoff": wrong_slot_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_group_picture_not_continued_after_public_pictures",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "handoff": wrong_public_group_offset_handoff,
            "prompt": named_multimedia_prompt,
        },
        {
            "name": "reject_enabled_video_audio_without_independent_audio_asset",
            "mode": "Ref2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_error_codes": [
                "HANDOFF_VIDEO_VISIBLE_CONTENT_REQUIRES_SUBJECT",
                "HANDOFF_VIDEO_AUDIO_ASSET_MISSING",
            ],
            "handoff": video_audio_without_asset_handoff,
            "prompt": video_only_prompt,
        },
        {
            "name": "valid_external_parameters_omitted_from_prompt",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": external_parameter_handoff,
            "prompt": plain_t2va_prompt,
        },
        {
            "name": "reject_external_parameters_auto_written_without_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": external_parameter_handoff,
            "prompt": parameterized_t2va_prompt,
        },
        {
            "name": "reject_duration_argument_is_not_prompt_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """integrated_multimodal_description: The target video has a total duration of 5 seconds. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "valid_handoff_USER_DECISION_parameter_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": authorized_parameter_handoff,
            "prompt": parameterized_t2va_prompt,
        },
        {
            "name": "valid_fallback_yaml_USER_DECISION_parameter_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": fallback_authorized_handoff,
            "prompt": parameterized_t2va_prompt,
        },
        {
            "name": "reject_handoff_authorization_wrong_source_layer",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": invalid_layer_handoff,
            "prompt": """integrated_multimodal_description: The target video has a total duration of 5 seconds. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_handoff_authorization_empty_user_evidence",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": missing_evidence_handoff,
            "prompt": """integrated_multimodal_description: The target video has a total duration of 5 seconds. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_workflow_setting_evidence_is_not_prompt_inclusion_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": workflow_only_evidence_handoff,
            "prompt": """integrated_multimodal_description: The target video has a total duration of 5 seconds. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_generic_prompt_language_plus_workflow_duration_evidence",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": generic_usage_evidence_handoff,
            "prompt": duration_t2va_prompt,
        },
        {
            "name": "valid_directed_prompt_use_evidence",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": directed_prompt_usage_handoff,
            "prompt": duration_t2va_prompt,
        },
        {
            "name": "reject_authorization_without_profile_scope",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": missing_profiles_handoff,
            "prompt": duration_t2va_prompt,
        },
        {
            "name": "reject_authorized_parameter_value_conflict",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": authorized_parameter_handoff,
            "prompt": """integrated_multimodal_description: The target video has a total duration of 6 seconds. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "valid_cli_explicit_parameter_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": external_parameter_handoff,
            "allowed_prompt_parameters": list(PROMPT_PARAMETER_KEYS),
            "prompt": parameterized_t2va_prompt,
        },
        {
            "name": "reject_cli_authorization_without_external_aspect_value",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "allowed_prompt_parameters": ["aspect_ratio"],
            "prompt": """integrated_multimodal_description: The target video has a 16:9 aspect ratio. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_handoff_official_profile_does_not_authorize_chinese_prompt",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "expected_parameter_profiles": ["h3_generation_prompt_zh"],
            "handoff": official_only_duration_handoff,
            "prompt": duration_t2va_prompt,
            "user_prompt_zh": duration_prompt_zh,
        },
        {
            "name": "valid_handoff_chinese_profile_only_authorization",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": chinese_only_duration_handoff,
            "prompt": plain_t2va_prompt,
            "user_prompt_zh": duration_prompt_zh,
        },
        {
            "name": "reject_cli_authorization_does_not_authorize_chinese_prompt",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "expected_parameter_profiles": ["h3_generation_prompt_zh"],
            "allowed_prompt_parameters": ["total_duration"],
            "prompt": duration_t2va_prompt,
            "user_prompt_zh": duration_prompt_zh,
        },
        {
            "name": "valid_protocol_zero_anchor_cut_time_and_dialogue_are_exempt",
            "mode": "I2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": """For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.

integrated_multimodal_description: [Shot 1] The figure in <Picture 1> reads a production note aloud: <d>[Chinese] 16:9，120 帧，24 fps，5 秒视频。</d> [Shot 2] At 00:03.000, the view cuts closer.

overall_soundscape: Quiet room tone and the original spoken line.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_bare_orientation_and_seconds_in_generation_parameter_context",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """integrated_multimodal_description: 【生成参数】竖屏，5秒。[Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_uncommon_ratio_in_explicit_generation_parameter_context",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """integrated_multimodal_description: 【生成参数】画幅 5:4。[Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_uncommon_ratio_with_postfix_video_format_context",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """integrated_multimodal_description: The target uses a 5:4 video format. [Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_uncommon_ratio_with_chinese_postfix_aspect_context",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """integrated_multimodal_description: 5:4画幅构图。[Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_bare_portrait_video_orientation",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """integrated_multimodal_description: 竖屏。[Shot 1] A paper boat drifts slowly.

overall_soundscape: Soft water movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "valid_character_board_wide_canvas_phrase_is_not_video_aspect_ratio",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": """integrated_multimodal_description: [Shot 1] The character reference is described as an 独立于最终视频画幅的横向宽幅单画布 while the figure remains still.

overall_soundscape: Quiet studio room tone.

non_diegetic_music: N/A
""",
        },
        {
            "name": "valid_action_internal_frame_timing_is_not_total_frame_count",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": """integrated_multimodal_description: [Shot 1] The stop-motion character blinks over 3 frames, then remains still.

overall_soundscape: Soft paper movement.

non_diegetic_music: N/A
""",
            "user_prompt_zh": "【动作】角色眨眼持续 3 帧，随后保持静止。",
        },
        {
            "name": "valid_ref2va_one_to_one_retention_is_not_video_aspect_ratio",
            "mode": "Ref2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": """subject_definitions:
<Subject 1> is the paper character whose identity comes from <Picture 1>.

summary:
[reference generation] The target video preserves <Subject 1>.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - identity is reused 1:1 from <Picture 1>.

detailed_description:
The target video uses restrained stop-motion staging.
[Shot 1] <Subject 1> turns slowly while retaining the construction from <Picture 1>.

overall_soundscape:
Soft paper movement.

non_diegetic_music:
N/A
""",
            "user_prompt_zh": "人物身份按 <Picture 1> 1:1复用，也就是一比一复用；不声明视频比例。",
        },
        {
            "name": "reject_fl2va_mandatory_final_duration_without_authorization",
            "mode": "FL2VA",
            "duration": 8,
            "expect": "FAIL",
            "expected_structural_status": "PASS",
            "expected_parameter_authorization_status": "BLOCKED",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; Picture 2 (from Shot 1) aligns with the 8.00-second mark of the target video.

integrated_multimodal_description: [Shot 1] A paper figure develops from Picture 1 and settles into Picture 2.

overall_soundscape: Soft paper movement.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_l2va_mandatory_final_duration_without_authorization",
            "mode": "L2VA",
            "duration": 6,
            "expect": "FAIL",
            "expected_structural_status": "PASS",
            "expected_parameter_authorization_status": "BLOCKED",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": """How the reference pictures align with the target video — <Picture 1> (from [Shot 1]) aligns with the 6.00-second mark of the target video.

integrated_multimodal_description: [Shot 1] A rolling glass slows and converges on <Picture 1>.

overall_soundscape: Glass rolls and settles.

non_diegetic_music: N/A
""",
        },
        {
            "name": "reject_unauthorized_parameters_in_chinese_master_prompt",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "handoff": external_parameter_handoff,
            "prompt": plain_t2va_prompt,
            "user_prompt_zh": parameterized_prompt_zh,
        },
        {
            "name": "reject_unauthorized_clip_duration",
            "mode": "T2VA",
            "duration": 5,
            "expect": "FAIL",
            "expected_error_codes": ["PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"],
            "prompt": plain_t2va_prompt.replace("still water.", "still water. The clip lasts 5 seconds."),
        },
        {
            "name": "valid_authorized_target_clip_duration",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "handoff": authorized_parameter_handoff,
            "prompt": plain_t2va_prompt.replace("still water.", "still water. The target clip runs for 5 seconds."),
        },
        {
            "name": "valid_reference_clip_and_action_timing",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": plain_t2va_prompt.replace("still water.", "still water. The pause lasts 2 seconds. The reference clip lasts 7 seconds."),
        },
        {
            "name": "valid_quoted_clip_duration",
            "mode": "T2VA",
            "duration": 5,
            "expect": "PASS",
            "prompt": plain_t2va_prompt.replace("still water.", "still water. A narrator (S1) says: <d>[English] The clip lasts 5 seconds.</d>"),
        },
    ]
    results: list[dict[str, Any]] = []
    ok = True
    for case in cases:
        report = validate_prompt(
            case["prompt"],
            case["mode"],
            case["duration"],
            case.get("handoff"),
            user_prompt_zh=case.get("user_prompt_zh"),
            allowed_prompt_parameters=case.get("allowed_prompt_parameters"),
            public_prompt=case.get("public_prompt"),
            public_user_prompt_zh=case.get("public_user_prompt_zh"),
        )
        error_codes = [issue["code"] for issue in report["errors"]]
        required_error_codes = set(case.get("expected_error_codes", []))
        observed_parameter_profiles = {
            issue.get("profile")
            for issue in report["errors"]
            if issue["code"] == "PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"
            and issue.get("profile")
        }
        required_parameter_profiles = set(case.get("expected_parameter_profiles", []))
        expected_structural_status = case.get("expected_structural_status")
        expected_parameter_status = case.get("expected_parameter_authorization_status")
        passed = (
            report["status"] == case["expect"]
            and required_error_codes.issubset(error_codes)
            and required_parameter_profiles.issubset(observed_parameter_profiles)
            and (
                expected_structural_status is None
                or report.get("structural_status") == expected_structural_status
            )
            and (
                expected_parameter_status is None
                or report.get("prompt_parameter_authorization_status")
                == expected_parameter_status
            )
        )
        ok = ok and passed
        results.append(
            {
                "name": case["name"],
                "expected": case["expect"],
                "observed": report["status"],
                "passed": passed,
                "error_codes": error_codes,
                "parameter_error_profiles": sorted(observed_parameter_profiles),
                "structural_status": report.get("structural_status"),
                "parameter_authorization_status": report.get(
                    "prompt_parameter_authorization_status"
                ),
            }
        )
    return ok, results


def _print_human(report: dict[str, Any]) -> None:
    print(f"{report['status']}: H3 prompt structure")
    for issue in report["errors"]:
        print(f"ERROR {issue['code']}: {issue['message']}")
    for issue in report["warnings"]:
        print(f"WARN {issue['code']}: {issue['message']}")
    print(
        "scope: prompt structure, reference semantics, metadata isolation, and parameter authorization only; "
        "no video was generated or reviewed"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate official MiniMax H3 prompt structure; never queues or renders."
    )
    parser.add_argument("prompt", nargs="?", help="UTF-8 prompt file, or - for stdin.")
    parser.add_argument("--mode", choices=MODES, help="H3 mode.")
    parser.add_argument("--duration", help="Effective target duration in seconds (4–15).")
    parser.add_argument("--handoff", type=Path, help="Optional H3_DIRECTOR_HANDOFF YAML/JSON.")
    parser.add_argument(
        "--user-prompt-zh",
        type=Path,
        help="Optional Chinese h3_generation_prompt_zh file, or the Chinese shot/group block when --public-user-prompt-zh is supplied.",
    )
    parser.add_argument(
        "--public-prompt",
        type=Path,
        help=(
            "Optional Ref2VA public subject_definitions prefix. When supplied, the positional "
            "prompt is the current shot/group block beginning with optional local definitions "
            "followed by summary. The validator assembles and checks both blocks."
        ),
    )
    parser.add_argument(
        "--public-user-prompt-zh",
        type=Path,
        help=(
            "Optional Chinese Ref2VA public prefix. Requires --user-prompt-zh to contain the "
            "current Chinese shot/group block; both are assembled before named-asset checks."
        ),
    )
    parser.add_argument(
        "--allow-prompt-parameter",
        action="append",
        choices=PROMPT_PARAMETER_KEYS,
        default=[],
        dest="allowed_prompt_parameters",
        help=(
            "Repeat only for a generation parameter the user explicitly requested to be written "
            "into official_structured_en; a matching external value is still required, and "
            "--duration alone never grants this authorization."
        ),
    )
    parser.add_argument("--json", action="store_true", help="Emit the report as JSON.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in positive/negative checks.")
    args = parser.parse_args(argv)

    if args.self_test:
        ok, results = _self_test()
        payload = {"status": "PASS" if ok else "FAIL", "tests": results}
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.json else payload)
        return 0 if ok else 1

    if not args.prompt:
        parser.error("prompt is required unless --self-test is used")

    handoff: dict[str, Any] | None = None
    handoff_fallback = False
    if args.handoff:
        try:
            handoff, handoff_fallback = _load_handoff(args.handoff)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            print(f"FAIL: cannot read handoff: {exc}", file=sys.stderr)
            return 2

    mode_value: Any = args.mode
    duration_value: Any = args.duration
    if handoff is not None:
        if mode_value is None:
            mode_value = _deep_first(handoff, {"mode", "h3_mode"})
        if duration_value is None:
            duration_value = _deep_first(
                handoff,
                {"effective_duration_seconds", "effective_duration", "duration_seconds", "duration"},
            )
    if mode_value is None or duration_value is None:
        parser.error("--mode and --duration are required unless both are present in --handoff")

    try:
        prompt = sys.stdin.read() if args.prompt == "-" else _read_utf8(Path(args.prompt))
    except (OSError, UnicodeDecodeError) as exc:
        print(f"FAIL: cannot read prompt as UTF-8: {exc}", file=sys.stderr)
        return 2

    user_prompt_zh: str | None = None
    if args.user_prompt_zh:
        try:
            user_prompt_zh = _read_utf8(args.user_prompt_zh)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"FAIL: cannot read Chinese user prompt as UTF-8: {exc}", file=sys.stderr)
            return 2

    public_prompt: str | None = None
    if args.public_prompt:
        try:
            public_prompt = _read_utf8(args.public_prompt)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"FAIL: cannot read public prompt as UTF-8: {exc}", file=sys.stderr)
            return 2

    public_user_prompt_zh: str | None = None
    if args.public_user_prompt_zh:
        try:
            public_user_prompt_zh = _read_utf8(args.public_user_prompt_zh)
        except (OSError, UnicodeDecodeError) as exc:
            print(
                f"FAIL: cannot read Chinese public prompt as UTF-8: {exc}",
                file=sys.stderr,
            )
            return 2

    report = validate_prompt(
        prompt,
        mode_value,
        duration_value,
        handoff,
        handoff_fallback,
        user_prompt_zh,
        allowed_prompt_parameters=args.allowed_prompt_parameters,
        public_prompt=public_prompt,
        public_user_prompt_zh=public_user_prompt_zh,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human(report)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
