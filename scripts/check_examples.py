"""Run independent, synthetic CLI fixtures and verify the actual JSON output."""

import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "examples" / "quick-shot"


def invoke(file_name, extra=()):
    args = [
        sys.executable, "-B", str(ROOT / "scripts" / "validate_h3_prompt.py"),
        str(BASE / file_name),
        "--handoff", str(BASE / "handoff.json"),
        "--json",
        *extra,
    ]
    result = subprocess.run(args, cwd=ROOT, capture_output=True, encoding="utf-8",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError("Validator did not return JSON") from None
    return result.returncode, data


def main():
    ok_code, ok = invoke(
        "official-en.txt",
        ("--user-prompt-zh", str(BASE / "h3-generation-prompt-zh.txt")),
    )
    if ok_code != 0 or ok["status"] != "PASS" or ok["errors"]:
        raise RuntimeError("Valid fixture did not pass")
    if ok.get("generation_or_media_quality_verified") is not False:
        raise RuntimeError("A static check must not claim generated media verification")
    print("PASS  | Valid T2VA: Chinese + English prompt structure and handoff")

    bad_code, bad = invoke("reject-unapproved-parameters-en.txt")
    codes = {e["code"] for e in bad["errors"]}
    params = {e["parameter"] for e in bad["errors"]}
    expected = {"aspect_ratio", "frame_count", "frame_rate_fps", "total_duration"}
    if (
        bad_code != 1
        or bad["status"] != "FAIL"
        or codes != {"PROMPT_GENERATION_PARAMETER_NOT_USER_AUTHORIZED"}
        or params != expected
    ):
        raise RuntimeError("Unauthorized generation-parameter fixture was not rejected")
    print("PASS  | Four unauthorized prompt parameters correctly blocked")
    print("2/2 synthetic CLI examples passed. No media generated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
