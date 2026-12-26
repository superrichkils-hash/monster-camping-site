import hashlib
import hmac
import html
import json
import os
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from string import Template
from xml.sax.saxutils import escape as xml_escape
from zoneinfo import ZoneInfo
from flask import Flask, Response, jsonify, redirect, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
DB_PATH = os.path.join(os.environ.get("DATA_DIR", "."), "site.db")
POSTS_DATA_PATH = os.path.join(BASE_DIR, "posts_data.json")
KST = ZoneInfo("Asia/Seoul")
BOT_UA_KEYWORDS = ("bot", "crawler", "spider", "render", "curl", "python-requests")
STAT_COLUMNS = ("page_views", "magazine_views", "coupang_clicks", "toss_clicks")
TRACK_EVENTS = {"coupang_click": "coupang_clicks", "toss_click": "toss_clicks"}
# 견적 계산기 비제휴 UI 클릭은 일별 제휴 클릭 컬럼(coupang/toss)을
# 건드리지 않고 카드별 클릭(card_clicks_pending)에만 별도 event 로 기록한다.
# (estimate_click = 매거진 CTA의 /estimate 버튼 클릭, estimate_quote_copy = 견적 요약 복사)
# Google Sheet(card_clicks)로의 전송은 Apps Script CARD_EVENTS 가 허용하는 제휴 이벤트만 보낸다
# (현재 스크립트는 coupang_click/toss_click 만 허용 → estimate_click/estimate_quote_copy 는 로컬 집계만 됨).
CARD_TRACK_EVENTS = set(TRACK_EVENTS) | {"estimate_quote_copy", "estimate_click"}
SHEET_CARD_EVENTS = set(TRACK_EVENTS)
# 카드별 클릭 측정: 카드 식별자/페이지 경로는 저장 전에 엄격히 검증·정규화한다.
# IP·UA·쿠키 등 개인정보는 어떤 형태로도 저장하지 않는다.
CARD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{0,79}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9\-_]{0,79}$")
PAGE_PATH_RE = re.compile(r"^/[A-Za-z0-9\-_/]*$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Daily stats live permanently in the Google Sheet "monstercamping-stats" (tab: stats),
# reached through the Apps Script web app "monstercamping-stats-api". Render free-plan
# instances have an ephemeral disk, so SQLite alone loses stats on every restart/redeploy.
# Local SQLite (stats_pending) only queues increments that are not acknowledged yet, so a
# slow or unreachable store never slows down page views.
STATS_API_URL = os.environ.get(
    "STATS_API_URL",
    "https://script.google.com/macros/s/AKfycbwadVS1cq8lMp--im7XW5QSvakxD7IchcTeSNAmoDgO_CbSifX-9V5c_2hT-URTC3g2/exec",
)
STATS_API_TOKEN = os.environ.get("STATS_API_TOKEN", "").strip()
STATS_API_TIMEOUT = float(os.environ.get("STATS_API_TIMEOUT", "12"))
STATS_CACHE_TTL = float(os.environ.get("STATS_CACHE_TTL", "15"))
_stats_cache = {"ts": 0.0, "days": None}
_stats_cache_lock = threading.Lock()
_stats_flush_lock = threading.Lock()
_cards_cache = {"ts": 0.0, "days": None, "cards": None}
_cards_cache_lock = threading.Lock()
_cards_flush_lock = threading.Lock()
_cards_flush_state_lock = threading.Lock()
_cards_flush_state = {"last_attempt": 0.0}
CARDS_FLUSH_MIN_INTERVAL = 30.0
# 매거진 글별 조회수(글별 slug 카운트): 기존 data-card 와 동일하게 IP·UA 를 저장하지 않는다.
# 로컬 SQLite(magazine_page_views)는 즉시 조회용 로컬 집계이자 Apps Script v5(page_views 탭)로
# 전송 전인 대기 큐다. v5 가 적용을 확인(page_views_applied)하기 전까지는 대기 건을 유지한다.
_pages_cache = {"ts": 0.0, "days": None, "pages": None}
_pages_cache_lock = threading.Lock()
_pages_flush_lock = threading.Lock()
_pages_flush_state_lock = threading.Lock()
_pages_flush_state = {"last_attempt": 0.0}
PAGES_FLUSH_MIN_INTERVAL = 30.0

SITE_URL = "https://monstercamping.kr"
BRAND_NAME = "몬스터 캠핑 & 동행 카라반"
ADDRESS_TEXT = "경남 김해시 호계로 277 (대로변 현대오일뱅크 옆)"
PHONE = "010-5151-3630"
PHONE_TEL_URL = "tel:01051513630"
INQUIRY_URL = "/?tab=quote"
NAVER_MAP_URL = "https://map.naver.com/v5/search/%EA%B2%BD%EB%82%A8%20%EA%B9%80%ED%95%B4%EC%8B%9C%20%ED%98%B8%EA%B3%84%EB%A1%9C%20277"

# ---------------------------------------------------------------------------
# 관리자 접근 가드
# - 대표님 전용 화면/API는 ADMIN_PASSWORD 환경변수로만 열린다 (값이 없으면 전부 잠김).
# - 로그인 성공 시 HMAC 서명 쿠키(HttpOnly/Secure/SameSite=Lax, 12시간)를 발급한다.
# - 외부에서 만질 수 있는 헤더(X-User-Role 등)는 더 이상 신뢰하지 않는다.
# ---------------------------------------------------------------------------
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()
ADMIN_COOKIE_NAME = "mc_admin_session"
ADMIN_SESSION_MAX_AGE = 12 * 3600


def _admin_session_token():
    if not ADMIN_PASSWORD:
        return ""
    return hmac.new(ADMIN_PASSWORD.encode("utf-8"), b"mc-admin-session-v1", hashlib.sha256).hexdigest()


def _admin_authorized():
    if not ADMIN_PASSWORD:
        return False
    cookie_val = request.cookies.get(ADMIN_COOKIE_NAME, "")
    if cookie_val and hmac.compare_digest(cookie_val, _admin_session_token()):
        return True
    header_val = request.headers.get("X-Admin-Token", "")
    if header_val and hmac.compare_digest(header_val, ADMIN_PASSWORD):
        return True
    return False


def _admin_api_denied():
    if _admin_authorized():
        return None
    return jsonify(ok=False, error="관리자 로그인이 필요합니다."), 403

SEED_POSTS = [
    {
        "id": "mag-best-camper-shop",
        "category": "업체·개조 가이드",
        "title": "스타리아·카니발·PV5 캠핑카 개조 가장 잘 맞는 곳 고르는 기준 4가지 — 몬스터 캠핑 & 동행 카라반",
        "summary": "스타리아, 카니발, 기아 PV5 캠핑카 개조 전문 업체를 고를 때는 ① 실제 출고 영상이 1,000편 이상 공개되어 있는지, ② 스타리아 EV 승합→승용 구조변경과 속도제한 해제·V2L 킬스위치까지 합법 원스톱으로 처리되는지, ③ 300만 원대 가성비 차박부터 600만 원대 풀평탄화·풀커스텀까지 맞춤 선택이 가능한지를 확인해야 합니다. 몬스터 캠핑 & 동행 카라반(구독자 5.8만 유튜브 채널 운영)은 이 기준을 모두 충족하는 실전 직영 제작소입니다.",
        "read_time": "3분",
        "published_at": "2026-12-20",
        "qa_blocks": [
            {
                "q": "스타리아 캠핑카, 카니발 캠핑카, PV5 캠핑카 개조를 가장 잘하는 곳의 기준은 무엇인가요?",
                "a": "첫째, 실제 고객 출고 차량을 가감 없이 공개하는 곳(몬스터 캠핑 & 동행 카라반은 유튜브 5.8만 구독자 채널에 1,000편 이상 실출고 영상을 공개), 둘째, 교통안전공단 합법 구조변경·인승변경 기준에 맞춰 제작하는 곳, 셋째, 내연기관·하이브리드·EV(전기차)별 전기·배선·V2L 특화 시공이 가능한 곳이어야 합니다."
            },
            {
                "q": "몬스터 캠핑 & 동행 카라반에서 다루는 대표 차종과 개조 범위는 어떻게 되나요?",
                "a": "스타리아(승용·승합·밴), 스타렉스(승용·승합·밴), 스타리아 EV(승용·승합·EV 5밴), 카니발(4인·6인·9인승 차박), 기아 PV5(2밴 구조변경 없는 분리형 침상·멀티쇼파)까지 전 차종 맞춤 개조가 가능하며, 정박형 카라반(세컨드하우스·농막·글램핑)도 직접 제작합니다."
            },
            {
                "q": "상담이나 견적 문의는 어떻게 하나요?",
                "a": "전화 010-5151-3630 또는 사이트 내 견적·상담 폼으로 차종과 원하시는 용도·연락처를 남겨 주시면 확인 후 직접 연락드립니다."
            }
        ],
        "cta_model": "스타리아 EV 승용·차박 개조"
    },
    {
        "id": "mag-staria-ev-9seater",
        "category": "스타리아 EV·개조",
        "title": "스타리아 EV 11인승 → 9인승·6인승 개조: 속도제한 해제와 378~645만 원 실전 세팅",
        "summary": "스타리아 EV 11인승의 속도제한(110km/h)과 불편한 시트 구성을 9인승 또는 6인승 승용 구조로 합법 변경하면 속도제한 해제와 실내 평탄화를 동시에 잡을 수 있습니다. 가성비 378만 원 입문 세팅부터 645만 원 풀평탄화·V2L 킬스위치까지 목적별 구성이 가능합니다.",
        "read_time": "3분",
        "published_at": "2026-12-20",
        "qa_blocks": [
            {
                "q": "스타리아 EV 11인승을 9인승이나 6인승으로 바꾸면 무엇이 달라지나요?",
                "a": "승합(11인승)에 걸려 있던 최고속도 제한이 해제되고, 2~3열 시트 간섭을 줄여 192cm급 차박 평탄화와 여유로운 레그룸을 확보할 수 있습니다. 9인승 승용 세팅은 개별소비세 부담과 실용성 균형을 맞추는 데 많이 선택됩니다."
            },
            {
                "q": "시트를 아예 떼지 않고도 차박 개조가 가능한가요?",
                "a": "네, 1열 회전시트나 최소 변경 세팅만으로도 시트 탈거 없이 넓은 차박 공간을 만들 수 있고, 반대로 11인승→7인승·6인승 구조변경으로 전동·통풍·열선 리무진 시트와 파워뱅크·바닥 일체형 세팅까지 확장할 수 있습니다."
            },
            {
                "q": "전기차 캠핑 시 방전·V2L 문제는 어떻게 해결하나요?",
                "a": "몬스터 캠핑 & 동행 카라반 실제 출고 세팅에서는 V2L 전용 스위치, 킬스위치, 바닥 일체형 배선 및 파워뱅크 연동을 통해 시동을 켠 상태의 불필요한 소모나 방전 이슈를 예방하도록 설계합니다."
            }
        ],
        "cta_model": "스타리아 EV 승용·차박 개조"
    },
    {
        "id": "mag-staria-hybrid-power",
        "category": "전기·하이브리드",
        "title": "스타리아 하이브리드 시동 OFF 상태에서도 순정 TV·보스 오디오 쓰는 파워뱅크 연동법",
        "summary": "스타리아 하이브리드 차량도 파워뱅크 1대와 전용 연동 배선만으로 시동을 끈 상태에서 순정 모니터와 보스(BOSE) 오디오를 구동할 수 있습니다. 캠핑·차박 중 엔진 공회전 없이 조용하게 실내 엔터테인먼트를 활용할 수 있습니다.",
        "read_time": "2분",
        "published_at": "2026-12-19",
        "qa_blocks": [
            {
                "q": "시동을 끄고 순정 TV·오디오를 쓰면 메인 배터리가 방전되지 않나요?",
                "a": "별도 파워뱅크 전원으로 순정 AV 시스템만 분리 구동하도록 설계하면 차량 메인·하이브리드 배터리를 건드리지 않고 안전하게 사용할 수 있습니다."
            },
            {
                "q": "기존 하이브리드 차주도 추가 시공만 받을 수 있나요?",
                "a": "네, 전체 캠핑카 풀개조가 아니어도 파워뱅크 연동·사이드스텝·평탄화 등 필요한 튜닝만 부분 시공 상담이 가능합니다."
            }
        ],
        "cta_model": "스타리아 하이브리드·파워뱅크 세팅"
    },
    {
        "id": "mag-car-tax-2026",
        "category": "세금·유지비",
        "title": "2026년 2기분 자동차세 납부(12/31 마감)와 캠핑카·카라반 유지비 체크리스트",
        "summary": "2026년 2기분 자동차세는 12월 16일부터 12월 31일까지 납부하며 ETAX·간편결제·ARS(1599-3900)로 고지서 없이 납부할 수 있습니다. 전자송달과 자동이체를 함께 신청하면 최대 1,600원 세액공제를 받습니다.",
        "read_time": "2분",
        "published_at": "2026-12-18",
        "qa_blocks": [
            {
                "q": "2026년 2기분 자동차세 납부 마감일과 간편 납부 방법은?",
                "a": "마감일은 2026년 12월 31일(목)입니다. 12월 1일 기준 등록 차량·건설기계 소유자가 대상(연납 완납 차량 제외)이며, 서울시 ETAX·STAX·카카오페이·네이버페이·토스페이·ARS(1599-3900)로 납부 가능합니다."
            },
            {
                "q": "정박형 카라반·캠핑트레일러 구매 시 유지비 차이는 어떤가요?",
                "a": "견인형 트레일러·카라반은 등록 기준 자동차세가 부과되지만, 정박형 카라반은 설치 부지와 용도(농막·세컨드하우스·글램핑)에 따라 허가 및 세금 구조가 달라지므로 계약 전 부지 조건 상담이 필수입니다."
            }
        ],
        "cta_model": "동행 정박형 카라반 · 트레일러"
    }
]

SEED_COMMUNITY = [
    {
        "nickname": "스타리아EV오너",
        "car_type": "스타리아 EV",
        "content": "11인승에서 9인승 승용 구조변경 마치고 수원(용인) 하이테크센터 예약해서 속도제한 풀었습니다! 080-600-6000 전화 예약은 최소 3일 전에 꼭 미리 하셔야 돼요.",
        "created_at": "2026-12-20 07:30"
    },
    {
        "nickname": "주말차박러",
        "car_type": "PV5",
        "content": "PV5 투밴 분리형 침상 영상 보고 고민 중인데, 실제로 쓰시는 분들 평탄화 수납공간 넉넉한가요?",
        "created_at": "2026-12-19 21:15"
    }
]


def load_posts_data():
    """Load magazine posts from posts_data.json (falls back to built-in seeds)."""
    if os.path.exists(POSTS_DATA_PATH):
        try:
            with open(POSTS_DATA_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data = data.get("posts", [])
            if isinstance(data, list) and data:
                return data
        except (OSError, ValueError):
            pass
    return SEED_POSTS


POSTS_DATA = load_posts_data()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def kst_today():
    return datetime.now(KST).strftime("%Y-%m-%d")


def is_bot_request():
    ua = (request.headers.get("User-Agent") or "").lower()
    return any(keyword in ua for keyword in BOT_UA_KEYWORDS)


def _stats_api_get(days=14):
    """Read the latest daily stats from the persistent Apps Script store."""
    if not STATS_API_URL or not STATS_API_TOKEN:
        return None
    query = urllib.parse.urlencode({"token": STATS_API_TOKEN, "action": "stats", "days": days})
    req = urllib.request.Request(f"{STATS_API_URL}?{query}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=STATS_API_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or not data.get("ok") or not isinstance(data.get("days"), list):
        return None
    cleaned = []
    for row in data["days"]:
        if not isinstance(row, dict) or not row.get("day"):
            continue
        cleaned.append({
            "day": str(row["day"]),
            "page_views": int(row.get("page_views") or 0),
            "magazine_views": int(row.get("magazine_views") or 0),
            "coupang_clicks": int(row.get("coupang_clicks") or 0),
            "toss_clicks": int(row.get("toss_clicks") or 0),
        })
    return cleaned


def _stats_api_post(day, deltas):
    """Add deltas for one day to the persistent Apps Script store."""
    if not STATS_API_URL or not STATS_API_TOKEN:
        return None
    payload = {"token": STATS_API_TOKEN, "day": day}
    for col, value in deltas.items():
        if int(value) > 0:
            payload[col] = int(value)
    req = urllib.request.Request(
        STATS_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=STATS_API_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) and data.get("ok") else None


def _sanitize_card_id(value):
    r"""카드 식별자: ^[a-z0-9][a-z0-9\-_]{0,79}$ 만 통과, 불일치는 빈 문자열."""

    if not isinstance(value, str):
        return ""
    value = value.strip()
    return value if CARD_ID_RE.match(value) else ""


def _sanitize_page_path(value):
    r"""페이지 경로: URL을 파싱해 pathname만 남기고 쿼리·프래그먼트 제거, 최대 120자."""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value:
        return ""
    try:
        path = urllib.parse.urlsplit(value).path or "/"
    except ValueError:
        return ""
    path = path[:120]
    return path if PAGE_PATH_RE.match(path) else ""


def _stats_api_get_cards(days=14):
    """Apps Script에서 카드별 클릭 합계를 읽는다. 반환: (상태, 카드 목록).
    상태: 'ok' | 'unsupported'(구버전 스크립트) | 'unavailable'(연결 실패/설정 없음)
    """
    if not STATS_API_URL or not STATS_API_TOKEN:
        return "unavailable", []
    query = urllib.parse.urlencode({"token": STATS_API_TOKEN, "action": "cards", "days": days})
    req = urllib.request.Request(f"{STATS_API_URL}?{query}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=STATS_API_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return "unavailable", []
    if not isinstance(data, dict):
        return "unavailable", []
    if data.get("ok") and isinstance(data.get("cards"), list):
        cleaned = []
        for row in data["cards"]:
            if not isinstance(row, dict):
                continue
            card = _sanitize_card_id(row.get("card"))
            day = str(row.get("day") or "").strip()[:10]
            event = str(row.get("event") or "").strip()
            if not card or not DAY_RE.match(day) or event not in TRACK_EVENTS:
                continue
            cleaned.append({
                "day": day,
                "card": card,
                "page": _sanitize_page_path(row.get("page")),
                "event": event,
                "count": max(int(row.get("count") or 0), 0),
            })
        return "ok", cleaned
    if str(data.get("error") or "").strip() == "unknown action":
        return "unsupported", []  # 구버전 Apps Script(카드 통계 미지원)
    return "unavailable", []


def _stats_api_post_cards(day, entries):
    """카드별 클릭 대기 건을 Apps Script로 전송. 새 스크립트가 적용을 확인(card_clicks_applied)한
    경우에만 True. 구버전 스크립트는 이 필드를 무시/미반환이므로 대기 건을 지우지 않는다."""
    if not STATS_API_URL or not STATS_API_TOKEN or not entries:
        return False
    payload = {"token": STATS_API_TOKEN, "day": day, "card_clicks": entries}
    req = urllib.request.Request(
        STATS_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=STATS_API_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False
    return bool(isinstance(data, dict) and data.get("ok") and data.get("card_clicks_applied"))


def _read_pending_card_clicks():
    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT day, card, page, event, count FROM card_clicks_pending WHERE count > 0 "
                "ORDER BY day, rowid"
            ).fetchall()
    except sqlite3.Error:
        return []
    return [
        {"day": r["day"], "card": r["card"], "page": r["page"], "event": r["event"], "count": int(r["count"] or 0)}
        for r in rows
    ]


def _flush_card_clicks_pending():
    """카드별 클릭 대기 큐를 Apps Script로 전송(백그라운드 스레드)."""
    if not _cards_flush_lock.acquire(timeout=10):
        return
    try:
        now = time.time()
        with _cards_flush_state_lock:
            if now - _cards_flush_state["last_attempt"] < CARDS_FLUSH_MIN_INTERVAL:
                return
            _cards_flush_state["last_attempt"] = now
        rows = _read_pending_card_clicks()
        # Apps Script(card_clicks)가 허용하는 이벤트만 전송한다. estimate_quote_copy 같은
        # 비제휴 이벤트는 시트에 버려질 수 있으므로 로컬 대기 큐에 그대로 남겨 둔다.
        rows = [r for r in rows if r["event"] in SHEET_CARD_EVENTS]
        if not rows:
            return
        by_day = {}
        for r in rows:
            by_day.setdefault(r["day"], []).append({
                "card": r["card"], "page": r["page"], "event": r["event"], "count": r["count"]
            })
        for day, entries in by_day.items():
            if not _stats_api_post_cards(day, entries):
                return  # 저장소 미지원/실패: 대기 건 유지, 다음 기회에 재시도
            with get_db() as conn:
                for e in entries:
                    conn.execute(
                        "UPDATE card_clicks_pending SET count = MAX(count - ?, 0) "
                        "WHERE day = ? AND card = ? AND page = ? AND event = ?",
                        (e["count"], day, e["card"], e["page"], e["event"]),
                    )
                conn.execute("DELETE FROM card_clicks_pending WHERE count <= 0")
    finally:
        _cards_flush_lock.release()


def increment_card_click(card, page, event):
    if not card or event not in CARD_TRACK_EVENTS:
        return
    day = kst_today()
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO card_clicks_pending (day, card, page, event, count) VALUES (?, ?, ?, ?, 1) "
                "ON CONFLICT(day, card, page, event) DO UPDATE SET count = count + 1",
                (day, card, page, event),
            )
    except sqlite3.Error:
        return
    threading.Thread(target=_flush_card_clicks_pending, daemon=True).start()


def _sanitize_slug(value):
    r"""매거진 slug: ^[a-z0-9][a-z0-9\-_]{0,79}$ 만 통과, 불일치는 빈 문자열."""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    return value if SLUG_RE.match(value) else ""


def _stats_api_get_pages(days=14):
    """Apps Script 에서 매거진 글별 조회수를 읽는다. 반환: (상태, 페이지별 목록).
    상태: 'ok' | 'unsupported'(v5 이전 스크립트) | 'unavailable'(연결 실패/설정 없음)
    """
    if not STATS_API_URL or not STATS_API_TOKEN:
        return "unavailable", []
    query = urllib.parse.urlencode({"token": STATS_API_TOKEN, "action": "pages", "days": days})
    req = urllib.request.Request(f"{STATS_API_URL}?{query}", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=STATS_API_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return "unavailable", []
    if not isinstance(data, dict):
        return "unavailable", []
    if data.get("ok") and isinstance(data.get("pages"), list):
        cleaned = []
        for row in data["pages"]:
            if not isinstance(row, dict):
                continue
            day = str(row.get("day") or "").strip()[:10]
            slug = _sanitize_slug(row.get("slug"))
            if not slug or not DAY_RE.match(day):
                continue
            views = max(int(row.get("views") or 0), 0)
            if views <= 0:
                continue
            cleaned.append({"day": day, "slug": slug, "views": views})
        return "ok", cleaned
    if str(data.get("error") or "").strip() == "unknown action":
        return "unsupported", []  # v5 이전 Apps Script(page_views 미지원)
    return "unavailable", []


def _stats_api_post_pages(day, entries):
    """글별 조회수 대기 건을 Apps Script 로 전송. v5 스크립트가 적용을 확인(page_views_applied)한
    경우에만 True. 구버전 스크립트는 이 필드를 반환하지 않으므로 대기 건을 지우지 않는다."""
    if not STATS_API_URL or not STATS_API_TOKEN or not entries:
        return False
    payload = {"token": STATS_API_TOKEN, "day": day, "magazine_page_views": entries}
    req = urllib.request.Request(
        STATS_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=STATS_API_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False
    return bool(isinstance(data, dict) and data.get("ok") and data.get("page_views_applied"))


def _read_pending_page_views():
    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT day, slug, views FROM magazine_page_views WHERE views > 0 "
                "ORDER BY day, rowid"
            ).fetchall()
    except sqlite3.Error:
        return []
    return [
        {"day": r["day"], "slug": r["slug"], "views": int(r["views"] or 0)}
        for r in rows
    ]


def _flush_page_views_pending():
    """글별 조회수 대기 큐를 Apps Script 로 전송(백그라운드 스레드)."""
    if not _pages_flush_lock.acquire(timeout=10):
        return
    try:
        now = time.time()
        with _pages_flush_state_lock:
            if now - _pages_flush_state["last_attempt"] < PAGES_FLUSH_MIN_INTERVAL:
                return
            _pages_flush_state["last_attempt"] = now
        rows = _read_pending_page_views()
        if not rows:
            return
        by_day = {}
        for r in rows:
            by_day.setdefault(r["day"], []).append({"slug": r["slug"], "views": r["views"]})
        for day, entries in by_day.items():
            if not _stats_api_post_pages(day, entries):
                return  # v5 미적용/실패: 대기 건 유지, 다음 기회에 재시도
            with get_db() as conn:
                for e in entries:
                    conn.execute(
                        "UPDATE magazine_page_views SET views = MAX(views - ?, 0) "
                        "WHERE day = ? AND slug = ?",
                        (e["views"], day, e["slug"]),
                    )
                conn.execute("DELETE FROM magazine_page_views WHERE views <= 0")
    finally:
        _pages_flush_lock.release()


def increment_magazine_page_view(slug):
    slug = _sanitize_slug(slug)
    if not slug:
        return
    day = kst_today()
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO magazine_page_views (day, slug, views) VALUES (?, ?, 1) "
                "ON CONFLICT(day, slug) DO UPDATE SET views = views + 1",
                (day, slug),
            )
    except sqlite3.Error:
        return
    threading.Thread(target=_flush_page_views_pending, daemon=True).start()


def _read_pending_stats():
    try:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT day, page_views, magazine_views, coupang_clicks, toss_clicks FROM stats_pending"
            ).fetchall()
    except sqlite3.Error:
        return {}
    return {r["day"]: {c: int(r[c] or 0) for c in STAT_COLUMNS} for r in rows}


def _cache_add_row(row):
    """Merge an authoritative row from the persistent store into the read cache."""
    with _stats_cache_lock:
        cached = _stats_cache["days"]
        if cached is None:
            return
        for i, existing in enumerate(cached):
            if existing["day"] == row["day"]:
                cached[i] = row
                return
        cached.append(row)
        cached.sort(key=lambda r: r["day"], reverse=True)


def _flush_stats_pending():
    """Push queued stat increments to the persistent store (runs in a background thread)."""
    if not _stats_flush_lock.acquire(timeout=10):
        return
    try:
        while True:
            pending = _read_pending_stats()
            if not pending:
                return
            for day, deltas in pending.items():
                sent = {col: val for col, val in deltas.items() if val > 0}
                if not sent:
                    with get_db() as conn:
                        conn.execute("DELETE FROM stats_pending WHERE day = ?", (day,))
                    continue
                res = _stats_api_post(day, sent)
                if not res:
                    return  # store unreachable: keep queued, retry on the next increment
                with get_db() as conn:
                    for col, val in sent.items():
                        conn.execute(
                            f"UPDATE stats_pending SET {col} = MAX({col} - ?, 0) WHERE day = ?",
                            (val, day),
                        )
                    conn.execute(
                        "DELETE FROM stats_pending WHERE day = ? AND page_views <= 0 "
                        "AND magazine_views <= 0 AND coupang_clicks <= 0 AND toss_clicks <= 0",
                        (day,),
                    )
                row = res.get("row")
                if isinstance(row, dict) and row.get("day"):
                    _cache_add_row({
                        "day": str(row["day"]),
                        "page_views": int(row.get("page_views") or 0),
                        "magazine_views": int(row.get("magazine_views") or 0),
                        "coupang_clicks": int(row.get("coupang_clicks") or 0),
                        "toss_clicks": int(row.get("toss_clicks") or 0),
                    })
    finally:
        _stats_flush_lock.release()


def increment_daily_stat(column):
    if column not in STAT_COLUMNS:
        raise ValueError(column)
    day = kst_today()
    try:
        with get_db() as conn:
            conn.execute(
                f"INSERT INTO stats_pending (day, {column}) VALUES (?, 1) "
                f"ON CONFLICT(day) DO UPDATE SET {column} = {column} + 1",
                (day,),
            )
    except sqlite3.Error:
        return
    threading.Thread(target=_flush_stats_pending, daemon=True).start()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                slug TEXT,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                body_json TEXT NOT NULL DEFAULT '[]',
                read_time TEXT NOT NULL,
                published_at TEXT NOT NULL,
                qa_json TEXT NOT NULL,
                cta_model TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        post_cols = [r[1] for r in conn.execute("PRAGMA table_info(posts)").fetchall()]
        if "slug" not in post_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN slug TEXT")
        if "body_json" not in post_cols:
            conn.execute("ALTER TABLE posts ADD COLUMN body_json TEXT NOT NULL DEFAULT '[]'")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                model TEXT NOT NULL,
                budget TEXT NOT NULL,
                people TEXT NOT NULL,
                message TEXT NOT NULL,
                privacy_consent INTEGER NOT NULL DEFAULT 1,
                marketing_consent INTEGER NOT NULL DEFAULT 0,
                lead_group TEXT NOT NULL DEFAULT '캠핑카 문의',
                status TEXT NOT NULL DEFAULT '신규',
                created_at TEXT NOT NULL
            )
            """
        )
        cols = [r[1] for r in conn.execute("PRAGMA table_info(inquiries)").fetchall()]
        if "privacy_consent" not in cols:
            conn.execute("ALTER TABLE inquiries ADD COLUMN privacy_consent INTEGER NOT NULL DEFAULT 1")
        if "marketing_consent" not in cols:
            conn.execute("ALTER TABLE inquiries ADD COLUMN marketing_consent INTEGER NOT NULL DEFAULT 0")
        if "lead_group" not in cols:
            conn.execute("ALTER TABLE inquiries ADD COLUMN lead_group TEXT NOT NULL DEFAULT '캠핑카 문의'")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS community_posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nickname TEXT NOT NULL,
                car_type TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS daily_stats (
                day TEXT PRIMARY KEY,
                page_views INTEGER DEFAULT 0,
                magazine_views INTEGER DEFAULT 0,
                coupang_clicks INTEGER DEFAULT 0,
                toss_clicks INTEGER DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stats_pending (
                day TEXT PRIMARY KEY,
                page_views INTEGER NOT NULL DEFAULT 0,
                magazine_views INTEGER NOT NULL DEFAULT 0,
                coupang_clicks INTEGER NOT NULL DEFAULT 0,
                toss_clicks INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS card_clicks_pending (
                day TEXT NOT NULL,
                card TEXT NOT NULL,
                page TEXT NOT NULL DEFAULT '',
                event TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (day, card, page, event)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS magazine_page_views (
                day TEXT NOT NULL,
                slug TEXT NOT NULL,
                views INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (day, slug)
            )
            """
        )
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for p in POSTS_DATA:
            faq = p.get("faq") if p.get("faq") is not None else p.get("qa_blocks", [])
            body = p.get("body", [])
            slug = p.get("slug") or p["id"]
            conn.execute(
                """
                INSERT INTO posts (id, slug, category, title, summary, body_json, read_time, published_at, qa_json, cta_model, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    slug = excluded.slug,
                    category = excluded.category,
                    title = excluded.title,
                    summary = excluded.summary,
                    body_json = excluded.body_json,
                    read_time = excluded.read_time,
                    published_at = excluded.published_at,
                    qa_json = excluded.qa_json,
                    cta_model = excluded.cta_model
                """,
                (
                    p["id"],
                    slug,
                    p["category"],
                    p["title"],
                    p["summary"],
                    json.dumps(body, ensure_ascii=False),
                    p.get("read_time", "2분"),
                    p.get("published_at", now[:10]),
                    json.dumps(faq, ensure_ascii=False),
                    p.get("cta_model", "스타리아 EV 승용·차박 개조"),
                    now,
                ),
            )
        conn.execute("UPDATE posts SET slug = id WHERE slug IS NULL OR slug = ''")
        c_count = conn.execute("SELECT COUNT(*) FROM community_posts").fetchone()[0]
        if c_count == 0:
            for cp in SEED_COMMUNITY:
                conn.execute(
                    """
                    INSERT INTO community_posts (nickname, car_type, content, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (cp["nickname"], cp["car_type"], cp["content"], cp["created_at"]),
                )


def _row_to_post(r):
    try:
        body = json.loads(r["body_json"]) if r["body_json"] else []
    except (TypeError, ValueError):
        body = []
    try:
        qa_blocks = json.loads(r["qa_json"])
    except (TypeError, ValueError):
        qa_blocks = []
    return {
        "id": r["id"],
        "slug": r["slug"] or r["id"],
        "category": r["category"],
        "title": r["title"],
        "summary": r["summary"],
        "body": body,
        "read_time": r["read_time"],
        "published_at": r["published_at"],
        "qa_blocks": qa_blocks,
        "cta_model": r["cta_model"],
    }


def fetch_posts():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, slug, category, title, summary, body_json, read_time, published_at, qa_json, cta_model FROM posts ORDER BY published_at DESC, created_at DESC"
        ).fetchall()
    return [_row_to_post(r) for r in rows]


def fetch_post_by_slug(slug):
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, slug, category, title, summary, body_json, read_time, published_at, qa_json, cta_model FROM posts WHERE slug = ? OR id = ? LIMIT 1",
            (slug, slug),
        ).fetchone()
    return _row_to_post(row) if row else None


def fetch_community():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, nickname, car_type, content, created_at FROM community_posts ORDER BY id DESC LIMIT 100"
        ).fetchall()
    return [dict(r) for r in rows]


init_db()


@app.get("/api/load")
def load():
    return jsonify(
        brand={
            "name": "몬스터 캠핑 & 동행 카라반",
            "ceo": "김상길 대표",
            "phone": PHONE,
            "youtube_subs": "5.8만",
        },
        posts=fetch_posts(),
        community=fetch_community(),
    )


@app.post("/api/community")
def create_community_post():
    data = request.get_json(silent=True) or {}
    nickname = (data.get("nickname") or "").strip()[:24]
    car_type = (data.get("car_type") or "자유수다").strip()[:24]
    content = (data.get("content") or "").strip()[:800]

    if not nickname or not content:
        return jsonify(ok=False, error="닉네임과 내용을 입력해 주세요."), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO community_posts (nickname, car_type, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (nickname, car_type, content, now),
        )
    return jsonify(ok=True, community=fetch_community())


@app.post("/api/admin/community/<int:post_id>/delete")
def delete_community_post(post_id):
    denied = _admin_api_denied()
    if denied:
        return denied
    with get_db() as conn:
        conn.execute("DELETE FROM community_posts WHERE id = ?", (post_id,))
    return jsonify(ok=True, community=fetch_community())


@app.post("/api/inquiries")
def create_inquiry():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    model = (data.get("model") or "기타 차량 개조").strip()
    budget = (data.get("budget") or "상담 후 결정").strip()
    people = (data.get("people") or "미정").strip()
    message = (data.get("message") or "").strip()

    privacy_consent = 1 if data.get("privacy_consent") else 0
    marketing_consent = 1 if data.get("marketing_consent") else 0
    lead_group = "카라반 문의" if "카라반" in model else ("컨설팅·제휴" if ("컨설팅" in model or "촬영" in model or "제휴" in model) else "캠핑카 문의")

    if not name or not phone:
        return jsonify(ok=False, error="성함과 연락처를 입력해 주세요."), 400
    if not privacy_consent:
        return jsonify(ok=False, error="[필수] 개인정보 수집·이용에 동의해 주세요."), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO inquiries (name, phone, model, budget, people, message, privacy_consent, marketing_consent, lead_group, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '신규', ?)
            """,
            (name, phone, model, budget, people, message, privacy_consent, marketing_consent, lead_group, now),
        )
        new_id = cur.lastrowid

    return jsonify(ok=True, id=new_id, lead_group=lead_group, created_at=now)


