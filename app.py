import json
import os
import sqlite3
from datetime import datetime
from flask import Flask, Response, jsonify, request, send_from_directory

app = Flask(__name__)
DB_PATH = os.path.join(os.environ.get("DATA_DIR", "."), "site.db")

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
                "a": "사이트 내 견적·상담 폼이나 카카오톡 ID(item119)로 차종과 원하시는 용도·연락처를 남겨 주시면 확인 후 직접 연락드립니다."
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


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                read_time TEXT NOT NULL,
                published_at TEXT NOT NULL,
                qa_json TEXT NOT NULL,
                cta_model TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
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
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for p in SEED_POSTS:
            exists = conn.execute("SELECT 1 FROM posts WHERE id = ?", (p["id"],)).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO posts (id, category, title, summary, read_time, published_at, qa_json, cta_model, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p["id"],
                        p["category"],
                        p["title"],
                        p["summary"],
                        p["read_time"],
                        p["published_at"],
                        json.dumps(p["qa_blocks"], ensure_ascii=False),
                        p["cta_model"],
                        now,
                    ),
                )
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


def fetch_posts():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, category, title, summary, read_time, published_at, qa_json, cta_model FROM posts ORDER BY published_at DESC, created_at DESC"
        ).fetchall()
    result = []
    for r in rows:
        result.append(
            {
                "id": r["id"],
                "category": r["category"],
                "title": r["title"],
                "summary": r["summary"],
                "read_time": r["read_time"],
                "published_at": r["published_at"],
                "qa_blocks": json.loads(r["qa_json"]),
                "cta_model": r["cta_model"],
            }
        )
    return result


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
            "kakao": "item119",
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
    role = request.headers.get("X-User-Role", "owner")
    if role != "owner":
        return jsonify(ok=False, error="대표님 전용 메뉴입니다."), 403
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
    role = request.headers.get("X-User-Role", "owner")
    if role != "owner":
        return jsonify(ok=False, error="대표님 전용 메뉴입니다."), 403
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, phone, model, budget, people, message, privacy_consent, marketing_consent, lead_group, status, created_at FROM inquiries ORDER BY id DESC"
        ).fetchall()
    return jsonify(ok=True, inquiries=[dict(r) for r in rows])


@app.post("/api/admin/inquiries/<int:inq_id>/status")
def toggle_inquiry_status(inq_id):
    role = request.headers.get("X-User-Role", "owner")
    if role != "owner":
        return jsonify(ok=False, error="대표님 전용 메뉴입니다."), 403
    data = request.get_json(silent=True) or {}
    status = data.get("status", "상담완료")
    with get_db() as conn:
        conn.execute("UPDATE inquiries SET status = ? WHERE id = ?", (status, inq_id))
    return jsonify(ok=True, id=inq_id, status=status)


@app.post("/api/posts")
def create_post():
    role = request.headers.get("X-User-Role", "owner")
    if role != "owner":
        return jsonify(ok=False, error="대표님 전용 메뉴입니다."), 403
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
            INSERT INTO posts (id, category, title, summary, read_time, published_at, qa_json, cta_model, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                slug,
                category,
                title,
                summary,
                "2분",
                today,
                json.dumps(qa_blocks, ensure_ascii=False),
                cta_model,
                now,
            ),
        )
    return jsonify(ok=True, id=slug, posts=fetch_posts())


BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@app.get("/")
def serve_home():
    with open(os.path.join(BASE_DIR, "index.html"), "r", encoding="utf-8") as f:
        html_str = f.read()
    initial = {
        "brand": {
            "name": "몬스터 캠핑 & 동행 카라반",
            "ceo": "김상길 대표",
            "kakao": "item119",
            "youtube_subs": "5.8만",
        },
        "posts": fetch_posts(),
        "community": fetch_community(),
    }
    inject = f"<script>window.initialData = {json.dumps(initial, ensure_ascii=False)};</script>\n"
    html_str = html_str.replace("  <script>\n    const state", inject + "  <script>\n    const state", 1)
    return Response(html_str, mimetype="text/html; charset=utf-8")


@app.get("/hero-staria.png")
def serve_hero():
    return send_from_directory(BASE_DIR, "hero-staria.png")


@app.get("/robots.txt")
def serve_robots():
    return Response("User-agent: *\nAllow: /\nSitemap: https://monstercamping.kr/sitemap.xml\n", mimetype="text/plain")


@app.get("/sitemap.xml")
def serve_sitemap():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://monstercamping.kr/</loc><changefreq>daily</changefreq><priority>1.0</priority></url>
</urlset>"""
    return Response(xml, mimetype="application/xml")
