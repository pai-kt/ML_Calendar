"""Notion 팀 달력을 크리스마스 분위기의 월간 달력으로 보여 준다."""

from __future__ import annotations

import calendar
import csv
import html
import io
import json
import random
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import streamlit as st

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

.flake, .sleigh, .flyer, .garland { pointer-events: none; }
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
.kicker:before {
  content: "";
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #9f1239;
  box-shadow: 0 0 0 3px rgba(159, 18, 57, .12);
}
.hero h1 {
  margin: 0;
  font-family: "Song Myung", "Hahmlet", "Apple SD Gothic Neo", serif;
  font-size: 52px;
  font-weight: 400;
  line-height: 1.15;
  letter-spacing: .01em;
  color: #143d2c;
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
}
.stat i { width: 8px; height: 8px; border-radius: 50%; display: block; }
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
    if not projects:
        gaps.append("프로젝트")
    return gaps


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
    start = coerce_date(st.session_state.reg_start)
    end = coerce_date(st.session_state.reg_end)
    gaps = registration_gaps(catalog)
    if gaps:
        st.session_state._form_error = f"{', '.join(gaps)} 항목을 입력해 주세요."
        return False
    title = compose_title(kind, people, projects)
    notice = slack_message(kind, title, people, projects, start, end)
    append_event(
        {
            "id": f"local-{uuid.uuid4().hex[:12]}",
            "title": title,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "people": people,
            "projects": projects,
            "kind": kind,
            "note": compose_note(title, people),
        }
    )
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
    if kind not in catalog.kinds or not people or not projects or end < start:
        st.session_state._form_error = "일정을 다시 수정해 주세요."
        return False
    title = compose_title(kind, people, projects)
    notice = slack_message(kind, title, people, projects, start, end)
    replace_event(
        pending["id"],
        {
            "id": pending["id"],
            "title": title,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "people": people,
            "projects": projects,
            "kind": kind,
            "note": compose_note(title, people),
        },
    )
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
    start_col, end_col = st.columns(2)
    with start_col:
        st.date_input("시작", key="edit_start", min_value=first_day, max_value=last_day, format="YYYY-MM-DD")
    with end_col:
        st.date_input("끝", key="edit_end", min_value=first_day, max_value=last_day, format="YYYY-MM-DD")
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
        st.caption("성함, 근무상태, 날짜, 프로젝트를 모두 입력하면 수정할 수 있어요.")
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
    with st.container(border=True):
        st.markdown(
            "<div class='reg-kicker'>일정 등록</div>"
            f"<div class='reg-date'>{day.month}월 {day.day}일 {WEEKDAY[day.weekday()]}요일</div>",
            unsafe_allow_html=True,
        )
        if st.session_state.get("_form_ok"):
            st.success(st.session_state._form_ok)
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
                    min_value=first_day,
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
            st.caption("성함, 근무상태, 날짜, 프로젝트를 모두 입력하면 등록할 수 있어요.")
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


def page_href(year: int, month: int, filters: Filters, day: date | None = None) -> str:
    selected = day.isoformat() if day else ""
    return "?" + urlencode(query_params(year, month, filters, selected))


def edit_href(filters: Filters, day: date, event_id: str) -> str:
    return "?" + urlencode(query_params(day.year, day.month, filters, day.isoformat(), event_id))


ORNAMENTS = ["🎁", "⭐", "🔔", "🎀", "🍬", "🧦", "✨", "🎄", "🌟", "🕯️", "🎊", "❄️"]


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
    for direction, top, duration, delay, size, bob, glyph in pieces:
        bits.append(
            f"<div class='flyer {direction}' style='top:{top}%;animation-duration:{duration}s;"
            f"animation-delay:{delay}s;font-size:{size}px;--bob:{bob}px'>{glyph}</div>"
        )
    for index, glyph in enumerate(ORNAMENTS):
        direction = "east" if index % 2 == 0 else "west"
        bits.append(
            "<div class='flyer {direction}' style='top:{top:.1f}%;animation-duration:{dur:.1f}s;"
            "animation-delay:{delay:.1f}s;font-size:{size}px;--bob:{bob}px'>"
            "<span class='face'>{glyph}</span></div>".format(
                direction=direction,
                top=rng.uniform(3, 86),
                dur=rng.uniform(11, 27),
                delay=rng.uniform(-27, 0),
                size=rng.choice([15, 17, 18, 20, 22, 26]),
                bob=rng.randint(10, 34) * (1 if index % 2 == 0 else -1),
                glyph=glyph,
            )
        )
    return "".join(bits)