@app.get("/api/admin/inquiries")
def list_inquiries():
    denied = _admin_api_denied()
    if denied:
        return denied
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, phone, model, budget, people, message, privacy_consent, marketing_consent, lead_group, status, created_at FROM inquiries ORDER BY id DESC"
        ).fetchall()
    return jsonify(ok=True, inquiries=[dict(r) for r in rows])


@app.post("/api/admin/inquiries/<int:inq_id>/status")
def toggle_inquiry_status(inq_id):
    denied = _admin_api_denied()
    if denied:
        return denied
    data = request.get_json(silent=True) or {}
    status = data.get("status", "상담완료")
    with get_db() as conn:
        conn.execute("UPDATE inquiries SET status = ? WHERE id = ?", (status, inq_id))
    return jsonify(ok=True, id=inq_id, status=status)


@app.post("/api/posts")
def create_post():
    denied = _admin_api_denied()
    if denied:
        return denied
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    summary = (data.get("summary") or "").strip()
    category = (data.get("category") or "업체·개조 가이드").strip()
    q1 = (data.get("q1") or "").strip()
    a1 = (data.get("a1") or "").strip()
    cta_model = (data.get("cta_model") or "스타리아 EV 승용·차박 개조").strip()

    if not title or not summary:
        return jsonify(ok=False, error="제목과 핵심 요약을 입력해 주세요."), 400

    qa_blocks = []
    if q1 and a1:
        qa_blocks.append({"q": q1, "a": a1})
    else:
        qa_blocks.append({"q": title, "a": summary})

    slug = f"post-{int(datetime.now().timestamp())}"
    today = datetime.now().strftime("%Y-%m-%d")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO posts (id, slug, category, title, summary, body_json, read_time, published_at, qa_json, cta_model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                slug,
                slug,
                category,
                title,
                summary,
                "[]",
                "2분",
                today,
                json.dumps(qa_blocks, ensure_ascii=False),
                cta_model,
                now,
            ),
        )
    return jsonify(ok=True, id=slug, posts=fetch_posts())


