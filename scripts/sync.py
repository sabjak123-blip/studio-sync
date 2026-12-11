"""
스튜디오 대관 예약 통합 동기화
- 각 채널의 iCal 주소(환경변수/GitHub Secrets)를 읽어 예약을 모은다
- 공간 겹침 규칙으로 '막힌 시간'을 계산한다
- 고객용 달력 데이터(개인정보 없음)와 채널별 차단용 .ics 파일을 만든다

공간 모델
  실제 공간은 1F, B1 두 개.
  전체대관 = {1F, B1}, 1층 = {1F}, 지하 = {B1}, 파티룸(지하) = {B1}
  두 예약의 공간이 하나라도 겹치면 동시에 받을 수 없다.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from icalendar import Calendar

KST = ZoneInfo("Asia/Seoul")
OUT = Path(os.environ.get("OUT_DIR", "_site"))
FEED_TOKEN = os.environ.get("FEED_TOKEN", "feed")  # 차단용 .ics 경로를 추측하기 어렵게
DAYS_BACK = 1
DAYS_AHEAD = 180

# 채널 정의: (환경변수 이름, 채널, 공간)  공간이 None이면 일정 제목으로 판단
SOURCES = [
    ("SC_ALL_ICS", "spacecloud", {"1F", "B1"}),   # 스페이스클라우드 전체대관
    ("SC_1F_ICS", "spacecloud", {"1F"}),          # 스페이스클라우드 1층
    ("SC_B1_ICS", "spacecloud", {"B1"}),          # 스페이스클라우드 지하1층
    ("SC_PARTY_ICS", "spacecloud", {"B1"}),       # 스페이스클라우드 파티룸(지하)
    ("HP_ALL_ICS", "hourplace", None),            # 아워플레이스 전체 일정
    ("IMWEB_ICS", "imweb", None),                 # 아임웹 예약(구글 캘린더 비공개 iCal)
    ("MANUAL_ICS", "manual", None),               # (선택) 직접 입력용 구글 캘린더
]

SPACE_LABEL = {"1F": "1층", "B1": "지하"}


def guess_spaces(text: str) -> set[str]:
    """일정 제목·설명으로 공간 추정. 모르면 안전하게 전체로 본다."""
    t = (text or "").upper().replace(" ", "")
    if "전체" in t or "1F&B1" in t or "1F+B1" in t:
        return {"1F", "B1"}
    spaces = set()
    if "1F" in t or "1층" in t:
        spaces.add("1F")
    if "B1" in t or "지하" in t or "파티" in t:
        spaces.add("B1")
    return spaces or {"1F", "B1"}


@dataclass
class Booking:
    start: datetime
    end: datetime
    spaces: frozenset
    source: str
    uid: str


def to_kst(value) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:  # floating time는 한국시간으로 간주
            return value.replace(tzinfo=KST)
        return value.astimezone(KST)
    if isinstance(value, date):  # 하루 종일 일정
        return datetime(value.year, value.month, value.day, tzinfo=KST)
    raise TypeError(value)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "studio-sync/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def parse_ics(raw: bytes, source: str, fixed_spaces) -> list[Booking]:
    cal = Calendar.from_ical(raw)
    out = []
    for ev in cal.walk("VEVENT"):
        status = str(ev.get("STATUS", "")).upper()
        if status == "CANCELLED":
            continue
        if "DTSTART" not in ev:
            continue
        start = to_kst(ev["DTSTART"].dt)
        if "DTEND" in ev:
            end = to_kst(ev["DTEND"].dt)
        elif "DURATION" in ev:
            end = start + ev["DURATION"].dt
        else:
            end = start + (timedelta(days=1) if not isinstance(ev["DTSTART"].dt, datetime) else timedelta(hours=1))
        if end <= start:
            continue
        text = f"{ev.get('SUMMARY', '')} {ev.get('DESCRIPTION', '')} {ev.get('LOCATION', '')}"
        spaces = fixed_spaces or guess_spaces(text)
        out.append(Booking(start, end, frozenset(spaces), source, str(ev.get("UID", ""))))
    return out


def collect() -> tuple[list[Booking], list[str]]:
    bookings, errors = [], []
    for env, source, spaces in SOURCES:
        url = os.environ.get(env, "").strip()
        if not url:
            continue
        try:
            bookings += parse_ics(fetch(url), source, spaces)
        except Exception as e:  # 한 채널이 실패해도 나머지는 계속
            errors.append(f"{env}: {type(e).__name__}")
            print(f"[경고] {env} 읽기 실패: {e}", file=sys.stderr)
    now = datetime.now(KST)
    lo, hi = now - timedelta(days=DAYS_BACK), now + timedelta(days=DAYS_AHEAD)
    bookings = [b for b in bookings if b.end > lo and b.start < hi]
    bookings.sort(key=lambda b: (b.start, b.end))
    return bookings, errors


def merge(intervals):
    """겹치거나 붙은 시간 구간을 합친다."""
    merged = []
    for s, e in sorted(intervals):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


def blocked_for(bookings, area: set[str], exclude_source: str | None = None):
    """area(공간 집합)를 쓰는 상품이 받을 수 없는 시간."""
    return merge(
        (b.start, b.end) for b in bookings
        if b.spaces & area and b.source != exclude_source
    )


def ics_text(intervals, name: str) -> str:
    def fmt(dt):
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    stamp = fmt(datetime.now(KST))
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//studio-sync//KO", "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{name}",
    ]
    for s, e in intervals:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{fmt(s)}-{fmt(e)}-{name}@studio-sync",
            f"DTSTAMP:{stamp}", f"DTSTART:{fmt(s)}", f"DTEND:{fmt(e)}",
            "SUMMARY:예약 불가", "TRANSP:OPAQUE", "STATUS:CONFIRMED",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def main():
    bookings, errors = collect()
    OUT.mkdir(parents=True, exist_ok=True)
    feed_dir = OUT / FEED_TOKEN
    feed_dir.mkdir(parents=True, exist_ok=True)

    # 1) 고객용 달력 데이터: 시간과 공간만, 개인정보·채널명 없음
    slots = []
    #    예약 건별로 표시 (붙어 있는 예약도 합치지 않음, 같은 시간 중복만 제거)
    for area in ("1F", "B1"):
        for s, e in sorted({(b.start, b.end) for b in bookings if area in b.spaces}):
            slots.append({"space": SPACE_LABEL[area],
                          "start": s.isoformat(), "end": e.isoformat()})
    slots.sort(key=lambda x: (x["start"], x["space"]))
    (OUT / "busy.json").write_text(json.dumps({
        "updated": datetime.now(KST).isoformat(timespec="minutes"),
        "slots": slots,
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    # 2) 아워플레이스 차단용 피드
    #    아워플레이스 자기 예약도 포함한다. 아워플레이스 안의 '두개층(전체)'과 'B1' 상품은
    #    서로 연동되지 않아서, 포함해야 아워플레이스 내부 중복예약도 막을 수 있다.
    both = {"1F", "B1"}
    feeds = {
        "hourplace-all.ics": blocked_for(bookings, both),
        "hourplace-1f.ics": blocked_for(bookings, {"1F"}),
        "hourplace-b1.ics": blocked_for(bookings, {"B1"}),
        # 다른 서비스(채널매니저 등)에 쓸 수 있는 전체 차단 피드
        "all.ics": blocked_for(bookings, both),
    }
    for fname, iv in feeds.items():
        (feed_dir / fname).write_text(ics_text(iv, fname.removesuffix(".ics")), encoding="utf-8")

    # 3) 실행 요약 (Actions 로그용, 개인정보 없음)
    by_src = {}
    for b in bookings:
        by_src[b.source] = by_src.get(b.source, 0) + 1
    print("수집 건수:", by_src, "| 실패:", errors or "없음")
    if errors:
        # 하나라도 실패하면 배포하지 않는다. 일부만 반영된 피드가 나가면
        # 막아야 할 시간이 풀려 중복예약이 생길 수 있으므로 기존 배포를 유지한다.
        sys.exit(1)


if __name__ == "__main__":
    main()
