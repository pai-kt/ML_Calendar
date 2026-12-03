"""달력 사용 기록을 서버 파일에 남긴다."""

from __future__ import annotations

import fcntl
import json
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
LOG_PATH = ROOT / "logs" / "activity.jsonl"
SUGGEST_PATH = ROOT / "logs" / "suggestions.jsonl"
KST = ZoneInfo("Asia/Seoul")
_COMPONENT = components.declare_component(
    "mlcal_log",
    path=str(ROOT / "monitor_component"),
)


def monitoring_href() -> str:
    raw = ""
    try:
        raw = st.context.url or ""
    except Exception:
        raw = ""
    if not raw:
        return "monitoring"
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit(raw)
    path = parts.path.rstrip("/")
    if path.endswith("/monitoring"):
        path = path[: -len("/monitoring")]
    return urlunsplit((parts.scheme, parts.netloc, f"{path}/monitoring", "", ""))


def _sid() -> str:
    if "monitor_sid" not in st.session_state:
        st.session_state.monitor_sid = uuid.uuid4().hex[:12]
    return st.session_state.monitor_sid


def append_event(kind: str, detail: str, sid: str | None = None) -> None:
    record = {
        "t": datetime.now(KST).isoformat(timespec="seconds"),
        "kind": kind,
        "detail": detail,
        "sid": sid or _sid(),
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                handle.write(line)
                handle.flush()
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        return


def note_view() -> None:
    if st.session_state.get("monitor_view_logged"):
        return
    st.session_state.monitor_view_logged = True
    append_event("view", "")


def read_events() -> list[dict]:
    if not LOG_PATH.exists():
        return []
    try:
        with LOG_PATH.open("r", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH)
            try:
                text = handle.read()
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("kind") in {"view", "play", "egg"}:
            rows.append(row)
    return rows


def consume_activity(payload: object) -> None:
    if not isinstance(payload, dict):
        return
    events = payload.get("events")
    if not isinstance(events, list):
        return
    seen: list[str] = st.session_state.setdefault("monitor_seen", [])
    known = set(seen)
    for event in events:
        if not isinstance(event, dict):
            continue
        eid = str(event.get("id") or "")
        kind = str(event.get("kind") or "")
        detail = str(event.get("detail") or "")
        if not eid or eid in known:
            continue
        if kind == "play" and detail:
            append_event("play", detail)
        elif kind == "egg" and detail in {"1", "2", "3"}:
            append_event("egg", detail)
        else:
            continue
        seen.append(eid)
        known.add(eid)
    if len(seen) > 300:
        del seen[:-200]


def add_suggestion(name: str, body: str) -> dict | None:
    text = body.strip()[:1000]
    if not text:
        return False
    who = " ".join(name.split())[:40] or "익명"
    record = {
        "t": datetime.now(KST).isoformat(timespec="seconds"),
        "name": who,
        "body": text,
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    try:
        SUGGEST_PATH.parent.mkdir(parents=True, exist_ok=True)
        with SUGGEST_PATH.open("a", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                handle.write(line)
                handle.flush()
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        return None
    return record


def read_suggestions() -> list[dict]:
    if not SUGGEST_PATH.exists():
        return []
    try:
        with SUGGEST_PATH.open("r", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH)
            try:
                text = handle.read()
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and str(row.get("body") or "").strip():
            rows.append(row)
    return rows


def render_activity_bridge() -> None:
    payload = _COMPONENT(default=None, key="mlcal_activity", tab_index=-1)
    consume_activity(payload)