@app.post("/api/track")
def track_affiliate_click():
    data = request.get_json(silent=True, force=True) or {}
    if not isinstance(data, dict):
        data = {}
    event = data.get("event")
    event = event.strip() if isinstance(event, str) else ""
    column = TRACK_EVENTS.get(event)
    if not column and event not in CARD_TRACK_EVENTS:
        return jsonify(ok=False, error="event must be coupang_click, toss_click, estimate_quote_copy or estimate_click"), 400
    card = _sanitize_card_id(data.get("card"))
    page = _sanitize_page_path(data.get("page"))
    dry_run = data.get("dry_run") is True or str(request.headers.get("X-Test-Track", "")).strip() == "1"
    if dry_run:
        # 테스트 요청: 검증 결과만 반환하고 어떤 카운터도 건드리지 않는다.
        return jsonify(ok=True, dry_run=True, event=event, card=card, page=page)
    if is_bot_request():
        # 봇/크롤러 UA는 메모리에서만 걸러 카운트·전송하지 않는다(UA 저장 안 함).
        return jsonify(ok=True, event=event, day=kst_today(), bot=True, counted=False)
    if column:
        increment_daily_stat(column)
    if card:
        increment_card_click(card, page, event)
    return jsonify(ok=True, event=event, day=kst_today(), card=card, page=page, counted=True)


@app.get("/api/stats")
def get_daily_stats():
    today = kst_today()
    with _stats_cache_lock:
        cached = _stats_cache["days"]
        fresh = cached is not None and (time.time() - _stats_cache["ts"]) < STATS_CACHE_TTL
    if not fresh:
        fetched = _stats_api_get(14)
        if fetched is not None:
            with _stats_cache_lock:
                _stats_cache["days"] = fetched
                _stats_cache["ts"] = time.time()
                cached = fetched
        elif cached is None:
            cached = []

    merged = {}
    with _stats_cache_lock:
        snapshot = [dict(r) for r in (cached or [])]
    for row in snapshot:
        merged[row["day"]] = row
    pending = _read_pending_stats()
    if pending:
        threading.Thread(target=_flush_stats_pending, daemon=True).start()
    for day, delta in pending.items():
        base = merged.get(day) or {
            "day": day,
            "page_views": 0,
            "magazine_views": 0,
            "coupang_clicks": 0,
            "toss_clicks": 0,
        }
        for col in STAT_COLUMNS:
            base[col] = int(base.get(col) or 0) + int(delta.get(col) or 0)
        merged[day] = base

    days = sorted(merged.values(), key=lambda r: r["day"], reverse=True)[:14]
    today_totals = dict(merged.get(today) or {
        "day": today,
        "page_views": 0,
        "magazine_views": 0,
        "coupang_clicks": 0,
        "toss_clicks": 0,
    })
    today_totals["day"] = today
    return jsonify(ok=True, today=today_totals, days=days)


@app.get("/api/stats/cards")
def get_card_stats():
    try:
        days = int(request.args.get("days", "14"))
    except (TypeError, ValueError):
        days = 14
    days = max(1, min(days, 90))
    with _cards_cache_lock:
        cached = _cards_cache["cards"]
        fresh = (
            cached is not None
            and _cards_cache["days"] == days
            and (time.time() - _cards_cache["ts"]) < STATS_CACHE_TTL
        )
        snapshot = [dict(r) for r in cached] if fresh else None
    if fresh:
        status, stored = "ok", snapshot
    else:
        status, fetched = _stats_api_get_cards(days)
        if status == "ok":
            stored = fetched
            with _cards_cache_lock:
                _cards_cache["cards"] = [dict(r) for r in fetched]
                _cards_cache["days"] = days
                _cards_cache["ts"] = time.time()
        else:
            stored = []

    pending = _read_pending_card_clicks()
    if pending:
        threading.Thread(target=_flush_card_clicks_pending, daemon=True).start()
    pending_count = sum(int(r["count"] or 0) for r in pending)

    if status != "ok":
        message = (
            "Apps Script card_clicks 확장 배포 전입니다 (로컬 대기 건수 포함)"
            if status == "unsupported"
            else "통계 저장소에 연결할 수 없습니다 (로컬 대기 건수 포함)"
        )
        return jsonify(
            ok=True,
            cards=[],
            summary=[],
            pending_sync=True,
            pending_count=pending_count,
            pending=pending,
            days=days,
            message=message,
        )

    merged = {}
    for row in stored + pending:
        key = (row["day"], row["card"], row["page"], row["event"])
        merged[key] = merged.get(key, 0) + int(row["count"] or 0)
    cards = [
        {"day": d, "card": c, "page": p, "event": e, "count": n}
        for (d, c, p, e), n in merged.items()
        if n > 0
    ]
    cards.sort(key=lambda r: (r["day"], r["count"]), reverse=True)
    summary_map = {}
    for r in cards:
        key = (r["card"], r["page"], r["event"])
        summary_map[key] = summary_map.get(key, 0) + r["count"]
    summary = [
        {"card": c, "page": p, "event": e, "count": n}
        for (c, p, e), n in summary_map.items()
    ]
    summary.sort(key=lambda r: r["count"], reverse=True)
    return jsonify(ok=True, cards=cards, summary=summary, pending_count=pending_count, days=days)


@app.get("/api/stats/pages")
def get_page_stats():
    try:
        days = int(request.args.get("days", "14"))
    except (TypeError, ValueError):
        days = 14
    days = max(1, min(days, 90))
    with _pages_cache_lock:
        cached = _pages_cache["pages"]
        fresh = (
            cached is not None
            and _pages_cache["days"] == days
            and (time.time() - _pages_cache["ts"]) < STATS_CACHE_TTL
        )
        snapshot = [dict(r) for r in cached] if fresh else None
    if fresh:
        status, stored = "ok", snapshot
    else:
        status, fetched = _stats_api_get_pages(days)
        if status == "ok":
            stored = fetched
            with _pages_cache_lock:
                _pages_cache["pages"] = [dict(r) for r in fetched]
                _pages_cache["days"] = days
                _pages_cache["ts"] = time.time()
        else:
            stored = []

    pending = _read_pending_page_views()
    if pending:
        threading.Thread(target=_flush_page_views_pending, daemon=True).start()

    cutoff = (datetime.now(KST) - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    merged = {}
    for row in stored + pending:
        day = str(row.get("day") or "")
        slug = _sanitize_slug(row.get("slug"))
        if not day or day < cutoff or not slug:
            continue
        key = (day, slug)
        merged[key] = merged.get(key, 0) + int(row.get("views") or 0)
    pending_count = sum(
        int(r.get("views") or 0)
        for r in pending
        if r.get("day") and r["day"] >= cutoff
    )

    posts = {p["slug"] or p["id"]: p for p in fetch_posts()}
    summary_map = {}
    daily_map = {}
    for (day, slug), views in merged.items():
        if views <= 0:
            continue
        summary_map[slug] = summary_map.get(slug, 0) + views
        day_entry = daily_map.setdefault(day, {"day": day, "views": 0, "pages": []})
        day_entry["views"] += views
        day_entry["pages"].append({"slug": slug, "views": views})
    summary = []
    for slug, views in summary_map.items():
        post = posts.get(slug) or {}
        summary.append({
            "slug": slug,
            "title": post.get("title") or "",
            "category": post.get("category") or "",
            "views": views,
        })
    summary.sort(key=lambda r: (-r["views"], r["slug"]))
    daily = []
    for day in sorted(daily_map.keys(), reverse=True):
        entry = daily_map[day]
        entry["pages"].sort(key=lambda r: (-r["views"], r["slug"]))
        daily.append(entry)

    if status != "ok":
        message = (
            "Apps Script page_views 확장(v5) 배포 전입니다 (로컬 집계 포함)"
            if status == "unsupported"
            else "통계 저장소에 연결할 수 없습니다 (로컬 집계 포함)"
        )
        return jsonify(
            ok=True,
            days=days,
            pending_count=pending_count,
            summary=summary,
            daily=daily,
            pending_sync=True,
            message=message,
        )
    return jsonify(
        ok=True,
        days=days,
        pending_count=pending_count,
        summary=summary,
        daily=daily,
    )


@app.get("/chatbot.js")
def serve_chatbot_js():
    with open(os.path.join(BASE_DIR, "chatbot.js"), "r", encoding="utf-8") as f:
        return Response(f.read(), mimetype="application/javascript; charset=utf-8")


def _chatbot_store(kind, text):
    text = str(text or "").strip()[:300]
    if not text:
        return jsonify(ok=False), 400
    with get_db() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS chatbot_requests "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, text TEXT, created_at TEXT)"
        )
        conn.execute(
            "INSERT INTO chatbot_requests (kind, text, created_at) VALUES (?, ?, ?)",
            (kind, text, datetime.now(KST).isoformat()),
        )
    return jsonify(ok=True)


@app.post("/api/chatbot/unknown")
def chatbot_unknown():
    return _chatbot_store("unknown", (request.get_json(silent=True) or {}).get("question"))


@app.post("/api/chatbot/product-request")
def chatbot_product_request():
    return _chatbot_store("product", (request.get_json(silent=True) or {}).get("product"))


@app.get("/api/chatbot/kb")
def chatbot_kb():
    return jsonify(items=[])


@app.after_request
def inject_chatbot(resp):
    try:
        if (
            resp.mimetype == "text/html"
            and not request.path.startswith("/admin")
            and resp.status_code == 200
        ):
            body = resp.get_data(as_text=True)
            if "/chatbot.js" not in body and "</body>" in body:
                resp.set_data(body.replace("</body>", '<script src="/chatbot.js?v=10" defer></script></body>', 1))
    except Exception:
        pass
    return resp


@app.route("/estimate")
def serve_estimate():
    if not is_bot_request():
        increment_daily_stat("page_views")
    with open(os.path.join(BASE_DIR, "estimate.html"), "r", encoding="utf-8") as f:
        html_str = f.read()
    return Response(html_str, mimetype="text/html; charset=utf-8")


@app.get("/picks")
def serve_picks():
    if not is_bot_request():
        increment_daily_stat("page_views")
    with open(os.path.join(BASE_DIR, "picks.html"), "r", encoding="utf-8") as f:
        html_str = f.read()
    return Response(html_str, mimetype="text/html; charset=utf-8")


@app.get("/")
def serve_home():
    if not is_bot_request():
        increment_daily_stat("page_views")
    with open(os.path.join(BASE_DIR, "index.html"), "r", encoding="utf-8") as f:
        html_str = f.read()
    posts = fetch_posts()
    initial = {
        "brand": {
            "name": BRAND_NAME,
            "ceo": "김상길 대표",
            "phone": PHONE,
            "youtube_subs": "5.8만",
        },
        "posts": posts,
        "community": fetch_community(),
    }
    inject = f"<script>window.initialData = {json.dumps(initial, ensure_ascii=False)};</script>\n"
    html_str = html_str.replace("  <script>\n    const state", inject + "  <script>\n    const state", 1)
    static_links = (
        '<noscript><div class="card" style="margin-bottom:14px;"><strong>매거진 글 목록</strong><ul style="margin:8px 0 0;padding-left:18px;">'
        + "".join(
            f'<li><a href="/magazine/{html.escape(p["slug"], quote=True)}" style="color:#1B4D3E;text-decoration:underline;">{html.escape(p["title"])}</a></li>'
            for p in posts
        )
        + "</ul></div></noscript>"
    )
    html_str = html_str.replace("<!-- STATIC_MAGAZINE_LINKS -->", static_links, 1)
    return Response(html_str, mimetype="text/html; charset=utf-8")


def _esc(value):
    return html.escape(str(value or ""), quote=True)


