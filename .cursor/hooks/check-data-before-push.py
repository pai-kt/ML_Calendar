#!/usr/bin/env python3
"""git push 앞에서 data 일정 검사를 통과한 경우만 실행을 허용한다."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def allow() -> None:
    json.dump({"permission": "allow"}, sys.stdout)
    sys.exit(0)


def deny(message: str) -> None:
    json.dump(
        {
            "permission": "deny",
            "user_message": message,
            "agent_message": message,
        },
        sys.stdout,
        ensure_ascii=False,
    )
    sys.exit(0)


def main() -> None:
    payload = json.load(sys.stdin)
    command = payload.get("command") or ""
    if not re.search(r"(^|[;&|]\s*)git\s+push\b", command):
        allow()
    result = subprocess.run(
        ["python3", str(ROOT / "scripts" / "check_data.py"), "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        allow()
    detail = (result.stderr or result.stdout).strip()
    deny(detail or "data 일정이 events.json 에 모두 들어갔는지 확인하지 못해 git push 를 멈췄습니다.")


if __name__ == "__main__":
    main()
