"""Notion 팀 달력을 크리스마스 분위기의 월간 달력으로 보여 준다."""

from __future__ import annotations

import base64
import calendar
import csv
import html
import io
import json
import random
import re
import unicodedata
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import streamlit as st
import streamlit.components.v1 as components

from mail_notice import notify_event, notify_suggestion
from monitor_log import add_suggestion, monitoring_href, note_view, read_suggestions, render_activity_bridge

_CAL_NAV = components.declare_component(
    "mlcal_nav",
    path=str(Path(__file__).resolve().parent / "calendar_nav"),
)

DATA_PATH = Path(__file__).with_name("events.json")
CATALOG_PATH = DATA_PATH.with_name("catalog.json")
SLACK_SHARE = "근태 공유"

PEOPLE = ["김은솔", "이가현", "손혜선", "권민욱", "서근태", "최인준", "박승용"]
PROJECT_ORDER = [
    "한고원 일자리매칭",
    "카카오 오픈플랫폼",
    "농수산대 전복종자",
    "농촌진흥청",
    "김제 스마트팜",
    "현대차 RAMP",
    "현대차 모터시스템제어변수추출",
    "풀무원 해수부 김생체",
]
KIND_ORDER = [
    "공휴일",
    "대체휴무",
    "정기미팅",
    "출장",
    "연차",
    "반차(오전)",
    "반차(오후)",
    "공가(건강검진 등)",
    "예비군",
    "회식",
    "동아리",
    "생일",
    "기타",
]
# (글자색, 배경색). 상태 색은 달력에서 한눈에 구분되도록 맞춘다.
KIND_STYLE = {
    "공휴일": ("#44403c", "#f5f5f4"),
    "대체휴무": ("#0f766e", "#ccfbf1"),
    "정기미팅": ("#5b21b6", "#ede9fe"),
    "출장": ("#9a3412", "#ffedd5"),
    "연차": ("#854d0e", "#fef3c7"),
    "반차(오전)": ("#854d0e", "#fef3c7"),
    "반차(오후)": ("#854d0e", "#fef3c7"),
    "공가(건강검진 등)": ("#1e3a8a", "#dbeafe"),
    "예비군": ("#3f3f46", "#e4e4e7"),
    "회식": ("#9f1239", "#ffe4e6"),
    "동아리": ("#065f46", "#d1fae5"),
    "생일": ("#86198f", "#fae8ff"),
    "기타": ("#14532d", "#ecfdf5"),
}
# Notion 달력이 사람 속성 색을 쓰므로 그 팔레트를 맞춰 둔다.
PERSON_STYLE = {
    "김은솔": ("#92400e", "#fde68a"),
    "이가현": ("#9d174d", "#fbcfe8"),
    "손혜선": ("#1e3a8a", "#bfdbfe"),
    "권민욱": ("#065f46", "#a7f3d0"),
    "서근태": ("#3f3f46", "#e4e4e7"),
    "최인준": ("#991b1b", "#fecaca"),
    "박승용": ("#5b21b6", "#ddd6fe"),
    "전부": ("#9a3412", "#fed7aa"),
}
EXTRA_PERSON_COLORS = [
    ("#9f1239", "#fecdd3"),
    ("#0f766e", "#99f6e4"),
    ("#1d4ed8", "#bfdbfe"),
    ("#a16207", "#fde68a"),
    ("#6d28d9", "#ddd6fe"),
    ("#be123c", "#fda4af"),
    ("#0369a1", "#bae6fd"),
    ("#3f6212", "#d9f99d"),
]
CATALOG_GROUPS = {"이름": "people", "프로젝트": "projects", "근무상태": "kinds"}
WEEKDAY = "월화수목금토일"
EN_MONTH = [
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
BULB_COLORS = ["#e11d48", "#fbbf24", "#16a34a", "#38bdf8", "#fb7185", "#f59e0b"]
QUERY_KEYS = ("y", "m", "d", "who", "kind", "proj", "q", "color", "edit")
MAX_CHIPS = 3

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Hahmlet:wght@500;600;700&family=Noto+Sans+KR:wght@400;500;600;700&family=Song+Myung&display=swap');

.stApp {
  background:
    radial-gradient(980px 460px at -8% -12%, rgba(190, 18, 60, .14), transparent 56%),
    radial-gradient(860px 420px at 108% -8%, rgba(20, 90, 50, .13), transparent 52%),
    linear-gradient(180deg, #fbf7ef 0%, #f3ecdf 100%);
  font-family: "Noto Sans KR", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif;
  color: #1c1917;
}
.block-container { padding-top: 4.6rem; padding-bottom: 3rem; max-width: 1180px; }
html[data-play-dock="1"] [data-testid="stMain"] .block-container {
  max-width: none;
  width: auto;
  margin-left: 20px;
  margin-right: 348px;
}
header[data-testid="stHeader"] {
  background: linear-gradient(180deg, rgba(251, 247, 239, .96) 0%, rgba(251, 247, 239, .88) 70%, rgba(251, 247, 239, 0) 100%);
}
footer { display: none; }
section[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stSidebarCollapseButton"],
[data-testid="collapsedControl"],
button[data-testid="stExpandSidebarButton"] {
  display: none !important;
}
.stApp button[data-testid="stBaseButton-secondary"],
.stApp button[kind="secondary"] {
  background: #fffdf8 !important;
  color: #143d2c !important;
  border: 1px solid rgba(20, 61, 44, .16) !important;
  border-radius: 999px !important;
  font-weight: 700 !important;
}
.stApp button[data-testid="stBaseButton-primary"],
.stApp button[kind="primary"] {
  background: #9f1239 !important;
  color: #fff !important;
  border: none !important;
  border-radius: 999px !important;
  font-weight: 700 !important;
}

.garland, .sleigh { pointer-events: none; }
.flake, .flyer { pointer-events: auto; cursor: pointer; }
.flake::after, .flyer::after { content: ""; position: absolute; inset: -12px; }
.flyer:hover, .flake:hover { filter: drop-shadow(0 0 10px rgba(224, 163, 26, .95)); }
.burst { position: fixed; z-index: 110; width: 0; height: 0; pointer-events: none; }
.burst i {
  position: absolute; left: 0; top: 0; width: 9px; height: 9px; margin: -4px 0 0 -4px;
  border-radius: 50%; animation: burst .65s ease-out forwards;
}
.burst b {
  position: absolute; left: 0; top: 0; color: #9f1239; font-size: 22px; font-weight: 900;
  animation: bang .7s ease-out forwards; text-shadow: 0 2px 0 #fff;
}
@keyframes burst {
  to { transform: translate(var(--dx), var(--dy)) scale(.3); opacity: 0; }
}
@keyframes bang {
  0% { opacity: 0; transform: translate(-50%, -40%) scale(.5); }
  35% { opacity: 1; transform: translate(-50%, -80%) scale(1.15); }
  100% { opacity: 0; transform: translate(-50%, -120%) scale(1); }
}
.burst.win i { width: 16px; height: 16px; margin: -8px 0 0 -8px; animation-duration: 1.15s; }
.burst.win i.ribbon { width: 8px; height: 18px; border-radius: 2px; }
.burst.win b {
  font-size: 84px; letter-spacing: -.04em; color: #9f1239;
  animation: jackpot 1.2s cubic-bezier(.2, 1.3, .3, 1) forwards;
  text-shadow: 0 4px 0 #fff, 0 0 24px #fbbf24;
}
.burst.win b.prize { top: 78px; font-size: 36px; color: #e0a31a; }
.win-flash {
  position: fixed; inset: 0; z-index: 108; pointer-events: none;
  background: radial-gradient(circle at center, rgba(255, 236, 170, .78), rgba(255, 255, 255, 0) 62%);
  animation: flash .85s ease-out forwards;
}
@keyframes jackpot {
  0% { opacity: 0; transform: translate(-50%, -50%) scale(.15) rotate(-12deg); }
  45% { opacity: 1; transform: translate(-50%, -80%) scale(1.45) rotate(4deg); }
  100% { opacity: 0; transform: translate(-50%, -140%) scale(1.7) rotate(0deg); }
}
@keyframes flash { to { opacity: 0; } }
.fortune.win {
  width: min(480px, calc(100vw - 28px));
  padding: 28px 28px 24px; text-align: center;
  border: 3px solid #e0a31a;
  background:
    radial-gradient(circle at 50% 0%, #ffe08a, transparent 46%),
    radial-gradient(circle at 0% 100%, #fecdd3, transparent 42%),
    linear-gradient(180deg, #fffaf0, #fff);
  box-shadow: 0 28px 70px rgba(159, 18, 57, .28), 0 0 0 8px rgba(224, 163, 26, .28);
  animation: win-pop .48s cubic-bezier(.16, 1.4, .36, 1);
}
.fortune.win .fortune-kicker { font-size: 15px; letter-spacing: .32em; }
.fortune.win .fortune-when { font-size: 13px; }
.fortune.win .fortune-title { margin-top: 10px; font-size: 48px; color: #9f1239; }
.fortune.win .fortune-body { margin-top: 8px; font-size: 24px; font-weight: 800; line-height: 1.45; }
.fortune-egg {
  margin: 14px 0 0; color: #9f1239;
  font-family: "Song Myung", "Hahmlet", serif;
  font-size: 22px; font-weight: 400; line-height: 1.45; word-break: keep-all;
}
.fortune-egg[hidden] { display: none !important; }
@keyframes win-pop {
  0% { transform: scale(.62); }
  100% { transform: none; }
}
.fortune {
  position: fixed; z-index: 120; width: min(340px, calc(100vw - 24px));
  max-height: min(460px, calc(100vh - 96px)); overflow: auto;
  padding: 16px 16px 14px; border-radius: 22px; color: #1c1917;
  background:
    radial-gradient(120px 60px at 100% 0%, #ffe4e6, transparent 72%),
    linear-gradient(180deg, #fffdf8, #fff6ea);
  border: 1px solid rgba(255, 255, 255, .94);
  box-shadow: 0 18px 40px rgba(90, 30, 20, .18);
}
.fortune[hidden] { display: none !important; }
.fortune-kicker { margin: 0; color: #9f1239; font-size: 11px; font-weight: 800; letter-spacing: .16em; }
.fortune-when { margin: 4px 0 0; color: #a8a29e; font-size: 12px; font-weight: 700; }
.fortune-title {
  margin: 8px 0 6px; font-family: "Song Myung", "Hahmlet", serif;
  font-size: 24px; font-weight: 400; line-height: 1.25; color: #143d2c;
}
.fortune-body { margin: 0; font-size: 14px; line-height: 1.55; font-weight: 600; white-space: pre-line; }
.fortune.intro {
  text-align: center;
  width: min(380px, calc(100vw - 24px));
  padding: 28px 26px 24px;
}
.fortune.intro .fortune-body {
  font-family: "Song Myung", "Hahmlet", serif;
  font-size: 22px; font-weight: 400; line-height: 1.65; color: #143d2c;
}
.flyer.photo.hyeseon { border-radius: 18px; }
.fortune-lines { margin: 10px 0 0; padding: 0; list-style: none; display: grid; gap: 7px; }
.fortune-lines li {
  display: grid; grid-template-columns: 32px minmax(0, 1fr); gap: 8px;
  align-items: start; font-size: 13px; line-height: 1.45; font-weight: 600;
}
.fortune-lines b { color: #9f1239; font-size: 11px; letter-spacing: .02em; padding-top: 2px; }
.fortune-extra { margin: 10px 0 0; color: #9f1239; font-size: 12px; font-weight: 800; line-height: 1.45; }
.fortune-close {
  position: absolute; top: 10px; right: 10px; width: 28px; height: 28px;
  border: 0; border-radius: 999px; background: #fff; color: #9f1239; cursor: pointer;
  font-weight: 800; box-shadow: inset 0 0 0 1px rgba(159, 18, 57, .16);
}
.flake {
  position: fixed;
  top: -16px;
  z-index: 30;
  border-radius: 50%;
  background: #f7fbff;
  box-shadow: 0 1px 2px rgba(80, 100, 130, .28), 0 0 8px rgba(255, 255, 255, .95);
  animation: fall linear infinite;
}
.flake.emoji {
  background: transparent;
  box-shadow: none;
  width: auto !important;
  height: auto !important;
  color: #fff;
  font-size: 15px;
  text-shadow: 0 1px 2px rgba(80, 100, 130, .35);
}
.sleigh {
  position: fixed;
  top: 13%;
  left: -8%;
  z-index: 31;
  font-size: 22px;
  animation: fly 26s linear infinite;
  filter: drop-shadow(0 6px 6px rgba(80, 40, 20, .18));
}
.flyer {
  position: fixed;
  left: 0;
  z-index: 32;
  line-height: 1;
  animation-timing-function: linear;
  animation-iteration-count: infinite;
  filter: drop-shadow(0 6px 6px rgba(80, 40, 20, .16));
  will-change: transform;
}
.flyer.east { animation-name: fly-right; }
.flyer.west { animation-name: fly-left; }
.flyer .face { display: inline-block; }
.flyer.east .face { transform: scaleX(-1); }
.flyer.convoy { letter-spacing: .08em; }
.flyer.photo {
  border-radius: 7px;
  overflow: hidden;
  background: #fff;
}
.flyer.photo img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  pointer-events: none;
}
.rudolph { position: relative; display: inline-block; }
.rudolph i {
  position: absolute;
  left: 16%;
  top: 46%;
  width: .26em;
  height: .26em;
  border-radius: 50%;
  background: #ff2a2a;
  box-shadow: 0 0 .4em .12em rgba(255, 40, 40, .95);
}
@keyframes fall {
  0% { transform: translate3d(0, -10vh, 0); }
  100% { transform: translate3d(var(--drift), 110vh, 0); }
}
@keyframes fly {
  0% { transform: translateX(0) translateY(0); }
  50% { transform: translateX(54vw) translateY(10px); }
  100% { transform: translateX(112vw) translateY(-6px); }
}
@keyframes fly-right {
  0% { transform: translate3d(-20vw, 0, 0); }
  25% { transform: translate3d(18vw, var(--bob, 16px), 0); }
  50% { transform: translate3d(52vw, calc(var(--bob, 16px) * -.55), 0); }
  75% { transform: translate3d(82vw, var(--bob, 16px), 0); }
  100% { transform: translate3d(120vw, 0, 0); }
}
@keyframes fly-left {
  0% { transform: translate3d(118vw, 0, 0); }
  25% { transform: translate3d(82vw, var(--bob, 16px), 0); }
  50% { transform: translate3d(48vw, calc(var(--bob, 16px) * -.55), 0); }
  75% { transform: translate3d(16vw, var(--bob, 16px), 0); }
  100% { transform: translate3d(-22vw, 0, 0); }
}
@keyframes sway {
  0%, 100% { transform: rotate(-8deg); }
  50% { transform: rotate(8deg); }
}
@keyframes twinkle {
  0%, 100% { opacity: 1; filter: brightness(1.25); }
  50% { opacity: .35; filter: brightness(.65); }
}
@media (prefers-reduced-motion: reduce) {
  .flake, .sleigh, .flyer, .garland i, .mark { animation: none !important; }
  .flake, .sleigh, .flyer { display: none; }
}

.hero { position: relative; z-index: 40; display: flex; flex-direction: column; margin: 0 0 6px; }
.carol {
  position: relative;
  z-index: 2;
  width: 100%;
  margin-top: 14px;
  display: grid;
  grid-template-columns: minmax(240px, 300px) minmax(0, 1fr);
  grid-template-areas:
    "top list"
    "must list"
    "now list"
    "bar list"
    "time list"
    "controls list"
    "similar list"
    "credit list";
  column-gap: 22px;
  align-items: start;
  padding: 16px 18px 12px;
  border-radius: 26px;
  background:
    radial-gradient(140px 70px at 100% 0%, #ffe4e6, transparent 70%),
    linear-gradient(180deg, #fffdf8, #fff4ea);
  border: 1px solid rgba(255, 255, 255, .92);
  box-shadow:
    0 16px 30px rgba(90, 48, 18, .1),
    inset 0 0 0 1px rgba(150, 90, 30, .08);
  color: #1c1917;
}
.carol-top { grid-area: top; display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; }
.carol-must { grid-area: must; }
.carol-now { grid-area: now; }
.carol-bar { grid-area: bar; }
.carol-time { grid-area: time; }
.carol-controls { grid-area: controls; }
.carol-similar { grid-area: similar; }
.carol-shelf { grid-area: list; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
.carol-credit { grid-area: credit; }
.carol-kicker {
  color: #9f1239; font-size: 11px; font-weight: 800; letter-spacing: .18em;
}
.carol-heading {
  margin: 1px 0 0;
  font-family: "Song Myung", "Hahmlet", serif;
  font-size: 28px; font-weight: 400; line-height: 1.1; color: #143d2c;
}
.carol-fold {
  border: 0; background: #fff; color: #9f1239; width: 32px; height: 32px;
  border-radius: 999px; font-weight: 800; cursor: pointer;
  box-shadow: inset 0 0 0 1px rgba(159, 18, 57, .16);
}
.carol-now {
  margin: 10px 0 6px; font-weight: 800; font-size: 14px; color: #143d2c;
  display: flex; align-items: flex-start; gap: 8px;
}
.carol-now-copy { min-width: 0; flex: 1; }
.carol-now-copy b,
.carol-now small { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.carol-now small { margin-top: 1px; color: #a8a29e; font-size: 11px; font-weight: 700; }
.carol-now-heart {
  flex: none; width: 34px; height: 34px; border: 0; border-radius: 999px; cursor: pointer;
  background: #fff; color: #d6d3d1; font-size: 16px;
  box-shadow: inset 0 0 0 1px rgba(159, 18, 57, .16);
}
.carol-now-heart.on { color: #9f1239; background: #ffe4e6; }
.carol-bar {
  height: 6px; border-radius: 99px; background: rgba(159, 18, 57, .12); cursor: pointer; overflow: hidden;
}
.carol-bar i { display: block; height: 100%; width: 0; background: #9f1239; border-radius: inherit; }
.carol-time { display: flex; justify-content: space-between; margin-top: 4px; color: #a8a29e; font-size: 11px; font-weight: 700; }
.carol-controls { display: flex; justify-content: center; gap: 8px; margin: 8px 0; }
.carol-controls button {
  width: 36px; height: 36px; border: 0; border-radius: 999px; cursor: pointer;
  background: #fff; color: #143d2c; font-size: 14px;
  box-shadow: inset 0 0 0 1px rgba(20, 61, 44, .12);
}
.carol-controls button.play { width: 44px; background: #9f1239; color: #fffdf8; box-shadow: none; font-size: 16px; }
.carol-list {
  list-style: none; margin: 0; padding: 0; overflow: auto; min-height: 0;
  display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 6px; align-content: start;
}
.carol-list button {
  width: 100%; text-align: left; border: 0; cursor: pointer;
  padding: 8px 10px; border-radius: 14px; color: #1c1917;
  background: rgba(255, 255, 255, .62);
}
.carol-list button.on { background: #fef3c7; }
.carol-list li { position: relative; }
.carol-list .carol-section {
  grid-column: 1 / -1; margin: 4px 2px 0; color: #9f1239;
  font-size: 11px; font-weight: 800; letter-spacing: .08em;
}
.carol-list button[data-index] { padding-right: 36px; }
.carol-list .carol-heart {
  position: absolute; top: 6px; right: 6px; z-index: 1;
  width: 28px; height: 28px; padding: 0; border: 0; border-radius: 999px;
  background: rgba(255, 255, 255, .92); color: #d6d3d1; cursor: pointer; font-size: 14px;
  box-shadow: inset 0 0 0 1px rgba(159, 18, 57, .12);
}
.carol-list .carol-heart.on { color: #9f1239; background: #ffe4e6; }
.carol-list b { display: block; font-size: 13px; }
.carol-list span { display: block; color: #a8a29e; font-size: 11px; font-weight: 700; }
.carol-list span.fav-note,
.carol-now .fav-note {
  display: block; margin-top: 3px; color: #9f1239; font-size: 11px; font-weight: 800; font-style: normal;
}
.fav-note[hidden] { display: none !important; }
.carol-who { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.carol-who span { color: #9f1239; font-size: 11px; font-weight: 800; letter-spacing: .08em; }
.carol-who select {
  border: 0; border-radius: 999px; padding: 6px 10px; max-width: 140px;
  background: #fff; color: #143d2c; font-weight: 800; font-size: 12px;
  box-shadow: inset 0 0 0 1px rgba(20, 61, 44, .12);
}
.carol-taste-note { margin: 0; color: #a8a29e; font-size: 11px; font-weight: 700; line-height: 1.45; }
.carol-similar { margin-top: 8px; }
.carol-similar[hidden] { display: none !important; }
.carol-similar > span { display: block; color: #9f1239; font-size: 11px; font-weight: 800; letter-spacing: .08em; }
.carol-similar-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.carol-similar-row button {
  border: 0; cursor: pointer; border-radius: 999px; padding: 5px 10px;
  background: #fff; color: #143d2c; font-size: 12px; font-weight: 800;
  box-shadow: inset 0 0 0 1px rgba(20, 61, 44, .12);
}
.carol-credit { margin: 8px 2px 0; color: #a8a29e; font-size: 10px; line-height: 1.4; }
.carol-credit a { color: #9f1239; text-decoration: none; font-weight: 700; }
.play-studio {
  margin-top: 14px;
  padding: 16px 14px 14px;
  border-radius: 26px;
  background:
    radial-gradient(120px 70px at 100% 0%, #ffe4e6, transparent 70%),
    linear-gradient(180deg, #fffdf8, #fff4ea);
  border: 1px solid rgba(255, 255, 255, .92);
  box-shadow:
    0 16px 30px rgba(90, 48, 18, .1),
    inset 0 0 0 1px rgba(150, 90, 30, .08);
  color: #1c1917;
}
.play-studio.is-docked {
  position: fixed;
  z-index: 46;
  top: 72px;
  right: 16px;
  width: 312px;
  max-height: calc(100vh - 88px);
  margin: 0;
  overflow: auto;
}
.play-title {
  margin: 2px 0 0;
  font-family: "Song Myung", "Hahmlet", serif;
  font-size: 26px; font-weight: 400; line-height: 1.25; color: #143d2c;
}
.play-note { margin: 6px 0 0; color: #a8a29e; font-size: 11px; font-weight: 700; line-height: 1.45; }
.play-new { display: flex; gap: 6px; margin-top: 12px; }
.play-new input {
  flex: 1; min-width: 0; border: 0; border-radius: 999px; padding: 8px 12px;
  background: #fff; color: #1c1917; font: 700 13px/1.2 "Noto Sans KR", sans-serif;
  box-shadow: inset 0 0 0 1px rgba(20, 61, 44, .12);
}
.play-new button,
.play-actions button,
.play-add button {
  border: 0; border-radius: 999px; cursor: pointer; padding: 8px 12px;
  background: #9f1239; color: #fffdf8; font: 800 12px/1 "Noto Sans KR", sans-serif;
}
.play-actions button.ghost,
.play-add button.ghost {
  background: #fff; color: #143d2c;
  box-shadow: inset 0 0 0 1px rgba(20, 61, 44, .12);
}
.play-actions button:disabled { opacity: .4; cursor: default; }
.carol > .play-studio { grid-column: 1 / -1; }
.play-empty { margin: 12px 2px 0; color: #78716c; font-size: 13px; font-weight: 700; line-height: 1.5; }
.play-card {
  margin-top: 10px; padding: 10px 10px 12px; border-radius: 18px;
  background: rgba(255, 255, 255, .78);
  box-shadow: inset 0 0 0 1px rgba(120, 90, 40, .12);
}
.play-card.on { box-shadow: inset 0 0 0 2px #143d2c; }
.play-card h3 { margin: 0; font-size: 14px; font-weight: 800; color: #143d2c; }
.play-card .play-meta { margin-top: 2px; color: #a8a29e; font-size: 11px; font-weight: 700; }
.play-actions, .play-add { display: flex; gap: 6px; margin-top: 8px; }
.play-add select {
  flex: 1; min-width: 0; border: 0; border-radius: 999px; padding: 6px 8px;
  background: #fff; color: #143d2c; font: 700 12px/1.2 "Noto Sans KR", sans-serif;
  box-shadow: inset 0 0 0 1px rgba(20, 61, 44, .12);
}
.play-songs { list-style: none; margin: 8px 0 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.play-songs li { display: flex; align-items: center; gap: 4px; }
.play-songs button.song {
  flex: 1; min-width: 0; text-align: left; border: 0; cursor: pointer;
  padding: 4px 6px; border-radius: 8px; background: transparent; color: #1c1917;
  font: 800 13px/1.3 "Noto Sans KR", sans-serif;
}
.play-songs button.song small { display: block; color: #a8a29e; font-size: 11px; font-weight: 700; }
.play-songs button.x {
  flex: none; width: 24px; height: 24px; padding: 0; border: 0; border-radius: 999px; cursor: pointer;
  background: #fff; color: #a8a29e; font-weight: 800;
  box-shadow: inset 0 0 0 1px rgba(120, 90, 40, .16);
}
.carol.is-collapsed .play-studio { display: none; }
.carol-tools { display: flex; align-items: center; gap: 6px; }
.today-badge {
  display: inline-block; margin-top: 4px; margin-right: 4px; padding: 1px 7px; border-radius: 999px;
  background: #9f1239; color: #fffdf8; font-size: 10px; font-weight: 800; letter-spacing: .04em;
}
.carol-list span.today-badge { color: #fffdf8; }
.carol-list span.today-badge.yesterday { background: #143d2c; }
.carol-list button.today { box-shadow: inset 0 0 0 1.5px #e0a31a; }
.carol-list button.yesterday { box-shadow: inset 0 0 0 1.5px #143d2c; }
.carol-list button.mine { box-shadow: inset 0 0 0 1.5px #9f1239; }
.carol-must {
  display: block; width: 100%; margin-top: 10px; padding: 8px 10px;
  border: 0; border-radius: 14px; cursor: pointer; text-align: left; color: #1c1917;
  background: rgba(255, 255, 255, .72);
  box-shadow: inset 0 0 0 1.5px #e0a31a;
}
.carol-must[hidden] { display: none; }
.carol-must b { display: block; font-size: 13px; font-weight: 800; }
.carol-must small { display: block; margin-top: 1px; color: #a8a29e; font-size: 11px; font-weight: 700; }
.must-badge {
  display: block; margin-top: 6px; padding: 5px 10px; border-radius: 999px;
  background: #9f1239; color: #fffdf8; font-size: 12px; font-weight: 800; text-align: center;
}
.carol-must.on { background: #fef3c7; }
.egg {
  position: fixed; z-index: 130; left: 50%; top: 50%;
  width: min(460px, calc(100vw - 28px)); padding: 32px 28px 26px; text-align: center;
  border-radius: 28px; border: 3px solid #e0a31a; color: #1c1917;
  background:
    radial-gradient(circle at 50% 0%, #ffe08a, transparent 46%),
    radial-gradient(circle at 0% 100%, #fecdd3, transparent 42%),
    linear-gradient(180deg, #fffaf0, #fff);
  box-shadow: 0 28px 70px rgba(159, 18, 57, .28), 0 0 0 8px rgba(224, 163, 26, .28);
  transform: translate(-50%, -50%);
  animation: win-pop .48s cubic-bezier(.16, 1.4, .36, 1);
}
.egg[hidden] { display: none !important; }
.egg-kicker { margin: 0; color: #9f1239; font-size: 13px; font-weight: 800; letter-spacing: .28em; }
.egg h3 {
  margin: 14px 0 0; font-family: "Song Myung", "Hahmlet", serif;
  font-size: 32px; font-weight: 400; line-height: 1.45; color: #9f1239;
  word-break: keep-all;
}
.carol-stop { display: none; }
.carol.is-collapsed {
  display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
}
.carol.is-collapsed .carol-top { flex: none; }
.carol.is-collapsed .carol-must,
.carol.is-collapsed .carol-time,
.carol.is-collapsed .carol-controls,
.carol.is-collapsed .carol-similar,
.carol.is-collapsed .carol-shelf,
.carol.is-collapsed .carol-list,
.carol.is-collapsed .carol-credit { display: none; }
.carol.is-collapsed .carol-now {
  flex: 0 1 180px; margin: 0; font-size: 13px;
}
.carol.is-collapsed .carol-now small,
.carol.is-collapsed .carol-now .fav-note { display: none; }
.carol.is-collapsed .carol-bar { flex: 1 1 120px; margin: 0; }
.carol.is-collapsed .carol-stop {
  display: inline-flex; align-items: center; justify-content: center;
  height: 34px; padding: 0 14px; border: 0; border-radius: 999px; cursor: pointer;
  background: #9f1239; color: #fffdf8; font-size: 13px; font-weight: 800;
}
.carol.is-collapsed .carol-stop:disabled { opacity: .4; cursor: default; }
.brand {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  padding: 16px 28px 16px 24px;
  border-radius: 30px;
  background:
    radial-gradient(180px 90px at 0% 0%, #fff4d6, transparent 72%),
    linear-gradient(180deg, #fffdf8, #fff6e8);
  border: 1px solid rgba(255, 255, 255, .92);
  box-shadow:
    0 16px 30px rgba(90, 48, 18, .08),
    inset 0 0 0 1px rgba(150, 90, 30, .08);
}
.brand-main { display: flex; align-items: center; min-width: 0; }
.hero-copy { min-width: 0; padding: 2px 2px 2px 0; }
.kicker {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #9f1239;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .26em;
}
.monitor-link {
  letter-spacing: 0;
  padding: 4px 10px;
  border-radius: 999px;
  background: #9f1239;
  color: #fffdf8;
  font-size: 11px;
  font-weight: 800;
  line-height: 1.2;
  text-decoration: none;
}
.monitor-link:hover { background: #881337; }
div[data-testid="stCustomComponentV1"] {
  height: 0 !important;
  min-height: 0 !important;
  margin: 0 !important;
  overflow: hidden;
}
.kicker:before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #9f1239;
  box-shadow: 0 0 0 3px rgba(159, 18, 57, .12);
}
.hero h1 {
  display: flex; align-items: center; gap: 12px;
  margin: 0;
  font-family: "Song Myung", "Hahmlet", "Apple SD Gothic Neo", serif;
  font-size: 52px;
  font-weight: 400;
  line-height: 1.15;
  letter-spacing: .01em;
  color: #143d2c;
}
.nest { display: inline-flex; align-items: flex-end; gap: 7px; }
.nest i {
  width: 18px; height: 24px;
  border-radius: 50% 50% 48% 48% / 60% 60% 40% 40%;
  background: #f4f1ea;
  box-shadow: inset 0 0 0 1.5px #b9b1a6;
}
.nest i.lit {
  background: radial-gradient(circle at 42% 38%, #fffceb 0%, #ffe08a 48%, #f6b73c 100%);
  box-shadow:
    inset 0 0 0 1.5px rgba(176, 104, 16, .55),
    inset 5px 4px 0 rgba(255, 255, 255, .55),
    0 0 8px 2px rgba(255, 214, 102, .95),
    0 0 16px 5px rgba(224, 163, 26, .4);
}
.egg-flyer {
  position: fixed; z-index: 140; pointer-events: none;
  border-radius: 50% 50% 48% 48% / 60% 60% 40% 40%;
  background: rgba(255, 253, 248, .96);
  box-shadow: inset 0 0 0 1.5px rgba(120, 90, 40, .45), inset 5px 4px 0 rgba(255, 255, 255, .8);
}
.egg-flyer.lit {
  background: radial-gradient(circle at 42% 38%, #fffceb 0%, #ffe08a 42%, #f6b73c 100%);
  box-shadow:
    inset 0 0 0 1.5px rgba(176, 104, 16, .55),
    inset 6px 5px 0 rgba(255, 255, 255, .55),
    0 0 18px 6px rgba(255, 214, 102, .95),
    0 0 40px 14px rgba(224, 163, 26, .5);
  animation: egg-glow .4s ease-out;
}
@keyframes egg-glow {
  0% { filter: brightness(1.9); }
  100% { filter: brightness(1); }
}
.sub {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin: 5px 0 0;
  color: #78716c;
  font-size: 13px;
  font-weight: 600;
}
.sub i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: #e0a31a;
  box-shadow: 0 0 0 2px rgba(224, 163, 26, .18);
}
.brand-aside { margin-left: auto; padding-right: 10px; text-align: right; }
.brand-aside b {
  display: block;
  font-family: "Hahmlet", "Song Myung", serif;
  font-size: 28px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: -.03em;
  color: #143d2c;
}
.brand-aside span {
  display: block;
  margin-top: 5px;
  color: #a8a29e;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: .2em;
}
.count-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 14px;
}
.xmas-pill {
  --wash: #fff;
  --ink: #143d2c;
  --accent: #143d2c;
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1 1 220px;
  min-height: 62px;
  padding: 8px 12px 8px 8px;
  border-radius: 18px;
  text-decoration: none;
  color: #1c1917;
  background:
    radial-gradient(18px 18px at 92% 0%, rgba(255, 255, 255, .9), transparent 70%),
    linear-gradient(180deg, rgba(255, 253, 248, .96), var(--wash));
  border: 1px solid rgba(255, 255, 255, .8);
  box-shadow:
    0 12px 24px rgba(80, 40, 20, .08),
    inset 0 0 0 1px rgba(120, 70, 30, .08);
}
.xmas-pill.dinner { --wash: #ffe4e6; --ink: #9f1239; --accent: #9f1239; }
.xmas-pill.eve { --wash: #ffedd5; --ink: #9a3412; --accent: #c2410c; }
.xmas-pill.xmas { --wash: #dcfce7; --ink: #14532d; --accent: #166534; }
.xmas-pill.year { --wash: #fef3c7; --ink: #854d0e; --accent: #a16207; }
.xmas-ico {
  width: 40px;
  height: 40px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 14px;
  background: var(--ink);
  color: #fff;
  font-size: 20px;
  box-shadow: inset 0 -3px 0 rgba(0, 0, 0, .16), 0 6px 12px rgba(80, 30, 20, .12);
}
.xmas-copy { display: flex; flex-direction: column; min-width: 0; line-height: 1.15; }
.xmas-name { font-size: 13px; font-weight: 800; letter-spacing: -.02em; }
.xmas-when { margin-top: 3px; font-size: 11px; font-weight: 600; color: #78716c; }
.xmas-d {
  margin-left: auto;
  font-family: "Hahmlet", "Song Myung", serif;
  font-size: 20px;
  line-height: 1;
  font-weight: 700;
  color: var(--accent);
  letter-spacing: -.04em;
}
.xmas-pill:hover {
  transform: translateY(-2px);
  box-shadow:
    0 16px 28px rgba(80, 40, 20, .12),
    inset 0 0 0 1px rgba(120, 70, 30, .12);
}
.xmas-pill:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }

.stack { display: flex; flex-direction: column; gap: 16px; margin-top: 8px; }
.board {
  background: rgba(255, 253, 248, .9);
  border: 1px solid rgba(180, 140, 70, .18);
  border-radius: 28px;
  padding: 14px 14px 16px;
  box-shadow: 0 22px 50px rgba(80, 40, 10, .07);
}
.garland { position: relative; display: flex; justify-content: space-between; padding: 0 8px 8px; }
.garland::before {
  content: "";
  position: absolute; left: 10px; right: 10px; top: 0; height: 2px;
  background: #14532d; opacity: .35;
}
.garland i {
  width: 10px; height: 14px; display: block;
  border-radius: 0 0 8px 8px;
  background: currentColor;
  box-shadow: 0 0 10px currentColor;
  animation: twinkle 1.5s ease-in-out infinite;
}
.board-head {
  display: flex; justify-content: space-between; align-items: flex-end; gap: 12px;
  padding: 2px 8px 12px; margin-bottom: 8px;
  border-bottom: 1px solid rgba(182, 137, 58, .35);
}
.en {
  font-size: 11px; letter-spacing: .18em; color: #b6893a; font-weight: 800;
}
.board-head h2 {
  margin: 0;
  font-family: "Hahmlet", "Song Myung", serif;
  font-size: 32px; color: #143d2c; letter-spacing: -.03em;
}
.board-head h2 em {
  font-style: normal; font-size: 14px; color: #78716c; margin-left: 8px;
  font-family: "Noto Sans KR", sans-serif; font-weight: 600;
}
.stats { display: flex; flex-wrap: wrap; gap: 6px; justify-content: flex-end; max-width: 520px; }
.stat {
  display: inline-flex; align-items: center; gap: 6px;
  background: #fff; border-radius: 999px; padding: 4px 10px;
  font-size: 12px; color: #44403c; border: 1px solid #efe4d2; font-weight: 700;
  text-decoration: none; cursor: pointer;
}
.stat:hover { border-color: #b6893a; }
.stat i { width: 8px; height: 8px; border-radius: 50%; display: block; }
.stat .tick {
  width: 13px; height: 13px; border-radius: 4px; border: 1.5px solid #a8a29e;
  display: inline-grid; place-items: center; flex: none;
}
.stat.on { border-color: #143d2c; background: #f4faf6; }
.stat.on .tick { border-color: #143d2c; background: #143d2c; }
.stat.on .tick::after { content: "✓"; color: #fff; font-size: 9px; line-height: 1; }
.stat.off { opacity: .45; }
.stat.quiet { color: #a8a29e; }

.cal-scroll { overflow-x: auto; padding-bottom: 2px; }
.cal { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; min-width: 740px; }
.wd {
  text-align: center; font-size: 12px; font-weight: 600; color: #78716c; padding: 4px 0 6px;
  font-family: "Hahmlet", "Song Myung", serif;
}
.wd.sun { color: #be123c; }
.wd.sat { color: #1d4ed8; }
.cell {
  position: relative;
  min-height: 108px;
  padding: 7px;
  border-radius: 14px;
  background: rgba(255, 255, 255, .9);
  border: 1px solid rgba(120, 90, 40, .08);
  display: flex; flex-direction: column;
  text-decoration: none; color: inherit;
  min-width: 0;
}
.cell:hover { background: #fff; border-color: rgba(182, 137, 58, .55); }
.cell:focus-visible { outline: 2px solid #b6893a; outline-offset: 2px; }
.day-fill { position: absolute; inset: 0; z-index: 1; border-radius: inherit; }
.day-fill:focus-visible { outline: 2px solid #b6893a; outline-offset: 2px; }
.top, .evs { position: relative; z-index: 2; pointer-events: none; }
.cell.out { background: transparent; border-color: transparent; }
.cell.out:hover { background: rgba(255, 255, 255, .55); }
.cell.today { background: #fff6f7; border-color: rgba(159, 18, 57, .28); }
.cell.on { box-shadow: inset 0 0 0 2px #143d2c; }
.cell.xmas {
  background:
    radial-gradient(circle at 88% 88%, rgba(225, 29, 72, .16), transparent 46%),
    #fff7f7;
}
.top { display: flex; align-items: center; justify-content: space-between; gap: 4px; }
.num {
  width: 24px; height: 24px; display: inline-grid; place-items: center;
  border-radius: 99px;
  font-family: "Hahmlet", "Song Myung", serif;
  font-size: 13px; font-weight: 600;
}
.num.sun { color: #be123c; }
.num.sat { color: #1d4ed8; }
.cell.out .num { color: #d6d3d1; }
.cell.today .num { background: #9f1239; color: #fff !important; }
.mark { font-size: 14px; animation: sway 2.6s ease-in-out infinite; transform-origin: 50% 100%; }
.evs { display: flex; flex-direction: column; gap: 3px; margin-top: 6px; min-width: 0; }
.chip {
  display: flex; align-items: center; gap: 4px;
  border-radius: 7px; padding: 2px 6px;
  font-size: 11px; font-weight: 700; line-height: 1.35;
  border: 1px solid rgba(28, 25, 23, .06);
  min-width: 0;
  color: inherit;
  text-decoration: none;
  cursor: pointer;
  pointer-events: auto;
}
.chip:hover { filter: brightness(.97); }
.chip span {
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  white-space: normal;
  min-width: 0;
}
.dots { display: inline-flex; gap: 2px; flex: none; }
.dot { width: 6px; height: 6px; border-radius: 99px; display: block; }
.more { font-size: 11px; color: #78716c; font-weight: 800; padding-left: 2px; }

.detail { margin-top: 14px; padding-top: 14px; border-top: 1px dashed rgba(182, 137, 58, .5); }
.sheet { margin-top: 16px; }
.sheet-title {
  display: flex; align-items: center; gap: 8px;
  margin: 0 0 8px; font-size: 15px; font-weight: 800; color: #1e3a8a;
}
.sheet-title i { width: 3px; height: 16px; border-radius: 99px; background: #2563eb; display: block; }
.sheet-scroll { overflow-x: auto; }
.sheet-table {
  width: 100%; min-width: 640px; border-collapse: separate; border-spacing: 0;
  background: #fff; border: 1px solid #e7e5e4; border-radius: 12px; overflow: hidden;
  font-size: 13px;
}
.sheet-table th {
  text-align: left; font-weight: 700; color: #64748b; background: #f8fafc;
  padding: 10px 12px; border-bottom: 1px solid #e7e5e4; white-space: nowrap;
}
.sheet-table td {
  padding: 10px 12px; border-top: 1px solid #f1f5f9; color: #1c1917; vertical-align: middle;
}
.sheet-table tr:hover td { background: #f8fafc; }
.sheet-table a { color: #1d4ed8; font-weight: 700; text-decoration: none; }
.sheet-table a:hover { text-decoration: underline; }
.detail-kicker { font-size: 11px; letter-spacing: .14em; color: #b6893a; font-weight: 800; }
.detail-title {
  margin: 2px 0 10px;
  font-family: "Hahmlet", "Song Myung", serif;
  font-size: 22px; color: #143d2c;
}
.today-flag {
  display: inline-block; margin-left: 8px; vertical-align: 3px;
  background: #9f1239; color: #fff; border-radius: 999px;
  font-family: "Noto Sans KR", sans-serif;
  font-size: 11px; font-weight: 800; padding: 2px 8px;
}
.dcards { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 8px; }
.dcard {
  display: block;
  background: #fff; border-radius: 14px; padding: 12px 14px;
  border: 1px solid rgba(120, 90, 40, .1); border-left: 4px solid #143d2c;
  color: inherit; text-decoration: none; cursor: pointer;
}
.dcard:hover { border-color: #b6893a; }
.dkind {
  display: inline-flex; border-radius: 999px; padding: 2px 8px;
  font-size: 11px; font-weight: 800;
}
.dcard h3 { margin: 6px 0 4px; font-size: 15px; line-height: 1.4; word-break: keep-all; }
.dmeta { margin: 0; color: #57534e; font-size: 13px; word-break: keep-all; }
.empty { display: flex; gap: 12px; align-items: center; padding: 4px 4px 2px; }
.empty-ico { font-size: 28px; }
.empty b { display: block; color: #143d2c; }
.empty p { margin: 2px 0 0; color: #78716c; font-size: 14px; }

.agenda h3 {
  margin: 2px 8px 10px;
  font-family: "Hahmlet", "Song Myung", serif;
  font-size: 22px; color: #143d2c;
}
.ag {
  display: flex; gap: 12px; align-items: center;
  padding: 10px 12px; margin-top: 8px;
  border-radius: 16px; background: rgba(255, 255, 255, .82);
  text-decoration: none; color: inherit;
  border: 1px solid rgba(120, 90, 40, .1);
}
.ag:hover { border-color: #b6893a; background: #fff; }
.ag.on { border-color: #143d2c; background: #f4faf6; }
.ag-date { width: 58px; flex: none; text-align: center; color: #143d2c; }
.ag-date b {
  display: block; font-size: 22px; line-height: 1;
  font-family: "Hahmlet", "Song Myung", serif;
}
.ag-date span { font-size: 11px; color: #78716c; font-weight: 700; }
.ag-body { min-width: 0; }
.ag-title { font-weight: 700; word-break: keep-all; }
.ag-meta { color: #57534e; font-size: 13px; margin-top: 2px; word-break: keep-all; }
.colophon {
  margin: 28px 4px 8px; padding: 18px 18px 16px; text-align: center;
  border-radius: 22px; color: #57534e;
  background:
    radial-gradient(120px 50px at 50% 0%, #ffe4e6, transparent 70%),
    rgba(255, 253, 248, .72);
  border: 1px solid rgba(120, 90, 40, .12);
}
.colophon b {
  display: block; margin: 0; color: #9f1239; letter-spacing: .14em;
  font-size: 11px; font-weight: 800;
}
.colophon p {
  margin: 8px 0 0; font-family: "Song Myung", "Hahmlet", serif;
  font-size: 18px; line-height: 1.45; color: #143d2c; word-break: keep-all;
}
.colophon span { display: block; margin-top: 8px; font-size: 13px; font-weight: 700; line-height: 1.5; }
.suggest-list { display: grid; gap: 8px; margin: 4px 0 18px; }
.suggest-card {
  padding: 12px 14px; border-radius: 16px; text-align: left;
  background: rgba(255, 253, 248, .9);
  border: 1px solid rgba(120, 90, 40, .12);
}
.suggest-card b { color: #9f1239; font-size: 13px; }
.suggest-card time { margin-left: 8px; color: #a8a29e; font-size: 12px; font-weight: 700; }
.suggest-card p {
  margin: 6px 0 0; color: #1c1917; font-size: 15px; line-height: 1.55;
  white-space: pre-wrap; word-break: keep-all;
}
.suggest-empty { margin: 0 2px 16px; color: #78716c; font-weight: 600; }
.st-key-suggest_name input,
.st-key-suggest_body textarea {
  font-size: 16px !important; font-weight: 600 !important; letter-spacing: 0 !important;
}

.legend { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; }
.key {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12px; color: #44403c; background: #fff;
  border-radius: 999px; padding: 3px 8px 3px 6px;
  border: 1px solid rgba(120, 90, 40, .12); font-weight: 700;
}
.key i { width: 10px; height: 10px; border-radius: 99px; border: 1.5px solid; display: block; }

.reg-kicker {
  font-size: 12px; font-weight: 800; letter-spacing: .16em; color: #9f1239;
}
.reg-date {
  font-family: "Hahmlet", "Song Myung", serif; font-size: 28px; line-height: 1.25;
  color: #143d2c; margin: 2px 0 8px;
}
.prop-label { font-size: 14px; font-weight: 700; color: #78716c; }
.reg-hint { margin: 4px 2px 12px; color: #78716c; font-weight: 600; }
section[data-testid="stMain"] [data-testid="stTextInput"] input {
  font-size: 22px; font-weight: 700; letter-spacing: -.02em;
}

@media (max-width: 800px) {
  .carol {
    grid-template-columns: 1fr;
    grid-template-areas: "top" "must" "now" "bar" "time" "controls" "similar" "list" "credit";
  }
}
@media (max-width: 720px) {
  .brand { padding-right: 16px; }
  .brand-aside { display: none; }
  .hero h1 { font-size: 36px; }
  .count-row { margin-top: 10px; }
  .xmas-pill { flex-basis: calc(50% - 10px); }
  .board-head { flex-direction: column; align-items: flex-start; }
  .stats { justify-content: flex-start; }
}
"""


@dataclass
class Filters:
    who: list[str]
    kinds: list[str]
    projects: list[str]
    query: str
    color_mode: str

    @property
    def active(self) -> bool:
        return bool(self.who or self.kinds or self.projects or self.query.strip())


def h(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def suggestion_when(value: object) -> str:
    text = str(value or "")
    if len(text) >= 16:
        return text[5:16].replace("T", " ")
    return text


def render_suggestion_box() -> None:
    st.markdown(
        "<div class='reg-kicker'>건의함</div>"
        "<p class='reg-hint'>달력에 대한 의견을 남겨 주세요. 남긴 글은 아래에 바로 보입니다.</p>",
        unsafe_allow_html=True,
    )
    with st.form("suggestion", clear_on_submit=True):
        name = st.text_input("이름", key="suggest_name", placeholder="비워 두면 익명")
        body = st.text_area("내용", key="suggest_body", placeholder="여기에 건의를 적어 주세요", height=110)
        submitted = st.form_submit_button("남기기", type="primary")
    if submitted:
        saved = add_suggestion(name, body)
        if saved:
            st.success("건의함에 넣었어요.")
            mail_error = notify_suggestion(str(saved.get("name") or "익명"), str(saved.get("body") or ""), str(saved.get("t") or ""))
            if mail_error:
                st.warning(mail_error)
            else:
                st.caption("rmsxo0606@naver.com 으로 메일을 보냈어요.")
        else:
            st.warning("내용을 적어 주세요.")
    notes = list(reversed(read_suggestions()))
    if not notes:
        st.markdown("<p class='suggest-empty'>아직 올라온 글이 없어요.</p>", unsafe_allow_html=True)
        return
    cards = []
    for note in notes:
        cards.append(
            "<article class='suggest-card'>"
            f"<b>{h(note.get('name') or '익명')}</b>"
            f"<time>{h(suggestion_when(note.get('t')))}</time>"
            f"<p>{h(note.get('body'))}</p>"
            "</article>"
        )
    st.html("<div class='suggest-list'>" + "".join(cards) + "</div>")


def events_csv(events: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["제목", "시작", "끝", "이름", "근무상태", "프로젝트", "내용"])
    ordered = sorted(events, key=lambda event: (event["start"].isoformat(), event.get("title", "")))
    for event in ordered:
        names = [person for person in event["people"] if person != "전부"]
        if "전부" in event["people"]:
            names = ["전부", *names]
        writer.writerow([
            event.get("title") or "",
            event["start"].isoformat(),
            event["end"].isoformat(),
            ", ".join(names),
            event.get("kind") or "",
            ", ".join(event.get("projects") or []),
            event.get("note") or "",
        ])
    return "\ufeff" + buffer.getvalue()


def load_bundle() -> list[dict]:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    events = []
    for item in payload["events"]:
        event = dict(item)
        event["start"] = date.fromisoformat(event["start"])
        event["end"] = date.fromisoformat(event["end"])
        event["people"] = list(event.get("people") or [])
        event["projects"] = list(event.get("projects") or [])
        event["kind"] = event.get("kind") or "기타"
        event["note"] = event.get("note") or ""
        events.append(event)
    return events


def coerce_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def compose_title(kind: str, people: list[str], projects: list[str]) -> str:
    names = [person for person in people if person != "전부"]
    if "전부" in people:
        names = ["전부", *names]
    who = ", ".join(names)
    project = ", ".join(projects)
    if kind and who and project:
        return f"[{kind}] {who} - {project}"
    if kind and who:
        return f"[{kind}] {who}"
    if kind and project:
        return f"[{kind}] - {project}"
    if kind:
        return f"[{kind}]"
    return who or project or "새 일정"


def slack_kind_label(kind: str) -> str:
    if kind in {"반차(오전)", "반차(오후)"}:
        return "연차"
    return kind or "기타"


def slack_detail(title: str, kind: str, people: list[str], projects: list[str]) -> str:
    cleaned = title.strip()
    if not cleaned or cleaned == compose_title(kind, people, projects):
        if projects:
            return ", ".join(projects)
        if slack_kind_label(kind) == "연차":
            return "개인 연차"
        return kind or "일정"
    note = compose_note(cleaned, people)
    return note or cleaned


def slack_schedule(start: date, end: date, kind: str) -> str:
    suffix = {"반차(오전)": "오전반차", "반차(오후)": "오후반차"}.get(kind, "")

    def one(day: date) -> str:
        text = f"{day.month}/{day.day}({WEEKDAY[day.weekday()]})"
        return f"{text} {suffix}" if suffix else text

    if end < start:
        end = start
    if start == end or not suffix or (end - start).days > 6:
        if start == end:
            return one(start)
        return f"{one(start)} ~ {one(end)}"
    days = [(start + timedelta(days=offset)) for offset in range((end - start).days + 1)]
    return ", ".join(one(day) for day in days)


def slack_names(people: list[str]) -> str:
    names = [person for person in people if person != "전부"]
    if "전부" in people:
        names = ["전부", *names]
    return ", ".join(names)


def slack_message(kind: str, title: str, people: list[str], projects: list[str], start: date, end: date) -> str:
    return "\n".join(
        [
            f"[{SLACK_SHARE} - {slack_kind_label(kind)}]",
            "• 이름 : " + slack_names(people),
            "• 내용 : " + slack_detail(title, kind, people, projects),
            "• 일정 : " + slack_schedule(start, end, kind),
        ]
    )


def render_copy_notice(text: str) -> None:
    payload = json.dumps(text, ensure_ascii=False)
    lines = text.count("\n") + 1
    height = 36 + lines * 24 + 56
    st.components.v1.html(
        f"""
        <div class="copy-box">
          <pre>{html.escape(text)}</pre>
          <button type="button" id="copy-notice">복사</button>
        </div>
        <style>
          html, body {{ margin: 0; background: transparent; }}
          .copy-box {{
            background: #fffdf8;
            border: 1px solid rgba(120, 90, 40, .16);
            border-radius: 16px;
            padding: 12px 14px;
            font-family: "Noto Sans KR", "Apple SD Gothic Neo", sans-serif;
          }}
          pre {{
            margin: 0 0 10px;
            white-space: pre-wrap;
            font: 600 14px/1.55 "Noto Sans KR", "Apple SD Gothic Neo", sans-serif;
            color: #1c1917;
          }}
          button {{
            border: 0;
            border-radius: 999px;
            background: #143d2c;
            color: #fffdf8;
            font: 800 13px/1 "Noto Sans KR", sans-serif;
            padding: 9px 16px;
            cursor: pointer;
          }}
        </style>
        <script>
          const text = {payload};
          const button = document.getElementById("copy-notice");
          button.addEventListener("click", async () => {{
            try {{
              await navigator.clipboard.writeText(text);
            }} catch (error) {{
              const area = document.createElement("textarea");
              area.value = text;
              document.body.appendChild(area);
              area.select();
              document.execCommand("copy");
              area.remove();
            }}
            button.textContent = "복사했어요";
          }});
        </script>
        """,
        height=height,
    )


def compose_note(title: str, people: list[str]) -> str:
    text = re.sub(r"^\[[^\]]*\]", "", title).strip()
    for person in sorted(people, key=len, reverse=True):
        text = text.replace(person, " ")
    text = text.replace(",", " ")
    text = re.sub(r"\s+", " ", text).strip(" -–")
    return text


def write_event_file(payload: dict, path: Path = DATA_PATH) -> None:
    payload["events"] = sorted(payload.get("events", []), key=lambda item: (item.get("start", ""), item.get("title", "")))
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def append_event(record: dict, path: Path = DATA_PATH) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload.setdefault("events", []).append(record)
    write_event_file(payload, path)


def replace_event(event_id: str, record: dict | None, path: Path = DATA_PATH) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    events = []
    found = False
    for item in payload.get("events", []):
        if item.get("id") != event_id:
            events.append(item)
            continue
        found = True
        if record is not None:
            events.append(record)
    if record is not None and not found:
        events.append(record)
    payload["events"] = events
    write_event_file(payload, path)


def prepare_register_form(day: date) -> None:
    marker = day.isoformat()
    if st.session_state.get("reg_for") == marker:
        return
    st.session_state.reg_for = marker
    st.session_state.reg_people = []
    st.session_state.reg_kind = "연차"
    st.session_state.reg_start = day
    st.session_state.reg_end = day
    st.session_state.reg_projects = []
    st.session_state._people_error = ""
    st.session_state._project_error = ""
    if st.session_state.get("_form_ok_day") != marker:
        st.session_state._form_ok = ""
        st.session_state._form_error = ""
        st.session_state._copy_notice = ""
        st.session_state._mail_error = ""
        st.session_state._mail_sent = False


@dataclass
class Catalog:
    people: list[str]
    projects: list[str]
    kinds: list[str]

    @property
    def form_people(self) -> list[str]:
        return ["전부", *self.people]


def default_catalog() -> Catalog:
    return Catalog(people=list(PEOPLE), projects=list(PROJECT_ORDER), kinds=list(KIND_ORDER))


def _clean_items(values: list) -> list[str]:
    found = []
    for value in values:
        name = " ".join(str(value).split())
        if name and name != "전부" and name not in found:
            found.append(name)
    return found


def load_catalog(path: Path = CATALOG_PATH) -> Catalog:
    if not path.exists():
        catalog = default_catalog()
        save_catalog(catalog, path)
        return catalog
    payload = json.loads(path.read_text(encoding="utf-8"))
    catalog = Catalog(
        people=_clean_items(payload.get("people") or []),
        projects=_clean_items(payload.get("projects") or []),
        kinds=_clean_items(payload.get("kinds") or []),
    )
    if not catalog.kinds:
        catalog.kinds = list(KIND_ORDER)
    return catalog


def save_catalog(catalog: Catalog, path: Path = CATALOG_PATH) -> None:
    payload = {"people": catalog.people, "projects": catalog.projects, "kinds": catalog.kinds}
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def catalog_items(catalog: Catalog, group: str) -> list[str]:
    return list(getattr(catalog, group))


def add_catalog_item(catalog: Catalog, group: str, raw_name: str) -> tuple[Catalog, str]:
    name = " ".join(raw_name.split())
    if not name:
        return catalog, "추가할 내용을 입력해 주세요."
    if "," in name or name == "전부":
        return catalog, "쉼표는 넣을 수 없고, 전부는 이미 있는 항목이에요."
    if len(name) > 40:
        return catalog, "40자 안으로 입력해 주세요."
    items = catalog_items(catalog, group)
    if name in items:
        return catalog, f"'{name}'은 이미 있어요."
    items.append(name)
    setattr(catalog, group, items)
    return catalog, ""


def remove_catalog_item(catalog: Catalog, group: str, name: str) -> tuple[Catalog, str]:
    items = catalog_items(catalog, group)
    if name not in items:
        return catalog, ""
    if group == "kinds" and len(items) == 1:
        return catalog, "근무상태는 하나 이상 남아 있어야 해요."
    setattr(catalog, group, [item for item in items if item != name])
    return catalog, ""


def usage_count(events: list[dict], group: str, name: str) -> int:
    if group == "people":
        return sum(name in event["people"] for event in events)
    if group == "projects":
        return sum(name in event["projects"] for event in events)
    return sum(event["kind"] == name for event in events)


def orphan_names(events: list[dict], catalog: Catalog, group: str) -> list[str]:
    if group == "people":
        found = {person for event in events for person in event["people"] if person != "전부"}
    elif group == "projects":
        found = {project for event in events for project in event["projects"]}
    else:
        found = {event["kind"] for event in events}
    return sorted(found - set(catalog_items(catalog, group)))


def strip_catalog_value(group: str, name: str, fallback_kind: str, path: Path = DATA_PATH) -> int:
    payload = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for event in payload.get("events", []):
        if group == "people" and name in event.get("people", []):
            event["people"] = [person for person in event["people"] if person != name]
            changed += 1
        elif group == "projects" and name in event.get("projects", []):
            event["projects"] = [project for project in event["projects"] if project != name]
            changed += 1
        elif group == "kinds" and event.get("kind") == name:
            event["kind"] = fallback_kind
            changed += 1
    if changed:
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    return changed


def sanitize_choice(key: str, allowed: list[str], fallback: str | None = None) -> None:
    if key not in st.session_state:
        return
    value = st.session_state[key]
    if isinstance(value, list):
        st.session_state[key] = [item for item in value if item in allowed]
    elif allowed and value not in allowed:
        st.session_state[key] = fallback if fallback in allowed else allowed[0]


def commit_catalog_action(catalog: Catalog) -> tuple[Catalog, bool]:
    action = st.session_state.pop("_catalog_action", None)
    if not action:
        return catalog, False
    op, group, name = action
    if op == "add":
        catalog, error = add_catalog_item(catalog, group, name)
        if error:
            st.session_state._catalog_msg = error
            return catalog, False
        save_catalog(catalog)
        st.session_state.catalog_new = ""
        st.session_state._catalog_msg = f"'{name}' 항목을 추가했어요."
        return catalog, False
    if op == "remove":
        catalog, error = remove_catalog_item(catalog, group, name)
        if error:
            st.session_state._catalog_msg = error
            return catalog, False
        save_catalog(catalog)
        st.session_state._catalog_msg = f"'{name}' 항목을 목록에서 뺐어요."
        return catalog, False
    if group == "kinds" and name in catalog.kinds and len(catalog.kinds) == 1:
        st.session_state._catalog_msg = "근무상태는 하나 이상 남아 있어야 해요."
        return catalog, False
    fallback = "기타" if "기타" in catalog.kinds and name != "기타" else next(
        (item for item in catalog.kinds if item != name),
        "기타",
    )
    changed = strip_catalog_value(group, name, fallback)
    catalog, error = remove_catalog_item(catalog, group, name)
    if error:
        st.session_state._catalog_msg = error
        return catalog, False
    save_catalog(catalog)
    if group == "kinds":
        st.session_state._catalog_msg = f"'{name}' 상태를 빼고, 일정 {changed}건은 {fallback}로 바꿨어요."
    else:
        st.session_state._catalog_msg = f"'{name}' 항목을 목록과 일정 {changed}건에서 뺐어요."
    return catalog, True


def render_catalog_manager(catalog: Catalog, events: list[dict]) -> None:
    with st.expander("이름 · 프로젝트 관리"):
        st.caption("추가한 항목은 필터와 일정 등록에 바로 나타나요. 제거는 목록에서만 빼며, 적힌 일정까지 지우려면 일정에서 빼기를 누르세요.")
        label = st.selectbox("구분", list(CATALOG_GROUPS), key="catalog_group")
        group = CATALOG_GROUPS[label]
        st.text_input("새 항목", key="catalog_new", label_visibility="collapsed", placeholder=f"새 {label}")
        if st.button("추가", key="catalog_add", width="stretch"):
            st.session_state._catalog_action = ("add", group, st.session_state.get("catalog_new", ""))
            st.rerun()
        if st.session_state.get("_catalog_msg"):
            st.caption(st.session_state._catalog_msg)
        for name in catalog_items(catalog, group):
            count = usage_count(events, group, name)
            st.markdown(f"**{name}**" + (f" · {count}건" if count else ""))
            remove_col, strip_col = st.columns(2)
            with remove_col:
                if st.button("제거", key=f"cat-rm-{group}-{name}", width="stretch"):
                    st.session_state._catalog_action = ("remove", group, name)
                    st.rerun()
            with strip_col:
                if count and st.button("일정에서 빼기", key=f"cat-strip-{group}-{name}", width="stretch"):
                    st.session_state._catalog_action = ("strip", group, name)
                    st.rerun()
        extras = orphan_names(events, catalog, group)
        if extras:
            st.caption("일정에만 남아 있는 항목")
            for name in extras:
                st.markdown(f"**{name}**")
                back_col, drop_col = st.columns(2)
                with back_col:
                    if st.button("다시 넣기", key=f"cat-back-{group}-{name}", width="stretch"):
                        st.session_state._catalog_action = ("add", group, name)
                        st.rerun()
                with drop_col:
                    if st.button("일정에서 빼기", key=f"cat-orphan-{group}-{name}", width="stretch"):
                        st.session_state._catalog_action = ("strip", group, name)
                        st.rerun()


def absorb_new_choices(catalog: Catalog, key: str, group: str, allowed: list[str]) -> tuple[Catalog, str]:
    selected = st.session_state.get(key)
    if not isinstance(selected, list):
        return catalog, ""
    kept: list[str] = []
    added: list[str] = []
    error = ""
    for raw in selected:
        name = " ".join(str(raw).split())
        if not name or name in kept:
            continue
        if name in allowed:
            kept.append(name)
            continue
        catalog, item_error = add_catalog_item(catalog, group, name)
        if item_error:
            error = item_error
            continue
        added.append(name)
        kept.append(name)
    if added:
        save_catalog(catalog)
    if kept != list(selected):
        st.session_state[key] = kept
    return catalog, error


def commit_new_project(catalog: Catalog) -> Catalog:
    catalog, people_error = absorb_new_choices(catalog, "reg_people", "people", catalog.form_people)
    catalog, project_error = absorb_new_choices(catalog, "reg_projects", "projects", catalog.projects)
    st.session_state._people_error = people_error
    st.session_state._project_error = project_error
    return catalog


def project_optional(kind: str | None) -> bool:
    return kind != "출장"


def align_range(prefix: str) -> None:
    start_key, end_key = f"{prefix}_start", f"{prefix}_end"
    if start_key not in st.session_state or end_key not in st.session_state:
        return
    try:
        start = coerce_date(st.session_state[start_key])
        end = coerce_date(st.session_state[end_key])
    except (TypeError, ValueError):
        return
    if end < start:
        st.session_state[end_key] = start


def registration_gaps(catalog: Catalog, prefix: str = "reg") -> list[str]:
    gaps = []
    people = [person for person in catalog.form_people if person in (st.session_state.get(f"{prefix}_people") or [])]
    if not people:
        gaps.append("성함")
    kind = st.session_state.get(f"{prefix}_kind")
    if not kind or kind not in catalog.kinds:
        gaps.append("근무상태")
    try:
        start = coerce_date(st.session_state[f"{prefix}_start"])
        end = coerce_date(st.session_state[f"{prefix}_end"])
    except (KeyError, TypeError, ValueError):
        start = end = None
    if start is None or end is None or end < start:
        gaps.append("날짜")
    projects = [project for project in catalog.projects if project in (st.session_state.get(f"{prefix}_projects") or [])]
    if not projects and not project_optional(kind):
        gaps.append("프로젝트")
    return gaps


def remember_mail(error: str | None) -> None:
    st.session_state._mail_error = error or ""
    st.session_state._mail_sent = error is None


def commit_new_event(catalog: Catalog) -> bool:
    if not st.session_state.pop("_save_event", False):
        return False
    required = ("reg_kind", "reg_people", "reg_projects", "reg_start", "reg_end")
    if any(key not in st.session_state for key in required):
        st.session_state._form_error = "일정을 다시 입력해 주세요."
        return False
    kind = st.session_state.reg_kind
    if kind not in catalog.kinds:
        st.session_state._form_error = "근무상태를 다시 골라 주세요."
        return False
    people = [person for person in catalog.form_people if person in st.session_state.reg_people]
    projects = [project for project in catalog.projects if project in st.session_state.reg_projects]
    align_range("reg")
    start = coerce_date(st.session_state.reg_start)
    end = coerce_date(st.session_state.reg_end)
    gaps = registration_gaps(catalog)
    if gaps:
        st.session_state._form_error = f"{', '.join(gaps)} 항목을 입력해 주세요."
        return False
    title = compose_title(kind, people, projects)
    notice = slack_message(kind, title, people, projects, start, end)
    record = {
        "id": f"local-{uuid.uuid4().hex[:12]}",
        "title": title,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "people": people,
        "projects": projects,
        "kind": kind,
        "note": compose_note(title, people),
    }
    append_event(record)
    remember_mail(notify_event("등록", record))
    st.session_state.reg_people = []
    st.session_state.reg_projects = []
    st.session_state.reg_start = start
    st.session_state.reg_end = end
    st.session_state._form_error = ""
    when = dot(start) if start == end else f"{dot(start)} – {dot(end)}"
    st.session_state._copy_notice = notice
    st.session_state._form_ok = f"{title} 일정을 {when}에 등록했어요."
    st.session_state._form_ok_day = start.isoformat()
    st.session_state.selected_day = start.isoformat()
    label = month_label(start.year, start.month)
    st.session_state.month_pick = label
    st.session_state._shown_month = label
    return True


def prepare_edit_form(event: dict, catalog: Catalog) -> None:
    if st.session_state.get("edit_for") == event["id"]:
        return
    st.session_state.edit_for = event["id"]
    st.session_state.edit_people = [person for person in event["people"] if person in catalog.form_people or person]
    st.session_state.edit_kind = event["kind"] if event["kind"] in catalog.kinds else (catalog.kinds[0] if catalog.kinds else "기타")
    st.session_state.edit_start = event["start"]
    st.session_state.edit_end = event["end"]
    st.session_state.edit_projects = list(event["projects"])
    st.session_state._edit_people_error = ""
    st.session_state._edit_project_error = ""
    st.session_state._edit_confirm = ""


def option_list(base: list[str], selected: list[str]) -> list[str]:
    options = list(base)
    for name in selected:
        if name not in options:
            options.append(name)
    return options


def commit_pending_edit(catalog: Catalog) -> bool:
    deleting = st.session_state.pop("_pending_delete", None)
    pending = st.session_state.pop("_pending_edit", None)
    if deleting:
        payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        current = next((item for item in payload.get("events", []) if item.get("id") == deleting), None)
        title = current.get("title", "일정") if current else "일정"
        start = coerce_date(current["start"]) if current else date.today()
        replace_event(deleting, None)
        removed = current or {
            "title": title,
            "start": start.isoformat(),
            "end": start.isoformat(),
            "people": [],
            "projects": [],
            "kind": "",
        }
        remember_mail(notify_event("삭제", removed))
        st.session_state.edit_id = ""
        st.session_state.selected_day = start.isoformat()
        st.session_state._form_ok_day = start.isoformat()
        st.session_state._form_error = ""
        st.session_state._copy_notice = ""
        st.session_state._form_ok = f"{title} 일정을 제거했어요."
        label = month_label(start.year, start.month)
        st.session_state.month_pick = label
        st.session_state._shown_month = label
        return True
    if not pending:
        return False
    kind = pending["kind"]
    people = [person for person in pending["people"] if person in catalog.form_people]
    projects = [project for project in pending["projects"] if project in catalog.projects]
    start = coerce_date(pending["start"])
    end = coerce_date(pending["end"])
    if end < start:
        end = start
    if kind not in catalog.kinds or not people or (not projects and not project_optional(kind)):
        st.session_state._form_error = "일정을 다시 수정해 주세요."
        return False
    title = compose_title(kind, people, projects)
    notice = slack_message(kind, title, people, projects, start, end)
    before = next((item for item in load_bundle() if item["id"] == pending["id"]), None)
    record = {
        "id": pending["id"],
        "title": title,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "people": people,
        "projects": projects,
        "kind": kind,
        "note": compose_note(title, people),
    }
    replace_event(pending["id"], record)
    before_mail = None
    if before is not None:
        before_mail = {**before, "start": before["start"].isoformat(), "end": before["end"].isoformat()}
    remember_mail(notify_event("수정", record, before_mail))
    st.session_state.edit_id = ""
    st.session_state.selected_day = start.isoformat()
    st.session_state._form_ok_day = start.isoformat()
    st.session_state._form_error = ""
    when = dot(start) if start == end else f"{dot(start)} – {dot(end)}"
    st.session_state._copy_notice = notice
    st.session_state._form_ok = f"{title} 일정을 {when}으로 수정했어요."
    label = month_label(start.year, start.month)
    st.session_state.month_pick = label
    st.session_state._shown_month = label
    return True


def dismiss_edit() -> None:
    st.session_state.edit_id = ""
    st.session_state._edit_confirm = ""


@st.dialog("일정 수정", width="large", on_dismiss=dismiss_edit)
def edit_event_dialog(event_id: str) -> None:
    catalog = load_catalog()
    event = next((item for item in load_bundle() if item["id"] == event_id), None)
    if event is None:
        st.info("이 일정을 찾을 수 없어요.")
        if st.button("닫기", key="edit_missing_close"):
            st.session_state.edit_id = ""
            st.rerun()
        return
    prepare_edit_form(event, catalog)
    catalog, people_error = absorb_new_choices(catalog, "edit_people", "people", catalog.form_people)
    catalog, project_error = absorb_new_choices(catalog, "edit_projects", "projects", catalog.projects)
    st.session_state._edit_people_error = people_error
    st.session_state._edit_project_error = project_error
    people_options = option_list(catalog.form_people, event["people"])
    project_options = option_list(catalog.projects, event["projects"])
    sanitize_choice("edit_people", people_options)
    sanitize_choice("edit_projects", project_options)
    sanitize_choice("edit_kind", catalog.kinds, event["kind"])
    align_range("edit")
    low, high = year_bounds(date.today())
    first_day = min(date(low, 1, 1), event["start"])
    last_day = max(date(high, 12, 31), event["end"])
    st.caption("제목은 성함, 근무상태, 프로젝트로 다시 만들어져요.")
    st.multiselect(
        "성함",
        people_options,
        key="edit_people",
        placeholder="선택하거나 새 이름 입력",
        accept_new_options=True,
    )
    if people_error:
        st.caption(people_error)
    st.selectbox("근무상태", catalog.kinds, key="edit_kind")
    edit_start_day = coerce_date(st.session_state.edit_start)
    end_floor = min(max(first_day, edit_start_day), last_day)
    start_col, end_col = st.columns(2)
    with start_col:
        st.date_input("시작", key="edit_start", min_value=first_day, max_value=last_day, format="YYYY-MM-DD")
    with end_col:
        st.date_input("끝", key="edit_end", min_value=end_floor, max_value=last_day, format="YYYY-MM-DD")
    st.multiselect(
        "프로젝트",
        project_options,
        key="edit_projects",
        placeholder="선택하거나 새 이름 입력",
        accept_new_options=True,
    )
    if project_error:
        st.caption(project_error)
    gaps = registration_gaps(catalog, "edit")
    save_col, delete_col = st.columns(2)
    with save_col:
        if st.button("수정", key="edit_save", type="primary", width="stretch", disabled=bool(gaps)):
            st.session_state._pending_edit = {
                "id": event["id"],
                "kind": st.session_state.edit_kind,
                "people": list(st.session_state.edit_people),
                "projects": list(st.session_state.edit_projects),
                "start": coerce_date(st.session_state.edit_start).isoformat(),
                "end": coerce_date(st.session_state.edit_end).isoformat(),
            }
            st.session_state.edit_id = ""
            st.rerun()
    with delete_col:
        if st.button("제거", key="edit_delete", width="stretch"):
            st.session_state._edit_confirm = event["id"]
    if gaps:
        if project_optional(st.session_state.get("edit_kind")):
            st.caption("성함, 근무상태, 날짜를 입력하면 수정할 수 있어요. 출장이 아니면 프로젝트는 없어도 돼요.")
        else:
            st.caption("출장은 프로젝트도 함께 입력해야 수정할 수 있어요.")
    if st.session_state.get("_edit_confirm") == event["id"]:
        st.warning("이 일정을 달력에서 제거할까요?")
        if st.button("제거하기", key="edit_delete_confirm", type="primary", width="stretch"):
            st.session_state._pending_delete = event["id"]
            st.session_state.edit_id = ""
            st.rerun()


def render_register(day: date | None, first_day: date, last_day: date, catalog: Catalog) -> None:
    if day is None:
        st.markdown(
            "<p class='reg-hint'>날짜를 누르면 그 날의 일정을 등록할 수 있어요.</p>",
            unsafe_allow_html=True,
        )
        return

    prepare_register_form(day)
    sanitize_choice("reg_people", catalog.form_people)
    sanitize_choice("reg_projects", catalog.projects)
    sanitize_choice("reg_kind", catalog.kinds, "연차")
    align_range("reg")
    with st.container(border=True):
        st.markdown(
            "<div class='reg-kicker'>일정 등록</div>"
            f"<div class='reg-date'>{day.month}월 {day.day}일 {WEEKDAY[day.weekday()]}요일</div>",
            unsafe_allow_html=True,
        )
        if st.session_state.get("_form_ok"):
            st.success(st.session_state._form_ok)
            if st.session_state.get("_mail_error"):
                st.warning(st.session_state._mail_error)
            elif st.session_state.get("_mail_sent"):
                st.caption("rmsxo0606@naver.com 으로 메일을 보냈어요.")
        if st.session_state.get("_form_error"):
            st.error(st.session_state._form_error)

        name_label, name_field = st.columns([1, 4], vertical_alignment="center")
        with name_label:
            st.markdown("<div class='prop-label'>성함</div>", unsafe_allow_html=True)
        with name_field:
            st.multiselect(
                "성함",
                catalog.form_people,
                key="reg_people",
                placeholder="선택하거나 새 이름 입력",
                label_visibility="collapsed",
                accept_new_options=True,
            )
            if st.session_state.get("_people_error"):
                st.caption(st.session_state._people_error)

        kind_label, kind_field = st.columns([1, 4], vertical_alignment="center")
        with kind_label:
            st.markdown("<div class='prop-label'>근무상태</div>", unsafe_allow_html=True)
        with kind_field:
            st.selectbox("근무상태", catalog.kinds, key="reg_kind", label_visibility="collapsed")

        date_label, date_field = st.columns([1, 4], vertical_alignment="center")
        with date_label:
            st.markdown("<div class='prop-label'>날짜</div>", unsafe_allow_html=True)
        with date_field:
            start_day = coerce_date(st.session_state.reg_start)
            end_floor = min(max(first_day, start_day), last_day)
            start_col, end_col = st.columns(2)
            with start_col:
                st.date_input(
                    "시작",
                    key="reg_start",
                    min_value=first_day,
                    max_value=last_day,
                    format="YYYY-MM-DD",
                )
            with end_col:
                st.date_input(
                    "끝",
                    key="reg_end",
                    min_value=end_floor,
                    max_value=last_day,
                    format="YYYY-MM-DD",
                )

        proj_label, proj_field = st.columns([1, 4], vertical_alignment="center")
        with proj_label:
            st.markdown("<div class='prop-label'>프로젝트</div>", unsafe_allow_html=True)
        with proj_field:
            st.multiselect(
                "프로젝트",
                catalog.projects,
                key="reg_projects",
                placeholder="선택하거나 새 이름 입력",
                label_visibility="collapsed",
                accept_new_options=True,
            )
            if st.session_state.get("_project_error"):
                st.caption(st.session_state._project_error)

        gaps = registration_gaps(catalog)
        save_col, _gap = st.columns([1, 4])
        with save_col:
            if st.button("일정 등록", key="save_event", type="primary", width="stretch", disabled=bool(gaps)):
                st.session_state._save_event = True
                st.rerun()
        if gaps:
            if project_optional(st.session_state.get("reg_kind")):
                st.caption("성함, 근무상태, 날짜를 입력하면 등록할 수 있어요. 출장이 아니면 프로젝트는 없어도 돼요.")
            else:
                st.caption("출장은 프로젝트도 함께 입력해야 등록할 수 있어요.")
        if st.session_state.get("_copy_notice"):
            render_copy_notice(st.session_state._copy_notice)


def year_bounds(today: date) -> tuple[int, int]:
    return min(2025, today.year), max(2028, today.year + 1)


def month_label(year: int, month: int) -> str:
    return f"{year}년 {month}월"


def parse_month_label(label: str) -> tuple[int, int]:
    year_text, month_text = label.split("년 ")
    return int(year_text), int(month_text.replace("월", ""))


def shift_month(year: int, month: int, delta: int, low: int, high: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    moved = divmod(index, 12)
    if moved[0] < low or moved[0] > high:
        return year, month
    return moved[0], moved[1] + 1


def month_labels(low: int, high: int) -> list[str]:
    return [month_label(year, month) for year in range(low, high + 1) for month in range(1, 13)]


def dot(day: date) -> str:
    return f"{day.year}.{day.month:02}.{day.day:02}"


def kind_rank(kind: str) -> int:
    try:
        return KIND_ORDER.index(kind)
    except ValueError:
        return len(KIND_ORDER)


def chip_label(event: dict) -> str:
    names = [person for person in event["people"] if person != "전부"]
    if len(names) > 2:
        who = f"{names[0]} 외 {len(names) - 1}"
    else:
        who = ", ".join(names)
    note = event["note"]
    kind = event["kind"]
    if kind == "생일" and note:
        return note
    if note in {"크리스마스", "크리스마스 이브", "신년"}:
        return note
    if kind in {"공휴일", "회식", "동아리", "생일", "정기미팅"} and note:
        if kind in note:
            return note
        return f"{kind} · {note}"
    if who:
        return f"{kind} · {who}"
    if note:
        return f"{kind} · {note}"
    return kind


def person_style(name: str) -> tuple[str, str]:
    if name in PERSON_STYLE:
        return PERSON_STYLE[name]
    index = sum(ord(char) for char in name) % len(EXTRA_PERSON_COLORS)
    return EXTRA_PERSON_COLORS[index]


def kind_style(kind: str) -> tuple[str, str]:
    return KIND_STYLE.get(kind, ("#14532d", "#ecfdf5"))


def chip_colors(event: dict, color_mode: str) -> tuple[str, str]:
    if color_mode == "사람":
        people = [person for person in event["people"] if person != "전부"]
        if not people:
            return kind_style(event["kind"])
        if len(people) == 1:
            return person_style(people[0])
        colors = [person_style(person)[1] for person in people[:3]]
        return "#1c1917", f"linear-gradient(90deg, {', '.join(colors)})"
    return kind_style(event["kind"])


def span_text(event: dict) -> str:
    days = (event["end"] - event["start"]).days + 1
    start, end = event["start"], event["end"]
    if start.year == end.year and start.month == end.month:
        return f"{start.month}월 {start.day}–{end.day}일 · {days}일"
    if start.year == end.year:
        return f"{start.month}/{start.day}–{end.month}/{end.day} · {days}일"
    return f"{start.isoformat()}–{end.isoformat()} · {days}일"


def meta_line(event: dict) -> str:
    bits = []
    names = [person for person in event["people"] if person != "전부"]
    if event["start"] != event["end"]:
        bits.append(span_text(event))
    if event["projects"] and not all(project in event["title"] for project in event["projects"]):
        bits.append(", ".join(event["projects"]))
    if names and not all(name in event["title"] for name in names):
        bits.append(", ".join(names))
    if "전부" in event["people"] and "전부" not in event["title"]:
        bits.append("팀 전체")
    return " · ".join(bits)


def event_matches(event: dict, filters: Filters) -> bool:
    if filters.who:
        names = set(event["people"])
        picked = set(filters.who)
        if "전부" not in names and not (names & picked) and not any(person in event["title"] for person in picked):
            return False
    if filters.kinds and event["kind"] not in filters.kinds:
        return False
    if filters.projects and not (set(event["projects"]) & set(filters.projects)):
        return False
    query = filters.query.strip().casefold()
    if not query:
        return True
    blob = " ".join(
        [event["title"], event["note"], event["kind"], *event["people"], *event["projects"]]
    ).casefold()
    return query in blob


def overlaps_month(event: dict, year: int, month: int) -> bool:
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    return event["start"] <= end and event["end"] >= start


def bucket_days(events: list[dict]) -> dict[date, list[dict]]:
    grouped: dict[date, list[dict]] = {}
    for event in events:
        day = event["start"]
        guard = 0
        while day <= event["end"] and guard < 80:
            grouped.setdefault(day, []).append(event)
            day += timedelta(days=1)
            guard += 1
    for items in grouped.values():
        items.sort(key=lambda event: (kind_rank(event["kind"]), event["title"]))
    return grouped


def query_params(year: int, month: int, filters: Filters, selected: str = "", edit: str = "") -> dict[str, str]:
    params = {"y": str(year), "m": str(month)}
    if selected:
        params["d"] = selected
    if edit:
        params["edit"] = edit
    if filters.who:
        params["who"] = ",".join(filters.who)
    if filters.kinds:
        params["kind"] = ",".join(filters.kinds)
    if filters.projects:
        params["proj"] = ",".join(filters.projects)
    if filters.query:
        params["q"] = filters.query
    if filters.color_mode == "사람":
        params["color"] = "person"
    return params


def nav_attrs(day: date | None = None, edit: str = "", kind: str = "", action: str = "open") -> str:
    bits = ["href='#'", f"data-cal='{action}'"]
    if day is not None:
        bits.append(f"data-day='{day.isoformat()}'")
    if action == "open":
        bits.append(f"data-edit='{h(edit)}'")
    if kind:
        bits.append(f"data-kind='{h(kind)}'")
    return " ".join(bits)


ORNAMENTS = ["🎁", "⭐", "🔔", "🎀", "🍬", "🧦", "✨", "🎄", "🌟", "🕯️", "🎊", "❄️"]
FLOATERS = ["sweater.webp", "puppy.webp", "monkey.webp", "cat.webp", "smile.webp", "santa.webp"]
FLOATER_SIZE = 26


def floater_uri(name: str) -> str:
    raw = (Path(__file__).resolve().parent / "assets" / "floaters" / name).read_bytes()
    return "data:image/webp;base64," + base64.b64encode(raw).decode("ascii")


def render_photo_flyers(start: int) -> str:
    rng = random.Random(20261226)
    bits = []
    for index, name in enumerate(FLOATERS):
        direction = "east" if index % 2 == 0 else "west"
        bits.append(
            "<div class='flyer photo {direction}' role='button' data-fortune='{slot}' aria-label='장식을 잡아 오늘의 운세 보기' "
            "style='top:{top:.1f}%;animation-duration:{dur:.1f}s;"
            "animation-delay:{delay:.1f}s;width:{size}px;height:{size}px;--bob:{bob}px'>"
            "<img src='{src}' alt=''></div>".format(
                direction=direction,
                top=6 + index * 14.5,
                dur=rng.uniform(18, 32),
                delay=rng.uniform(-32, 0),
                size=FLOATER_SIZE,
                bob=rng.randint(12, 28) * (1 if index % 2 == 0 else -1),
                src=floater_uri(name),
                slot="sponsor" if name == "smile.webp" else start + index,
            )
        )
    bits.append(
        "<div class='flyer photo hyeseon west' role='button' data-fortune='hyeseon' aria-label='손혜선 만나기' "
        "style='top:28%;animation-duration:24s;animation-delay:-9s;width:88px;height:88px;--bob:16px'>"
        f"<img src='{floater_uri('hyeseon.webp')}' alt=''></div>"
    )
    return "".join(bits)


def render_flyers() -> str:
    rng = random.Random(20261218)
    pieces = [
        (
            "east convoy",
            7,
            21,
            -6,
            32,
            18,
            "<span class='face'><span class='rudolph'>🦌<i></i></span>🦌🦌🎅🛷</span>",
        ),
        (
            "west convoy",
            34,
            26,
            -14,
            28,
            -22,
            "<span class='face'><span class='rudolph'>🦌<i></i></span>🦌🎅🛷</span>",
        ),
    ]
    bits = []
    for index, (direction, top, duration, delay, size, bob, glyph) in enumerate(pieces):
        bits.append(
            f"<div class='flyer {direction}' role='button' data-fortune='{index}' aria-label='장식을 잡아 오늘의 운세 보기' "
            f"style='top:{top}%;animation-duration:{duration}s;"
            f"animation-delay:{delay}s;font-size:{size}px;--bob:{bob}px'>{glyph}</div>"
        )
    for index, glyph in enumerate(ORNAMENTS):
        direction = "east" if index % 2 == 0 else "west"
        bits.append(
            "<div class='flyer {direction}' role='button' data-fortune='{slot}' aria-label='장식을 잡아 오늘의 운세 보기' "
            "style='top:{top:.1f}%;animation-duration:{dur:.1f}s;"
            "animation-delay:{delay:.1f}s;font-size:{size}px;--bob:{bob}px'>"
            "<span class='face'>{glyph}</span></div>".format(
                direction=direction,
                top=rng.uniform(3, 86),
                dur=rng.uniform(11, 27),
                delay=rng.uniform(-27, 0),
                size=rng.choice([15, 17, 18, 20, 22, 26]),
                bob=rng.randint(10, 34) * (1 if index % 2 == 0 else -1),
                glyph=glyph,
                slot=len(pieces) + index,
            )
        )
    return "".join(bits) + render_photo_flyers(len(pieces) + len(ORNAMENTS))


def render_flakes() -> str:
    rng = random.Random(20261225)
    bits = []
    for index in range(16):
        emoji = index % 7 == 0
        bits.append(
            "<span class='flake{emoji}' role='button' data-fortune='{slot}' aria-label='눈송이를 잡아 오늘의 운세 보기' "
            "style='left:{left:.1f}%;animation-duration:{dur:.1f}s;"
            "animation-delay:{delay:.1f}s;width:{size}px;height:{size}px;opacity:{opacity:.2f};"
            "--drift:{drift}px'>{char}</span>".format(
                emoji=" emoji" if emoji else "",
                left=rng.uniform(0, 100),
                dur=rng.uniform(12, 24),
                delay=rng.uniform(-24, 0),
                size=rng.choice([4, 5, 6, 7, 8, 10]),
                opacity=rng.uniform(0.5, 0.95),
                drift=rng.randint(-36, 48),
                char="❄" if emoji else "",
                slot=len(ORNAMENTS) + len(FLOATERS) + 2 + index,
            )
        )
    return "".join(bits)


def render_garland() -> str:
    bulbs = []
    for index in range(22):
        color = BULB_COLORS[index % len(BULB_COLORS)]
        bulbs.append(f"<i style='color:{color};animation-delay:{index * 0.12:.2f}s'></i>")
    return "<div class='garland' aria-hidden='true'>" + "".join(bulbs) + "</div>"


def season_marks(today: date) -> list[tuple[str, date]]:
    year = today.year

    def next_on(month: int, day: int) -> date:
        this_year = date(year, month, day)
        if today <= this_year:
            return this_year
        return date(year + 1, month, day)

    marks = [
        ("연말회식", next_on(12, 18)),
        ("크리스마스 이브", next_on(12, 24)),
        ("크리스마스", next_on(12, 25)),
        ("신년", next_on(1, 1)),
    ]
    return sorted(marks, key=lambda item: item[1])


COUNT_LOOK = {
    "연말회식": ("dinner", "🥂"),
    "크리스마스 이브": ("eve", "🕯️"),
    "크리스마스": ("xmas", "🎄"),
    "신년": ("year", "🎆"),
}


def holiday_pills(today: date) -> str:
    pills = []
    for name, day in season_marks(today):
        left = (day - today).days
        if left > 45:
            continue
        kind, icon = COUNT_LOOK.get(name, ("year", "✨"))
        when = f"{day.month}월 {day.day}일 {WEEKDAY[day.weekday()]}요일"
        remain = "오늘" if left == 0 else f"D-{left}"
        spoken = f"{name} {remain}, {when}"
        pills.append(
            f"<a class='xmas-pill {kind}' {nav_attrs(day)} title='{h(when)}' aria-label='{h(spoken)}'>"
            f"<span class='xmas-ico' aria-hidden='true'>{icon}</span>"
            f"<span class='xmas-copy'><span class='xmas-name'>{h(name)}</span>"
            f"<span class='xmas-when'>{h(when)}</span></span>"
            f"<b class='xmas-d'>{remain}</b></a>"
        )
    if not pills:
        pills.append(f"<span class='xmas-pill'>오늘 {today.month}월 {today.day}일</span>")
    return "<div class='count-row'>" + "".join(pills) + "</div>"


FORTUNES = [
    {
        "title": "반짝이는 하루",
        "body": "거창한 계획보다 먼저 입을 여는 쪽이 분위기를 가져갑니다. 시작이 오늘의 절반입니다.",
        "work": "공유만 미뤄 둔 결과를 오전에 올리면 피드백이 빨리 돌아옵니다.",
        "people": "말수가 적은 동료에게 근황을 물어 보세요. 도움이 되는 이야기가 나옵니다.",
        "mind": "잘한 일 한 줄을 적어 두면 저녁 기분이 달라집니다.",
    },
    {
        "title": "가벼운 짐",
        "body": "할 일 목록이 실제보다 무겁게 느껴집니다. 하나를 끝내면 나머지가 작아 보입니다.",
        "work": "10분짜리 일부터 치우세요. 큰일은 그다음에 손이 갑니다.",
        "people": "부탁을 받으면 범위를 먼저 물어보세요. 다 하겠다고 하면 저녁이 없어집니다.",
        "mind": "끝낸 항목을 지우는 맛이 오늘의 보상입니다.",
    },
    {
        "title": "같이 가는 길",
        "body": "혼자 붙들면 제자리입니다. 막힌 지점을 한 문장으로 말하면 길이 열립니다.",
        "work": "어디가 막혔는지 적어서 물어보세요. 막연한 질문에는 막연한 답이 옵니다.",
        "people": "도움을 청해도 민폐가 되지 않습니다. 설명하는 사람도 정리가 됩니다.",
        "mind": "모른다는 말은 약점이 아니라 시간을 아끼는 말입니다.",
    },
    {
        "title": "오전 집중",
        "body": "머리가 맑은 시간이 짧습니다. 가장 어려운 조각은 오전에 넣으세요.",
        "work": "회의 전 25분만 알림을 끄면 초안이 나옵니다.",
        "people": "조용히 상의할 일은 사람이 모이기 전, 점심 이전이 좋습니다.",
        "mind": "오후에 처져도 실패한 게 아닙니다. 어려운 부분은 이미 넘긴 겁니다.",
    },
    {
        "title": "문 앞의 소식",
        "body": "기다리던 답이 생각지 않은 자리에서 도착할 수 있습니다. 편지함과 채팅을 한 번씩만 보세요.",
        "work": "오래 멈춘 대화에 짧은 후속을 달면 일이 다시 움직입니다.",
        "people": "먼저 안부를 보낸 사람이 좋은 소식을 같이 가져옵니다.",
        "mind": "늦은 답은 거절이 아닙니다. 오늘은 한 번 더 기다려도 됩니다.",
    },
    {
        "title": "건네는 손",
        "body": "큰 호의보다 작은 수고가 오래 남습니다. 자리, 링크, 자료 하나면 충분합니다.",
        "work": "다른 사람 문서의 빠진 링크를 고쳐 주면 신뢰가 쌓입니다.",
        "people": "고마움을 마음속에만 두지 마세요. 오늘 안에 한 줄로 보내세요.",
        "mind": "받은 호의를 바로 갚으려 애쓰지 않아도 됩니다.",
    },
    {
        "title": "풀리는 말",
        "body": "어색했던 이야기가 오늘은 부드럽게 나갑니다. 미뤄 둔 주제를 짧게 꺼내 보세요.",
        "work": "의견이 다를 때는 결론보다 이유를 먼저 말하면 회의가 짧아집니다.",
        "people": "오해가 있던 사람과는 변명 대신 사실 하나를 확인하세요.",
        "mind": "하고 싶은 말을 다 할 필요는 없습니다. 핵심 하나면 됩니다.",
    },
    {
        "title": "스치는 별",
        "body": "엉뚱한 생각이 오늘은 쓸모가 있습니다. 바로 만들지 말고 제목만 남겨 두세요.",
        "work": "새 기능 대신, 지금 일의 불편 하나를 적으면 다음 회의 안건이 됩니다.",
        "people": "아직 거친 생각은 한 사람에게만 보여 주세요.",
        "mind": "모든 생각을 실행할 필요는 없습니다. 보관이 오늘의 할 일입니다.",
    },
    {
        "title": "숨 고르기",
        "body": "한 박자 쉬는 날이 결과를 지킵니다. 무리한 일정은 내일로 넘기세요.",
        "work": "마감이 없는 일은 끝내지 않아도 됩니다. 어디까지 했는지만 적으세요.",
        "people": "피곤한 티를 숨기지 마세요. 짧게 말해야 상대도 맞춰 줍니다.",
        "mind": "따뜻한 잔 하나가 약입니다. 스스로를 몰아세우지 마세요.",
    },
    {
        "title": "도착하는 썰매",
        "body": "일이 잘 굴러갑니다. 새로 싣지 말고, 이미 움직인 것을 도착시키세요.",
        "work": "검토 요청과 제목 정리처럼 마지막 10%를 끝내면 체감이 큽니다.",
        "people": "진행을 먼저 알리면 재촉이 줄어듭니다.",
        "mind": "빠른 것과 성급한 것은 다릅니다. 확인 한 번은 속도를 깎지 않습니다.",
    },
    {
        "title": "드러나는 장점",
        "body": "당연하게 해 오던 일이 오늘은 눈에 띕니다. 겸손 뒤에 숨기지 마세요.",
        "work": "맡은 범위를 분명히 말하면 일이 새지 않고 공도 돌아옵니다.",
        "people": "칭찬에는 아니에요 대신 고마워요로 답하세요.",
        "mind": "남과 비교하는 순간 오늘의 빛이 줄어듭니다.",
    },
    {
        "title": "촛불 아래",
        "body": "답이 안 보일 때는 자료를 더 찾기보다 이미 있는 것을 펼치세요.",
        "work": "문서와 대화 기록을 시간순으로만 다시 봐도 구멍이 보입니다.",
        "people": "정리가 끝난 뒤에 사람을 부르세요. 중간에 부르면 둘 다 흩어집니다.",
        "mind": "서두름이 오늘의 실수 원인입니다. 한 템포만 늦추세요.",
    },
    {
        "title": "주머니 사정",
        "body": "기분으로 지갑을 열기 쉽습니다. 작은 즐거움은 괜찮고, 큰 결제는 하룻밤 재우세요.",
        "work": "도구를 새로 사기 전에 이미 있는 기능부터 확인하세요.",
        "people": "밥값은 나눠 내는 쪽이 마음이 편합니다.",
        "mind": "일 하나를 끝낸 뒤에 간식을 고르면 소비가 보상이 되지 않습니다.",
    },
    {
        "title": "다른 골목",
        "body": "같은 자리, 같은 순서에 갇혀 있습니다. 경로를 하나만 바꾸면 생각이 트입니다.",
        "work": "늘 쓰던 문서 대신 빈 페이지에 다시 써 보세요. 빠진 문장이 나옵니다.",
        "people": "점심을 다른 사람과 먹거나, 혼자라면 짧게 걸으며 드세요.",
        "mind": "변화가 거창할 필요 없습니다. 자리만 옮겨도 됩니다.",
    },
    {
        "title": "한 상",
        "body": "같이 먹는 시간이 회의보다 많은 것을 풀어 줍니다.",
        "work": "결정이 필요한 안건은 식탁에서 꺼내지 마세요. 밥 다음 5분이 더 정확합니다.",
        "people": "식사 자리에서는 전화기를 뒤집어 두세요.",
        "mind": "혼밥이어도 괜찮습니다. 맛을 느끼면 그게 휴식입니다.",
    },
    {
        "title": "작은 실수",
        "body": "오타나 빠진 사람이 나올 수 있습니다. 수습은 빠르니 숨기지 마세요.",
        "work": "보내기 전에 받는 사람과 날짜만 다시 보세요.",
        "people": "잘못은 사실, 영향, 고친 시각. 세 줄이면 됩니다.",
        "mind": "실수 하나를 하루 전체로 키우지 마세요.",
    },
    {
        "title": "괜찮은 거절",
        "body": "경계를 그어도 관계가 상하지 않습니다. 애매하게 끌면 내일 더 어렵습니다.",
        "work": "범위 밖 부탁에는 지금은 여기까지라고 선을 그으세요.",
        "people": "거절 뒤에 대안을 하나만 주면 차갑지 않습니다.",
        "mind": "모두를 만족시키는 답이 오늘의 목표는 아닙니다.",
    },
    {
        "title": "불을 끄는 시간",
        "body": "저녁까지 끌면 품질이 떨어집니다. 끝낼 시각을 미리 적으세요.",
        "work": "오늘 못 끝내는 일은 내일의 첫 문장으로 남겨 두세요.",
        "people": "급하지 않은 늦은 메시지는 아침으로 미루세요.",
        "mind": "쉬는 시간도 일정입니다. 빈칸을 남기세요.",
    },
    {
        "title": "목과 눈",
        "body": "몸은 이미 신호를 보내고 있습니다. 성과보다 컨디션을 먼저 보세요.",
        "work": "한 시간마다 화면에서 눈을 떼고 물을 한 잔 비우세요.",
        "people": "예민한 날은 회의에서 듣는 쪽이 더 정확합니다.",
        "mind": "어깨가 무거우면 버티지 마세요. 일찍 끊는 것이 내일의 집중입니다.",
    },
    {
        "title": "오래된 이름",
        "body": "오래 연락하지 않은 사람이 떠오릅니다. 용건 없는 안부도 좋은 날입니다.",
        "work": "예전 결정의 이유를 아는 사람에게 물으면 헤매는 시간이 줍니다.",
        "people": "긴 편지보다 기억나는 장면 한 줄이 낫습니다.",
        "mind": "답이 없어도 재촉하지 마세요. 보낸 마음이 남습니다.",
    },
    {
        "title": "익숙한 도구",
        "body": "새것을 찾을 때가 아닙니다. 이미 켜 둔 도구의 숨은 기능이 시간을 아껴 줍니다.",
        "work": "같은 클릭을 세 번 하면 단축키나 서식으로 바꾸세요.",
        "people": "요령은 팀 채널에 한 줄로 공유하세요. 혼자 두면 사라집니다.",
        "mind": "도구를 갈아타고 싶은 마음은 일이 어려울 때 옵니다. 오늘은 그 마음을 의심하세요.",
    },
    {
        "title": "한 문장",
        "body": "말이 많아질수록 요지가 흐립니다. 회의 전에 결론 한 문장을 적으세요.",
        "work": "자료는 세 장보다 한 장이 더 잘 전달됩니다.",
        "people": "발언 순서를 양보하면, 나중에 한 문장이 더 오래 남습니다.",
        "mind": "이해받지 못한 것 같아도 한 문장은 도착해 있을 수 있습니다.",
    },
    {
        "title": "한 박자 늦추기",
        "body": "감정은 빠르고 사실은 느린 날입니다. 답장을 바로 보내지 마세요.",
        "work": "날카로운 코멘트는 30분 뒤에 다시 읽고 보내세요.",
        "people": "짧은 답이 무관심은 아닐 수 있습니다. 상대의 상황을 한 번 더 생각하세요.",
        "mind": "물 한 잔이 문장을 부드럽게 바꿉니다.",
    },
    {
        "title": "이미 해 둔 일",
        "body": "새로 시작할 필요 없이, 지난주에 해 둔 일이 오늘 인정받습니다.",
        "work": "끝난 작업의 링크를 다시 공유하세요. 사람들은 찾아내지 못합니다.",
        "people": "같이 한 사람의 이름을 빼먹지 마세요. 공이 정확해야 다음이 쉽습니다.",
        "mind": "보여 주는 것은 자랑이 아닙니다. 일이 묻히지 않게 하는 절차입니다.",
    },
    {
        "title": "가벼운 농담",
        "body": "분위기가 살짝 굳어 있습니다. 상황을 부드럽게 받는 한 마디면 됩니다.",
        "work": "황당한 오류를 같이 웃을 거리로 바꾸면 수정이 빨라집니다.",
        "people": "놀림은 피하세요. 오늘은 같이 웃는 농담만 안전합니다.",
        "mind": "웃음 뒤에 할 일을 잊지 않으면 가벼움이 무르지 않습니다.",
    },
    {
        "title": "책상 한 구석",
        "body": "정리가 생각의 자리를 만듭니다. 전체를 비우지 말고 손 닿는 곳만 치우세요.",
        "work": "파일 이름을 날짜와 내용으로 다시 붙이면 내일의 자신이 편해집니다.",
        "people": "공용 문서의 오래된 초안은 지우기 전에 물어보세요.",
        "mind": "깨끗한 화면보다, 지금 볼 것만 남기는 쪽이 마음이 편합니다.",
    },
    {
        "title": "창밖 공기",
        "body": "생각이 방 안에서 맴돕니다. 밖에 5분만 나가도 문장이 달라집니다.",
        "work": "막힌 문제는 자리로 돌아오기 전에 한 줄로 중얼거려 보세요.",
        "people": "걸으며 나눈 이야기가 회의실보다 솔직합니다.",
        "mind": "어깨를 한 번 펴는 것만으로 숨이 깊어집니다.",
    },
    {
        "title": "여유 있는 약속",
        "body": "시간은 예상보다 더 걸립니다. 약속은 앞당기고 일정은 한 칸 비우세요.",
        "work": "연속 회의 사이에는 이동과 메모 시간을 넣으세요.",
        "people": "늦을 것 같으면 일찍 말하세요. 도착 후의 사과보다 짧고 따뜻합니다.",
        "mind": "서두르다 빠뜨릴 자료와 인사를 한 번만 떠올리세요.",
    },
    {
        "title": "묻는 용기",
        "body": "아는 척이 오늘 가장 먼 길입니다. 기초처럼 보이는 질문이 핵심을 엽니다.",
        "work": "용어 하나를 확인하면 잘못된 방향으로 가던 일이 멈춥니다.",
        "people": "질문 앞에 잠깐만을 붙이면 상대도 설명을 정리할 시간을 갖습니다.",
        "mind": "늦게 묻는 것이 민망할 뿐, 묻는 것 자체는 민망한 일이 아닙니다.",
    },
    {
        "title": "닫는 날",
        "body": "새 일을 벌리면 연말이 더 무거워집니다. 열린 항목을 닫는 데 쓰세요.",
        "work": "진행 중으로만 남은 일은 끝내거나, 다음 담당과 날짜를 적으세요.",
        "people": "마무리를 같이 확인할 사람을 한 명 정하세요.",
        "mind": "못 닫은 일은 실패가 아닙니다. 다음 달의 첫 줄로 남기면 됩니다.",
    },
    {
        "title": "조용한 복",
        "body": "큰 이벤트 없는 하루가 사실 가장 좋은 운입니다. 잔잔함을 심심하다고 깨지 마세요.",
        "work": "평소 속도면 오류가 적습니다. 의욕이 나도 범위를 늘리지 마세요.",
        "people": "특별한 말이 없어도 같이 있는 시간으로 충분합니다.",
        "mind": "평범한 하루를 보냈다 해도, 그것만으로 잘 보낸 겁니다.",
    },
    {
        "title": "후원",
        "body": "우리은행 1002450492548 서근태\n후원 감사합니다~~!!",
        "work": "",
        "people": "",
        "mind": "",
    },
]
LUCKY_COLORS = ["산타 빨강", "루돌프 코", "트리 초록", "금색", "아이보리", "눈빛", "따뜻한 밤색", "눈 위 파랑"]
LUCKY_BITS = ["창가 자리", "따뜻한 차", "손글씨 메모", "이어폰", "간식 하나", "일찍 나온 점심", "산책 5분", "빨간 펜", "짧은 낮잠", "좋아하는 노래"]


CAROLS = [
    ("징글벨", "Jingle Bells", "https://upload.wikimedia.org/wikipedia/commons/4/4d/Jingle_Bells_%28ISRC_USUAN1100187%29.mp3"),
    ("메리 크리스마스", "We Wish You a Merry Christmas", "https://upload.wikimedia.org/wikipedia/commons/a/a6/We_Wish_you_a_Merry_Christmas_%28ISRC_USUAN1100369%29.mp3"),
    ("고요한 밤 거룩한 밤", "Silent Night", "https://upload.wikimedia.org/wikipedia/commons/0/0f/Silent_Night_%28ISRC_USUAN1100075%29.mp3"),
    ("오 크리스마스 트리", "O Christmas Tree", "https://upload.wikimedia.org/wikipedia/commons/9/99/Oh%2C_Christmas_Tree_%28ISRC_USUAN1100366%29.mp3"),
    ("덱 더 홀스", "Deck the Halls", "https://upload.wikimedia.org/wikipedia/commons/a/a6/Deck_the_Halls_A_%28ISRC_USUAN1100263%29.mp3"),
    ("굴뚝 위의 산타", "Up on the Housetop", "https://upload.wikimedia.org/wikipedia/commons/3/35/Up_on_a_Housetop_%28ISRC_USUAN1100365%29.mp3"),
    ("호두까기 인형", "Dance of the Sugar Plum Fairy", "https://upload.wikimedia.org/wikipedia/commons/d/d1/Dance_of_the_Sugar_Plum_Fairy_%28ISRC_USUAN1100625%29.mp3"),
    ("천사들의 노래", "Angels We Have Heard on High", "https://upload.wikimedia.org/wikipedia/commons/2/2f/Angels_We_Have_Heard_on_High_%28ISRC_USUAN1100329%29.mp3"),
]
MUSIC_DIR = Path(__file__).with_name("music")
SONG_FAVORITES = {
    "로스트 스타즈": "서근태 최애곡",
    "렛 잇 고": "이가현 최애곡",
    "시티 오브 스타즈": "권민욱 최애곡",
    "산타 텔 미": "손혜선 최애곡",
}
LOCAL_SONGS = [
    ("로스트 스타즈", "Lost Stars · Adam Levine", "Adam Levine - Lost Stars (from Begin Again).mp3"),
    ("눈사람 만들래?", "Do You Want to Build a Snowman", "Do You Want to Build a Snowman (From FrozenSing-Along).mp3"),
    ("폴링 슬로울리", "Falling Slowly · Glen Hansard", "Glen Hansard, Marketa Irglova - Falling Slowly (Official Video) [k8mtXwtapX4].mp3"),
    ("렛 잇 고", "Let It Go · Idina Menzel", "Idina Menzel - Let It Go (from Frozen) (Official Video).mp3"),
    ("시티 오브 스타즈", "City of Stars", "city of stars [hIUlcH87kt8].mp3"),
    ("빅", "BiiiG · BIGBANG", "BIGBANG - ‘BiiiG’ MV(mp3j.cc).mp3"),
    ("아이 스파이", "I SPY · NCT WISH", "NCT WISH 'I SPY' Lyrics (엔시티 위시 I SPY 가사) [Color Coded Han_Rom_Eng] _ ShadowByYoongi [i3iNXG_BTIw].mp3"),
    ("위드", "With · RESCENE", "RESCENE (리센느) - With [가사_Lyrics].mp3"),
    ("백화요란", "Inside Out · RESCENE", "RESCENE(리센느) - 백화요란 (Inside Out) [싱크가사_Lyric Video] [ZAbNfX-2bwM] (1).mp3"),
    ("헤비 세레나데", "Heavy Serenade · NMIXX", "[4K] NMIXX(엔믹스) - Heavy Serenade [불후의 명곡2 전설을 노래하다_Immortal Songs 2] _ KBS 261031 방송.mp3"),
    ("퇴사할게여", "소연", "소연 (SOYEON) - 퇴사할게여 (Narr. 기안84) [가사_Lyrics] [SEU4gUmXxrk].mp3"),
    ("멸종위기사랑", "이찬혁", "이찬혁 - 멸종위기사랑 [더 시즌즈-10CM의 쓰담쓰담] KBS 250905 방송(mp3j.cc).mp3"),
    ("디토", "Ditto · NewJeans", "[단독샷캠4K] 뉴진스 'Ditto' 단독샷 별도녹화│NewJeans ONE TAKE STAGE @SBS Inkigayo 230115 [jUNz-uTF--E].mp3"),
    ("산타 텔 미", "Santa Tell Me · Ariana Grande", "🎅🏻모든 한국인이 사랑하는 국민 캐롤 _ Ariana Grande - Santa Tell Me [가사_해석_lyrics] [BBmKnbPRzbM].mp3"),
    ("메리 앤 해피", "Merry & Happy · TWICE", "TWICE(트와이스) - Merry & Happy [가사_Lyrics] [t_Yb51g8XoU].mp3"),
    ("키스 앤 텔", "Kiss n tell · aespa", "aespa (에스파) 'Kiss n tell' (Color Coded Lyrics).mp3"),
    ("메이크 잇 투 크리스마스", "Make It To Christmas · Alessia Cara", "혼자 크리스마스를 보내기 싫어, Alessia Cara - Make It To Christmas [가사_해석_자막_lyrics] [Pq7eMObh6GQ].mp3"),
    ("Attention", "NewJeans", "[단독샷캠4K] 뉴진스 'Attention' 단독샷 별도녹화│NewJeans ONE TAKE STAGE @SBS Inkigayo 220807 [c6URxEZbJP4].mp3", "must"),
]
SONG_TAGS = {
    "로스트 스타즈": ("Adam Levine", ["ballad"]),
    "눈사람 만들래?": ("겨울왕국", ["musical", "carol"]),
    "폴링 슬로울리": ("Glen Hansard", ["ballad"]),
    "렛 잇 고": ("Idina Menzel", ["musical"]),
    "시티 오브 스타즈": ("라라랜드", ["ballad", "musical"]),
    "빅": ("BIGBANG", ["kpop"]),
    "아이 스파이": ("NCT WISH", ["kpop"]),
    "위드": ("RESCENE", ["kpop"]),
    "백화요란": ("RESCENE", ["kpop"]),
    "헤비 세레나데": ("NMIXX", ["kpop"]),
    "퇴사할게여": ("소연", ["kpop"]),
    "멸종위기사랑": ("이찬혁", ["ballad"]),
    "디토": ("NewJeans", ["kpop"]),
    "산타 텔 미": ("Ariana Grande", ["carol"]),
    "메리 앤 해피": ("TWICE", ["carol", "kpop"]),
    "키스 앤 텔": ("aespa", ["kpop"]),
    "메이크 잇 투 크리스마스": ("Alessia Cara", ["carol"]),
    "Attention": ("NewJeans", ["kpop"]),
}


def song_file(filename: str) -> Path | None:
    direct = MUSIC_DIR / filename
    if direct.is_file():
        return direct
    wanted = unicodedata.normalize("NFC", filename)
    if not MUSIC_DIR.is_dir():
        return None
    for path in MUSIC_DIR.iterdir():
        if path.is_file() and unicodedata.normalize("NFC", path.name) == wanted:
            return path
    return None


def track_tags(title: str, *, carol: bool) -> dict:
    if carol:
        return {"artist": "캐럴", "moods": ["carol"]}
    artist, moods = SONG_TAGS.get(title, ("", []))
    return {"artist": artist, "moods": list(moods)}


def song_tracks() -> list[dict]:
    tracks = [
        {
            "title": title,
            "english": english,
            "url": url,
            "id": url,
            "local": False,
            **track_tags(title, carol=True),
        }
        for title, english, url in CAROLS
    ]
    from streamlit.runtime import get_instance

    manager = get_instance().media_file_mgr
    for index, song in enumerate(LOCAL_SONGS):
        title, english, filename = song[0], song[1], song[2]
        must = len(song) > 3 and song[3] == "must"
        path = song_file(filename)
        if path is None:
            continue
        url = manager.add(str(path), "audio/mpeg", f"local-song-{index}", file_name=path.name)
        track = {
            "title": title,
            "english": english,
            "url": url,
            "id": filename,
            "local": not must,
            "must": must,
            **track_tags(title, carol=False),
        }
        if title in SONG_FAVORITES:
            track["favorite"] = SONG_FAVORITES[title]
        tracks.append(track)
    return tracks


def render_carol_script() -> str:
    payload = json.dumps(song_tracks(), ensure_ascii=False)
    listeners = json.dumps(PEOPLE, ensure_ascii=False)
    fortunes = json.dumps(FORTUNES, ensure_ascii=False)
    colors = json.dumps(LUCKY_COLORS, ensure_ascii=False)
    bits = json.dumps(LUCKY_BITS, ensure_ascii=False)
    return """
<!DOCTYPE html>
<html>
<body>
<script>
(function () {
  const parentWin = window.parent;
  const parentDoc = parentWin.document;
  const tracks = __TRACKS__;
  const listeners = __LISTENERS__;
  const TASTE_KEY = "mlcal-taste-v1";
  const WHO_KEY = "mlcal-who";
  const ID_KEY = "mlcal-listener";
  const MOOD_WEIGHT = { carol: 1, kpop: 1, ballad: 2, musical: 2 };
  function listenerId() {
    let id = "";
    try { id = parentWin.localStorage.getItem(ID_KEY) || ""; } catch (error) { id = ""; }
    if (!id) {
      id = Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
      try { parentWin.localStorage.setItem(ID_KEY, id); } catch (error) { return id; }
    }
    return id;
  }
  function whoName() {
    let name = "";
    try { name = parentWin.localStorage.getItem(WHO_KEY) || ""; } catch (error) { name = ""; }
    return listeners.indexOf(name) === -1 ? "" : name;
  }
  function profileKey() {
    const name = whoName();
    return name || ("browser:" + listenerId());
  }
  function dayKey(date) {
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return date.getFullYear() + "-" + month + "-" + day;
  }
  function shiftDay(delta) {
    const date = new Date();
    date.setHours(12, 0, 0, 0);
    date.setDate(date.getDate() + delta);
    return dayKey(date);
  }
  function readAllTaste() {
    try {
      const raw = JSON.parse(parentWin.localStorage.getItem(TASTE_KEY) || "{}");
      return raw && typeof raw === "object" ? raw : {};
    } catch (error) {
      return {};
    }
  }
  function readTaste() {
    const row = readAllTaste()[profileKey()];
    if (!row || typeof row !== "object") return { plays: {}, favorites: [] };
    return {
      plays: row.plays && typeof row.plays === "object" ? row.plays : {},
      favorites: Array.isArray(row.favorites) ? row.favorites.map(String) : []
    };
  }
  function writeTaste(taste) {
    const all = readAllTaste();
    all[profileKey()] = { plays: taste.plays || {}, favorites: taste.favorites || [] };
    try { parentWin.localStorage.setItem(TASTE_KEY, JSON.stringify(all)); } catch (error) { return; }
  }
  function notePlay(track) {
    if (!track) return;
    const taste = readTaste();
    const today = shiftDay(0);
    const id = String(track.id || track.title);
    if (!taste.plays[today] || typeof taste.plays[today] !== "object") taste.plays[today] = {};
    taste.plays[today][id] = (Number(taste.plays[today][id]) || 0) + 1;
    const keep = {};
    const oldest = shiftDay(-14);
    Object.keys(taste.plays).forEach(function (key) {
      if (key >= oldest) keep[key] = taste.plays[key];
    });
    taste.plays = keep;
    writeTaste(taste);
  }
  function toggleFavorite(track) {
    if (!track) return;
    const taste = readTaste();
    const id = String(track.id || track.title);
    const at = taste.favorites.indexOf(id);
    if (at === -1) taste.favorites.push(id);
    else taste.favorites.splice(at, 1);
    writeTaste(taste);
  }
  function isMine(track) {
    if (!track) return false;
    return readTaste().favorites.indexOf(String(track.id || track.title)) !== -1;
  }
  function rankedPlays(plays) {
    return Object.keys(plays || {}).map(function (id) {
      return { id: id, count: Number(plays[id]) || 0 };
    }).filter(function (row) {
      return row.count > 0;
    }).sort(function (a, b) {
      if (b.count !== a.count) return b.count - a.count;
      return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
    });
  }
  function recommendation() {
    const taste = readTaste();
    for (let ago = 1; ago <= 7; ago += 1) {
      const rows = rankedPlays(taste.plays[shiftDay(-ago)]);
      if (rows.length) return { ago: ago, rows: rows };
    }
    return { ago: 0, rows: [] };
  }
  function todayTop() {
    const rows = rankedPlays(readTaste().plays[shiftDay(0)]);
    return rows.length ? rows[0] : null;
  }
  function trackById(id) {
    const key = String(id);
    for (let i = 0; i < tracks.length; i += 1) {
      if (String(tracks[i].id || tracks[i].title) === key) return { track: tracks[i], index: i };
    }
    return null;
  }
  function similarIds(track, limit) {
    if (!track) return [];
    const scored = [];
    tracks.forEach(function (other, itemIndex) {
      if (other === track) return;
      let score = 0;
      if (track.artist && other.artist && track.artist === other.artist) score += 10;
      (track.moods || []).forEach(function (mood) {
        if ((other.moods || []).indexOf(mood) !== -1) score += MOOD_WEIGHT[mood] || 1;
      });
      if (score > 0) scored.push({ id: String(other.id || other.title), score: score, index: itemIndex });
    });
    scored.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.index - b.index;
    });
    return scored.slice(0, limit || 4).map(function (row) { return row.id; });
  }
  function reportActivity(kind, detail) {
    const queue = parentWin.__mlPending || (parentWin.__mlPending = []);
    queue.push({
      kind: String(kind || ""),
      detail: String(detail || ""),
      id: Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
    });
    if (typeof parentWin.__mlFlush === "function") parentWin.__mlFlush();
  }
  parentWin.__mlReport = reportActivity;
  (function pickToday() {
    const locals = [];
    tracks.forEach(function (track, index) {
      if (track.local && !track.must) locals.push(index);
    });
    if (!locals.length) return;
    const now = new Date();
    const key = now.getFullYear() * 10000 + (now.getMonth() + 1) * 100 + now.getDate();
    tracks[locals[(key * 17) % locals.length]].today = true;
  })();
  const frame = window.frameElement;
  if (frame) {
    frame.style.display = "none";
    const box = frame.parentElement;
    if (box) {
      box.style.height = "0px";
      box.style.minHeight = "0px";
      box.style.margin = "0";
      box.style.padding = "0";
      box.style.overflow = "hidden";
    }
  }
  const host = parentDoc.querySelector(".stApp") || parentDoc.body;
  let audio = parentDoc.getElementById("mlcal-audio");
  if (!audio) {
    audio = parentDoc.querySelector("#carol-panel audio") || parentDoc.createElement("audio");
    audio.id = "mlcal-audio";
    audio.preload = "none";
    parentDoc.body.appendChild(audio);
  }
  audio.style.cssText = "position:fixed;left:0;top:0;width:1px;height:1px;opacity:0;pointer-events:none";
  let panel = parentDoc.getElementById("carol-panel");
  if (!panel && parentWin.__mlCarolPanel && parentWin.__mlCarolPanel.dataset.build === "songs-16") {
    panel = parentWin.__mlCarolPanel;
  }
  if (panel && panel.dataset.build !== "songs-16") {
    panel.remove();
    panel = null;
    parentWin.__mlCarolPanel = null;
  }
  const oldStudio = parentDoc.getElementById("play-studio");
  if (oldStudio && oldStudio.dataset.build !== "songs-16") oldStudio.remove();
  if (!panel) {
    panel = parentDoc.createElement("aside");
    panel.id = "carol-panel";
    panel.className = "carol";
    panel.dataset.build = "songs-16";
    panel.innerHTML = [
      '<div class="carol-top"><div><div class="carol-kicker">CHRISTMAS</div><div class="carol-heading">캐럴</div></div>',
      '<div class="carol-tools"><button type="button" class="carol-fold" aria-expanded="true" aria-label="플레이리스트 접기">▴</button></div></div>',
      '<button type="button" class="carol-must" hidden><b></b><small></small><span class="must-badge">ML필수음악</span></button>',
      '<div class="carol-now"><button type="button" class="carol-now-heart" aria-label="내 최애곡">♥</button><div class="carol-now-copy"><b></b><small></small><em class="fav-note" hidden></em></div></div>',
      '<div class="carol-bar" role="slider" aria-label="재생 위치" tabindex="0"><i></i></div>',
      '<button type="button" class="carol-stop" aria-label="재생 중단">일시정지</button>',
      '<div class="carol-time"><span>0:00</span><span>0:00</span></div>',
      '<div class="carol-controls"><button type="button" data-act="prev" aria-label="이전 곡">⏮</button>',
      '<button type="button" class="play" data-act="play" aria-label="재생">▶</button>',
      '<button type="button" data-act="next" aria-label="다음 곡">⏭</button></div>',
      '<div class="carol-similar" hidden><span>비슷한 곡</span><div class="carol-similar-row"></div></div>',
      '<div class="carol-shelf"><div class="carol-who"><span>듣는 사람</span><select aria-label="듣는 사람"></select></div><p class="carol-taste-note"></p><ol class="carol-list"></ol></div>',
      '<p class="carol-credit">캐럴 Music by <a href="https://incompetech.com/" target="_blank" rel="noopener">Kevin MacLeod</a>',
      ' · <a href="https://creativecommons.org/licenses/by/3.0/" target="_blank" rel="noopener">CC BY 3.0</a></p>'
    ].join("");
    const list = panel.querySelector(".carol-list");
    host.appendChild(panel);
    if (audio.dataset.folded === "1" || (audio.dataset.folded !== "0" && parentWin.matchMedia("(max-width: 900px)").matches)) {
      panel.classList.add("is-collapsed");
      panel.querySelector(".carol-fold").setAttribute("aria-expanded", "false");
      panel.querySelector(".carol-fold").textContent = "▾";
    }

    let index = 0;
    const title = panel.querySelector(".carol-now b");
    const english = panel.querySelector(".carol-now small");
    const favorite = panel.querySelector(".carol-now .fav-note");
    const bar = panel.querySelector(".carol-bar i");
    const times = panel.querySelectorAll(".carol-time span");
    const playButton = panel.querySelector('[data-act="play"]');

    if (!parentDoc.documentElement.dataset.eggBound) {
      parentDoc.documentElement.dataset.eggBound = "1";
      parentDoc.addEventListener("click", function (event) {
        parentDoc.querySelectorAll("#egg-card, #egg3-card").forEach(function (card) {
          if (card.hidden) return;
          if (card.contains(event.target)) return;
          card.hidden = true;
        });
      });
      parentDoc.addEventListener("keydown", function (event) {
        if (event.key !== "Escape") return;
        parentDoc.querySelectorAll("#egg-card, #egg3-card").forEach(function (card) {
          card.hidden = true;
        });
      });
    }

    function clock(value) {
      if (!Number.isFinite(value)) return "0:00";
      const whole = Math.max(0, Math.floor(value));
      return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0");
    }
    function paintSimilar() {
      const box = panel.querySelector(".carol-similar");
      const row = panel.querySelector(".carol-similar-row");
      if (!box || !row) return;
      const ids = similarIds(tracks[index], 4);
      row.innerHTML = "";
      if (!ids.length) {
        box.hidden = true;
        return;
      }
      box.hidden = false;
      ids.forEach(function (id) {
        const found = trackById(id);
        if (!found) return;
        const button = parentDoc.createElement("button");
        button.type = "button";
        button.dataset.index = String(found.index);
        button.textContent = found.track.title;
        row.appendChild(button);
      });
    }
    function render() {
      if (!panel.isConnected) return;
      const track = tracks[index];
      if (!track) return;
      title.textContent = track.title;
      const rec = recommendation();
      const heard = rec.rows.filter(function (row) { return row.id === String(track.id || track.title); })[0];
      const prefix = heard ? ((rec.ago === 1 ? "어제 " + heard.count + "번 · " : "최근 " + heard.count + "번 · ")) : (track.today ? "오늘의 노래 · " : "");
      english.textContent = prefix + track.english;
      if (favorite) {
        const bits = [];
        if (isMine(track)) bits.push("내 최애곡");
        if (track.favorite) bits.push(track.favorite);
        favorite.hidden = !bits.length;
        favorite.textContent = bits.join(" · ");
      }
      const nowHeart = panel.querySelector(".carol-now-heart");
      if (nowHeart) {
        const mine = isMine(track);
        nowHeart.classList.toggle("on", mine);
        nowHeart.setAttribute("aria-label", mine ? "최애곡 해제" : "내 최애곡");
      }
      panel.querySelectorAll(".carol-list button[data-index]").forEach(function (button) {
        const itemIndex = Number(button.dataset.index);
        button.classList.toggle("on", itemIndex === index);
        if (tracks[itemIndex]) button.classList.toggle("today", !!tracks[itemIndex].today);
      });
      const mustButton = panel.querySelector(".carol-must");
      if (mustButton) mustButton.classList.toggle("on", !!tracks[index].must);
      playButton.textContent = audio.paused ? "▶" : "❚❚";
      playButton.setAttribute("aria-label", audio.paused ? "재생" : "일시정지");
      const stopButton = panel.querySelector(".carol-stop");
      if (stopButton) stopButton.disabled = audio.paused || !audio.src;
      paintSimilar();
    }
    function addBadge(button, text, kind) {
      const badge = parentDoc.createElement("span");
      badge.className = "today-badge" + (kind ? " " + kind : "");
      badge.textContent = text;
      button.appendChild(badge);
    }
    function addTrack(found, allowMust) {
      if (!found) return "";
      const id = String(found.track.id || found.track.title);
      if (found.track.must && !allowMust) return "";
      const item = parentDoc.createElement("li");
      const button = parentDoc.createElement("button");
      button.type = "button";
      button.dataset.index = String(found.index);
      const name = parentDoc.createElement("b");
      name.textContent = found.track.title;
      const englishName = parentDoc.createElement("span");
      englishName.textContent = found.track.english;
      button.append(name, englishName);
      if (isMine(found.track)) {
        button.classList.add("mine");
        addBadge(button, "내 최애곡", "mine");
      }
      const rec = recommendation();
      rec.rows.forEach(function (row) {
        if (row.id !== id) return;
        button.classList.add("yesterday");
        addBadge(button, (rec.ago === 1 ? "어제 " : "최근 ") + row.count + "번", "yesterday");
      });
      if (found.track.today) addBadge(button, "오늘의 노래", "");
      if (found.track.favorite) {
        const note = parentDoc.createElement("span");
        note.className = "fav-note";
        note.textContent = found.track.favorite;
        button.appendChild(note);
      }
      const heart = parentDoc.createElement("button");
      heart.type = "button";
      heart.className = "carol-heart" + (isMine(found.track) ? " on" : "");
      heart.dataset.id = id;
      heart.textContent = "♥";
      heart.setAttribute("aria-label", isMine(found.track) ? "최애곡 해제" : "내 최애곡");
      item.append(button, heart);
      list.appendChild(item);
      return id;
    }
    function addSection(label) {
      const item = parentDoc.createElement("li");
      item.className = "carol-section";
      item.textContent = label;
      list.appendChild(item);
    }
    function renderList() {
      const seen = {};
      list.innerHTML = "";
      const favs = readTaste().favorites.map(trackById).filter(function (found) { return !!found; });
      const rec = recommendation();
      let grouped = false;
      if (favs.length) {
        addSection("내 최애곡");
        grouped = true;
        favs.forEach(function (found) {
          const id = addTrack(found, true);
          if (id) seen[id] = 1;
        });
      }
      if (rec.rows.length) {
        let header = false;
        rec.rows.slice(0, 3).forEach(function (row) {
          const found = trackById(row.id);
          if (!found || seen[String(found.track.id || found.track.title)]) return;
          if (!header) {
            addSection(rec.ago === 1 ? "어제 많이 들은 곡" : "최근 많이 들은 곡");
            header = true;
            grouped = true;
          }
          const id = addTrack(found, true);
          if (id) seen[id] = 1;
        });
      }
      if (grouped) addSection("전체");
      tracks.forEach(function (track, itemIndex) {
        const id = String(track.id || track.title);
        if (seen[id] || track.must) return;
        const added = addTrack({ track: track, index: itemIndex }, false);
        if (added) seen[added] = 1;
      });
    }
    function tasteNote() {
      const note = panel.querySelector(".carol-taste-note");
      if (!note) return;
      const name = whoName();
      const prefix = name ? name + " · " : "";
      const top = todayTop();
      if (top) {
        const found = trackById(top.id);
        const label = found ? found.track.title : "이 곡";
        note.textContent = prefix + "오늘 「" + label + "」 " + top.count + "번. 내일 이 곡을 먼저 추천해요.";
        return;
      }
      const rec = recommendation();
      if (rec.rows.length) {
        const found = trackById(rec.rows[0].id);
        const label = found ? found.track.title : "이 곡";
        const when = rec.ago === 1 ? "어제" : "최근";
        note.textContent = prefix + when + " 많이 들은 곡: 「" + label + "」";
        return;
      }
      note.textContent = prefix + "재생과 최애곡은 이 브라우저에만 남아요.";
    }
    parentWin.__mlTasteNote = tasteNote;
    function preferredStart() {
      const rec = recommendation();
      for (let i = 0; i < rec.rows.length; i += 1) {
        const found = trackById(rec.rows[i].id);
        if (found) return found.index;
      }
      let start = 0;
      tracks.forEach(function (track, itemIndex) {
        if (track.today) start = itemIndex;
      });
      return start;
    }
    function hostedUrl(url) {
      if (url.indexOf("/media/") !== 0 && url.indexOf("/app/static/") !== 0) return url;
      const scripts = parentDoc.querySelectorAll("script[src]");
      for (let i = 0; i < scripts.length; i += 1) {
        const src = scripts[i].src || "";
        const at = src.indexOf("/static/");
        if (at <= 0) continue;
        return src.slice(0, at) + url;
      }
      return url;
    }
    function load(next, autoplay) {
      index = (next + tracks.length) % tracks.length;
      audio.dataset.index = String(index);
      audio.dataset.counted = "";
      audio.dataset.tasteMark = "";
      const source = hostedUrl(tracks[index].url);
      if (audio.getAttribute("src") !== source) {
        audio.src = source;
      }
      render();
      if (autoplay) {
        audio.play().catch(function () { render(); });
      }
    }
    panel.querySelector(".carol-fold").addEventListener("click", function () {
      const collapsed = panel.classList.toggle("is-collapsed");
      audio.dataset.folded = collapsed ? "1" : "0";
      this.setAttribute("aria-expanded", collapsed ? "false" : "true");
      this.textContent = collapsed ? "▾" : "▴";
      this.setAttribute("aria-label", collapsed ? "플레이리스트 펼치기" : "플레이리스트 접기");
    });
    panel.querySelector('[data-act="prev"]').addEventListener("click", function () { stepTrack(-1); });
    panel.querySelector('[data-act="next"]').addEventListener("click", function () { stepTrack(1); });
    playButton.addEventListener("click", function () {
      if (!audio.src) load(index, true);
      else if (audio.paused) audio.play().catch(function () { render(); });
      else audio.pause();
    });
    panel.querySelector(".carol-stop").addEventListener("click", function () {
      audio.pause();
      render();
    });
    const mustButton = panel.querySelector(".carol-must");
    const mustIndex = tracks.findIndex(function (track) { return track.must; });
    if (mustButton && mustIndex >= 0) {
      mustButton.hidden = false;
      mustButton.querySelector("b").textContent = tracks[mustIndex].title;
      mustButton.querySelector("small").textContent = tracks[mustIndex].english;
      mustButton.addEventListener("click", function () {
        audio.dataset.playlist = "";
        load(mustIndex, true);
        renderPlaylists();
      });
    }
    const nowHeart = panel.querySelector(".carol-now-heart");
    if (nowHeart) {
      nowHeart.addEventListener("click", function () {
        toggleFavorite(tracks[index]);
        renderList();
        render();
        tasteNote();
      });
    }
    const whoSelect = panel.querySelector(".carol-who select");
    if (whoSelect) {
      const blank = parentDoc.createElement("option");
      blank.value = "";
      blank.textContent = "이 브라우저";
      whoSelect.appendChild(blank);
      listeners.forEach(function (name) {
        const option = parentDoc.createElement("option");
        option.value = name;
        option.textContent = name;
        whoSelect.appendChild(option);
      });
      whoSelect.value = whoName();
      whoSelect.addEventListener("change", function () {
        if (whoSelect.value) parentWin.localStorage.setItem(WHO_KEY, whoSelect.value);
        else parentWin.localStorage.removeItem(WHO_KEY);
        renderList();
        renderPlaylists();
        tasteNote();
        if (audio.paused && (!audio.currentTime || audio.currentTime < 1)) load(preferredStart(), false);
        else render();
      });
    }
    const similarRow = panel.querySelector(".carol-similar-row");
    if (similarRow) {
      similarRow.addEventListener("click", function (event) {
        const button = event.target.closest("button[data-index]");
        if (!button) return;
        audio.dataset.playlist = "";
        load(Number(button.dataset.index), true);
        renderPlaylists();
      });
    }
    list.addEventListener("click", function (event) {
      const heart = event.target.closest(".carol-heart");
      if (heart) {
        const found = trackById(heart.dataset.id);
        if (found) toggleFavorite(found.track);
        renderList();
        render();
        tasteNote();
        return;
      }
      const button = event.target.closest("button[data-index]");
      if (!button) return;
      audio.dataset.playlist = "";
      load(Number(button.dataset.index), true);
      renderPlaylists();
    });
    const LIST_KEY = "mlcal-playlists-v1";
    function readPlaylists() {
      try {
        const raw = JSON.parse(parentWin.localStorage.getItem(LIST_KEY) || "{}");
        const rows = raw && raw[profileKey()];
        if (!Array.isArray(rows)) return [];
        return rows.filter(function (row) {
          return row && typeof row === "object" && row.id && row.name;
        }).map(function (row) {
          return {
            id: String(row.id),
            name: String(row.name).slice(0, 24),
            songs: Array.isArray(row.songs) ? row.songs.map(String) : []
          };
        });
      } catch (error) {
        return [];
      }
    }
    function writePlaylists(rows) {
      let all = {};
      try {
        const raw = JSON.parse(parentWin.localStorage.getItem(LIST_KEY) || "{}");
        if (raw && typeof raw === "object" && !Array.isArray(raw)) all = raw;
      } catch (error) {
        all = {};
      }
      all[profileKey()] = rows;
      try { parentWin.localStorage.setItem(LIST_KEY, JSON.stringify(all)); } catch (error) { return; }
    }
    function activePlaylist() {
      const id = audio.dataset.playlist || "";
      if (!id) return null;
      const found = readPlaylists().filter(function (row) { return row.id === id; })[0];
      return found || null;
    }
    function playlistIndexes(row) {
      const order = [];
      (row.songs || []).forEach(function (id) {
        const found = trackById(id);
        if (found) order.push(found.index);
      });
      return order;
    }
    function stepTrack(delta) {
      const row = activePlaylist();
      const order = row ? playlistIndexes(row) : [];
      if (!order.length) {
        load(index + delta, true);
        return;
      }
      let at = order.indexOf(index);
      if (at < 0) at = delta > 0 ? -1 : 0;
      load(order[(at + delta + order.length) % order.length], true);
    }
    parentWin.__mlCarolAfter = function () { stepTrack(1); };
    function playInList(row, songId) {
      audio.dataset.playlist = row.id;
      const found = songId ? trackById(songId) : trackById((row.songs || [])[0]);
      if (!found) return;
      load(found.index, true);
      renderPlaylists();
    }
    function renderPlaylists() {
      const studio = parentDoc.getElementById("play-studio");
      const boards = studio && studio.querySelector(".play-boards");
      if (!boards) return;
      const rows = readPlaylists();
      const active = audio.dataset.playlist || "";
      boards.innerHTML = "";
      if (!rows.length) {
        const empty = parentDoc.createElement("p");
        empty.className = "play-empty";
        empty.textContent = "이름을 적고 만들면, 여기에 곡을 담을 수 있어요.";
        boards.appendChild(empty);
        return;
      }
      rows.forEach(function (row) {
        const card = parentDoc.createElement("article");
        card.className = "play-card" + (row.id === active ? " on" : "");
        const title = parentDoc.createElement("h3");
        title.textContent = row.name;
        const meta = parentDoc.createElement("p");
        meta.className = "play-meta";
        const count = playlistIndexes(row).length;
        meta.textContent = count ? count + "곡" : "아직 곡이 없어요";
        const actions = parentDoc.createElement("div");
        actions.className = "play-actions";
        const play = parentDoc.createElement("button");
        play.type = "button";
        play.textContent = row.id === active ? "재생 중" : "재생";
        play.disabled = !count;
        play.addEventListener("click", function () { playInList(row); });
        const removeList = parentDoc.createElement("button");
        removeList.type = "button";
        removeList.className = "ghost";
        removeList.textContent = "삭제";
        removeList.addEventListener("click", function () {
          if (audio.dataset.playlist === row.id) audio.dataset.playlist = "";
          writePlaylists(readPlaylists().filter(function (item) { return item.id !== row.id; }));
          renderPlaylists();
        });
        actions.append(play, removeList);
        const songs = parentDoc.createElement("ol");
        songs.className = "play-songs";
        (row.songs || []).forEach(function (id) {
          const found = trackById(id);
          if (!found) return;
          const item = parentDoc.createElement("li");
          const song = parentDoc.createElement("button");
          song.type = "button";
          song.className = "song";
          const name = parentDoc.createElement("b");
          name.textContent = found.track.title;
          const englishName = parentDoc.createElement("small");
          englishName.textContent = found.track.english;
          song.append(name, englishName);
          song.addEventListener("click", function () { playInList(row, id); });
          const drop = parentDoc.createElement("button");
          drop.type = "button";
          drop.className = "x";
          drop.textContent = "×";
          drop.setAttribute("aria-label", found.track.title + " 빼기");
          drop.addEventListener("click", function () {
            const next = readPlaylists().map(function (item) {
              if (item.id !== row.id) return item;
              return { id: item.id, name: item.name, songs: item.songs.filter(function (songId) { return songId !== id; }) };
            });
            writePlaylists(next);
            renderPlaylists();
          });
          item.append(song, drop);
          songs.appendChild(item);
        });
        const add = parentDoc.createElement("div");
        add.className = "play-add";
        const select = parentDoc.createElement("select");
        select.setAttribute("aria-label", row.name + "에 담을 곡");
        tracks.forEach(function (track) {
          const option = parentDoc.createElement("option");
          option.value = String(track.id || track.title);
          option.textContent = track.title;
          select.appendChild(option);
        });
        const addButton = parentDoc.createElement("button");
        addButton.type = "button";
        addButton.className = "ghost";
        addButton.textContent = "담기";
        addButton.addEventListener("click", function () {
          const songId = select.value;
          if (!songId) return;
          const next = readPlaylists().map(function (item) {
            if (item.id !== row.id || item.songs.indexOf(songId) !== -1) return item;
            return { id: item.id, name: item.name, songs: item.songs.concat(songId).slice(0, 40) };
          });
          writePlaylists(next);
          renderPlaylists();
        });
        const currentButton = parentDoc.createElement("button");
        currentButton.type = "button";
        currentButton.textContent = "지금 곡";
        currentButton.addEventListener("click", function () {
          const track = tracks[index];
          if (!track) return;
          const songId = String(track.id || track.title);
          const next = readPlaylists().map(function (item) {
            if (item.id !== row.id || item.songs.indexOf(songId) !== -1) return item;
            return { id: item.id, name: item.name, songs: item.songs.concat(songId).slice(0, 40) };
          });
          writePlaylists(next);
          renderPlaylists();
        });
        add.append(select, addButton, currentButton);
        card.append(title, meta, actions, songs, add);
        boards.appendChild(card);
      });
    }
    function placeStudio() {
      let studio = parentDoc.getElementById("play-studio");
      if (!studio) {
        studio = parentDoc.createElement("aside");
        studio.id = "play-studio";
        studio.className = "play-studio";
        studio.dataset.build = "songs-16";
        studio.innerHTML = [
          '<p class="carol-kicker">MY LIST</p>',
          '<h2 class="play-title">나만의 플레이리스트</h2>',
          '<p class="play-note">만든 목록은 이 브라우저에만 남아요.</p>',
          '<form class="play-new"><input maxlength="24" placeholder="플레이리스트 이름" aria-label="플레이리스트 이름">',
          '<button type="submit">만들기</button></form>',
          '<div class="play-boards"></div>'
        ].join("");
        studio.querySelector("form").addEventListener("submit", function (event) {
          event.preventDefault();
          const input = studio.querySelector("input");
          const name = (input.value || "").replace(/\\s+/g, " ").trim().slice(0, 24);
          if (!name) return;
          const rows = readPlaylists();
          if (rows.length >= 12) return;
          rows.push({ id: "p" + Date.now().toString(36), name: name, songs: [] });
          writePlaylists(rows);
          input.value = "";
          renderPlaylists();
        });
      }
      const wide = parentWin.matchMedia("(min-width: 1320px)").matches;
      if (wide) {
        if (studio.parentElement !== parentDoc.body) parentDoc.body.appendChild(studio);
        studio.classList.add("is-docked");
        parentDoc.documentElement.dataset.playDock = "1";
      } else if (panel.isConnected) {
        if (studio.parentElement !== panel) panel.appendChild(studio);
        studio.classList.remove("is-docked");
        delete parentDoc.documentElement.dataset.playDock;
      }
      renderPlaylists();
    }
    parentWin.__mlPlaceStudio = placeStudio;
    placeStudio();
    renderList();
    tasteNote();
    panel.querySelector(".carol-bar").addEventListener("click", function (event) {
      if (!audio.duration) return;
      const rect = this.getBoundingClientRect();
      audio.currentTime = audio.duration * Math.min(1, Math.max(0, (event.clientX - rect.left) / rect.width));
    });
    function tick() {
      if (!panel.isConnected) return;
      times[0].textContent = clock(audio.currentTime);
      times[1].textContent = clock(audio.duration);
      bar.style.width = audio.duration ? (audio.currentTime / audio.duration * 100) + "%" : "0";
    }
    parentWin.__mlTracks = tracks;
    parentWin.__mlCarolRender = render;
    parentWin.__mlCarolLoad = load;
    parentWin.__mlCarolTick = tick;
    if (!audio.dataset.wired) {
      audio.dataset.wired = "1";
      audio.addEventListener("play", function () {
        if (parentWin.__mlCarolRender) parentWin.__mlCarolRender();
        const list = parentWin.__mlTracks || [];
        const track = list[Number(audio.dataset.index || 0)];
        if (!track) return;
        const mark = String(track.id || track.title);
        if (audio.dataset.counted === mark) return;
        audio.dataset.counted = mark;
        reportActivity("play", track.title);
      });
      audio.addEventListener("pause", function () {
        if (parentWin.__mlCarolRender) parentWin.__mlCarolRender();
      });
      audio.addEventListener("ended", function () {
        const list = parentWin.__mlTracks || [];
        const current = Number(audio.dataset.index || 0);
        const track = list[current];
        if (track && track.today && parentWin.localStorage.getItem("mlcal-found-2") !== "1") {
          parentWin.localStorage.setItem("mlcal-found-2", "1");
          reportActivity("egg", "2");
          parentWin.__mlEggPending = parentWin.__mlEggPending || {};
          parentWin.__mlEggPending[2] = true;
          parentWin.alert("2번째 이스터 에그를 찾으셨습니다");
          if (parentWin.__mlCelebrateEgg) parentWin.__mlCelebrateEgg(2);
        }
        if (typeof parentWin.__mlCarolAfter === "function") parentWin.__mlCarolAfter();
        else if (parentWin.__mlCarolLoad) parentWin.__mlCarolLoad(current + 1, true);
      });
      audio.addEventListener("timeupdate", function () {
        if (parentWin.__mlCarolTick) parentWin.__mlCarolTick();
      });
    }
    if (audio.getAttribute("src")) {
      index = Number(audio.dataset.index || 0);
      if (!tracks[index]) index = 0;
      render();
      tick();
    } else {
      load(preferredStart(), false);
    }
  } else {
    parentWin.__mlTracks = tracks;
  }
  parentWin.__mlCarolPanel = panel;
  parentWin.__mlNotePlay = function (track) {
    notePlay(track);
    if (typeof parentWin.__mlTasteNote === "function") parentWin.__mlTasteNote();
    if (typeof parentWin.__mlCarolRender === "function") parentWin.__mlCarolRender();
  };
  if (audio && !audio.dataset.tasteWired) {
    audio.dataset.tasteWired = "1";
    audio.addEventListener("play", function () {
      const playing = (parentWin.__mlTracks || [])[Number(audio.dataset.index || 0)];
      if (!playing) return;
      const mark = String(playing.id || playing.title);
      if (audio.dataset.tasteMark === mark) return;
      audio.dataset.tasteMark = mark;
      if (typeof parentWin.__mlNotePlay === "function") parentWin.__mlNotePlay(playing);
    });
  }

  function place() {
    const hero = parentDoc.querySelector(".hero");
    const brand = hero && hero.querySelector(".brand");
    const box = parentDoc.getElementById("carol-panel");
    if (!hero || !brand || !box) return;
    if (box.previousElementSibling !== brand) brand.insertAdjacentElement("afterend", box);
    box.style.width = "";
    box.style.top = "";
    box.style.left = "";
    if (typeof parentWin.__mlPlaceStudio === "function") parentWin.__mlPlaceStudio();
  }
  place();
  parentWin.requestAnimationFrame(place);
  if (!parentWin.__mlCarolKeep) {
    parentWin.__mlCarolKeep = new parentWin.MutationObserver(function () {
      const box = parentWin.__mlCarolPanel;
      if (!box || box.dataset.build !== "songs-16") return;
      const brand = parentDoc.querySelector(".hero .brand");
      if (!brand || box.previousElementSibling === brand) return;
      brand.insertAdjacentElement("afterend", box);
    });
    parentWin.__mlCarolKeep.observe(parentDoc.body, { childList: true, subtree: true });
    parentWin.addEventListener("resize", place);
  }

  function readCaught() {
    try {
      const raw = JSON.parse(parentWin.localStorage.getItem("mlcal-caught") || "[]");
      return Array.isArray(raw) ? raw.map(String) : [];
    } catch (error) {
      return [];
    }
  }
  function syncFloaterTotal() {
    const seen = {};
    readCaught().forEach(function (id) { seen[id] = 1; });
    parentDoc.querySelectorAll(".flyer, .flake").forEach(function (node) {
      if (node.dataset.fortune) seen[String(node.dataset.fortune)] = 1;
    });
    const total = Object.keys(seen).length;
    const prev = Number(parentWin.localStorage.getItem("mlcal-floater-total") || 0);
    const next = Math.max(prev, total);
    if (next !== prev) parentWin.localStorage.setItem("mlcal-floater-total", String(next));
    return next;
  }
  function sweepCaught() {
    if (!parentDoc.querySelector(".sky, .snow")) return;
    const caught = readCaught();
    parentDoc.querySelectorAll(".flyer, .flake").forEach(function (node) {
      if (caught.indexOf(String(node.dataset.fortune)) !== -1) node.remove();
    });
    syncFloaterTotal();
  }
  parentWin.__mlNoteCatch = function (id) {
    const caught = readCaught();
    const key = String(id);
    if (!key || caught.indexOf(key) !== -1) return false;
    caught.push(key);
    parentWin.localStorage.setItem("mlcal-caught", JSON.stringify(caught));
    syncFloaterTotal();
    const progress = Number(parentWin.localStorage.getItem("mlcal-found-3-progress") || 0) + 1;
    parentWin.localStorage.setItem("mlcal-found-3-progress", String(progress));
    return progress >= 5;
  };
  parentWin.__mlShowEgg3 = function () {
    if (parentWin.localStorage.getItem("mlcal-found-3") === "1") return;
    parentWin.localStorage.setItem("mlcal-found-3", "1");
    reportActivity("egg", "3");
    parentWin.__mlEggPending = parentWin.__mlEggPending || {};
    parentWin.__mlEggPending[3] = true;
    let card = parentDoc.getElementById("egg3-card");
    if (!card) {
      card = parentDoc.createElement("aside");
      card.id = "egg3-card";
      card.className = "egg";
      card.innerHTML = [
        '<button type="button" class="fortune-close" aria-label="닫기">×</button>',
        '<p class="egg-kicker">EASTER EGG</p>',
        '<h3>3번째 이스터 에그를<br>찾으셨습니다</h3>'
      ].join("");
      parentDoc.body.appendChild(card);
      card.querySelector("button").addEventListener("click", function (event) {
        event.stopPropagation();
        card.hidden = true;
      });
    }
    const flash = parentDoc.createElement("div");
    flash.className = "win-flash";
    parentDoc.body.appendChild(flash);
    parentWin.setTimeout(function () { flash.remove(); }, 900);
    card.hidden = false;
    const watch = parentWin.setInterval(function () {
      if (!card.hidden) return;
      parentWin.clearInterval(watch);
      if (parentWin.__mlCelebrateEgg) parentWin.__mlCelebrateEgg(3);
    }, 80);
  };
  function paintEggs() {
    const pending = parentWin.__mlEggPending || {};
    const found = [
      parentWin.localStorage.getItem("mlcal-found-1") === "1",
      parentWin.localStorage.getItem("mlcal-found-2") === "1",
      parentWin.localStorage.getItem("mlcal-found-3") === "1",
    ];
    parentDoc.querySelectorAll(".nest [data-egg]").forEach(function (egg) {
      const number = Number(egg.dataset.egg);
      if (pending[number] || egg.dataset.flying === "1") return;
      egg.classList.toggle("lit", !!found[number - 1]);
    });
  }
  function sparkle(x, y) {
    const pop = parentDoc.createElement("div");
    pop.className = "burst win";
    pop.style.left = x + "px";
    pop.style.top = y + "px";
    const sparks = ["#fff7d6", "#ffe08a", "#f6b73c", "#fff", "#9f1239"];
    for (let index = 0; index < 16; index += 1) {
      const bit = parentDoc.createElement("i");
      const angle = (Math.PI * 2 * index) / 16;
      const dist = 70 + (index % 4) * 28;
      bit.style.setProperty("--dx", Math.cos(angle) * dist + "px");
      bit.style.setProperty("--dy", Math.sin(angle) * dist + "px");
      bit.style.background = sparks[index % sparks.length];
      pop.appendChild(bit);
    }
    parentDoc.body.appendChild(pop);
    parentWin.setTimeout(function () { pop.remove(); }, 1000);
  }
  parentWin.__mlCelebrateEgg = function (number) {
    const pending = parentWin.__mlEggPending || {};
    if (!pending[number]) return;
    delete pending[number];
    const egg = parentDoc.querySelector('.nest [data-egg="' + number + '"]');
    if (!egg) return;
    if (parentWin.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      egg.classList.add("lit");
      return;
    }
    if (egg.dataset.flying === "1") return;
    egg.dataset.flying = "1";
    const start = egg.getBoundingClientRect();
    const flyer = parentDoc.createElement("i");
    flyer.className = "egg-flyer";
    flyer.style.left = start.left + "px";
    flyer.style.top = start.top + "px";
    flyer.style.width = start.width + "px";
    flyer.style.height = start.height + "px";
    parentDoc.body.appendChild(flyer);
    egg.style.visibility = "hidden";
    const dx = parentWin.innerWidth / 2 - (start.left + start.width / 2);
    const dy = parentWin.innerHeight / 2 - (start.top + start.height / 2) - 10;
    const approach = flyer.animate([
      { transform: "translate(0px, 0px) scale(1)" },
      { transform: "translate(" + (dx * 0.5) + "px, " + (dy * 0.35) + "px) scale(2.1)", offset: 0.45 },
      { transform: "translate(" + dx + "px, " + dy + "px) scale(3.8)" }
    ], { duration: 780, easing: "cubic-bezier(.16, 1.12, .28, 1)", fill: "forwards" });
    approach.onfinish = function () {
      flyer.classList.add("lit");
      const flash = parentDoc.createElement("div");
      flash.className = "win-flash";
      parentDoc.body.appendChild(flash);
      parentWin.setTimeout(function () { flash.remove(); }, 700);
      sparkle(parentWin.innerWidth / 2, parentWin.innerHeight / 2);
      parentWin.setTimeout(function () {
        const home = egg.getBoundingClientRect();
        const backX = home.width ? (home.left + home.width / 2) - (start.left + start.width / 2) : 0;
        const backY = home.height ? (home.top + home.height / 2) - (start.top + start.height / 2) : 0;
        const back = flyer.animate([
          { transform: "translate(" + dx + "px, " + dy + "px) scale(3.8)" },
          { transform: "translate(" + backX + "px, " + backY + "px) scale(1)" }
        ], { duration: 700, easing: "cubic-bezier(.45, 0, .2, 1)", fill: "forwards" });
        back.onfinish = function () {
          flyer.remove();
          egg.style.visibility = "";
          egg.classList.add("lit");
          delete egg.dataset.flying;
        };
      }, 680);
    };
  };
  parentWin.__mlPaintEggs = paintEggs;
  sweepCaught();
  paintEggs();
  parentWin.requestAnimationFrame(function () {
    sweepCaught();
    paintEggs();
  });
})();
(function () {
  const parentWin = window.parent;
  const parentDoc = parentWin.document;
  if (parentDoc.documentElement.dataset.fortuneBound) return;
  parentDoc.documentElement.dataset.fortuneBound = "1";
  const fortunes = __FORTUNES__;
  const colors = __COLORS__;
  const bits = __BITS__;
  const week = "일월화수목금토";

  function todayFortune(slot) {
    const now = new Date();
    const key = now.getFullYear() * 10000 + (now.getMonth() + 1) * 100 + now.getDate();
    const sponsorSlots = [3, 10, 24, 33];
    const rawNumber = Number(slot);
    const sponsored = slot === "sponsor" || sponsorSlots.indexOf(rawNumber) !== -1;
    const sponsorIndex = fortunes.findIndex(function (item) { return item.title === "후원"; });
    const raw = sponsored ? 18 : (rawNumber || 0);
    const pick = sponsored ? Math.max(sponsorIndex, 0) : raw % fortunes.length;
    const mix = key + raw * 17;
    const item = fortunes[pick];
    const hour = 9 + (mix % 8);
    return {
      when: (now.getMonth() + 1) + "월 " + now.getDate() + "일 " + week[now.getDay()] + "요일",
      title: item.title,
      body: item.body,
      work: item.work,
      people: item.people,
      mind: item.mind,
      sponsored: sponsored,
      extra: "행운의 색 " + colors[mix % colors.length]
        + " · 숫자 " + ((mix % 9) + 1)
        + " · " + hour + "시 전후 · " + bits[mix % bits.length]
    };
  }
  function burst(x, y, win) {
    if (win) {
      const flash = parentDoc.createElement("div");
      flash.className = "win-flash";
      parentDoc.body.appendChild(flash);
      parentWin.setTimeout(function () { flash.remove(); }, 900);
    }
    const pop = parentDoc.createElement("div");
    pop.className = win ? "burst win" : "burst";
    pop.style.left = x + "px";
    pop.style.top = y + "px";
    const sparks = ["#9f1239", "#e0a31a", "#166534", "#fff", "#fb7185", "#fbbf24"];
    const count = win ? 32 : 12;
    for (let index = 0; index < count; index += 1) {
      const bit = parentDoc.createElement("i");
      const angle = (Math.PI * 2 * index) / count;
      const dist = win ? 90 + (index % 5) * 36 : 34 + (index % 3) * 18;
      if (win && index % 3 === 0) bit.className = "ribbon";
      bit.style.setProperty("--dx", Math.cos(angle) * dist + "px");
      bit.style.setProperty("--dy", Math.sin(angle) * dist + "px");
      bit.style.background = sparks[index % sparks.length];
      pop.appendChild(bit);
    }
    const bang = parentDoc.createElement("b");
    bang.textContent = "펑";
    pop.appendChild(bang);
    if (win) {
      const prize = parentDoc.createElement("b");
      prize.className = "prize";
      prize.textContent = "당첨!";
      pop.appendChild(prize);
    }
    parentDoc.body.appendChild(pop);
    parentWin.setTimeout(function () { pop.remove(); }, win ? 1200 : 700);
  }
  let card = null;
  function hideFortune() {
    if (!card || card.hidden) return;
    card.hidden = true;
    if (parentWin.__mlCelebrateEgg) parentWin.__mlCelebrateEgg(1);
  }
  function showFortune(x, y, slot) {
    if (!card) {
      card = parentDoc.createElement("aside");
      card.id = "fortune-card";
      card.className = "fortune";
      card.hidden = true;
      card.innerHTML = [
        '<button type="button" class="fortune-close" aria-label="운세 닫기">×</button>',
        '<p class="fortune-kicker">오늘의 운세</p>',
        '<p class="fortune-when"></p>',
        '<h3 class="fortune-title"></h3>',
        '<p class="fortune-body"></p>',
        '<p class="fortune-egg" hidden>1번째 이스터 에그를 찾으셨습니다</p>',
        '<ul class="fortune-lines">',
        '<li><b>일</b><span class="fortune-work"></span></li>',
        '<li><b>사람</b><span class="fortune-people"></span></li>',
        '<li><b>마음</b><span class="fortune-mind"></span></li>',
        '</ul>',
        '<p class="fortune-extra"></p>'
      ].join("");
      parentDoc.body.appendChild(card);
      card.querySelector(".fortune-close").addEventListener("click", function (event) {
        event.stopPropagation();
        hideFortune();
      });
      parentDoc.addEventListener("keydown", function (event) {
        if (event.key === "Escape") hideFortune();
      });
    }
    if (slot === "hyeseon") {
      card.classList.remove("win");
      card.classList.add("intro");
      card.querySelector(".fortune-kicker").hidden = true;
      card.querySelector(".fortune-when").hidden = true;
      card.querySelector(".fortune-title").hidden = true;
      card.querySelector(".fortune-egg").hidden = true;
      card.querySelector(".fortune-lines").hidden = true;
      card.querySelector(".fortune-extra").hidden = true;
      card.querySelector(".fortune-body").textContent = "안녕하세요\\n한고원 가산의 자존심\\n추천시스템의 여왕\\n손혜선입니다";
      card.hidden = false;
      const introWidth = card.offsetWidth || 320;
      const introHeight = card.offsetHeight || 180;
      card.style.left = Math.max(12, (parentWin.innerWidth - introWidth) / 2) + "px";
      card.style.top = Math.max(72, (parentWin.innerHeight - introHeight) / 2) + "px";
      return;
    }
    const fortune = todayFortune(slot);
    card.classList.remove("win", "intro");
    card.querySelector(".fortune-kicker").hidden = false;
    card.querySelector(".fortune-when").hidden = false;
    card.querySelector(".fortune-title").hidden = false;
    card.querySelector(".fortune-kicker").textContent = fortune.sponsored ? "당첨" : "오늘의 운세";
    if (fortune.sponsored) {
      void card.offsetWidth;
      card.classList.add("win");
      const first = parentWin.localStorage.getItem("mlcal-found-1") !== "1";
      parentWin.localStorage.setItem("mlcal-found-1", "1");
      if (first) {
        parentWin.__mlEggPending = parentWin.__mlEggPending || {};
        parentWin.__mlEggPending[1] = true;
        if (typeof parentWin.__mlReport === "function") parentWin.__mlReport("egg", "1");
      }
    }
    card.querySelector(".fortune-when").textContent = fortune.when;
    card.querySelector(".fortune-title").textContent = fortune.title;
    card.querySelector(".fortune-body").textContent = fortune.body;
    let eggLine = card.querySelector(".fortune-egg");
    if (!eggLine) {
      eggLine = parentDoc.createElement("p");
      eggLine.className = "fortune-egg";
      card.querySelector(".fortune-body").insertAdjacentElement("afterend", eggLine);
    }
    eggLine.hidden = !fortune.sponsored;
    eggLine.textContent = fortune.sponsored ? "1번째 이스터 에그를 찾으셨습니다" : "";
    card.querySelector(".fortune-work").textContent = fortune.work || "";
    card.querySelector(".fortune-people").textContent = fortune.people || "";
    card.querySelector(".fortune-mind").textContent = fortune.mind || "";
    card.querySelector(".fortune-work").closest("li").hidden = !fortune.work;
    card.querySelector(".fortune-people").closest("li").hidden = !fortune.people;
    card.querySelector(".fortune-mind").closest("li").hidden = !fortune.mind;
    card.querySelector(".fortune-lines").hidden = !(fortune.work || fortune.people || fortune.mind);
    card.querySelector(".fortune-extra").hidden = !!fortune.sponsored;
    card.querySelector(".fortune-extra").textContent = fortune.extra;
    card.hidden = false;
    const width = card.offsetWidth || 280;
    const height = card.offsetHeight || 180;
    if (fortune.sponsored) {
      card.style.left = Math.max(12, (parentWin.innerWidth - width) / 2) + "px";
      card.style.top = Math.max(48, (parentWin.innerHeight - height) / 2) + "px";
    } else {
      card.style.left = Math.min(parentWin.innerWidth - width - 12, Math.max(12, x - width / 2)) + "px";
      card.style.top = Math.min(parentWin.innerHeight - height - 12, Math.max(72, y + 18)) + "px";
    }
  }
  parentDoc.addEventListener("click", function (event) {
    const target = event.target.closest && event.target.closest(".flyer, .flake");
    if (target) {
      if (target.dataset.caught) return;
      event.preventDefault();
      event.stopPropagation();
      target.dataset.caught = "1";
      const rect = target.getBoundingClientRect();
      const x = rect.left + rect.width / 2;
      const y = rect.top + rect.height / 2;
      target.style.visibility = "hidden";
      const fortuneSlot = target.dataset.fortune;
      const won = fortuneSlot !== "hyeseon" && todayFortune(fortuneSlot).sponsored;
      burst(won ? parentWin.innerWidth / 2 : x, won ? parentWin.innerHeight / 2 : y, won);
      showFortune(x, y, fortuneSlot);
      parentWin.setTimeout(function () {
        target.remove();
        if (fortuneSlot && parentWin.__mlNoteCatch && parentWin.__mlNoteCatch(fortuneSlot)) {
          if (parentWin.__mlShowEgg3) parentWin.__mlShowEgg3();
        }
      }, 40);
      return;
    }
    if (card && !card.hidden && !card.contains(event.target)) hideFortune();
  }, true);
})();
</script>
</body>
</html>
""".replace("__TRACKS__", payload).replace("__LISTENERS__", listeners).replace("__FORTUNES__", fortunes).replace("__COLORS__", colors).replace("__BITS__", bits)


def render_carol() -> None:
    st.components.v1.html(render_carol_script(), height=1, width=1, scrolling=False)


def render_hero(today: date, year: int, month: int, monitor_url: str) -> str:
    return (
        "<div class='snow'>" + render_flakes() + "</div>"
        "<div class='sky'>" + render_flyers() + "</div>"
        "<header class='hero'>"
        "<div class='brand'>"
        "<div class='brand-main'>"
        "<div class='hero-copy'><div class='kicker'>ML TEAM"
        f"<a class='monitor-link' href='{h(monitor_url)}' target='_blank' rel='noopener noreferrer'>모니터링</a>"
        "</div><h1>달력"
        "<span class='nest' aria-label='이스터 에그'>"
        "<i data-egg='1'></i><i data-egg='2'></i><i data-egg='3'></i>"
        "</span></h1>"
        "<p class='sub'><span>출장</span><i></i><span>연차</span><i></i><span>일정을 한눈에</span></p></div>"
        "</div>"
        f"<div class='brand-aside'><b>{month}월</b><span>{year}</span></div>"
        "</div>"
        f"{holiday_pills(today)}"
        "</header>"
    )


def render_stats(events: list[dict], selected: list[str]) -> str:
    counts = Counter(event["kind"] for event in events)
    ordered = [kind for kind in KIND_ORDER if counts[kind]]
    ordered += sorted(kind for kind in counts if kind not in KIND_ORDER)
    filtering = bool(selected)
    bits = []
    for kind in ordered:
        if not counts[kind]:
            continue
        checked = kind in selected
        css = "stat"
        if filtering and checked:
            css += " on"
        elif filtering:
            css += " off"
        fg, bg = kind_style(kind)
        action = "해제" if checked else "추가"
        bits.append(
            f"<a class='{css}' {nav_attrs(kind=kind, action='filter')} "
            f"aria-pressed='{'true' if checked else 'false'}' aria-label='{h(kind)} {action}'>"
            f"<b class='tick' aria-hidden='true'></b>"
            f"<i style='background:{bg};box-shadow:inset 0 0 0 1.5px {fg}'></i>"
            f"{h(kind)} {counts[kind]}</a>"
        )
    if not bits:
        return "<span class='stat quiet'>이 달 일정 없음</span>"
    return "".join(bits)


def render_chip(event: dict, color_mode: str, day: date) -> str:
    fg, bg = chip_colors(event, color_mode)
    dots = ""
    if color_mode != "사람":
        names = [person for person in event["people"] if person != "전부"]
        if names:
            dots = "<span class='dots'>" + "".join(
                f"<i class='dot' style='background:{person_style(name)[0]}'></i>" for name in names[:3]
            ) + "</span>"
    tip = event["title"]
    if event["projects"]:
        tip += " · " + ", ".join(event["projects"])
    if event["start"] != event["end"]:
        tip += " · " + span_text(event)
    label = chip_label(event)
    return (
        f"<a class='chip' {nav_attrs(day, event['id'])} style='color:{fg};background:{bg}' title='{h(tip)}' "
        f"aria-label='{h(label)} 수정'>"
        f"{dots}<span>{h(label)}</span></a>"
    )


def render_cell(
    day: date,
    month: int,
    day_events: list[dict],
    today: date,
    view_day: date | None,
    color_mode: str,
    filters: Filters,
) -> str:
    classes = ["cell"]
    if day.month != month:
        classes.append("out")
    if day == today:
        classes.append("today")
    if view_day is not None and day == view_day:
        classes.append("on")
    if day.month == 12 and day.day == 25:
        classes.append("xmas")
    num_class = "num"
    if day.weekday() == 6:
        num_class += " sun"
    elif day.weekday() == 5:
        num_class += " sat"
    visible = day_events[:MAX_CHIPS]
    hidden = len(day_events) - len(visible)
    chips = "".join(render_chip(event, color_mode, day) for event in visible)
    more = f"<div class='more'>+{hidden}</div>" if hidden else ""
    mark = "🎄" if day.month == 12 and day.day == 25 else ""
    summary = ", ".join(chip_label(event) for event in day_events) if day_events else "일정 없음"
    aria = f"{day.month}월 {day.day}일, {summary}"
    return (
        f"<div class='{' '.join(classes)}' data-date='{day.isoformat()}'>"
        f"<a class='day-fill' {nav_attrs(day)} aria-label='{h(aria)}'></a>"
        f"<div class='top'><span class='{num_class}'>{day.day}</span><span class='mark'>{mark}</span></div>"
        f"<div class='evs'>{chips}{more}</div></div>"
    )


def empty_copy(day: date, month_has_events: bool, filters_on: bool) -> tuple[str, str]:
    if filters_on:
        return "선택한 종류가 이 날에는 없어요.", "종류 체크를 바꾸면 다른 일정이 보여요."
    if day.month == 12 and day.day == 25:
        return "메리 크리스마스", "오늘은 일정 대신 불을 켜 두었어요."
    if not month_has_events and day.month == 12:
        return "이 날 등록된 일정이 없어요.", "아래에서 이 날의 일정을 등록할 수 있어요."
    if not month_has_events:
        return "이 날 등록된 일정이 없어요.", "아래에서 등록하거나, 다른 달의 팀 일정을 볼 수 있어요."
    return "이 날 등록된 일정이 없어요.", "아래에서 일정을 등록할 수 있어요."


LEAVE_KINDS = {"연차", "반차(오전)", "반차(오후)", "공가(건강검진 등)", "대체휴무", "예비군"}
FIELD_KINDS = {"출장"}


def leave_label(kind: str) -> str:
    return {"반차(오전)": "오전 반차", "반차(오후)": "오후 반차"}.get(kind, kind)


def duration_text(event: dict) -> str:
    days = (event["end"] - event["start"]).days + 1
    if event["kind"] in {"반차(오전)", "반차(오후)"}:
        amount = days * 0.5
        length = f"{amount:g}일"
    else:
        length = f"{days}일"
    start, end = event["start"], event["end"]
    if start == end:
        return f"{start.isoformat()} ({length})"
    return f"{start.isoformat()} ~ {end.isoformat()} ({length})"


def row_names(event: dict) -> list[str]:
    names = [person for person in event["people"] if person != "전부"]
    if "전부" in event["people"]:
        names = ["전부", *names]
    return names or [event["title"] or "—"]


def visit_text(event: dict) -> str:
    note = (event.get("note") or "").strip()
    projects = event.get("projects") or []
    if note and note not in projects and note != ", ".join(projects):
        return note
    return "—"


def sheet_link(text: str, day: date, event_id: str) -> str:
    return f"<a {nav_attrs(day, event_id)}>{h(text)}</a>"


def sheet_markup(title: str, headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{h(name)}</th>" for name in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        "<section class='sheet'>"
        f"<h3 class='sheet-title'><i></i>{h(title)}</h3>"
        f"<div class='sheet-scroll'><table class='sheet-table'><thead><tr>{head}</tr></thead>"
        f"<tbody>{body}</tbody></table></div></section>"
    )


def render_day_sheets(day: date, events: list[dict]) -> str:
    field_rows = []
    leave_rows = []
    other_rows = []
    field_people = leave_people = False
    for event in events:
        names = row_names(event)
        named = bool(event["people"])
        projects = ", ".join(event["projects"]) or "—"
        if event["kind"] in FIELD_KINDS:
            field_people = field_people or named
            when = "종일" if event["start"] == event["end"] else duration_text(event)
            for name in names:
                field_rows.append([
                    sheet_link(name, day, event["id"]),
                    h(when),
                    h(visit_text(event)),
                    h(projects),
                ])
        elif event["kind"] in LEAVE_KINDS:
            leave_people = leave_people or named
            for name in names:
                leave_rows.append([
                    sheet_link(name, day, event["id"]),
                    h(leave_label(event["kind"])),
                    h(duration_text(event)),
                ])
        else:
            for name in names:
                other_rows.append([
                    sheet_link(name, day, event["id"]),
                    h(event["kind"]),
                    h(projects if projects != "—" else (event.get("note") or "—")),
                    h(duration_text(event)),
                ])
    stamp = day.isoformat()
    blocks = []
    if field_rows:
        unit = "명" if field_people else "건"
        blocks.append(sheet_markup(
            f"{stamp} 외근 {len(field_rows)}{unit}",
            ["이름", "시간", "방문처", "프로젝트"],
            field_rows,
        ))
    if leave_rows:
        unit = "명" if leave_people else "건"
        blocks.append(sheet_markup(
            f"{stamp} 휴가자 {len(leave_rows)}{unit}",
            ["이름", "종류", "기간"],
            leave_rows,
        ))
    if other_rows:
        blocks.append(sheet_markup(
            f"{stamp} 기타 일정 {len(other_rows)}건",
            ["이름", "종류", "내용", "기간"],
            other_rows,
        ))
    return "".join(blocks)


def render_detail(day: date | None, events: list[dict], today: date, month_has_events: bool, filters: Filters) -> str:
    if day is None:
        return "<div class='detail empty'><div><b>날짜를 눌러 일정을 등록하세요.</b></div></div>"
    flag = "<span class='today-flag'>오늘</span>" if day == today else ""
    heading = (
        f"<div class='detail-kicker'>선택한 날</div>"
        f"<div class='detail-title'>{day.month}월 {day.day}일 {WEEKDAY[day.weekday()]}요일{flag}</div>"
    )
    if not events:
        title, body = empty_copy(day, month_has_events, filters.active)
        return (
            f"<section class='detail'>{heading}"
            f"<div class='empty'><div class='empty-ico'>🎁</div><div><b>{h(title)}</b><p>{h(body)}</p></div></div>"
            "</section>"
        )
    return f"<section class='detail'>{heading}{render_day_sheets(day, events)}</section>"


def render_board(
    year: int,
    month: int,
    filtered: list[dict],
    today: date,
    view_day: date | None,
    filters: Filters,
    month_has_events: bool,
    stats_events: list[dict],
) -> str:
    weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(year, month)
    by_day = bucket_days(filtered)
    headers = []
    for index, name in enumerate("일월화수목금토"):
        css = "wd sun" if index == 0 else "wd sat" if index == 6 else "wd"
        headers.append(f"<div class='{css}'>{name}</div>")
    cells = []
    for week in weeks:
        for day in week:
            cells.append(
                render_cell(
                    day,
                    month,
                    by_day.get(day, []),
                    today,
                    view_day,
                    filters.color_mode,
                    filters,
                )
            )
    count = sum(1 for event in filtered if overlaps_month(event, year, month))
    detail_events = []
    if view_day is not None:
        detail_events = by_day.get(view_day, [])
    return (
        "<section class='board'>"
        f"{render_garland()}"
        "<div class='board-head'><div>"
        f"<div class='en'>{EN_MONTH[month].upper()}</div>"
        f"<h2>{year}년 {month}월 <em>{count}건</em></h2>"
        "</div>"
        f"<div class='stats'>{render_stats([event for event in stats_events if overlaps_month(event, year, month)], filters.kinds)}</div>"
        "</div>"
        f"<div class='cal-scroll'><div class='cal'>{''.join(headers)}{''.join(cells)}</div></div>"
        f"{render_detail(view_day, detail_events, today, month_has_events, filters)}"
        "</section>"
    )


def agenda_message(month: int, filters_on: bool, raw_count: int) -> tuple[str, str]:
    if filters_on and raw_count:
        return "필터에 맞는 일정이 이 달에 없어요.", "사람, 상태, 프로젝트를 다시 골라 보세요."
    if month == 12 and raw_count == 0:
        return "12월에 적힌 일정이 아직 없어요.", "날짜를 누르면 일정을 등록할 수 있어요."
    return "이 달에 적힌 일정이 없어요.", "다른 달로 옮겨 확인해 보세요."


def render_agenda(
    year: int,
    month: int,
    events: list[dict],
    view_day: date | None,
    filters: Filters,
    raw_count: int,
) -> str:
    if not events:
        title, body = agenda_message(month, filters.active, raw_count)
        body_html = (
            f"<div class='empty'><div class='empty-ico'>🎄</div><div><b>{h(title)}</b><p>{h(body)}</p></div></div>"
        )
    else:
        rows = []
        ordered = sorted(events, key=lambda event: (event["start"], kind_rank(event["kind"]), event["title"]))
        month_start = date(year, month, 1)
        for event in ordered:
            anchor = event["start"] if event["start"] >= month_start else month_start
            fg, bg = chip_colors(event, "근무 상태")
            css = "ag on" if view_day and event["start"] <= view_day <= event["end"] else "ag"
            number = str(event["start"].day)
            if event["start"].month != month or event["start"].year != year:
                number = f"{event['start'].month}/{event['start'].day}"
            sub = WEEKDAY[event["start"].weekday()]
            if event["start"] != event["end"]:
                sub = f"{sub} · {(event['end'] - event['start']).days + 1}일"
            meta = meta_line(event)
            meta_html = f"<div class='ag-meta'>{h(meta)}</div>" if meta else ""
            rows.append(
                f"<a class='{css}' {nav_attrs(anchor, event['id'])}>"
                f"<div class='ag-date'><b>{h(number)}</b><span>{h(sub)}</span></div>"
                "<div class='ag-body'>"
                f"<span class='dkind' style='color:{fg};background:{bg}'>{h(event['kind'])}</span>"
                f"<div class='ag-title'>{h(event['title'])}</div>{meta_html}</div></a>"
            )
        body_html = "".join(rows)
    return (
        "<section class='board agenda'>"
        f"<h3>이 달의 일정</h3>{body_html}"
        "</section>"
    )


def legend_markup(color_mode: str, events: list[dict], people: list[str]) -> str:
    if color_mode == "사람":
        rows = [(name, person_style(name)) for name in people]
    else:
        used = {event["kind"] for event in events}
        ordered = [kind for kind in KIND_ORDER if kind in used]
        ordered += sorted(used - set(ordered))
        rows = [(kind, kind_style(kind)) for kind in ordered]
    items = []
    for name, (fg, bg) in rows:
        items.append(f"<span class='key'><i style='background:{bg};border-color:{fg}'></i>{h(name)}</span>")
    return "<div class='legend'>" + "".join(items) + "</div>"


def qp_get(key: str) -> str:
    if key not in st.query_params:
        return ""
    value = st.query_params[key]
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ""
    return "" if value is None else str(value)


def listed(value: str, allowed: list[str]) -> list[str]:
    found = []
    for part in value.split(","):
        part = part.strip()
        if part in allowed and part not in found:
            found.append(part)
    return found


def init_state(today: date, low: int, high: int, catalog: Catalog) -> None:
    if st.session_state.get("_ready"):
        return
    year = _as_int(qp_get("y"), today.year)
    month = _as_int(qp_get("m"), today.month)
    if not (low <= year <= high and 1 <= month <= 12):
        year, month = today.year, today.month
    selected = qp_get("d")
    try:
        if selected:
            date.fromisoformat(selected)
    except ValueError:
        selected = ""
    st.session_state.month_pick = month_label(year, month)
    st.session_state.who = listed(qp_get("who"), catalog.people)
    st.session_state.kind = listed(qp_get("kind"), catalog.kinds)
    st.session_state.proj = listed(qp_get("proj"), catalog.projects)
    st.session_state.q = qp_get("q")
    st.session_state.color_mode = "사람" if qp_get("color") == "person" else "근무 상태"
    st.session_state.selected_day = selected
    st.session_state.edit_id = qp_get("edit")
    st.session_state._shown_month = st.session_state.month_pick
    st.session_state._ready = True


def _as_int(value: str, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def sync_query(params: dict[str, str]) -> None:
    current = {key: qp_get(key) for key in QUERY_KEYS}
    desired = {key: params.get(key, "") for key in QUERY_KEYS}
    if current == desired:
        return
    st.query_params.clear()
    for key, value in desired.items():
        if value:
            st.query_params[key] = value


CALENDAR_PASSWORD = "ml"
GATE_HTML = """
<style>
header[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
#MainMenu,
footer,
section[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"],
button[data-testid="stExpandSidebarButton"] {
  display: none !important;
}
.stApp { background: #f6f1e7 !important; }
[data-testid="stMain"] {
  min-height: 100vh;
  display: flex !important;
  flex-direction: column !important;
  align-items: center !important;
  justify-content: center !important;
}
[data-testid="stMain"] .block-container {
  min-height: 0;
  width: min(360px, calc(100vw - 40px));
  max-width: 360px !important;
  padding: 0 !important;
}
div[data-testid="stForm"] {
  border: 0;
  border-radius: 28px;
  padding: 22px 22px 18px;
  background: #fffdf8;
  box-shadow: 0 24px 60px rgba(90, 30, 20, .14);
}
div[data-testid="stForm"] [data-testid="stTextInput"] label p {
  font-weight: 700;
  color: #78716c;
}
.gate-hint {
  margin: 2px 2px 14px;
  color: #78716c;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.6;
}
.gate-hint b {
  display: block;
  margin-bottom: 4px;
  color: #9f1239;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: .08em;
}
.gate-hint span { display: block; }
</style>
<div hidden></div>
"""


def require_calendar_password() -> None:
    if st.session_state.get("calendar_ok"):
        return
    st.html(GATE_HTML)
    with st.form("calendar_lock"):
        st.markdown(
            "<p class='gate-hint'><b>비밀번호 힌트</b><span>두글자</span><span>우리는 OO 팀이다</span></p>",
            unsafe_allow_html=True,
        )
        password = st.text_input("비밀번호", type="password", placeholder="비밀번호")
        submitted = st.form_submit_button("접속하기", type="primary", width="stretch")
    if submitted and password == CALENDAR_PASSWORD:
        st.session_state.calendar_ok = True
        st.rerun()
    if submitted:
        st.error("비밀번호가 맞지 않아요.")
    st.stop()


def current_filters() -> Filters:
    selected = [kind for kind in KIND_ORDER if kind in st.session_state.kind]
    selected += [kind for kind in st.session_state.kind if kind not in selected]
    return Filters(who=[], kinds=selected, projects=[], query="", color_mode="근무 상태")


def apply_calendar_nav(payload: dict, low: int, high: int) -> None:
    action = str(payload.get("action") or "")
    if action == "filter":
        kind = str(payload.get("kind") or "")
        if kind not in st.session_state.kind and kind not in KIND_ORDER:
            return
        chosen = [item for item in st.session_state.kind if item != kind]
        if kind not in st.session_state.kind:
            chosen.append(kind)
        order = {name: index for index, name in enumerate(KIND_ORDER)}
        chosen.sort(key=lambda name: (order.get(name, len(KIND_ORDER)), name))
        st.session_state.kind = chosen
        return
    if action != "open":
        return
    try:
        picked = date.fromisoformat(str(payload.get("day") or ""))
    except ValueError:
        return
    if not (low <= picked.year <= high):
        return
    label = month_label(picked.year, picked.month)
    st.session_state.month_pick = label
    st.session_state._shown_month = label
    st.session_state.selected_day = picked.isoformat()
    st.session_state.edit_id = str(payload.get("edit") or "")


def paint_view(year: int, month: int, selected: str, edit: str, filters: Filters) -> None:
    query = json.dumps("?" + urlencode(query_params(year, month, filters, selected, edit)))
    st.html(
        "<script>(function(){"
        "var aside=document.querySelector('.brand-aside');"
        "if(aside){"
        "var name=aside.querySelector('b');"
        "var yearText=aside.querySelector('span');"
        f"if(name)name.textContent='{int(month)}월';"
        f"if(yearText)yearText.textContent='{int(year)}';"
        "}"
        "var next=new URL(location.href);"
        f"next.search={query};"
        "if(next.search!==location.search)history.replaceState(history.state,'',next);"
        "})();</script><span hidden></span>",
        unsafe_allow_javascript=True,
    )


def listen_calendar_nav() -> dict | None:
    payload = _CAL_NAV(default=None, key="mlcal_nav", tab_index=-1)
    return payload if isinstance(payload, dict) else None


@st.fragment
def show_calendar(
    events: list[dict],
    catalog: Catalog,
    today: date,
    low: int,
    high: int,
    labels: list[str],
) -> None:
    payload = listen_calendar_nav()
    token = str(payload.get("id") or "") if payload else ""
    if token and token != st.session_state.get("_cal_nav"):
        st.session_state._cal_nav = token
        apply_calendar_nav(payload or {}, low, high)

    if st.session_state.month_pick not in labels:
        st.session_state.month_pick = month_label(today.year, today.month)
    year, month = parse_month_label(st.session_state.month_pick)
    previous, today_col, nxt, month_col = st.columns([1, 1, 1, 3], vertical_alignment="bottom", gap="small")
    with previous:
        if st.button("이전 달", key="prev_month", width="stretch", disabled=(year, month) == (low, 1)):
            st.session_state.month_pick = month_label(*shift_month(year, month, -1, low, high))
    with today_col:
        if st.button("오늘", key="jump_today", type="primary", width="stretch"):
            label = month_label(today.year, today.month)
            st.session_state.month_pick = label
            st.session_state.selected_day = today.isoformat()
            st.session_state.edit_id = ""
            st.session_state._shown_month = label
    with nxt:
        if st.button("다음 달", key="next_month", width="stretch", disabled=(year, month) == (high, 12)):
            st.session_state.month_pick = month_label(*shift_month(year, month, 1, low, high))
    with month_col:
        st.selectbox("보는 달", labels, key="month_pick")

    if st.session_state._shown_month != st.session_state.month_pick:
        st.session_state.selected_day = ""
        st.session_state.edit_id = ""
        st.session_state._shown_month = st.session_state.month_pick
    year, month = parse_month_label(st.session_state.month_pick)
    filters = current_filters()
    paint_view(
        year,
        month,
        st.session_state.selected_day,
        st.session_state.get("edit_id") or "",
        filters,
    )

    filtered = [event for event in events if event_matches(event, filters)]
    weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(year, month)
    grid_days = {day for week in weeks for day in week}
    explicit = None
    if st.session_state.selected_day:
        try:
            explicit = date.fromisoformat(st.session_state.selected_day)
        except ValueError:
            explicit = None
    if explicit in grid_days:
        view_day = explicit
    elif today.year == year and today.month == month:
        view_day = today
    else:
        view_day = None
    month_events = [event for event in filtered if overlaps_month(event, year, month)]
    raw_month = [event for event in events if overlaps_month(event, year, month)]
    st.html(
        "<style>" + CSS + "</style><div class='stack'>"
        + render_board(
            year,
            month,
            filtered,
            today,
            view_day,
            filters,
            bool(raw_month),
            raw_month,
        )
        + "</div>"
    )
    render_register(view_day, date(low, 1, 1), date(high, 12, 31), catalog)
    st.html(
        "<style>" + CSS + "</style><div class='stack'>"
        + render_agenda(
            year,
            month,
            month_events,
            view_day,
            filters,
            len(raw_month),
        )
        + "</div>"
    )
    edit_id = st.session_state.get("edit_id") or ""
    if edit_id and any(event["id"] == edit_id for event in events):
        edit_event_dialog(edit_id)
    elif edit_id:
        st.session_state.edit_id = ""


def main() -> None:
    st.set_page_config(page_title="달력", page_icon="🎄", layout="wide", initial_sidebar_state="collapsed")
    require_calendar_password()
    if not DATA_PATH.exists():
        st.error("events.json 파일을 찾을 수 없어요.")
        st.stop()

    events = load_bundle()
    catalog = load_catalog()
    today = date.today()
    low, high = year_bounds(today)
    labels = month_labels(low, high)

    init_state(today, low, high, catalog)
    if st.session_state.pop("_clear", False):
        st.session_state.who = []
        st.session_state.kind = []
        st.session_state.proj = []
        st.session_state.q = ""
    if st.session_state._shown_month != st.session_state.month_pick:
        st.session_state.selected_day = ""
        st.session_state._shown_month = st.session_state.month_pick

    catalog, events_changed = commit_catalog_action(catalog)
    if events_changed:
        events = load_bundle()
    catalog = commit_new_project(catalog)
    if commit_pending_edit(catalog) or commit_new_event(catalog):
        events = load_bundle()
    sanitize_choice("who", catalog.people)
    sanitize_choice("kind", catalog.kinds)
    sanitize_choice("proj", catalog.projects)

    if st.session_state.month_pick not in labels:
        st.session_state.month_pick = month_label(today.year, today.month)
    year, month = parse_month_label(st.session_state.month_pick)

    note_view()
    st.html("<style>" + CSS + "</style>" + render_hero(today, year, month, monitoring_href()))
    render_activity_bridge()
    render_carol()
    show_calendar(events, catalog, today, low, high, labels)
    year, month = parse_month_label(st.session_state.month_pick)
    filters = current_filters()
    st.download_button(
        "전체 일정 CSV 내려받기",
        data=events_csv(events),
        file_name="전체일정.csv",
        mime="text/csv",
        key="download_all_events",
        width="content",
    )
    render_suggestion_box()
    st.html(
        "<style>" + CSS + "</style>"
        "<div class='colophon'>"
        "<b>COPYRIGHT</b>"
        "<p>이 달력의 저작권은, 아무래도, 서근태 님께 있습니다.</p>"
        "<span>달력 구매 문의(선제시) : 우리은행 1002450492428 서근태</span>"
        "</div>"
    )
    sync_query(query_params(year, month, filters, st.session_state.selected_day, st.session_state.get("edit_id") or ""))


if __name__ == "__main__":
    main()
