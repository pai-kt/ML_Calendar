"""달력 사용 기록을 그래프로 보여 준다."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from monitor_log import read_events, read_suggestions

EGG_LABELS = {
    "1": "1번째 · 후원",
    "2": "2번째 · 오늘의 노래",
    "3": "3번째 · 장식 5개",
}
KIND_LABELS = {"view": "조회", "play": "재생", "egg": "이스터에그"}
MONITOR_PASSWORD = "1225"


def app_root() -> str:
    raw = ""
    try:
        raw = st.context.url or ""
    except Exception:
        raw = ""
    if raw.rstrip("/").endswith("/monitoring"):
        return raw.rstrip("/")[: -len("/monitoring")] + "/"
    return raw or "/"


def chart(frame: pd.DataFrame, x: str, y: str) -> None:
    import altair as alt

    plot = (
        alt.Chart(frame)
        .mark_bar(color="#9f1239", cornerRadiusEnd=6)
        .encode(
            x=alt.X(f"{y}:Q", title=y),
            y=alt.Y(f"{x}:N", sort="-x", title=None),
            tooltip=[x, y],
        )
        .properties(height=max(160, 36 * len(frame)))
    )
    st.altair_chart(plot, width="stretch")


@st.fragment(run_every=10)
def board() -> None:
    rows = read_events()
    views = sum(1 for row in rows if row.get("kind") == "view")
    visitors = len({row.get("sid") for row in rows if row.get("kind") == "view" and row.get("sid")})
    plays = sum(1 for row in rows if row.get("kind") == "play")
    eggs = sum(1 for row in rows if row.get("kind") == "egg")
    columns = st.columns(4)
    columns[0].metric("조회수", views)
    columns[1].metric("방문자", visitors)
    columns[2].metric("음악 재생", plays)
    columns[3].metric("이스터에그", eggs)

    if not rows:
        st.info("아직 기록이 없습니다. 달력에서 노래를 듣거나 이스터에그를 찾으면 여기에 쌓입니다.")
        return

    frame = pd.DataFrame(rows)
    frame["time"] = pd.to_datetime(frame["t"], errors="coerce")
    frame = frame.dropna(subset=["time"])
    frame["날짜"] = frame["time"].dt.strftime("%Y-%m-%d")

    daily = frame[frame["kind"] == "view"].groupby("날짜").size().reset_index(name="조회수")
    st.subheader("조회수")
    if daily.empty:
        st.caption("조회 기록이 없습니다.")
    else:
        chart(daily, "날짜", "조회수")

    songs = frame[frame["kind"] == "play"].groupby("detail").size().reset_index(name="재생")
    songs = songs.rename(columns={"detail": "곡"}).sort_values("재생", ascending=False)
    st.subheader("음악 재생")
    if songs.empty:
        st.caption("아직 재생된 곡이 없습니다.")
    else:
        chart(songs, "곡", "재생")

    egg_rows = []
    egg_frame = frame[frame["kind"] == "egg"]
    for number, label in EGG_LABELS.items():
        egg_rows.append({"이스터에그": label, "달성": int((egg_frame["detail"] == number).sum())})
    st.subheader("이스터에그")
    chart(pd.DataFrame(egg_rows), "이스터에그", "달성")

    recent = frame.sort_values("time", ascending=False).head(40).copy()
    recent["시간"] = recent["time"].dt.strftime("%Y-%m-%d %H:%M")
    recent["종류"] = recent["kind"].map(KIND_LABELS).fillna(recent["kind"])
    recent["내용"] = recent.apply(
        lambda row: EGG_LABELS.get(row["detail"], row["detail"]) if row["kind"] == "egg" else row["detail"],
        axis=1,
    )
    st.subheader("최근 기록")
    st.dataframe(
        recent[["시간", "종류", "내용"]],
        hide_index=True,
        width="stretch",
    )


def require_password() -> bool:
    if st.session_state.get("monitor_ok"):
        return True
    st.title("모니터링")
    st.caption("기록을 보려면 비밀번호가 필요합니다.")
    st.link_button("달력으로", app_root())
    with st.form("monitor_lock"):
        password = st.text_input("비밀번호", type="password")
        submitted = st.form_submit_button("들어가기", type="primary")
    if submitted and password == MONITOR_PASSWORD:
        st.session_state.monitor_ok = True
        st.rerun()
    if submitted:
        st.error("비밀번호가 맞지 않아요.")
    return False


def main() -> None:
    st.set_page_config(page_title="모니터링", page_icon="📊", layout="wide")
    if not require_password():
        return
    st.title("모니터링")
    st.caption("배포된 달력에서 생긴 조회, 재생, 이스터에그 기록입니다. 앱 서버가 다시 시작되면 이 기록은 처음부터 쌓입니다.")
    st.link_button("달력으로", app_root())
    board()
    st.subheader("건의함")
    notes = list(reversed(read_suggestions()))
    if not notes:
        st.caption("아직 올라온 글이 없어요.")
    else:
        table = pd.DataFrame(
            [
                {
                    "시간": str(note.get("t") or "")[:16].replace("T", " "),
                    "이름": note.get("name") or "익명",
                    "내용": note.get("body") or "",
                }
                for note in notes
            ]
        )
        st.dataframe(table, hide_index=True, width="stretch")


main()
