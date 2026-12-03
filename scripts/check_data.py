#!/usr/bin/env python3
"""data/ 의 일정표가 events.json 에 모두 들어갔는지 확인한다.

기준은 data/*.csv 다. 같은 시작, 끝, 근무상태, 이름, 프로젝트가
events.json 에 같은 개수만큼 있으면 통과한다. 달력에만 있는 일정은 막지 않는다.
"""

from __future__ import annotations

import csv
import io
import json
import subprocess
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def split_names(value: str) -> tuple[str, ...]:
    text = (value or "").replace("，", ",")
    return tuple(sorted(part.strip() for part in text.split(",") if part.strip()))


def compact(value: str) -> str:
    return " ".join((value or "").split())


def row_key(row: dict[str, str]) -> tuple:
    return (
        compact(row.get("시작", "")),
        compact(row.get("끝", "")),
        compact(row.get("근무상태", "")),
        split_names(row.get("이름", "")),
        split_names(row.get("프로젝트", "")),
    )


def event_key(event: dict) -> tuple:
    return (
        compact(event.get("start", "")),
        compact(event.get("end", "")),
        compact(event.get("kind", "")),
        tuple(sorted(event.get("people") or [])),
        tuple(sorted(event.get("projects") or [])),
    )


def git_show(rev: str, path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{rev}:{path}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def read_csv_text(text: str, label: str) -> list[tuple[str, int, dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    rows = []
    for number, row in enumerate(reader, start=2):
        if not any(compact(value) for value in row.values()):
            continue
        if not compact(row.get("시작", "")) or not compact(row.get("끝", "")):
            raise SystemExit(f"{label}:{number} 행에 시작 또는 끝 날짜가 없습니다.")
        rows.append((label, number, row))
    return rows


def load_csv_rows() -> list[tuple[str, int, dict[str, str]]]:
    paths = sorted((ROOT / "data").glob("*.csv"))
    if not paths:
        raise SystemExit("data/ 에 csv 일정이 없습니다.")
    rows = []
    for path in paths:
        label = unicodedata.normalize("NFC", f"data/{path.name}")
        rows.extend(read_csv_text(path.read_text(encoding="utf-8-sig"), label))
    return rows


def load_from_rev(rev: str) -> tuple[list[tuple[str, int, dict[str, str]]], list[dict]]:
    raw_events = git_show(rev, "events.json")
    if raw_events is None:
        raise SystemExit(f"{rev} 에 events.json 이 없습니다.")
    events = json.loads(raw_events).get("events") or []
    return load_csv_rows(), events


def load_from_worktree() -> tuple[list[tuple[str, int, dict[str, str]]], list[dict]]:
    events_path = ROOT / "events.json"
    if not events_path.is_file():
        raise SystemExit("events.json 이 없습니다.")
    events = json.loads(events_path.read_text(encoding="utf-8")).get("events") or []
    return load_csv_rows(), events


def missing_rows(rows, events) -> list[str]:
    pool = Counter(event_key(event) for event in events)
    missing = []
    for label, number, row in rows:
        key = row_key(row)
        if pool[key]:
            pool[key] -= 1
            continue
        people = ", ".join(key[3]) or "이름 없음"
        projects = ", ".join(key[4])
        detail = f"{key[0]}~{key[1]} {key[2]} {people}"
        if projects:
            detail += f" / {projects}"
        title = compact(row.get("제목", ""))
        missing.append(f"{label}:{number} {title} ({detail})")
    return missing


def main() -> int:
    rev = sys.argv[1] if len(sys.argv) > 1 else ""
    rows, events = load_from_rev(rev) if rev else load_from_worktree()
    missing = missing_rows(rows, events)
    source = rev or "작업 폴더"
    if missing:
        print(f"{source} 기준으로 data 일정 {len(missing)}건이 events.json 에 없습니다.", file=sys.stderr)
        for line in missing:
            print(f"- {line}", file=sys.stderr)
        print("빠진 일정을 넣은 뒤에 다시 푸시하세요.", file=sys.stderr)
        return 1
    print(f"{source}: data 일정 {len(rows)}건이 events.json 에 있습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