def render_flakes() -> str:
    rng = random.Random(20261225)
    bits = []
    for index in range(16):
        emoji = index % 7 == 0
        bits.append(
            "<span class='flake{emoji}' style='left:{left:.1f}%;animation-duration:{dur:.1f}s;"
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
        href = f"?y={day.year}&m={day.month}&d={day.isoformat()}"
        pills.append(
            f"<a class='xmas-pill {kind}' href='{href}' title='{h(when)}' aria-label='{h(spoken)}'>"
            f"<span class='xmas-ico' aria-hidden='true'>{icon}</span>"
            f"<span class='xmas-copy'><span class='xmas-name'>{h(name)}</span>"
            f"<span class='xmas-when'>{h(when)}</span></span>"
            f"<b class='xmas-d'>{remain}</b></a>"
        )
    if not pills:
        pills.append(f"<span class='xmas-pill'>오늘 {today.month}월 {today.day}일</span>")
    return "<div class='count-row'>" + "".join(pills) + "</div>"


def render_hero(today: date, year: int, month: int) -> str:
    return (
        "<div class='snow' aria-hidden='true'>" + render_flakes() + "</div>"
        "<div class='sky' aria-hidden='true'>" + render_flyers() + "</div>"
        "<header class='hero'>"
        "<div class='brand'>"
        "<div class='brand-main'>"
        "<div class='hero-copy'><div class='kicker'>ML TEAM</div><h1>달력</h1>"
        "<p class='sub'><span>출장</span><i></i><span>연차</span><i></i><span>일정을 한눈에</span></p></div>"
        "</div>"
        f"<div class='brand-aside'><b>{month}월</b><span>{year}</span></div>"
        "</div>"
        f"{holiday_pills(today)}"
        "</header>"
    )


def render_stats(events: list[dict]) -> str:
    counts = Counter(event["kind"] for event in events)
    ordered = [kind for kind in KIND_ORDER if counts[kind]]
    ordered += sorted(kind for kind in counts if kind not in KIND_ORDER)
    bits = []
    for kind in ordered:
        if not counts[kind]:
            continue
        fg, bg = kind_style(kind)
        bits.append(
            f"<span class='stat'><i style='background:{bg};box-shadow:inset 0 0 0 1.5px {fg}'></i>"
            f"{h(kind)} {counts[kind]}</span>"
        )
    if not bits:
        return "<span class='stat quiet'>이 달 일정 없음</span>"
    return "".join(bits)


def render_chip(event: dict, color_mode: str, href: str) -> str:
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
        f"<a class='chip' href='{h(href)}' style='color:{fg};background:{bg}' title='{h(tip)}' "
        f"aria-label='{h(label)} 수정'>"
        f"{dots}<span>{h(label)}</span></a>"
    )


