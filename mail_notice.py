"""일정과 건의함 변경을 네이버 메일로 알린다."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

NOTICE_TO = "rmsxo0606@naver.com"
SMTP_HOST = "smtp.naver.com"
SMTP_PORT = 587


def _mail_login() -> tuple[str, str] | None:
    user = os.environ.get("MAIL_USER", "").strip()
    password = os.environ.get("MAIL_PASSWORD", "").strip()
    try:
        import streamlit as st

        section = st.secrets["mail"]
        user = str(section.get("user") or user).strip()
        password = str(section.get("password") or password).strip()
    except Exception:
        pass
    if not user or not password:
        return None
    return user, password


def _from_address(user: str) -> str:
    if "@" in user:
        return user
    return f"{user}@naver.com"


def send_notice(subject: str, body: str) -> str | None:
    """보냈으면 None, 실패하면 화면에 보여줄 짧은 이유를 돌려준다."""
    login = _mail_login()
    if login is None:
        return "메일 비밀번호가 없어서 알림을 보내지 못했어요."
    user, password = login
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = _from_address(user)
    message["To"] = NOTICE_TO
    message.set_content(body)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            try:
                smtp.login(user, password)
            except smtplib.SMTPAuthenticationError:
                if "@" not in user:
                    raise
                smtp.login(user.split("@", 1)[0], password)
            smtp.send_message(message)
    except Exception:
        return "메일을 보내지 못했어요. 네이버 SMTP 로그인과 앱 비밀번호를 확인해 주세요."
    return None


def _people(event: dict) -> str:
    names = [str(person) for person in event.get("people") or [] if person]
    return ", ".join(names) or "-"


def _projects(event: dict) -> str:
    names = [str(project) for project in event.get("projects") or [] if project]
    return ", ".join(names) or "-"


def _span(event: dict) -> str:
    start = str(event.get("start") or "")
    end = str(event.get("end") or "")
    if start and end and start != end:
        return f"{start} – {end}"
    return start or end or "-"


def _event_block(event: dict) -> list[str]:
    lines = [
        f"제목: {event.get('title') or '일정'}",
        f"근무상태: {event.get('kind') or '-'}",
        f"이름: {_people(event)}",
        f"프로젝트: {_projects(event)}",
        f"기간: {_span(event)}",
    ]
    note = str(event.get("note") or "").strip()
    if note:
        lines.append(f"내용: {note}")
    return lines


def notify_event(action: str, event: dict, before: dict | None = None) -> str | None:
    title = str(event.get("title") or "일정")
    lines = [f"구분: 일정 {action}", *_event_block(event)]
    if before:
        lines.extend(["", "변경 전", *_event_block(before)])
    return send_notice(f"[ML 달력] 일정 {action} — {title}", "\n".join(lines))


def notify_suggestion(name: str, body: str, when: str) -> str | None:
    text = "\n".join(
        [
            "구분: 건의함",
            f"이름: {name or '익명'}",
            f"시각: {when}",
            "",
            body,
        ]
    )
    return send_notice(f"[ML 달력] 건의함 — {name or '익명'}", text)