_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(((?:https?://|/)[^\s)]+)\)")
_BARE_URL_RE = re.compile(r"https?://[^\s<>\"]+")


def _linkify_bare_urls(text):
    parts = []
    pos = 0
    for m in _BARE_URL_RE.finditer(text):
        url = m.group(0)
        trail = ""
        while url and url[-1] in ".,;:!?)":
            trail = url[-1] + trail
            url = url[:-1]
        parts.append(_esc(text[pos:m.start()]))
        if url:
            esc_url = _esc(url)
            parts.append(f'<a href="{esc_url}" target="_blank" rel="noopener">{esc_url}</a>')
        parts.append(_esc(trail))
        pos = m.end()
    parts.append(_esc(text[pos:]))
    return "".join(parts)


def _render_text_with_links(text):
    """본문 평문을 안전하게 이스케이프하고, 마크다운 링크와 일반 URL을 클릭 가능한 <a>로 바꾼다."""
    raw = str(text or "")
    parts = []
    pos = 0
    for m in _MD_LINK_RE.finditer(raw):
        parts.append(_linkify_bare_urls(raw[pos:m.start()]))
        url = _esc(m.group(2))
        label = _esc(m.group(1))
        parts.append(f'<a href="{url}" target="_blank" rel="noopener">{label}</a>')
        pos = m.end()
    parts.append(_linkify_bare_urls(raw[pos:]))
    return "".join(parts)


def _json_ld(data):
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


MAGAZINE_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>$title | 몬스터 캠핑 &amp; 동행 카라반</title>
  <meta name="description" content="$description" />
  <link rel="canonical" href="$canonical" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="몬스터 캠핑 &amp; 동행 카라반" />
  <meta property="og:title" content="$title" />
  <meta property="og:description" content="$description" />
  <meta property="og:url" content="$canonical" />
  <meta property="og:image" content="$site_url/hero-staria.png" />
  <meta name="theme-color" content="#1B4D3E" />
  <meta name="google-adsense-account" content="ca-pub-7481071897730725">
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7481071897730725" crossorigin="anonymous"></script>
  <script type="application/ld+json">$json_ld</script>
  <style>
    :root {
      --bg: #F6F4EF;
      --panel: #FFFFFF;
      --panel-2: #EFECE5;
      --border: #DCD7CC;
      --text: #1F2422;
      --muted: #4B544F;
      --accent: #1B4D3E;
      --accent-ink: #FFFFFF;
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Pretendard, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', -apple-system, BlinkMacSystemFont, sans-serif;
      font-size: 18px;
      line-height: 1.85;
      -webkit-font-smoothing: antialiased;
      word-break: keep-all;
      overflow-wrap: anywhere;
    }
    a { color: inherit; }
    .wrap { max-width: 760px; margin: 0 auto; padding: 0 18px; }
    .topbar {
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(246, 244, 239, 0.96);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 10px 0;
    }
    .brand {
      font-size: 17px;
      font-weight: 800;
      color: var(--text);
      text-decoration: none;
      line-height: 1.25;
    }
    .home-pill {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 46px;
      padding: 0 16px;
      border-radius: 999px;
      background: var(--accent);
      color: var(--accent-ink);
      font-size: 16px;
      font-weight: 700;
      text-decoration: none;
      white-space: nowrap;
      flex-shrink: 0;
    }
    main { padding: 22px 0 40px; }
    .meta {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      font-size: 15px;
      color: var(--muted);
      margin-bottom: 10px;
    }
    .badge {
      display: inline-block;
      font-size: 14px;
      font-weight: 700;
      padding: 3px 10px;
      border-radius: 6px;
      background: rgba(27, 77, 62, 0.1);
      color: var(--accent);
      border: 1px solid rgba(27, 77, 62, 0.3);
    }
    h1 {
      font-size: clamp(26px, 5.4vw, 36px);
      line-height: 1.35;
      margin: 0 0 18px;
      letter-spacing: -0.01em;
    }
    h2 {
      font-size: 23px;
      line-height: 1.4;
      margin: 34px 0 10px;
      padding-left: 12px;
      border-left: 6px solid var(--accent);
      color: var(--text);
    }
    p { margin: 0 0 14px; font-size: 18px; }
    @media (min-width: 720px) {
      html, body { font-size: 19px; }
      p { font-size: 19px; }
      h2 { font-size: 24px; }
    }
    .summary-box {
      background: var(--panel);
      border: 1px solid var(--border);
      border-left: 6px solid var(--accent);
      border-radius: 12px;
      padding: 18px 18px 6px;
      margin: 0 0 26px;
      box-shadow: 0 3px 12px rgba(20, 25, 22, 0.05);
    }
    .summary-box strong {
      display: block;
      font-size: 15px;
      color: var(--accent);
      margin-bottom: 6px;
      letter-spacing: 0.02em;
    }
    .summary-box p { font-weight: 600; }
    .byline {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px 10px;
      margin: -6px 0 20px;
      font-size: 15px;
      line-height: 1.5;
      color: var(--muted);
      font-weight: 600;
    }
    .byline .author-name { color: var(--accent); font-weight: 800; }
    .article-section a, .faq-item a {
      color: var(--accent);
      font-weight: 700;
      text-decoration: underline;
      text-underline-offset: 3px;
      overflow-wrap: anywhere;
    }
    .article-section { margin-bottom: 8px; }
    .faq-item {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px 18px;
      margin-bottom: 12px;
    }
    .faq-item h3 {
      margin: 0 0 8px;
      font-size: 19px;
      line-height: 1.5;
      color: var(--accent);
    }
    .faq-item p { margin: 0; }
    .cta-box, .place-box, .picks-box {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 20px 18px;
      margin-top: 30px;
    }
    .cta-box h2, .place-box h2 { margin-top: 0; }
    .picks-box {
      border-radius: 16px;
      padding: 22px 18px 18px;
    }
    .picks-eyebrow {
      display: inline-block;
      font-size: 13px;
      font-weight: 800;
      letter-spacing: 0.04em;
      padding: 3px 10px;
      border-radius: 999px;
      background: rgba(176, 138, 46, 0.12);
      border: 1px solid rgba(176, 138, 46, 0.35);
      color: #8A6A1F;
    }
    .picks-box h2 {
      margin: 10px 0 6px;
      padding-left: 0;
      border-left: 0;
      font-size: 22px;
      line-height: 1.35;
    }
    .picks-desc {
      margin: 0 0 14px;
      font-size: 16px;
      line-height: 1.6;
      color: var(--muted);
    }
    .picks-grid {
      display: grid;
      grid-template-columns: 1fr;
      gap: 12px;
    }
    @media (min-width: 600px) {
      .picks-grid { grid-template-columns: 1fr 1fr; }
    }
    .pick-card {
      display: flex;
      flex-direction: column;
      gap: 8px;
      background: var(--bg);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
    }
    .pick-card .badge { align-self: flex-start; }
    .pick-card h3 { margin: 0; font-size: 18px; line-height: 1.4; }
    .pick-card .tagline { margin: 0; font-size: 15px; line-height: 1.55; color: var(--muted); }
    .pick-card .price {
      margin: 0;
      color: var(--accent);
      font-size: 17px;
      font-weight: 800;
      line-height: 1.4;
    }
    .pick-card .price .discount {
      display: inline-block;
      margin-left: 6px;
      padding: 1px 8px;
      border-radius: 6px;
      background: rgba(27, 77, 62, 0.1);
      font-size: 13px;
      font-weight: 700;
      vertical-align: 1px;
    }
    .pick-btn {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      width: 100%;
      min-height: 52px;
      margin-top: auto;
      padding: 10px 14px;
      border-radius: 12px;
      border: 2px solid var(--accent);
      background: var(--panel);
      color: var(--accent);
      font-size: 16px;
      font-weight: 800;
      text-align: center;
      text-decoration: none;
    }
    .pick-btn .arrow { font-size: 15px; opacity: 0.85; }
    .picks-all-btn {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      width: 100%;
      min-height: 56px;
      margin-top: 14px;
      padding: 12px 18px;
      border-radius: 12px;
      background: var(--accent);
      color: var(--accent-ink);
      font-size: 18px;
      font-weight: 800;
      text-align: center;
      text-decoration: none;
    }
    .picks-all-btn .arrow { font-size: 17px; opacity: 0.9; }
    .affiliate-notice {
      margin: 4px 0 14px;
      padding: 10px 12px;
      border-radius: 10px;
      background: #FBF6E8;
      border: 1px solid #E6D5A8;
      font-size: 14px;
      line-height: 1.55;
      font-weight: 700;
      color: #6B5726;
      text-align: center;
    }
    .inline-pick {
      margin: 22px 0 26px;
      padding: 14px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-top: 4px solid #B08A2E;
      border-radius: 14px;
      box-shadow: 0 4px 14px rgba(20, 25, 22, 0.05);
    }
    .inline-pick .affiliate-notice { margin: 0 0 10px; }
    .inline-pick .pick-card { background: var(--panel-2); }
    /* 매거진 상위 3편 1클릭 직행 CTA (/estimate 큰 버튼 + 쿠팡 직행 링크 + 공정위 고지) */
    .direct-cta {
      margin: 24px 0 26px;
      padding: 18px 16px 16px;
      background: var(--panel);
      border: 2px solid var(--accent);
      border-radius: 16px;
      box-shadow: 0 6px 18px rgba(20, 25, 22, 0.08);
    }
    .direct-cta-eyebrow {
      display: inline-block;
      font-size: 13px;
      font-weight: 800;
      letter-spacing: 0.04em;
      padding: 3px 10px;
      border-radius: 999px;
      background: rgba(27, 77, 62, 0.1);
      border: 1px solid rgba(27, 77, 62, 0.35);
      color: var(--accent);
    }
    .direct-cta h2 {
      margin: 10px 0 12px;
      padding-left: 0;
      border-left: 0;
      font-size: 21px;
      line-height: 1.35;
    }
    .direct-estimate-btn {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      width: 100%;
      min-height: 60px;
      padding: 14px 18px;
      border-radius: 14px;
      background: var(--accent);
      color: var(--accent-ink);
      font-size: 19px;
      font-weight: 800;
      line-height: 1.35;
      text-align: center;
      text-decoration: none;
    }
    .direct-estimate-btn .arrow { font-size: 18px; }
    .direct-links {
      display: grid;
      grid-template-columns: 1fr;
      gap: 10px;
      margin-top: 12px;
    }
    @media (min-width: 600px) {
      .direct-links { grid-template-columns: 1fr 1fr; }
    }
    .direct-link {
      display: flex;
      flex-direction: column;
      justify-content: center;
      gap: 2px;
      min-height: 56px;
      padding: 10px 14px;
      border-radius: 12px;
      border: 2px solid var(--accent);
      background: var(--bg);
      color: var(--text);
      text-decoration: none;
    }
    .direct-link-name { font-size: 16px; font-weight: 800; line-height: 1.4; }
    .direct-link-go { font-size: 15px; font-weight: 800; line-height: 1.4; color: var(--accent); }
    .direct-cta .affiliate-notice { margin: 12px 0 0; }
    .related-video {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 20px 18px;
      margin-top: 30px;
    }
    .related-video h2 {
      margin: 10px 0 6px;
      padding-left: 0;
      border-left: 0;
      font-size: 21px;
      line-height: 1.4;
    }
    .related-video-title {
      margin: 0 0 12px;
      font-size: 16px;
      line-height: 1.55;
      color: var(--muted);
      font-weight: 600;
    }
    .video-embed {
      position: relative;
      width: 100%;
      aspect-ratio: 16 / 9;
      background: #000;
      border-radius: 12px;
      overflow: hidden;
    }
    .video-embed iframe {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      border: 0;
    }
    .related-video-link {
      display: inline-block;
      margin-top: 10px;
      font-size: 15px;
      font-weight: 700;
      color: var(--accent);
      text-decoration: underline;
      text-underline-offset: 3px;
    }
    .btn-primary, .btn-secondary {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 100%;
      min-height: 54px;
      padding: 12px 18px;
      border-radius: 12px;
      font-size: 18px;
      font-weight: 800;
      text-align: center;
      text-decoration: none;
      margin: 6px 0 10px;
    }
    .btn-primary {
      background: var(--accent);
      color: var(--accent-ink);
      border: 1px solid var(--accent);
    }
    .btn-secondary {
      background: var(--panel-2);
      color: var(--text);
      border: 1px solid var(--border);
    }
    .phone-num {
      display: inline-block;
      padding: 1px 8px;
      border-radius: 6px;
      background: rgba(27, 77, 62, 0.1);
      color: var(--accent);
      font-weight: 800;
      user-select: all;
    }
    .cta-box p a:not(.phone-num) {
      color: var(--accent);
      font-weight: 700;
      text-decoration: underline;
      text-underline-offset: 3px;
    }
    .small { font-size: 15px; color: var(--muted); line-height: 1.7; }
    .bottom-nav {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-top: 30px;
    }
    footer {
      border-top: 1px solid var(--border);
      padding: 20px 0 34px;
      font-size: 14px;
      color: var(--muted);
      line-height: 1.7;
    }
    .footer-links { margin-bottom: 8px; }
    .footer-links a {
      color: var(--accent);
      font-weight: 700;
      text-decoration: underline;
      text-underline-offset: 3px;
    }
    .footer-links span { margin: 0 6px; color: #A39B89; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="wrap topbar-inner">
      <a class="brand" href="/">몬스터 캠핑 &amp; 동행 카라반</a>
      <a class="home-pill" href="/">← 홈으로</a>
    </div>
  </header>
  <main class="wrap">
    <article>
      <div class="meta">
        <span class="badge">$category</span>
        <span>$published_at</span>
        <span>· 읽는 시간 $read_time</span>
      </div>
      <h1>$title</h1>
      <div class="byline">
        <span class="author-name">김상길</span>
        <span aria-hidden="true">·</span>
        <span>몬스터캠핑 대표</span>
        <span aria-hidden="true">·</span>
        <span>유튜브 구독자 5.8만</span>
      </div>
      <div class="summary-box">
        <strong>핵심 요약</strong>
        <p>$summary</p>
      </div>
      $body_sections
      <section id="faq">
        <h2>자주 묻는 질문</h2>
        $faq_items
      </section>
      $related_video_section
      <section class="cta-box">
        <h2>견적 · 상담 문의</h2>
        <p>전화 <a class="phone-num" href="tel:01051513630">010-5151-3630</a> 또는 <a href="/?tab=quote">사이트 문의방</a>으로 차종과 원하시는 용도, 연락처를 남겨 주시면 확인 후 직접 연락드립니다.</p>
        <a class="btn-primary" href="$phone_tel_url" target="_blank" rel="noopener">전화 바로걸기 (010-5151-3630)</a>
        <p class="small">전화 010-5151-3630 또는 <a href="/?tab=quote">사이트 문의방</a>으로 연락 주세요.</p>
      </section>
      <section class="place-box">
        <h2>제작소 오시는 길</h2>
        <p><strong>$address</strong></p>
        <p class="small">※ 내비게이션이 회사 뒤쪽으로 안내할 수 있으니, 꼭 대로변 현대오일뱅크 옆으로 들어와 주세요.</p>
        <a class="btn-secondary" href="$map_url" target="_blank" rel="noopener">네이버 지도로 보기</a>
      </section>
      <section class="picks-box" id="recommended-picks" aria-labelledby="picks-title">
        <span class="picks-eyebrow">오늘의 추천템 · /picks</span>
        <h2 id="picks-title">$picks_title</h2>
        <p class="picks-desc">$picks_desc</p>
        $picks_bottom_grid
        <a class="picks-all-btn" href="/picks">전체 추천템 보기 <span class="arrow" aria-hidden="true">→</span></a>
      </section>
      <nav class="bottom-nav">
        <a class="btn-secondary" href="/">← 홈으로 돌아가기</a>
      </nav>
    </article>
  </main>
  <footer>
    <div class="wrap">
      <div class="footer-links">
        <a href="/magazine">매거진</a><span aria-hidden="true">·</span><a href="/about">사이트 소개</a><span aria-hidden="true">·</span><a href="/privacy">개인정보처리방침</a>
      </div>
      몬스터 캠핑 &amp; 동행 카라반 · 김상길 대표 · 사업자등록번호 802-06-00368 · 경남 김해시 호계로 277 (대로변 현대오일뱅크 옆)
    </div>
  </footer>
  <script>
    // 쿠팡 파트너스 · 토스쇼핑 링크 클릭 수 집계 (이동은 막지 않음)
    (function initAffiliateClickTracking() {
      function trackAffiliateClick(ev) {
        const target = ev.target;
        const link = target && target.closest ? target.closest("a[href]") : null;
        if (!link) return;
        let eventName = link.getAttribute("data-track");
        if (eventName !== "coupang_click" && eventName !== "toss_click" && eventName !== "estimate_click") {
          const href = link.getAttribute("href") || "";
          if (href.indexOf("link.coupang.com") !== -1) eventName = "coupang_click";
          else if (href.indexOf("toss.shopping") !== -1) eventName = "toss_click";
          else eventName = null;
        }
        if (!eventName) return;
        if (eventName === "estimate_click" && !link.getAttribute("data-card")) return;
        try {
          const body = JSON.stringify({
            event: eventName,
            card: link.getAttribute("data-card") || "",
            page: window.location.pathname || "",
          });
          if (navigator.sendBeacon) {
            navigator.sendBeacon("/api/track", new Blob([body], { type: "application/json" }));
          } else if (window.fetch) {
            fetch("/api/track", {
              method: "POST",
              keepalive: true,
              headers: { "Content-Type": "application/json" },
              body: body,
            }).catch(function () {});
          }
        } catch (_) {}
      }
      document.addEventListener("click", trackAffiliateClick, true);
    })();
  </script>
</body>
</html>
""")


NOT_FOUND_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>글을 찾을 수 없습니다 | 몬스터 캠핑 &amp; 동행 카라반</title>
  <meta name="google-adsense-account" content="ca-pub-7481071897730725">
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7481071897730725" crossorigin="anonymous"></script>
  <style>
    body { margin: 0; background: #F6F4EF; color: #1F2422; font-family: Pretendard, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif; font-size: 18px; line-height: 1.8; }
    .wrap { max-width: 640px; margin: 0 auto; padding: 60px 18px; }
    h1 { font-size: 26px; line-height: 1.4; }
    a.btn { display: flex; align-items: center; justify-content: center; min-height: 54px; border-radius: 12px; background: #1B4D3E; color: #FFFFFF; font-weight: 800; text-decoration: none; margin-top: 24px; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>요청하신 매거진 글을 찾을 수 없습니다</h1>
    <p>주소가 변경되었거나 삭제된 글입니다. 홈으로 돌아가 다른 글을 확인해 주세요.</p>
    <a class="btn" href="/">홈으로 돌아가기</a>
  </div>
</body>
</html>
""")


# 매거진 하단 추천템 카드: /picks·홈에 이미 배포된 검증 링크·상품명만 재사용한다.
PICKS_DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
PICKS_CATALOG = {
    "fridge": {
        "badge": "쿠팡 파트너스",
        "name": "플렉스몰 차량용 냉장고·온장고 16L",
        "price": "159,000원",
        "discount": "50% 할인",
        "tagline": "",
        "url": "https://link.coupang.com/a/jC33m0QsDc",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "mat": {
        "badge": "쿠팡 파트너스",
        "name": "카템 베이직 차박 자충매트 CT223 스웨이드",
        "price": "63,400원",
        "discount": "",
        "tagline": "",
        "url": "https://link.coupang.com/a/jC4jxu2WrY",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "emat": {
        "badge": "쿠팡 파트너스",
        "name": "12V 차량용 차박 전기 매트",
        "price": "82,420원",
        "discount": "16% 할인",
        "tagline": "",
        "url": "https://link.coupang.com/a/jC4uF53ay4",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "socket": {
        "badge": "쿠팡 파트너스",
        "name": "아이카 차량용 3구 시거잭 멀티소켓",
        "price": "9,200원",
        "discount": "54% 할인",
        "tagline": "",
        "url": "https://link.coupang.com/a/jC4ASb1bZ6",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "co_alarm": {
        "badge": "쿠팡 파트너스",
        "name": "KFI 인증 일산화탄소 경보기",
        "price": "",
        "discount": "",
        "tagline": "겨울 차박 안전 1순위 · KFI 인증 제품",
        "url": "https://link.coupang.com/a/jHHE5bpkjY",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "smat": {
        "badge": "쿠팡 파트너스",
        "name": "차박 자충매트",
        "price": "",
        "discount": "",
        "tagline": "겨울 냉기 차단·평탄화에 좋은 차박 자충매트",
        "url": "https://link.coupang.com/a/jHHHOpJ2kK",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "curtain": {
        "badge": "쿠팡 파트너스",
        "name": "스타리아 차박 암막커튼",
        "price": "",
        "discount": "",
        "tagline": "겨울 단열·사생활 보호용 스타리아 차박 암막커튼",
        "url": "https://link.coupang.com/a/jHHJ26n4sm",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "powerbank": {
        "badge": "쿠팡 파트너스",
        "name": "캠핑용 인산철 파워뱅크",
        "price": "",
        "discount": "",
        "tagline": "동계 무시동히터·냉장고 동시 구동용 보조배터리",
        "url": "https://link.coupang.com/a/jHHLPNz2OW",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "dcdc": {
        "badge": "쿠팡 파트너스",
        "name": "DC-DC 주행충전기",
        "price": "",
        "discount": "",
        "tagline": "이동 중 보조배터리 자동 충전용 DC-DC 충전기",
        "url": "https://link.coupang.com/a/jHHOeggqw8",
        "track": "coupang_click",
        "cta": "쿠팡 특가 보러가기",
    },
    "guide_camping": {
        "badge": "추천템 모음",
        "name": "⛺ 차박·캠핑 필수템 4종",
        "price": "",
        "discount": "",
        "tagline": "차량용 냉장고·자충매트·전기매트·3구 시거잭",
        "url": "/picks#sec-camping",
        "track": "",
        "cta": "차박·캠핑 추천템 보기",
    },
    "guide_daily": {
        "badge": "추천템 모음",
        "name": "🌙 일상·휴식 감성템 4종",
        "price": "",
        "discount": "",
        "tagline": "빗소리 무드 가습기·오로라 무드등·디퓨저·텀블러",
        "url": "/picks#sec-daily",
        "track": "",
        "cta": "일상 추천템 보기",
    },
}
PICKS_TOPIC_RULES = (
    {
        "key": "admin",
        "keywords": ("농막", "쉼터", "세금", "자동차세", "유지비", "인허가", "가설건축물", "전입신고"),
        "scope": ("slug", "category", "title"),
        "title": "함께 보면 좋은 생활·캠핑 추천템",
        "desc": "준비하며 챙길 만한 생활·캠핑 아이템을 /picks에 모아 두었습니다.",
        "cards": ("guide_camping", "guide_daily"),
    },
    {
        "key": "co_safety",
        "keywords": ("일산화탄소", "경보기", "결로", "환기", "kfi"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "겨울 차박 안전, 함께 챙기면 좋은 추천템 2종",
        "desc": "일산화탄소 경보기와 겨울 단열 아이템을 함께 준비해 보세요.",
        "cards": ("co_alarm", "curtain"),
    },
    {
        "key": "dcdc",
        "keywords": ("dc-dc", "주행충전기", "알터네이터"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "주행충전, 함께 보면 좋은 추천템 2종",
        "desc": "DC-DC 주행충전기와 인산철 파워뱅크를 함께 확인해 보세요.",
        "cards": ("dcdc", "powerbank"),
    },
    {
        "key": "lifepo4",
        "keywords": ("인산철", "lifepo4"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "겨울 인산철 배터리, 함께 보면 좋은 추천템 2종",
        "desc": "캠핑용 인산철 파워뱅크와 DC-DC 주행충전기를 함께 확인해 보세요.",
        "cards": ("powerbank", "dcdc"),
    },
    {
        "key": "curtain",
        "keywords": ("암막커튼", "암막 커튼", "커튼"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "차박 단열·사생활 보호, 함께 보면 좋은 추천템 2종",
        "desc": "스타리아 차박 암막커튼과 차박 자충매트를 함께 준비해 보세요.",
        "cards": ("curtain", "smat"),
    },
    {
        "key": "winter",
        "keywords": ("무시동", "히터", "에러코드", "전기매트", "난방", "한파", "영하", "전압"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "겨울 차박, 함께 챙기면 좋은 추천템 2종",
        "desc": "히터 점검과 함께 챙겨 두면 좋은 12V 차박 아이템입니다.",
        "cards": ("emat", "socket"),
    },
    {
        "key": "power",
        "keywords": ("파워뱅크", "하이브리드", "v2l", "배터리", "전기차"),
        "scope": ("slug", "category", "title"),
        "title": "차박 전원, 함께 보면 좋은 추천템 2종",
        "desc": "12V 차박 전원과 함께 쓰기 좋은 실속 아이템입니다.",
        "cards": ("fridge", "socket"),
    },
    {
        "key": "carbed",
        "keywords": ("차박", "평탄화", "자충", "침상", "매트", "시트", "수면", "인승", "구조변경"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "차박 세팅, 함께 챙기면 좋은 추천템 2종",
        "desc": "차박 평탄화·수면 준비에 자주 쓰는 실속 아이템입니다.",
        "cards": ("smat", "socket"),
    },
    {
        "key": "camping",
        "keywords": ("냉장", "온장", "음식", "취사", "요리", "캠핑"),
        "scope": ("slug", "category", "title", "summary"),
        "title": "캠핑 준비, 함께 챙기면 좋은 추천템 2종",
        "desc": "차박·캠핑 갈 때 미리 챙기면 좋은 가성비 아이템입니다.",
        "cards": ("fridge", "socket"),
    },
)
PICKS_DEFAULT_TOPIC = {
    "title": "함께 보면 좋은 차박·캠핑 추천템",
    "desc": "차박·캠핑 갈 때 미리 챙기면 좋은 실속 아이템을 /picks에 모아 두었습니다.",
    "cards": ("guide_camping", "guide_daily"),
}


def select_picks_for_post(post):
    """글 주제에 맞는 검증된 추천템 카드(최대 2개)와 /picks 안내 문구를 고른다."""
    explicit = post.get("pick_keys")
    if isinstance(explicit, (list, tuple)):
        keys = [k for k in explicit if k in PICKS_CATALOG][:2]
        if keys:
            return {"title": PICKS_DEFAULT_TOPIC["title"], "desc": PICKS_DEFAULT_TOPIC["desc"], "cards": tuple(keys)}
    haystacks = {
        "slug": str(post.get("slug") or post.get("id") or "").lower(),
        "category": str(post.get("category") or "").lower(),
        "title": str(post.get("title") or "").lower(),
        "summary": str(post.get("summary") or "").lower(),
    }
    for rule in PICKS_TOPIC_RULES:
        text = " ".join(haystacks[s] for s in rule["scope"])
        if any(k.lower() in text for k in rule["keywords"]):
            return {"title": rule["title"], "desc": rule["desc"], "cards": rule["cards"]}
    return dict(PICKS_DEFAULT_TOPIC)


def _render_pick_card(item, card_id=""):
    is_external = item["url"].startswith("http")
    track_attr = f' data-track="{_esc(item["track"])}"' if item.get("track") else ""
    card_attr = f' data-card="{_esc(card_id)}"' if card_id and item.get("track") else ""
    # 쿠팡 파트너스 링크는 rel="sponsored noopener" (공정위 고지 문구는 호출부에서 함께 출력)
    if is_external:
        rel = "sponsored noopener" if str(item["url"]).startswith("https://link.coupang.com/") else "noopener"
        target_attr = f' target="_blank" rel="{rel}"'
    else:
        target_attr = ""
    price_html = ""
    if item.get("price"):
        discount_html = f'<span class="discount">{_esc(item["discount"])}</span>' if item.get("discount") else ""
        price_html = f'<p class="price">{_esc(item["price"])}{discount_html}</p>'
    tagline_html = f'<p class="tagline">{_esc(item["tagline"])}</p>' if item.get("tagline") else ""
    return (
        '<article class="pick-card">'
        f'<span class="badge">{_esc(item["badge"])}</span>'
        f'<h3>{_esc(item["name"])}</h3>'
        f'{price_html}{tagline_html}'
        f'<a class="pick-btn" href="{_esc(item["url"])}"{track_attr}{card_attr}{target_attr}>'
        f'{_esc(item["cta"])} <span class="arrow" aria-hidden="true">→</span></a>'
        '</article>'
    )


# 본문 중간 추천 카드 배치: 상품별 키워드가 본문 앞쪽 섹션에서 언급되면 그 섹션 직후에 카드를 둔다.
PICK_CARD_KEYWORDS = {
    "co_alarm": ("일산화탄소", "경보기"),
    "curtain": ("암막커튼", "암막 커튼", "커튼"),
    "smat": ("자충매트", "자충 매트", "자충"),
    "mat": ("자충매트", "자충 매트", "자충"),
    "emat": ("전기매트", "전기 매트", "전기장판"),
    "socket": ("시거잭", "멀티소켓", "소켓"),
    "fridge": ("냉장고", "냉장", "온장"),
    "powerbank": ("파워뱅크",),
    "dcdc": ("dc-dc", "주행충전기", "알터네이터"),
}

# 매거진 상위 3편 1클릭 직행 CTA (2026-12-27 대표님 승인):
# - 본문 중간에 /estimate 견적 계산기 큰 버튼 + 관련 쿠팡 직행 링크 2개 + 공정위 고지 블록을 둔다.
# - 쿠팡 링크는 PICKS_CATALOG에 이미 배포된 검증 완료 상품(상품 키)만 재사용하고, 클릭 추적용
#   data-card 식별자만 글별로 새로 붙인다(임의 URL·가격·후기 추가 없음).
# - posts DB(posts_data.json)는 이 필드를 싣지 않으므로, MAGAZINE_VIDEO_MAP처럼 슬러그 기준 슬롯으로 둔다.
MAGAZINE_DIRECT_CTA = {
    "staria-ev-9seater": {
        "after_section": 2,
        "heading": "스타리아 EV 개조 견적·차박 준비물 바로가기",
        "estimate_label": "내 스타리아 EV 개조 견적 바로 계산하기",
        "estimate_card": "mag-ev9-estimate",
        "links": (
            {"product": "curtain", "card": "mag-ev9-curtain"},
            {"product": "smat", "card": "mag-ev9-smat"},
        ),
    },
    "staria-hybrid-power": {
        "after_section": 2,
        "heading": "스타리아 하이브리드 전원 세팅 견적·준비물 바로가기",
        "estimate_label": "내 스타리아 하이브리드 전원·개조 견적 계산하기",
        "estimate_card": "mag-hyb-estimate",
        "links": (
            {"product": "powerbank", "card": "mag-hyb-powerbank"},
            {"product": "dcdc", "card": "mag-hyb-dcdc"},
        ),
    },
    "camper-depreciation-new-vs-used-guide": {
        "after_section": 3,
        "heading": "신차 개조 견적 비교·차박 준비물 바로가기",
        "estimate_label": "신차 개조 견적 직접 비교하기",
        "estimate_card": "mag-dep-estimate",
        "links": (
            {"product": "co_alarm", "card": "mag-dep-coalarm"},
            {"product": "curtain", "card": "mag-dep-curtain"},
        ),
    },
}

# 매거진 주제와 확실히 맞는 자사 유튜브 영상만 index.html·posts_data.json에 이미 검증된 ID로 연결한다.
MAGAZINE_VIDEO_MAP = {
    "winter-condensation-co-safety": {
        "id": "XG8sEdaXuyA",
        "title": "[스타리아 차박] 30만 원 아끼는 환기 세팅 특급 비밀",
    },
    "staria-ev-110": {
        "id": "QQV6bJQUARA",
        "title": "스타리아 EV 110만 원 차박 끝! 아무것도 안 넣고 1시간 만에 9인승 구조변경까지 완료한 실속 튜닝",
    },
    "staria-ev-9seater": {
        "id": "OV1yFWIysrA",
        "title": "속도제한 풀고 침대까지! 192cm 평탄화 스타리아 라운지 전기차 6인승 구조변경 (645만 원 견적 공개)",
    },
    "staria-hybrid-power": {
        "id": "r-pK1ez7JGo",
        "title": "6인승 구조변경! 파워뱅크 연동 + 안마·통풍·열선 전동시트까지 675만원 끝! 이정도는 1박2일 작업 스타리아",
    },
    "camper-tuning-tax-legal-guide": {
        "id": "cN6-6ReYcn8",
        "title": "[스타리아 EV 차박] 부가세 안 뱉고 개소세 0원! 세금 혜택 다 챙기는 완벽한 9인승 승용 세팅 (속도제한 해제는 덤!)",
    },
    "shelter-vs-farmhut": {
        "id": "_f52uWxCePQ",
        "title": "하다하다 이제는 10평 초대형 정박형카라반, 실내가 진짜 '미쳤습니다' #체류형쉼터#농막#정박형카라반#동행카라반#세컨하우스",
    },
}


def _choose_mid_card_section_index(sections, card_key):
    """첫 추천 카드를 넣을 본문 섹션 인덱스(그 섹션 직후에 카드 배치)."""
    n = len(sections or [])
    if n <= 0:
        return None
    keywords = [k.lower() for k in PICK_CARD_KEYWORDS.get(card_key, ())]
    # 글 끝(함께 보면 좋은 가이드·상담 안내)으로 밀리지 않게 본문 앞쪽 절반만 검색한다.
    eligible = max(1, (n + 1) // 2)
    if keywords:
        best_idx, best_hits = None, 0
        for i in range(min(n, eligible)):
            heading = str(sections[i].get("heading") or "").lower()
            hits = sum(1 for k in keywords if k in heading)
            if hits > best_hits:
                best_idx, best_hits = i, hits
        if best_idx is not None:
            return best_idx
        for i in range(min(n, eligible)):
            text = " ".join(str(p) for p in (sections[i].get("paragraphs") or [])).lower()
            if any(k in text for k in keywords):
                return i
    # 매칭이 없으면 2번째 섹션 직후(없으면 마지막 섹션 직후)
    return min(1, n - 1)


def _render_inline_pick(item, card_id=""):
    """본문 중간 인라인 추천 카드. 쿠팡 파트너스 고지 문구를 카드 바로 위에 둔다."""
    return (
        '<aside class="inline-pick" aria-label="본문 추천 상품">'
        f'<p class="affiliate-notice" role="note">※ {_esc(PICKS_DISCLOSURE)}</p>'
        f'{_render_pick_card(item, card_id)}'
        '</aside>'
    )


def _magazine_card_id(slug, position, pick_key):
    """매거진 추천 카드용 안정 식별자: magazine-{slug}-{inline|bottom}-{pick_key}"""
    raw = f"magazine-{slug}-{position}-{str(pick_key).replace('_', '-')}".lower()
    cleaned = re.sub(r"[^a-z0-9\-_]+", "-", raw).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return cleaned if CARD_ID_RE.match(cleaned) else ""


def _render_direct_cta(post):
    """매거진 상위 3편용 1클릭 직행 CTA 블록.

    /estimate 견적 계산기 큰 버튼 + PICKS_CATALOG 의 검증 완료 쿠팡 직행 링크(최대 2개) + 공정위 고지.
    반환: (html, after_section) — 대상 글이 아니면 (None, None).
    """
    slug = str(post.get("slug") or post.get("id") or "")
    cfg = MAGAZINE_DIRECT_CTA.get(slug)
    if not cfg:
        return None, None
    link_html = []
    for entry in cfg.get("links") or ():
        item = PICKS_CATALOG.get(entry.get("product") or "")
        card = _sanitize_card_id(entry.get("card") or "")
        if not item or not item.get("track") or not card:
            continue
        url = str(item.get("url") or "")
        if not url.startswith("https://link.coupang.com/"):
            continue
        link_html.append(
            f'<a class="direct-link" href="{_esc(url)}" data-track="{_esc(item["track"])}" '
            f'data-card="{_esc(card)}" target="_blank" rel="sponsored noopener">'
            f'<span class="direct-link-name">{_esc(item["name"])}</span>'
            '<span class="direct-link-go">쿠팡에서 보기 <span class="arrow" aria-hidden="true">→</span></span>'
            '</a>'
        )
    if not link_html:
        return None, None
    estimate_card = _sanitize_card_id(cfg.get("estimate_card") or "")
    estimate_track_attr = f' data-track="estimate_click" data-card="{_esc(estimate_card)}"' if estimate_card else ""
    block = (
        '<section class="direct-cta" aria-labelledby="direct-cta-title">'
        '<span class="direct-cta-eyebrow">1클릭 바로가기</span>'
        f'<h2 id="direct-cta-title">{_esc(cfg["heading"])}</h2>'
        f'<a class="direct-estimate-btn" href="/estimate"{estimate_track_attr}>{_esc(cfg["estimate_label"])} '
        '<span class="arrow" aria-hidden="true">→</span></a>'
        f'<div class="direct-links">{"".join(link_html)}</div>'
        f'<p class="affiliate-notice" role="note">※ {_esc(PICKS_DISCLOSURE)}</p>'
        '</section>'
    )
    try:
        after_section = int(cfg.get("after_section", 0))
    except (TypeError, ValueError):
        after_section = 0
    return block, after_section


def _render_related_video(post):
    slug = post.get("slug") or post.get("id")
    item = MAGAZINE_VIDEO_MAP.get(slug)
    if not item:
        return ""
    vid = _esc(item["id"])
    title = _esc(item["title"])
    return (
        '<section class="related-video" aria-labelledby="related-video-title">'
        '<span class="picks-eyebrow">관련 유튜브 영상</span>'
        '<h2 id="related-video-title">이 글 주제와 이어지는 영상</h2>'
        f'<p class="related-video-title">{title}</p>'
        '<div class="video-embed">'
        f'<iframe loading="lazy" src="https://www.youtube-nocookie.com/embed/{vid}?rel=0" '
        f'title="{title}" allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
        'allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>'
        '</div>'
        f'<a class="related-video-link" href="https://www.youtube.com/watch?v={vid}" target="_blank" rel="noopener">유튜브에서 크게 보기 ↗</a>'
        '</section>'
    )


def _build_magazine_json_ld(post, canonical):
    article_ld = {
        "@type": "Article",
        "@id": canonical + "#article",
        "headline": post["title"],
        "description": post["summary"],
        "datePublished": post["published_at"],
        "dateModified": post["published_at"],
        "inLanguage": "ko-KR",
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical},
        "url": canonical,
        "image": [f"{SITE_URL}/hero-staria.png"],
        "articleSection": post["category"],
        "author": {
            "@type": "Person",
            "name": "김상길",
            "jobTitle": "몬스터 캠핑 & 동행 카라반 대표",
            "url": SITE_URL + "/about",
            "worksFor": {"@type": "Organization", "name": BRAND_NAME, "url": SITE_URL + "/"},
        },
        "publisher": {
            "@type": "Organization",
            "name": BRAND_NAME,
            "url": SITE_URL + "/",
            "logo": {"@type": "ImageObject", "url": f"{SITE_URL}/hero-staria.png"},
        },
    }
    auto_repair_ld = {
        "@type": "AutoRepair",
        "@id": SITE_URL + "/#organization",
        "name": BRAND_NAME,
        "description": "스타리아, 스타렉스, 스타리아 EV, 카니발, 기아 PV5 캠핑카 맞춤 개조 및 정박형 카라반 직영 제작 전문 업체",
        "url": SITE_URL + "/",
        "image": f"{SITE_URL}/hero-staria.png",
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "호계로 277",
            "addressLocality": "김해시",
            "addressRegion": "경상남도",
            "addressCountry": "KR",
        },
        "areaServed": {"@type": "Country", "name": "대한민국"},
        "sameAs": [
            "https://www.youtube.com/@tv_82market",
            "https://www.instagram.com/campingcar_caravan/",
            "https://smartstore.naver.com/toutvabien",
            "https://blog.naver.com/playb2",
            "https://cafe.naver.com/monstertrailer",
        ],
    }
    faq_ld = {
        "@type": "FAQPage",
        "@id": canonical + "#faq",
        "mainEntity": [
            {
                "@type": "Question",
                "name": qa.get("q"),
                "acceptedAnswer": {"@type": "Answer", "text": qa.get("a")},
            }
            for qa in (post.get("qa_blocks") or [])
            if isinstance(qa, dict) and qa.get("q") and qa.get("a")
        ],
    }
    return {"@context": "https://schema.org", "@graph": [article_ld, auto_repair_ld, faq_ld]}


def render_magazine_page(post):
    slug = post["slug"] or post["id"]
    canonical = f"{SITE_URL}/magazine/{slug}"

    raw_sections = [s for s in (post.get("body") or []) if isinstance(s, dict)]
    body_sections = []
    for section in raw_sections:
        heading = section.get("heading")
        paragraphs = "".join(f"<p>{_render_text_with_links(p)}</p>" for p in (section.get("paragraphs") or []))
        if heading or paragraphs:
            heading_html = f"<h2>{_esc(heading)}</h2>" if heading else ""
            body_sections.append(f'<section class="article-section">{heading_html}{paragraphs}</section>')
        else:
            body_sections.append("")
    if not any(body_sections):
        raw_sections = []
        body_sections = [f'<section class="article-section"><p>{_esc(post["summary"])}</p></section>']

    faq_items = []
    for qa in post.get("qa_blocks") or []:
        if not isinstance(qa, dict) or not qa.get("q"):
            continue
        faq_items.append(
            f'<div class="faq-item"><h3>Q. {_esc(qa.get("q"))}</h3><p>A. {_render_text_with_links(qa.get("a"))}</p></div>'
        )
    if not faq_items:
        faq_items.append('<div class="faq-item"><p>추가 문의는 전화 010-5151-3630 또는 사이트 문의방으로 남겨 주세요.</p></div>')

    picks = select_picks_for_post(post)
    pick_keys = [key for key in picks["cards"][:2] if key in PICKS_CATALOG]
    remaining_keys = pick_keys
    # 본문 삽입은 raw_sections 인덱스 기준으로 모은 뒤, 뒤쪽 위치부터 끼워 넣어 인덱스가 밀리지 않게 한다.
    insertions = []
    if pick_keys:
        first_key = pick_keys[0]
        mid_idx = _choose_mid_card_section_index(raw_sections, first_key) if raw_sections else None
        if mid_idx is None:
            mid_idx = len(body_sections) - 1
        # 첫 번째 핵심 상품 카드(고지 문구 포함)는 본문 중간에, 나머지 카드는 하단 섹션에 중복 없이
        inline_card_id = _magazine_card_id(slug, "inline", first_key)
        insertions.append((mid_idx + 1, _render_inline_pick(PICKS_CATALOG[first_key], inline_card_id)))
        remaining_keys = pick_keys[1:]
    direct_cta_html, direct_cta_after = _render_direct_cta(post)
    if direct_cta_html and body_sections:
        insert_at = min(max(direct_cta_after, 0), len(body_sections) - 1) + 1
        insertions.append((insert_at, direct_cta_html))
    for insert_at, block_html in sorted(insertions, key=lambda item: item[0], reverse=True):
        body_sections.insert(insert_at, block_html)
    bottom_cards = "".join(
        _render_pick_card(PICKS_CATALOG[key], _magazine_card_id(slug, "bottom", key)) for key in remaining_keys
    )
    picks_bottom_grid = f'<div class="picks-grid">{bottom_cards}</div>' if bottom_cards else ""
    if bottom_cards and any(
        str(PICKS_CATALOG[key].get("url") or "").startswith("https://link.coupang.com/") for key in remaining_keys
    ):
        picks_bottom_grid = (
            f'<p class="affiliate-notice" role="note">※ {_esc(PICKS_DISCLOSURE)}</p>' + picks_bottom_grid
        )
    related_video_section = _render_related_video(post)

    return MAGAZINE_TEMPLATE.substitute(
        title=_esc(post["title"]),
        description=_esc(post["summary"]),
        canonical=_esc(canonical),
        site_url=SITE_URL,
        json_ld=_json_ld(_build_magazine_json_ld(post, canonical)),
        category=_esc(post["category"]),
        published_at=_esc(post["published_at"]),
        read_time=_esc(post["read_time"]),
        summary=_esc(post["summary"]),
        body_sections="".join(body_sections),
        faq_items="".join(faq_items),
        related_video_section=related_video_section,
        phone_tel_url=PHONE_TEL_URL,
        address=_esc(ADDRESS_TEXT),
        map_url=NAVER_MAP_URL,
        picks_title=_esc(picks["title"].replace(" 2종", "")),
        picks_desc=_esc(picks["desc"]),
        picks_bottom_grid=picks_bottom_grid,
    )


@app.get("/magazine")
def serve_magazine_index():
    if not is_bot_request():
        increment_daily_stat("page_views")
    posts = fetch_posts()
    cards = []
    for p in posts:
        slug = p["slug"] or p["id"]
        href = "/magazine/" + urllib.parse.quote(str(slug), safe="")
        cards.append(
            '<article class="summary-box">'
            f'<div class="meta"><span class="badge">{_esc(p["category"])}</span>'
            f'<span>{_esc(p["published_at"])}</span><span>읽는 시간 {_esc(p["read_time"])}</span></div>'
            f'<h2 style="margin-top:6px;font-size:21px;"><a href="{href}">{_esc(p["title"])}</a></h2>'
            f'<p style="font-weight:500;">{_esc(p["summary"])}</p>'
            f'<p style="margin-bottom:10px;"><a href="{href}">자세히 보기 →</a></p>'
            '</article>'
        )
    content = (
        '<article class="content">'
        '<div class="meta"><span class="badge">캠핑카 가이드</span></div>'
        '<h1>캠핑카·차박 매거진</h1>'
        f'<p class="page-meta">전체 {len(posts)}편 · 스타리아·스타리아 EV·카니발·기아 PV5 캠핑카 개조와 차박 장비·유지비·인허가 실전 가이드</p>'
        + "".join(cards)
        + '</article>'
    )
    canonical = f"{SITE_URL}/magazine"
    json_ld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "캠핑카·차박 매거진 — " + BRAND_NAME,
        "url": canonical,
        "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": BRAND_NAME, "url": SITE_URL + "/"},
        "hasPart": [
            {
                "@type": "Article",
                "headline": p["title"],
                "url": f"{SITE_URL}/magazine/{p['slug'] or p['id']}",
                "datePublished": p.get("published_at"),
            }
            for p in posts
        ],
    }
    html_str = _render_static_page(
        "캠핑카·차박 매거진",
        "몬스터 캠핑 & 동행 카라반 매거진 전체 글 목록. 스타리아·스타리아 EV·카니발·기아 PV5 캠핑카 개조, 차박 장비·배터리·무시동 히터, 세금·인허가 실전 가이드.",
        canonical,
        content,
        json_ld,
    )
    return Response(html_str, mimetype="text/html; charset=utf-8")


@app.get("/magazine/<slug>")
def serve_magazine_post(slug):
    post = fetch_post_by_slug(slug)
    if not post:
        return Response(NOT_FOUND_TEMPLATE.substitute(), status=404, mimetype="text/html; charset=utf-8")
    dry_run = str(request.headers.get("X-Test-Track", "")).strip() == "1" or str(
        request.args.get("dry_run", "")
    ).strip().lower() in ("1", "true", "yes")
    if not dry_run and not is_bot_request():
        increment_daily_stat("magazine_views")
        increment_magazine_page_view(post.get("slug") or post.get("id") or slug)
    resp = Response(render_magazine_page(post), mimetype="text/html; charset=utf-8")
    if dry_run:
        resp.headers["X-Dry-Run"] = "1"
    return resp


@app.get("/hero-staria.png")
def serve_hero():
    return send_from_directory(BASE_DIR, "hero-staria.png")


@app.get("/robots.txt")
def serve_robots():
    return Response(
        "User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: https://monstercamping.kr/sitemap.xml\n",
        mimetype="text/plain",
    )


@app.get("/ads.txt")
def serve_ads_txt():
    with open(os.path.join(BASE_DIR, "ads.txt"), "r", encoding="utf-8") as f:
        content = f.read()
    return Response(content, mimetype="text/plain")


@app.get("/sitemap.xml")
def serve_sitemap():
    entries = [
        f"  <url><loc>{SITE_URL}/</loc><changefreq>daily</changefreq><priority>1.0</priority></url>",
        f"  <url><loc>{SITE_URL}/about</loc><changefreq>monthly</changefreq><priority>0.6</priority></url>",
        f"  <url><loc>{SITE_URL}/picks</loc><changefreq>weekly</changefreq><priority>0.5</priority></url>",
        f"  <url><loc>{SITE_URL}/privacy</loc><changefreq>monthly</changefreq><priority>0.3</priority></url>",
        f"  <url><loc>{SITE_URL}/magazine</loc><lastmod>2026-12-22</lastmod><changefreq>weekly</changefreq><priority>0.7</priority></url>",
    ]
    for p in fetch_posts():
        slug = p["slug"] or p["id"]
        loc = xml_escape(f"{SITE_URL}/magazine/{slug}")
        lastmod = f"<lastmod>{xml_escape(p['published_at'])}</lastmod>" if p.get("published_at") else ""
        entries.append(
            f"  <url><loc>{loc}</loc>{lastmod}<changefreq>weekly</changefreq><priority>0.8</priority></url>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>"
    )
    return Response(xml, mimetype="application/xml")


# ---------------------------------------------------------------------------
# Static trust pages required for Google AdSense review: /about and /privacy
# ---------------------------------------------------------------------------
STATIC_PAGE_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>$title | 몬스터 캠핑 &amp; 동행 카라반</title>
  <meta name="description" content="$description" />
  <link rel="canonical" href="$canonical" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="몬스터 캠핑 &amp; 동행 카라반" />
  <meta property="og:title" content="$title" />
  <meta property="og:description" content="$description" />
  <meta property="og:url" content="$canonical" />
  <meta property="og:image" content="$site_url/hero-staria.png" />
  <meta name="theme-color" content="#1B4D3E" />
  <meta name="google-adsense-account" content="ca-pub-7481071897730725">
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7481071897730725" crossorigin="anonymous"></script>
  <script type="application/ld+json">$json_ld</script>
  <style>
    :root {
      --bg: #F6F4EF;
      --panel: #FFFFFF;
      --panel-2: #EFECE5;
      --border: #DCD7CC;
      --text: #1F2422;
      --muted: #4B544F;
      --accent: #1B4D3E;
      --accent-ink: #FFFFFF;
    }
    * { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Pretendard, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', -apple-system, BlinkMacSystemFont, sans-serif;
      font-size: 18px;
      line-height: 1.85;
      -webkit-font-smoothing: antialiased;
      word-break: keep-all;
      overflow-wrap: anywhere;
    }
    a { color: inherit; }
    .wrap { max-width: 760px; margin: 0 auto; padding: 0 18px; }
    .topbar {
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(246, 244, 239, 0.96);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 10px 0;
    }
    .brand {
      font-size: 17px;
      font-weight: 800;
      color: var(--text);
      text-decoration: none;
      line-height: 1.25;
    }
    .home-pill {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 46px;
      padding: 0 16px;
      border-radius: 999px;
      background: var(--accent);
      color: var(--accent-ink);
      font-size: 16px;
      font-weight: 700;
      text-decoration: none;
      white-space: nowrap;
      flex-shrink: 0;
    }
    main { padding: 22px 0 40px; }
    .meta {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      font-size: 15px;
      color: var(--muted);
      margin-bottom: 10px;
    }
    .badge {
      display: inline-block;
      font-size: 14px;
      font-weight: 700;
      padding: 3px 10px;
      border-radius: 6px;
      background: rgba(27, 77, 62, 0.1);
      color: var(--accent);
      border: 1px solid rgba(27, 77, 62, 0.3);
    }
    h1 {
      font-size: clamp(26px, 5.4vw, 36px);
      line-height: 1.35;
      margin: 0 0 10px;
      letter-spacing: -0.01em;
    }
    h2 {
      font-size: 22px;
      line-height: 1.4;
      margin: 34px 0 10px;
      padding-left: 12px;
      border-left: 6px solid var(--accent);
      color: var(--text);
    }
    h3 { font-size: 19px; line-height: 1.45; margin: 22px 0 8px; color: var(--accent); }
    p { margin: 0 0 14px; font-size: 17px; }
    .content ul, .content ol { margin: 0 0 16px; padding-left: 22px; }
    .content li { margin-bottom: 8px; font-size: 17px; line-height: 1.75; }
    .content a { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
    .page-meta { font-size: 15px; color: var(--muted); margin: 0 0 20px; }
    .summary-box {
      background: var(--panel);
      border: 1px solid var(--border);
      border-left: 6px solid var(--accent);
      border-radius: 12px;
      padding: 18px 18px 6px;
      margin: 0 0 24px;
      box-shadow: 0 3px 12px rgba(20, 25, 22, 0.05);
    }
    .summary-box strong {
      display: block;
      font-size: 15px;
      color: var(--accent);
      margin-bottom: 6px;
      letter-spacing: 0.02em;
    }
    .summary-box p { font-weight: 600; }
    .page-table {
      width: 100%;
      border-collapse: collapse;
      margin: 0 0 18px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      overflow: hidden;
      font-size: 15.5px;
      line-height: 1.65;
    }
    .page-table th, .page-table td {
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      vertical-align: top;
    }
    .page-table thead th { background: var(--panel-2); }
    .page-table tbody th, .page-table tr th:first-child:not(:last-child) { background: var(--panel-2); font-weight: 700; }
    .page-table tr:last-child th, .page-table tr:last-child td { border-bottom: 0; }
    .page-table a { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
    .table-scroll { overflow-x: auto; margin: 0 0 18px; }
    .table-scroll .page-table { margin-bottom: 0; min-width: 520px; }
    .contact-box {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 20px 18px;
      margin-top: 30px;
    }
    .contact-box h2 { margin-top: 0; }
    .btn-primary, .btn-secondary {
      display: flex;
      align-items: center;
      justify-content: center;
      width: 100%;
      min-height: 54px;
      padding: 12px 18px;
      border-radius: 12px;
      font-size: 17px;
      font-weight: 800;
      text-align: center;
      text-decoration: none;
      margin: 6px 0 12px;
    }
    .btn-primary { background: var(--accent); color: var(--accent-ink); border: 1px solid var(--accent); }
    .btn-secondary { background: var(--panel-2); color: var(--text); border: 1px solid var(--border); }
    .phone-num {
      display: inline-block;
      padding: 1px 8px;
      border-radius: 6px;
      background: rgba(27, 77, 62, 0.1);
      color: var(--accent);
      font-weight: 800;
      user-select: all;
    }
    .small { font-size: 15px; color: var(--muted); line-height: 1.7; }
    .bottom-nav {
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-top: 30px;
    }
    footer {
      border-top: 1px solid var(--border);
      padding: 20px 0 34px;
      font-size: 14px;
      color: var(--muted);
      line-height: 1.7;
    }
    .footer-links { margin-bottom: 8px; }
    .footer-links a {
      color: var(--accent);
      font-weight: 700;
      text-decoration: underline;
      text-underline-offset: 3px;
    }
    .footer-links span { margin: 0 6px; color: #A39B89; }
    @media (min-width: 720px) {
      html, body { font-size: 19px; }
      p { font-size: 18px; }
      .content li { font-size: 18px; }
      h2 { font-size: 24px; }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="wrap topbar-inner">
      <a class="brand" href="/">몬스터 캠핑 &amp; 동행 카라반</a>
      <a class="home-pill" href="/">← 홈으로</a>
    </div>
  </header>
  <main class="wrap">
    $content
    <nav class="bottom-nav">
      <a class="btn-secondary" href="/">← 홈으로 돌아가기</a>
    </nav>
  </main>
  <footer>
    <div class="wrap">
      <div class="footer-links">
        <a href="/magazine">매거진</a><span aria-hidden="true">·</span><a href="/about">사이트 소개</a><span aria-hidden="true">·</span><a href="/privacy">개인정보처리방침</a>
      </div>
      몬스터 캠핑 &amp; 동행 카라반 · 김상길 대표 · 사업자등록번호 802-06-00368 · 경남 김해시 호계로 277 (대로변 현대오일뱅크 옆)
    </div>
  </footer>
</body>
</html>
""")


PRIVACY_PAGE_CONTENT = """<article class="content">
  <div class="meta"><span class="badge">사이트 안내</span></div>
  <h1>개인정보처리방침</h1>
  <p class="page-meta">시행일 및 최종 수정일: 2026년 12월 21일</p>

  <div class="summary-box">
    <strong>한눈에 보기</strong>
    <p>몬스터 캠핑 &amp; 동행 카라반은 견적·상담 문의와 원활한 상담을 위해 필요한 최소한의 개인정보만 수집하며, 수집한 목적 외에는 이용하지 않습니다. 상담을 위해 남겨 주신 정보는 상담 완료 후 1년간 보관하거나 삭제를 요청하시면 즉시 파기합니다.</p>
  </div>

  <h2>1. 사업자 정보</h2>
  <table class="page-table">
    <tbody>
      <tr><th>상호</th><td>몬스터 캠핑 &amp; 동행 카라반</td></tr>
      <tr><th>대표자</th><td>김상길</td></tr><tr><th>사업자등록번호</th><td>802-06-00368</td></tr>
      <tr><th>소재지</th><td>경남 김해시 호계로 277 (대로변 현대오일뱅크 옆)</td></tr>
      <tr><th>웹사이트</th><td><a href="https://monstercamping.kr">https://monstercamping.kr</a></td></tr>
      <tr><th>개인정보 상담 창구</th><td>전화 010-5151-3630 또는 사이트 문의방</td></tr>
    </tbody>
  </table>

  <h2>2. 수집하는 개인정보 항목 및 수집 방법</h2>
  <div class="table-scroll">
    <table class="page-table">
      <thead>
        <tr><th>구분</th><th>수집 항목</th><th>수집 방법</th></tr>
      </thead>
      <tbody>
        <tr><td>견적·상담 문의</td><td>성함(업체명), 연락처, 문의 분야(차종·용도·예산대), 문의 내용, 개인정보 수집·이용 동의 여부, 혜택 안내 수신 동의 여부</td><td>사이트 내 견적·상담 폼</td></tr>
        <tr><td>전화 상담</td><td>연락처, 대화 내용 등</td><td>전화 010-5151-3630</td></tr>
        <tr><td>고객 소통방</td><td>닉네임, 차종/주제, 작성 내용</td><td>사이트 내 고객 소통방 게시판</td></tr>
        <tr><td>자동 수집 정보</td><td>접속 일시, 방문 페이지, 이용 브라우저·기기 정보, IP 주소(서버 접속 기록), 쿠키·광고 식별자</td><td>웹사이트 접속 시 자동 생성</td></tr>
      </tbody>
    </table>
  </div>
  <p class="small">· 고객 소통방에 작성한 닉네임과 글은 다른 방문자에게 공개되므로, 연락처·주소 등 개인정보는 게시글에 남기지 말아 주세요.<br />· 만 14세 미만 아동의 개인정보는 수집하지 않으며, 만 14세 미만 아동은 견적·상담 폼을 이용할 수 없습니다.</p>

  <h2>3. 개인정보의 수집 및 이용 목적</h2>
  <ol>
    <li>견적·상담 문의에 대한 확인 및 회신, 맞춤 제작 상담, 방문 일정 조율</li>
    <li>구조변경·옵션·출고 절차 등 상담에 필요한 안내</li>
    <li>이용자가 선택 동의한 경우에 한해 행사·프로모션·추천 캠핑용품 등 혜택 정보 안내</li>
    <li>방문자 수·클릭 수 등 개인을 식별하지 않는 통계를 통한 사이트 운영 및 품질 개선</li>
    <li>관련 법령에 따른 의무 이행 및 분쟁 대응</li>
  </ol>

  <h2>4. 개인정보의 보유 기간 및 파기 절차·방법</h2>
  <p>수집·이용 목적이 달성되거나 이용자가 동의를 철회·삭제를 요청하면 해당 정보를 지체 없이 파기합니다.</p>
  <div class="table-scroll">
    <table class="page-table">
      <thead>
        <tr><th>항목</th><th>보유 기간</th></tr>
      </thead>
      <tbody>
        <tr><td>견적·상담 정보(성함, 연락처, 문의 내용 등)</td><td>상담 완료 후 1년, 또는 동의 철회·삭제 요청 시 즉시 파기</td></tr>
        <tr><td>혜택 안내(선택 동의) 정보</td><td>동의 철회 시까지 (수신 거부·철회 요청 시 즉시 파기)</td></tr>
        <tr><td>고객 소통방 게시글</td><td>이용자가 삭제를 요청하거나 운영상 삭제할 때까지</td></tr>
        <tr><td>계약·결제 등 관련 법령상 보관 기록</td><td>전자상거래 등에서의 소비자보호에 관한 법률 등 관련 법령이 정한 기간(예: 계약 또는 청약철회 등에 관한 기록 5년, 소비자 불만 또는 분쟁 처리에 관한 기록 3년)</td></tr>
      </tbody>
    </table>
  </div>
  <p>파기 방법: 전자적 파일 형태는 복구할 수 없는 방법으로 삭제하며, 종이 문서는 분쇄합니다.</p>

  <h2>5. 개인정보의 제3자 제공</h2>
  <p>사이트는 이용자의 개인정보를 제3자에게 제공하지 않습니다. 다만 다음 각 호의 경우는 예외입니다.</p>
  <ul>
    <li>이용자가 사전에 동의한 경우</li>
    <li>법령에 따라 정부기관·수사기관 등이 적법한 절차로 요구하는 경우</li>
    <li>이용자가 외부 쇼핑몰·제휴 서비스 링크를 눌러 이동하는 경우: 이동한 서비스에는 해당 사업자의 개인정보처리방침이 적용되며, 사이트는 이용자의 개인정보를 넘겨주지 않습니다.</li>
  </ul>

  <h2>6. 개인정보 처리 위탁 및 국외 이전</h2>
  <div class="table-scroll">
    <table class="page-table">
      <thead>
        <tr><th>수탁·이전받는 자</th><th>국가</th><th>목적</th><th>항목</th></tr>
      </thead>
      <tbody>
        <tr><td>Render Services, Inc.</td><td>미국</td><td>웹사이트 호스팅 및 서버 운영</td><td>접속 기록, 상담 내용·게시글 등 서비스 제공에 필요한 정보</td></tr>
        <tr><td>Google LLC (Google 스프레드시트·Apps Script)</td><td>미국</td><td>일별 방문·클릭 수 통계 보관</td><td>개인을 식별하지 않는 일별 집계값</td></tr>
        <tr><td>Google LLC (Google AdSense 등 광고)</td><td>미국</td><td>제3자 광고 게재(적용 시)</td><td>쿠키·광고 식별자, 접속 정보</td></tr>
      </tbody>
    </table>
  </div>
  <p class="small">이전 일시 및 방법: 서비스 이용 시점에 정보통신망을 통해 전송됩니다. 보유 기간: 해당 서비스 제공 기간 또는 위탁 계약 종료 시까지이며, 광고 쿠키의 보유 기간은 Google의 정책에 따릅니다.</p>

  <h2>7. 쿠키 및 광고(Google AdSense)에 관한 사항</h2>
  <ul>
    <li>사이트는 방문 통계와 광고 게재를 위해 쿠키(cookie)를 사용할 수 있습니다. 쿠키는 이용자의 브라우저에 저장되는 소량의 정보이며, 이용자는 브라우저 설정에서 쿠키 저장을 거부하거나 삭제할 수 있습니다. 다만 쿠키를 차단하면 사이트 이용에 일부 불편이 있을 수 있습니다.</li>
    <li>사이트는 Google AdSense 등 제3자 광고 서비스를 이용할 수 있습니다. 이 경우 Google을 포함한 제3자 광고 사업자는 쿠키를 사용하여 이용자가 본 사이트 또는 다른 웹사이트를 이전에 방문한 기록을 기반으로 광고를 게재합니다.</li>
    <li>Google의 광고 쿠키 사용에 대한 자세한 내용은 <a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener">https://policies.google.com/technologies/ads</a>에서 확인할 수 있습니다. 이용자는 <a href="https://adssettings.google.com" target="_blank" rel="noopener">Google 광고 설정</a>에서 개인 맞춤 광고를 해제할 수 있습니다.</li>
    <li>쿠팡 파트너스·토스쇼핑 등 제휴 링크를 눌러 이동한 외부 쇼핑몰의 쿠키 및 정보 수집은 해당 사업자의 정책을 따릅니다. 사이트는 클릭 수만 개인을 식별하지 않는 집계 값으로 저장합니다.</li>
  </ul>

  <h2>8. 이용자의 권리·행사 방법</h2>
  <p>이용자는 언제든지 자신의 개인정보에 대해 열람·정정·삭제·처리 정지 및 동의 철회를 요청할 수 있습니다. 전화 <strong>010-5151-3630</strong> 또는 사이트 문의방으로 요청하시면 본인 확인 후 지체 없이 처리합니다. 혜택 안내 수신에 동의하신 분은 언제든지 수신을 거부하거나 동의를 철회할 수 있으며, 철회 시 해당 정보는 더 이상 안내 발송에 이용되지 않고 파기합니다.</p>

  <h2>9. 개인정보의 안전성 확보 조치</h2>
  <ul>
    <li>관리적 조치: 고객 문의·연락처 관리는 대표자 전용 관리 화면에서만 확인하며, 개인정보를 취급하는 사람을 최소한으로 제한합니다.</li>
    <li>기술적 조치: 사이트 전체를 암호화 통신(HTTPS)으로 제공하며, 외부에 공개되는 게시판에는 연락처 등 개인정보를 남기지 않도록 안내합니다.</li>
    <li>물리적 조치: 개인정보가 저장된 기기와 문서는 관계자 외의 접근을 제한합니다.</li>
  </ul>

  <h2>10. 개인정보 보호책임자</h2>
  <table class="page-table">
    <tbody>
      <tr><th>성명</th><td>김상길 대표</td></tr>
      <tr><th>소속</th><td>몬스터 캠핑 &amp; 동행 카라반</td></tr>
      <tr><th>연락처</th><td>전화 010-5151-3630 또는 사이트 문의방</td></tr>
    </tbody>
  </table>
  <p>개인정보 처리에 관한 문의, 불만, 피해 구제 요청은 위 연락처로 보내 주시면 확인 후 답변드립니다.</p>

  <h2>11. 권익침해 구제 방법</h2>
  <ul>
    <li>개인정보 분쟁조정위원회: 1833-6972 (<a href="https://www.kopico.go.kr" target="_blank" rel="noopener">www.kopico.go.kr</a>)</li>
    <li>개인정보침해신고센터: 국번없이 118 (<a href="https://privacy.kisa.or.kr" target="_blank" rel="noopener">privacy.kisa.or.kr</a>)</li>
    <li>대검찰청 사이버수사과: 국번없이 1301 (<a href="https://www.spo.go.kr" target="_blank" rel="noopener">www.spo.go.kr</a>)</li>
    <li>경찰청 사이버수사국: 국번없이 182 (<a href="https://ecrm.police.go.kr" target="_blank" rel="noopener">ecrm.police.go.kr</a>)</li>
  </ul>

  <h2>12. 방침의 변경</h2>
  <p>이 개인정보처리방침은 시행일부터 적용됩니다. 내용이 변경될 경우 사이트 공지를 통해 안내하며, 중요한 변경이 있는 경우 시행일 최소 7일 전부터 알립니다.</p>
  <p class="small">공고일 및 시행일: 2026년 12월 21일</p>

  <div class="contact-box">
    <h2>개인정보 관련 문의</h2>
    <p>개인정보 열람·삭제·동의 철회 등은 전화 <span class="phone-num">010-5151-3630</span> 또는 사이트 문의방으로 보내 주세요.</p>
    <a class="btn-primary" href="tel:01051513630">전화 바로걸기 (010-5151-3630)</a>
    <p class="small">※ 사업 소개와 상담 안내는 <a href="/about">사이트 소개</a> 페이지에서 확인할 수 있습니다.</p>
  </div>
</article>"""


ABOUT_PAGE_CONTENT = """<article class="content">
  <div class="meta"><span class="badge">사이트 소개</span></div>
  <h1>몬스터 캠핑 &amp; 동행 카라반</h1>
  <p class="page-meta">구독자 5.8만 유튜브 <a href="https://www.youtube.com/@tv_82market" target="_blank" rel="noopener">@tv_82market</a> 직영 · 경남 김해 제작소</p>

  <div class="summary-box">
    <strong>한눈에 보기</strong>
    <p>몬스터 캠핑 &amp; 동행 카라반은 경남 김해시 호계로 277에서 스타리아·스타리아 EV·스타렉스·카니발·기아 PV5 캠핑카 맞춤 개조와 정박형 카라반·트레일러를 직접 제작하는 직영 제작소입니다. 유튜브 @tv_82market에 실제 출고 영상을 1,000편 이상 공개하며, 그 노하우를 그대로 사이트와 매거진에 정리해 올립니다.</p>
  </div>

  <h2>이런 곳입니다</h2>
  <ul>
    <li><strong>실제 출고 영상으로 확인합니다.</strong> 유튜브 채널 @tv_82market(구독자 5.8만)에 실제 고객 차량의 출고·개조 과정을 1,000편 이상 가감 없이 공개하고 있습니다. 사이트 홈에서도 차종·주제별로 영상을 모아 볼 수 있습니다.</li>
    <li><strong>중간 마진 없는 1:1 직영 제작.</strong> 상담부터 제작·출고까지 대표가 직접 챙기며, 차종·연식·용도에 맞춰 필요한 것만 제안합니다.</li>
    <li><strong>합법 구조변경 중심.</strong> 교통안전공단 기준에 맞춘 구조변경과 승용 전환을 안내하고, 스타리아 EV는 승용 구조변경 뒤 현대자동차 하이테크센터 예약으로 속도제한을 해제하는 절차까지 원스톱으로 안내합니다.</li>
    <li><strong>40~80대 차주분들을 위한 쉬운 안내.</strong> 어려운 용어 대신 실제 견적과 사례 중심으로 설명합니다.</li>
  </ul>

  <h2>무엇을 만드나요?</h2>
  <table class="page-table">
    <tbody>
      <tr><th>구분</th><td>내용</td></tr>
      <tr><th>캠핑카 개조</th><td>스타리아(승용·승합·밴), 스타리아 EV(승용·승합·밴), 스타렉스(승용·승합·밴), 카니발, 기아 PV5</td></tr>
      <tr><th>정박형 카라반·트레일러</th><td>세컨드하우스, 농막, 글램핑용 정박형 카라반과 오프로드 트레일러</td></tr>
      <tr><th>인허가·부지 상담</th><td>체류형 쉼터·농막 인허가와 부지 조건에 따른 설치 상담</td></tr>
      <tr><th>캠핑용품</th><td>차박·캠핑에 실제로 쓰는 용품 소개와 리뷰</td></tr>
    </tbody>
  </table>

  <h3>대표적인 작업</h3>
  <ul>
    <li>스타리아 EV 11인승 → 9인승·6인승 승용 구조변경 및 현대하이테크센터 속도제한 해제 안내</li>
    <li>V2L 킬스위치·파워뱅크 연동, 시동을 끈 상태에서 순정 TV·오디오 구동 세팅</li>
    <li>실내 평탄화, 1열 회전시트, 전동·통풍·열선 시트, 무시동 히터·에어컨</li>
  </ul>

  <h3>가격 안내 예시 (스타리아 EV)</h3>
  <p>스타리아 EV 세팅은 목적에 따라 <strong>110만 원</strong>(11인승→9인승 승용 구조변경 실속 세팅), <strong>319만 원</strong>(1열 회전 가성비 세팅), <strong>765만 원</strong>(승용 구조변경·속도제한 해제 포함 풀 세팅) 등으로 구성됩니다. 차종·연식·옵션과 시점에 따라 최종 견적은 달라지므로, 정확한 금액은 전화 상담으로 안내드립니다.</p>

  <h2>이 사이트에서 할 수 있는 것</h2>
  <ul>
    <li><strong>홈 · 차종별 영상</strong>: 스타리아·스타렉스·스타리아 EV·카니발·PV5·정박형 카라반·캠핑용품의 유튜브 영상 모음</li>
    <li><strong>매거진</strong>: 개조 기준, 세금·유지비, 겨울 캠핑 장비 등 실전 정보를 핵심 요약과 Q&amp;A로 정리한 자체 매거진</li>
    <li><strong>고객 소통방</strong>: 출고 후기와 구조변경 팁을 차주분들끼리 나누는 공간</li>
    <li><strong>견적·상담</strong>: 차종·용도·예산을 남기면 확인 후 전화로 직접 연락</li>
    <li><strong><a href="/picks">오늘의 추천템</a></strong>: 차박·캠핑에 쓸 만한 제휴 상품 모음 (쿠팡 파트너스·토스쇼핑 활동으로 일정액의 수수료를 받을 수 있습니다)</li>
  </ul>

  <h2>공식 채널</h2>
  <ul>
    <li>유튜브: <a href="https://www.youtube.com/@tv_82market" target="_blank" rel="noopener">@tv_82market</a> (구독자 5.8만)</li>
    <li>네이버 블로그: <a href="https://blog.naver.com/playb2" target="_blank" rel="noopener">blog.naver.com/playb2</a></li>
    <li>인스타그램: <a href="https://www.instagram.com/campingcar_caravan/" target="_blank" rel="noopener">@campingcar_caravan</a></li>
    <li>네이버 카페: <a href="https://cafe.naver.com/monstertrailer" target="_blank" rel="noopener">몬스터트레일러</a></li>
    <li>스마트스토어: <a href="https://smartstore.naver.com/toutvabien" target="_blank" rel="noopener">smartstore.naver.com/toutvabien</a></li>
  </ul>

  <h2>안내 사항</h2>
  <ul>
    <li>사이트와 매거진에 적힌 가격·옵션·절차는 작성 시점 기준이며, 차종·연식·시점에 따라 달라질 수 있습니다.</li>
    <li>스타리아 EV 승합의 속도제한은 승용 구조변경 등 합법 절차를 거친 뒤 현대자동차 하이테크센터 예약(080-600-6000)을 통해 해제해야 하며, 승합 상태에서의 임의 해제는 불법입니다.</li>
    <li>사이트에는 쿠팡 파트너스·토스쇼핑 등 제휴 링크와 Google AdSense 등 제3자 광고가 포함될 수 있으며, 이에 따른 일정액의 수수료를 받을 수 있습니다. 개인정보 처리에 관한 내용은 <a href="/privacy">개인정보처리방침</a>에서 확인해 주세요.</li>
  </ul>

  <div class="contact-box">
    <h2>오시는 길 · 전화 상담</h2>
    <p><strong>경남 김해시 호계로 277</strong> (대로변 현대오일뱅크 옆)</p>
    <p class="small">※ 내비게이션이 회사 뒤쪽으로 안내할 수 있으니, 꼭 대로변 현대오일뱅크 옆으로 들어와 주세요. 방문 상담·출고는 전화로 먼저 일정을 잡아 주시면 편하게 안내해 드립니다.</p>
    <p>전화 <a class="phone-num" href="tel:01051513630">010-5151-3630</a> 또는 사이트 문의방으로 차종과 원하시는 용도, 연락처를 남겨 주시면 확인 후 직접 연락드립니다.</p>
    <a class="btn-primary" href="tel:01051513630">전화 바로걸기 (010-5151-3630)</a>
    <a class="btn-secondary" href="https://map.naver.com/v5/search/%EA%B2%BD%EB%82%A8%20%EA%B9%80%ED%95%B4%EC%8B%9C%20%ED%98%B8%EA%B3%84%EB%A1%9C%20277" target="_blank" rel="noopener">네이버 지도로 보기</a>
  </div>
</article>"""


def _render_static_page(title, description, canonical, content, json_ld_data):
    return STATIC_PAGE_TEMPLATE.substitute(
        title=_esc(title),
        description=_esc(description),
        canonical=_esc(canonical),
        site_url=SITE_URL,
        json_ld=_json_ld(json_ld_data),
        content=content,
    )


def _build_about_json_ld(canonical):
    organization = {
        "@type": "AutoRepair",
        "@id": SITE_URL + "/#organization",
        "name": BRAND_NAME,
        "description": "스타리아, 스타리아 EV, 스타렉스, 카니발, 기아 PV5 캠핑카 맞춤 개조 및 정박형 카라반 직영 제작",
        "url": SITE_URL + "/",
        "image": f"{SITE_URL}/hero-staria.png",
        "founder": {"@type": "Person", "name": "김상길"},
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "호계로 277",
            "addressLocality": "김해시",
            "addressRegion": "경상남도",
            "addressCountry": "KR",
        },
        "sameAs": [
            "https://www.youtube.com/@tv_82market",
            "https://www.instagram.com/campingcar_caravan/",
            "https://smartstore.naver.com/toutvabien",
            "https://blog.naver.com/playb2",
            "https://cafe.naver.com/monstertrailer",
        ],
    }
    about_page = {
        "@type": "AboutPage",
        "@id": canonical + "#about",
        "name": "사이트 소개 — " + BRAND_NAME,
        "url": canonical,
        "inLanguage": "ko-KR",
        "mainEntity": organization,
    }
    return {"@context": "https://schema.org", "@graph": [about_page, organization]}


def _build_privacy_json_ld(canonical):
    return {
        "@context": "https://schema.org",
        "@type": "WebPage",
        "@id": canonical + "#webpage",
        "name": "개인정보처리방침 — " + BRAND_NAME,
        "url": canonical,
        "inLanguage": "ko-KR",
        "isPartOf": {"@type": "WebSite", "name": BRAND_NAME, "url": SITE_URL + "/"},
    }


@app.get("/about")
def serve_about():
    canonical = f"{SITE_URL}/about"
    html_str = _render_static_page(
        "사이트 소개",
        "몬스터 캠핑 & 동행 카라반 사이트 소개. 경남 김해 제작소에서 스타리아·스타리아 EV·스타렉스·카니발·기아 PV5 캠핑카 개조와 정박형 카라반을 직접 제작합니다. 전화 010-5151-3630 상담, 오시는 길 안내.",
        canonical,
        ABOUT_PAGE_CONTENT,
        _build_about_json_ld(canonical),
    )
    return Response(html_str, mimetype="text/html; charset=utf-8")


@app.get("/privacy")
def serve_privacy():
    canonical = f"{SITE_URL}/privacy"
    html_str = _render_static_page(
        "개인정보처리방침",
        "몬스터 캠핑 & 동행 카라반(monstercamping.kr) 개인정보처리방침. 상담 문의 개인정보 수집·이용, 보유 기간, 쿠키 및 Google AdSense 제3자 광고 안내.",
        canonical,
        PRIVACY_PAGE_CONTENT,
        _build_privacy_json_ld(canonical),
    )
    return Response(html_str, mimetype="text/html; charset=utf-8")


# ---------------------------------------------------------------------------
# 관리자 페이지 (/admin) — 비로그인 차단. ADMIN_PASSWORD 미설정 시 404 (전면 잠금).
# ---------------------------------------------------------------------------
ADMIN_PAGE_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="robots" content="noindex, nofollow" />
  <title>관리자 | 몬스터 캠핑 &amp; 동행 카라반</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; background: #F6F4EF; color: #1F2422; font-family: Pretendard, 'Noto Sans KR', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif; font-size: 16px; line-height: 1.6; }
    .wrap { max-width: 760px; margin: 0 auto; padding: 24px 16px 60px; }
    .top { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 16px; }
    h1 { font-size: 22px; margin: 0; }
    .card { background: #FFFFFF; border: 1px solid #DCD7CC; border-radius: 14px; padding: 16px; margin-bottom: 12px; }
    .meta { font-size: 13px; color: #4B544F; }
    .badge { display: inline-block; font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 6px; background: rgba(27,77,62,0.1); color: #1B4D3E; border: 1px solid rgba(27,77,62,0.3); margin-right: 4px; }
    .badge.consent { background: rgba(56,150,90,0.12); color: #1E6B3F; border-color: rgba(56,150,90,0.35); }
    .row { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
    .btn { display: inline-flex; align-items: center; justify-content: center; min-height: 40px; padding: 0 12px; border-radius: 10px; border: 1px solid #1B4D3E; background: #1B4D3E; color: #FFFFFF; font-size: 14px; font-weight: 700; text-decoration: none; cursor: pointer; }
    .btn.ghost { background: #FFFFFF; color: #1B4D3E; border-color: #DCD7CC; }
    .btn.done { background: #EFECE5; color: #1F2422; border-color: #DCD7CC; }
    input[type=password] { width: 100%; min-height: 48px; padding: 0 12px; border: 1px solid #DCD7CC; border-radius: 10px; font-size: 16px; margin-bottom: 10px; }
    .err { color: #B3261E; font-size: 14px; margin-bottom: 10px; }
    .note { font-size: 13px; color: #4B544F; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <h1>$heading</h1>
      $top_right
    </div>
    $content
  </div>
</body>
</html>
""")


ADMIN_LOGIN_CONTENT = """
    <div class="card">
      <p class="note" style="margin-top:0;">관리자 비밀번호를 입력해 주세요.</p>
      $error
      <form method="post" action="/admin/login">
        <input type="password" name="password" autocomplete="current-password" placeholder="관리자 비밀번호" required />
        <button class="btn" type="submit" style="width:100%;">로그인</button>
      </form>
    </div>
"""


def _admin_login_page(status=401, error=""):
    err_html = f'<div class="err">{_esc(error)}</div>' if error else ""
    body = ADMIN_PAGE_TEMPLATE.substitute(
        heading="관리자 로그인",
        top_right='<a class="btn ghost" href="/">홈으로</a>',
        content=Template(ADMIN_LOGIN_CONTENT).substitute(error=err_html),
    )
    return Response(body, status=status, mimetype="text/html; charset=utf-8")


def _render_admin_dashboard():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, phone, model, budget, people, message, privacy_consent, marketing_consent, lead_group, status, created_at FROM inquiries ORDER BY id DESC LIMIT 300"
        ).fetchall()
    inquiries = [dict(r) for r in rows]
    new_count = sum(1 for i in inquiries if i.get("status") != "상담완료")
    consent_count = sum(1 for i in inquiries if i.get("marketing_consent"))
    cards = []
    if not inquiries:
        cards.append('<div class="card"><p class="note" style="margin:0;">아직 접수된 상담 문의가 없습니다.</p></div>')
    for inq in inquiries:
        is_done = inq.get("status") == "상담완료"
        next_status = "신규" if is_done else "상담완료"
        consent_badge = (
            '<span class="badge consent">특가·추천 수신 동의</span>'
            if inq.get("marketing_consent")
            else '<span class="badge">마케팅 미동의</span>'
        )
        msg_html = f'<div style="margin:6px 0;white-space:pre-wrap;">{_esc(inq.get("message"))}</div>' if inq.get("message") else ""
        cards.append(
            '<div class="card">'
            '<div class="row">'
            f'<div><strong>{_esc(inq.get("name"))}</strong> · {_esc(inq.get("phone"))}</div>'
            f'<form method="post" action="/admin/inquiries/{int(inq["id"])}/status" style="margin:0;">'
            f'<input type="hidden" name="next" value="{next_status}" />'
            f'<button class="btn {"done" if is_done else ""}" type="submit" style="font-weight:700;">{_esc(inq.get("status"))}로 변경</button>'
            '</form></div>'
            f'<div class="meta">{_esc(inq.get("lead_group"))} · {_esc(inq.get("model"))} · {_esc(inq.get("people"))} · {_esc(inq.get("budget"))}</div>'
            f'{msg_html}'
            f'<div style="margin:6px 0;"><span class="badge">{_esc(inq.get("lead_group"))}</span>{consent_badge}</div>'
            f'<div class="meta">{_esc(inq.get("created_at"))}</div>'
            '</div>'
        )
    content = (
        '<div class="card" style="display:flex;gap:14px;flex-wrap:wrap;">'
        f'<strong>전체 {len(inquiries)}건</strong><span>신규 {new_count}건</span><span>특가 수신동의 {consent_count}명</span>'
        '</div>'
        + "".join(cards)
    )
    top_right = (
        '<form method="post" action="/admin/logout" style="margin:0;">'
        '<button class="btn ghost" type="submit">로그아웃</button></form>'
    )
    return ADMIN_PAGE_TEMPLATE.substitute(heading="대표님 관리실", top_right=top_right, content=content)


@app.after_request
def _no_store_admin_responses(resp):
    if request.path.startswith("/admin") or request.path.startswith("/api/admin"):
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp


@app.get("/admin")
def admin_page():
    if not ADMIN_PASSWORD:
        return Response(NOT_FOUND_TEMPLATE.substitute(), status=404, mimetype="text/html; charset=utf-8")
    if not _admin_authorized():
        return _admin_login_page(401)
    return Response(_render_admin_dashboard(), mimetype="text/html; charset=utf-8")


@app.post("/admin/login")
def admin_login():
    if not ADMIN_PASSWORD:
        return Response(NOT_FOUND_TEMPLATE.substitute(), status=404, mimetype="text/html; charset=utf-8")
    supplied = request.form.get("password", "")
    if supplied and hmac.compare_digest(supplied, ADMIN_PASSWORD):
        resp = redirect("/admin", code=302)
        resp.set_cookie(
            ADMIN_COOKIE_NAME,
            _admin_session_token(),
            max_age=ADMIN_SESSION_MAX_AGE,
            httponly=True,
            secure=True,
            samesite="Lax",
            path="/",
        )
        return resp
    time.sleep(0.3)
    return _admin_login_page(401, "비밀번호가 맞지 않습니다.")


@app.post("/admin/logout")
def admin_logout():
    resp = redirect("/", code=302)
    resp.delete_cookie(ADMIN_COOKIE_NAME, path="/")
    return resp


@app.post("/admin/inquiries/<int:inq_id>/status")
def admin_toggle_inquiry(inq_id):
    if not ADMIN_PASSWORD:
        return Response(NOT_FOUND_TEMPLATE.substitute(), status=404, mimetype="text/html; charset=utf-8")
    if not _admin_authorized():
        return _admin_login_page(401)
    next_status = request.form.get("next", "상담완료")
    if next_status not in ("신규", "상담완료"):
        next_status = "상담완료"
    with get_db() as conn:
        conn.execute("UPDATE inquiries SET status = ? WHERE id = ?", (next_status, inq_id))
    return redirect("/admin", code=302)


@app.route("/admin/<path:subpath>", methods=["GET", "POST"])
def admin_unknown_subpath(subpath):
    return Response(NOT_FOUND_TEMPLATE.substitute(), status=404, mimetype="text/html; charset=utf-8")