def render_cell(
    day: date,
    month: int,
    day_events: list[dict],
    today: date,
    view_day: date | None,
    href: str,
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
    chips = "".join(render_chip(event, color_mode, edit_href(filters, day, event["id"])) for event in visible)
    more = f"<div class='more'>+{hidden}</div>" if hidden else ""
    mark = "🎄" if day.month == 12 and day.day == 25 else ""
    summary = ", ".join(chip_label(event) for event in day_events) if day_events else "일정 없음"
    aria = f"{day.month}월 {day.day}일, {summary}"
    return (
        f"<div class='{' '.join(classes)}' data-date='{day.isoformat()}'>"
        f"<a class='day-fill' href='{h(href)}' aria-label='{h(aria)}'></a>"
        f"<div class='top'><span class='{num_class}'>{day.day}</span><span class='mark'>{mark}</span></div>"
        f"<div class='evs'>{chips}{more}</div></div>"
    )


def empty_copy(day: date, month_has_events: bool, filters_on: bool) -> tuple[str, str]:
    if day.month == 12 and day.day == 25:
        return "메리 크리스마스", "오늘은 일정 대신 불을 켜 두었어요."
    if filters_on and not month_has_events:
        return "이 날 표시할 일정이 없어요.", "필터를 바꾸면 다른 일정이 보일 수 있어요."
    if not month_has_events and day.month == 12:
        return "이 날 등록된 일정이 없어요.", "아래에서 이 날의 일정을 등록할 수 있어요."
    if not month_has_events:
        return "이 날 등록된 일정이 없어요.", "아래에서 등록하거나, 다른 달의 팀 일정을 볼 수 있어요."
    return "이 날 등록된 일정이 없어요.", "아래에서 일정을 등록할 수 있어요."


LEAVE_KINDS = {"연차", "반차(오전)", "반차(오후)", "대체휴무", "예비군"}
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


def sheet_link(text: str, href: str) -> str:
    return f"<a href='{h(href)}'>{h(text)}</a>"


def sheet_markup(title: str, headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{h(name)}</th>" for name in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return (
        "<section class='sheet'>"
        f"<h3 class='sheet-title'><i></i>{h(title)}</h3>"
        f"<div class='sheet-scroll'><table class='sheet-table'><thead><tr>{head}</tr></thead>"
        f"<tbody>{body}</tbody></table></div></section>"
    )


def render_day_sheets(day: date, events: list[dict], filters: Filters) -> str:
    field_rows = []
    leave_rows = []
    other_rows = []
    field_people = leave_people = False
    for event in events:
        href = edit_href(filters, day, event["id"])
        names = row_names(event)
        named = bool(event["people"])
        projects = ", ".join(event["projects"]) or "—"
        if event["kind"] in FIELD_KINDS:
            field_people = field_people or named
            when = "종일" if event["start"] == event["end"] else duration_text(event)
            for name in names:
                field_rows.append([
                    sheet_link(name, href),
                    h(when),
                    h(visit_text(event)),
                    h(projects),
                ])
        elif event["kind"] in LEAVE_KINDS:
            leave_people = leave_people or named
            for name in names:
                leave_rows.append([
                    sheet_link(name, href),
                    h(leave_label(event["kind"])),
                    h(duration_text(event)),
                ])
        else:
            for name in names:
                other_rows.append([
                    sheet_link(name, href),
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
    return f"<section class='detail'>{heading}{render_day_sheets(day, events, filters)}</section>"


def render_board(
    year: int,
    month: int,
    filtered: list[dict],
    today: date,
    view_day: date | None,
    filters: Filters,
    month_has_events: bool,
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
                    page_href(day.year, day.month, filters, day),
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
        f"<div class='stats'>{render_stats([event for event in filtered if overlaps_month(event, year, month)])}</div>"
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
                f"<a class='{css}' href='{h(edit_href(filters, anchor, event['id']))}'>"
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


def main() -> None:
    st.set_page_config(page_title="달력", page_icon="🎄", layout="wide", initial_sidebar_state="collapsed")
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

    st.html("<style>" + CSS + "</style>" + render_hero(today, year, month))
    previous, today_col, nxt, month_col = st.columns([1, 1, 1, 3], vertical_alignment="bottom", gap="small")
    with previous:
        if st.button("이전 달", key="prev_month", width="stretch", disabled=(year, month) == (low, 1)):
            moved = shift_month(year, month, -1, low, high)
            st.session_state.month_pick = month_label(*moved)
            st.rerun()
    with today_col:
        if st.button("오늘", key="jump_today", type="primary", width="stretch"):
            label = month_label(today.year, today.month)
            st.session_state.month_pick = label
            st.session_state.selected_day = today.isoformat()
            st.session_state._shown_month = label
            st.rerun()
    with nxt:
        if st.button("다음 달", key="next_month", width="stretch", disabled=(year, month) == (high, 12)):
            moved = shift_month(year, month, 1, low, high)
            st.session_state.month_pick = month_label(*moved)
            st.rerun()
    with month_col:
        st.selectbox("보는 달", labels, key="month_pick")

    filters = Filters(who=[], kinds=[], projects=[], query="", color_mode="근무 상태")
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
        + render_board(year, month, filtered, today, view_day, filters, bool(month_events))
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
    st.download_button(
        "전체 일정 CSV 내려받기",
        data=events_csv(events),
        file_name="전체일정.csv",
        mime="text/csv",
        key="download_all_events",
        width="content",
    )
    edit_id = st.session_state.get("edit_id") or ""
    if edit_id and any(event["id"] == edit_id for event in events):
        edit_event_dialog(edit_id)
    elif edit_id:
        st.session_state.edit_id = ""
    sync_query(query_params(year, month, filters, st.session_state.selected_day, st.session_state.get("edit_id") or ""))


if __name__ == "__main__":
    main()
