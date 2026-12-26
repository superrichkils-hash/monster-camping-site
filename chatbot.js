/* monstercamping 상담봇 v9 (견적 KB + 중고카라반 + 쿠팡 파트너스 추천) */
(function(){
var css="\n\n.mcbot-fab{position:fixed;right:18px;bottom:18px;z-index:99998;background:#ffd21f;color:#111;border:0;border-radius:999px;padding:16px 20px;font-weight:800;cursor:pointer}\n.mcbot-panel{position:fixed;right:14px;bottom:82px;z-index:99999;width:min(410px,calc(100vw - 28px));height:min(680px,calc(100dvh - 96px));max-height:calc(100dvh - 96px);background:#fff;color:#17202a;border-radius:22px;overflow:hidden;display:none;flex-direction:column;box-shadow:0 24px 70px #000a}.mcbot-panel.open{display:flex}\n.mcbot-head{background:#17202a;color:#fff;padding:16px 18px}.mcbot-head span{display:block;color:#b9c4cd;font-size:13px;margin-top:3px}.mcbot-log{flex:1 1 auto;min-height:120px;overflow-y:auto;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;padding:16px;background:#f3f6f8}\n.mcbot-msg{max-width:88%;padding:11px 13px;border-radius:16px;margin:0 0 10px;line-height:1.55;font-size:15px;white-space:pre-line}.mcbot-bot{background:#fff;border:1px solid #dde5eb;border-bottom-left-radius:4px}.mcbot-me{background:#ffd21f;margin-left:auto;border-bottom-right-radius:4px;font-weight:700}\n.mcbot-quick{padding:10px 12px;background:#fff;display:flex;flex-wrap:wrap;gap:7px}.mcbot-quick button{border:1.5px solid #17202a;background:#fff;border-radius:999px;padding:8px 11px;font-weight:700;cursor:pointer}\n.mcbot-form{display:flex;flex:0 0 auto;gap:8px;padding:12px;background:#fff;border-top:1px solid #e3e9ee}.mcbot-form input{flex:1;min-width:0;border:1.5px solid #cbd5dd;border-radius:999px;padding:12px 14px;font-size:15px}.mcbot-form button{background:#ffd21f;border:0;border-radius:999px;padding:0 18px;font-weight:800;cursor:pointer}\n.mcbot-close{float:right;background:#fff;border:0;border-radius:999px;width:34px;height:34px;font-size:20px;font-weight:900;cursor:pointer}@media(max-width:640px){.mcbot-panel{left:0;right:auto;top:0;bottom:auto;width:100vw;height:100dvh;max-height:100dvh;border-radius:0}.mcbot-panel.kb-open .mcbot-quick,.mcbot-panel.kb-open .mcbot-actions,.mcbot-panel.kb-open .mcbot-note{display:none}.mcbot-panel.kb-open .mcbot-head{padding:10px 14px}.mcbot-panel.kb-open .mcbot-head span{display:none}.mcbot-form{padding-bottom:calc(12px + env(safe-area-inset-bottom))}.mcbot-log{min-height:0}.mcbot-quick{max-height:92px;overflow-y:auto}.mcbot-form input{font-size:16px}.mcbot-fab{bottom:calc(76px + env(safe-area-inset-bottom))}}.mcbot-note{font-size:12px;color:#71808c;padding:0 14px 12px;background:#fff;line-height:1.5}.mcbot-actions{display:flex;gap:7px;padding:0 12px 10px;background:#fff}.mcbot-actions a{flex:1;text-align:center;border:1.5px solid #17202a;color:#17202a;border-radius:999px;padding:9px;text-decoration:none;font-weight:800;font-size:14px}\n";
var st=document.createElement('style');st.textContent=css;document.head.appendChild(st);
var wrap=document.createElement('div');wrap.innerHTML="<button type=\"button\" class=\"mcbot-fab\" id=\"mcbot-fab\" aria-label=\"캠핑카 상담 열기\">💬 캠핑카 상담</button>\n<section class=\"mcbot-panel\" id=\"mcbot-panel\"><div class=\"mcbot-head\"><button type=\"button\" class=\"mcbot-close\" id=\"mcbot-close\" aria-label=\"상담 닫기\">×</button><b>캠핑카 제작 상담</b><span>견적 프로그램 옵션·가격 기준으로 답합니다</span></div>\n<div class=\"mcbot-log\" id=\"mcbot-log\"></div><div class=\"mcbot-quick\" id=\"mcbot-quick\"></div>\n<div class=\"mcbot-actions\"><a href=\"https://monstercamping.kr/estimate\">견적 계산기</a><a href=\"tel:01051513630\">📞 010-5151-3630</a><a href=\"https://monstercamping.kr/?tab=quote\">문의방</a></div>\n<form class=\"mcbot-form\" id=\"mcbot-form\"><input id=\"mcbot-q\" placeholder=\"예: 전동 팝업이랑 배터리 600Ah 얼마예요?\" autocomplete=\"off\"><button type=\"submit\" id=\"mcbot-send\">전송</button></form>\n<div class=\"mcbot-note\">금액은 부가세 별도 예상 견적입니다. 최종 견적은 차량 상태·연식 확인 후 전화 상담으로 확정합니다.</div></section>";document.body.appendChild(wrap);

const KB={
  "source": "monstercamping /estimate estimate.html",
  "vat": "별도 기준, 포함은 x1.1",
  "phone": "010-5151-3630",
  "items": [
    {
      "key": "seat:shinsang",
      "group": "seat",
      "name": "신상 멀티시트 (수동 · 2인승 전용)",
      "price": 3300000,
      "qtyMax": 1,
      "aliases": [
        "신상 멀티시트",
        "신상시트"
      ]
    },
    {
      "key": "seat:mkg",
      "group": "seat",
      "name": "MKG 멀티시트 (수동)",
      "price": 3500000,
      "qtyMax": 1,
      "aliases": [
        "mkg",
        "엠케이지"
      ]
    },
    {
      "key": "seat:cheonseong2",
      "group": "seat",
      "name": "천성 전동 시트 (2인승 · 안마·통풍·열선)",
      "price": 4500000,
      "qtyMax": 1,
      "aliases": [
        "천성 전동 2인",
        "천성 2인"
      ]
    },
    {
      "key": "seat:cheonseong3",
      "group": "seat",
      "name": "천성 전동 시트 (3인승 · 안마·통풍·열선)",
      "price": 4800000,
      "qtyMax": 1,
      "aliases": [
        "천성 전동 3인",
        "천성 3인"
      ]
    },
    {
      "key": "seat:stech",
      "group": "seat",
      "name": "S테크 전동 시트 (최고급)",
      "price": 6500000,
      "qtyMax": 1,
      "aliases": [
        "s테크",
        "에스테크",
        "stech"
      ]
    },
    {
      "key": "structural_only",
      "group": "structural_only",
      "name": "구조변경 비용 (캠핑카 / 승용 공통 · 시트 교체 없음)",
      "price": 500000,
      "qtyMax": 1,
      "aliases": [
        "구조변경만",
        "구조 변경만"
      ]
    },
    {
      "key": "seat_remove2",
      "group": "seat_remove2",
      "name": "2열 시트 제거 · 에어백 경고등 센서 해제 (2열 시트 제거 시)",
      "price": 150000,
      "qtyMax": 1,
      "aliases": [
        "2열 시트 제거",
        "에어백 센서",
        "센서 해제"
      ]
    },
    {
      "key": "seat_assist_indep",
      "group": "seat_assist_indep",
      "name": "1열 조수석 독립 시트 교체 (시트값 포함 · 조수석 2인 시트 → 독립 시트)",
      "price": 1200000,
      "qtyMax": 1,
      "aliases": [
        "조수석 독립",
        "독립 시트 교체"
      ]
    },
    {
      "key": "seat_rotate2",
      "group": "seat_rotate2",
      "name": "시트 회전 (2인 시트 · 1열 2인 또는 2열 2인)",
      "price": 900000,
      "qtyMax": 1,
      "aliases": [
        "2인 시트 회전",
        "시트 회전 2인"
      ]
    },
    {
      "key": "seat_rotate1",
      "group": "seat_rotate1",
      "name": "시트 회전 (독립 시트 · 1인 독립 시트)",
      "price": 600000,
      "qtyMax": 1,
      "aliases": [
        "독립 시트 회전",
        "1인 시트 회전"
      ]
    },
    {
      "key": "seat_leather",
      "group": "seat_leather",
      "name": "리무진 가죽 시트 (독립 시트 기준 한쪽당)",
      "price": 500000,
      "qtyMax": 4,
      "aliases": [
        "리무진 가죽",
        "가죽 시트"
      ]
    },
    {
      "key": "floor:yacht_basic",
      "group": "floor",
      "name": "요트 바닥 마감 (기본 · 순정 매트 유지 + 장판)",
      "price": 700000,
      "qtyMax": 1,
      "aliases": [
        "요트 바닥 기본",
        "요트바닥 기본"
      ]
    },
    {
      "key": "floor:yacht_full",
      "group": "floor",
      "name": "요트 바닥 풀시공 (순정 제거 + 방음·방진·합판 + 장판)",
      "price": 1500000,
      "qtyMax": 1,
      "aliases": [
        "요트 바닥 풀",
        "바닥 풀시공",
        "풀시공"
      ]
    },
    {
      "key": "floor:alu_panel",
      "group": "floor",
      "name": "알루미늄 복합패널 (대리석 바닥 · 순정 매트 유지 + 2열 스커프 교체 포함)",
      "price": 1700000,
      "qtyMax": 1,
      "aliases": [
        "알루미늄 복합패널",
        "대리석 바닥",
        "복합패널"
      ]
    },
    {
      "key": "embo_partial",
      "group": "embo_partial",
      "name": "천정~트렁크 엠보 시공 (부분 시공)",
      "price": 900000,
      "qtyMax": 1,
      "aliases": [
        "천정 엠보",
        "트렁크 엠보",
        "부분 엠보"
      ]
    },
    {
      "key": "front_panel:full",
      "group": "front_panel",
      "name": "전면장 (풀 사이즈 · 냉장고·전자레인지·수전 포함)",
      "price": 2500000,
      "qtyMax": 1,
      "aliases": [
        "전면장 풀",
        "풀 사이즈 전면장"
      ]
    },
    {
      "key": "front_panel:simple",
      "group": "front_panel",
      "name": "전면장 (단순 수납형 · 전자제품 없음 · 매트 포함)",
      "price": 700000,
      "qtyMax": 1,
      "aliases": [
        "전면장 단순",
        "수납형 전면장"
      ]
    },
    {
      "key": "driver_side_panel",
      "group": "driver_side_panel",
      "name": "운전석 측장",
      "price": 150000,
      "qtyMax": 1,
      "aliases": [
        "운전석 측장",
        "측장"
      ]
    },
    {
      "key": "side_parts:wood",
      "group": "side_parts",
      "name": "사이드 확장 파츠 (나무 · 매트 포함)",
      "price": 700000,
      "qtyMax": 1,
      "aliases": [
        "나무 사이드",
        "사이드 나무"
      ]
    },
    {
      "key": "side_parts:steel",
      "group": "side_parts",
      "name": "사이드 확장 파츠 (올 철제 · 매트 포함)",
      "price": 1200000,
      "qtyMax": 1,
      "aliases": [
        "올 철제",
        "철제 사이드",
        "사이드 철제"
      ]
    },
    {
      "key": "side_sink:sink",
      "group": "side_sink",
      "name": "사이드 싱크 수전 (물통 포함)",
      "price": 1800000,
      "qtyMax": 1,
      "aliases": [
        "사이드 싱크",
        "싱크 수전"
      ]
    },
    {
      "key": "side_sink:sink_table",
      "group": "side_sink",
      "name": "사이드 싱크 수전 + 매립 테이블 (테이블 포함)",
      "price": 2200000,
      "qtyMax": 1,
      "aliases": [
        "매립 테이블",
        "싱크 테이블"
      ]
    },
    {
      "key": "furni2f",
      "group": "furni2f",
      "name": "3열 측면 가구 2층 (추가 상부 가구)",
      "price": 800000,
      "qtyMax": 1,
      "aliases": [
        "3열 측면 가구",
        "측면 가구 2층",
        "상부 가구"
      ]
    },
    {
      "key": "console_base",
      "group": "console_base",
      "name": "1열 콘솔 슬라이딩 냉장고 받침대 (받침대만 · 냉장고 별도)",
      "price": 770000,
      "qtyMax": 1,
      "aliases": [
        "콘솔 냉장고 받침대",
        "냉장고 받침대"
      ]
    },
    {
      "key": "micro_bracket",
      "group": "micro_bracket",
      "name": "1열 전자레인지 추가·브라켓 (브라켓 포함)",
      "price": 400000,
      "qtyMax": 1,
      "aliases": [
        "전자레인지 브라켓",
        "전자레인지 추가"
      ]
    },
    {
      "key": "curtain1",
      "group": "curtain1",
      "name": "프라이버시 커튼 (1열 · 정빈산업 고급 원단 베이지/블랙)",
      "price": 250000,
      "qtyMax": 1,
      "aliases": [
        "1열 커튼",
        "커튼 1열"
      ]
    },
    {
      "key": "curtain23",
      "group": "curtain23",
      "name": "프라이버시 커튼 (2열·3열·트렁크 · 정빈산업 고급 원단 베이지/블랙)",
      "price": 750000,
      "qtyMax": 1,
      "aliases": [
        "2열 커튼",
        "3열 커튼",
        "트렁크 커튼"
      ]
    },
    {
      "key": "trunk_net",
      "group": "trunk_net",
      "name": "트렁크 모기장 + 우레탄 창 (세트)",
      "price": 230000,
      "qtyMax": 1,
      "aliases": [
        "트렁크 모기장",
        "우레탄 창"
      ]
    },
    {
      "key": "door_mesh",
      "group": "door_mesh",
      "name": "슬라이딩 도어 고급 방충망 (한쪽당)",
      "price": 600000,
      "qtyMax": 2,
      "aliases": [
        "고급 방충망",
        "도어 방충망"
      ]
    },
    {
      "key": "door_zip",
      "group": "door_zip",
      "name": "슬라이딩 도어 지퍼형 모기장 (한쪽당)",
      "price": 180000,
      "qtyMax": 2,
      "aliases": [
        "지퍼형 모기장",
        "지퍼 모기장"
      ]
    },
    {
      "key": "camper_vent",
      "group": "camper_vent",
      "name": "캠퍼 벤트 (2열 쪽창 · 양쪽 + 팬 1개 + 가방 1개)",
      "price": 300000,
      "qtyMax": 1,
      "aliases": [
        "캠퍼 벤트",
        "캠퍼벤트"
      ]
    },
    {
      "key": "window_bag",
      "group": "window_bag",
      "name": "윈도우 백 (3열 창 수납 가방 · 운전석/조수석 각)",
      "price": 340000,
      "qtyMax": 2,
      "aliases": [
        "윈도우 백",
        "윈도우백"
      ]
    },
    {
      "key": "trunk_bag",
      "group": "trunk_bag",
      "name": "트렁크 백 (하부 수납 가방 · 2개 1세트)",
      "price": 550000,
      "qtyMax": 1,
      "aliases": [
        "트렁크 백",
        "트렁크백"
      ]
    },
    {
      "key": "popup:manual",
      "group": "popup",
      "name": "4주 팝업 (수동)",
      "price": 7700000,
      "qtyMax": 1,
      "aliases": [
        "수동 팝업",
        "팝업 수동"
      ]
    },
    {
      "key": "popup:auto",
      "group": "popup",
      "name": "4주 팝업 (전동)",
      "price": 9900000,
      "qtyMax": 1,
      "aliases": [
        "전동 팝업",
        "팝업 전동"
      ]
    },
    {
      "key": "step",
      "group": "step",
      "name": "고정식 스텝 발판 (디젤·가솔린·LPG)",
      "price": 400000,
      "qtyMax": 1,
      "aliases": [
        "스텝 발판",
        "고정식 스텝",
        "발판"
      ]
    },
    {
      "key": "ev_full",
      "group": "ev_full",
      "name": "EV 풀 전기 작업 (SMPS 포함 · 220V→12V 변환 50A 포함 · 천정등·전후방 콘센트 풀 시공)",
      "price": 1000000,
      "qtyMax": 1,
      "aliases": [
        "ev 풀 전기",
        "전기차 풀 전기",
        "풀 전기 작업"
      ]
    },
    {
      "key": "battery:b600",
      "group": "battery",
      "name": "인산철 배터리 600Ah (에어컨용 기준)",
      "price": 4200000,
      "qtyMax": 1,
      "aliases": [
        "배터리 600",
        "600ah"
      ]
    },
    {
      "key": "battery:b300",
      "group": "battery",
      "name": "인산철 배터리 300Ah",
      "price": 2100000,
      "qtyMax": 1,
      "aliases": [
        "배터리 300",
        "300ah"
      ]
    },
    {
      "key": "battery:b200",
      "group": "battery",
      "name": "인산철 배터리 200Ah (소용량 · 포장·부피 기본비 반영)",
      "price": 1900000,
      "qtyMax": 1,
      "aliases": [
        "배터리 200",
        "200ah"
      ]
    },
    {
      "key": "battery:custom",
      "group": "battery",
      "name": "인산철 배터리 (기타 용량 · 셀 선택)",
      "price": 0,
      "qtyMax": 1,
      "aliases": [
        "기타 용량 배터리"
      ]
    },
    {
      "key": "inverter:inv3",
      "group": "inverter",
      "name": "인버터 (220V · 내연기관 · 3kW)",
      "price": 600000,
      "qtyMax": 1,
      "aliases": [
        "인버터 3kw",
        "3kw 인버터"
      ]
    },
    {
      "key": "inverter:inv2",
      "group": "inverter",
      "name": "인버터 (220V · 내연기관 · 2kW)",
      "price": 500000,
      "qtyMax": 1,
      "aliases": [
        "인버터 2kw",
        "2kw 인버터"
      ]
    },
    {
      "key": "main_panel",
      "group": "main_panel",
      "name": "메인 컨트롤 패널 (적산계·등 제어)",
      "price": 300000,
      "qtyMax": 1,
      "aliases": [
        "메인 컨트롤 패널",
        "컨트롤 패널"
      ]
    },
    {
      "key": "shore_charger",
      "group": "shore_charger",
      "name": "한전 충전기 (30A)",
      "price": 350000,
      "qtyMax": 1,
      "aliases": [
        "한전 충전기"
      ]
    },
    {
      "key": "drive_charger",
      "group": "drive_charger",
      "name": "주행 충전기 (60A)",
      "price": 600000,
      "qtyMax": 1,
      "aliases": [
        "주행 충전기"
      ]
    },
    {
      "key": "alt_booster",
      "group": "alt_booster",
      "name": "알터 부스터 (고속 주행충전 · 시간당 약 100A)",
      "price": 1500000,
      "qtyMax": 1,
      "aliases": [
        "알터 부스터",
        "알터부스터"
      ]
    },
    {
      "key": "battery_floor_box",
      "group": "battery_floor_box",
      "name": "바닥 배터리함 시공 (시트 타입 타공 수납)",
      "price": 700000,
      "qtyMax": 1,
      "aliases": [
        "바닥 배터리함",
        "배터리함"
      ]
    },
    {
      "key": "solar:hard",
      "group": "solar",
      "name": "태양광 하드 타입 (500W)",
      "price": 1300000,
      "qtyMax": 1,
      "aliases": [
        "태양광 하드",
        "하드 태양광",
        "500w"
      ]
    },
    {
      "key": "solar:flex",
      "group": "solar",
      "name": "태양광 플렉시블 타입 (최대 440W · 기계 세차 가능)",
      "price": 1500000,
      "qtyMax": 1,
      "aliases": [
        "태양광 플렉시블",
        "플렉시블 태양광",
        "440w"
      ]
    },
    {
      "key": "lamp_round",
      "group": "lamp_round",
      "name": "실내 원형등 (1개당)",
      "price": 50000,
      "qtyMax": 10,
      "aliases": [
        "원형등"
      ]
    },
    {
      "key": "lamp_square",
      "group": "lamp_square",
      "name": "실내 사각등 (1개당)",
      "price": 150000,
      "qtyMax": 10,
      "aliases": [
        "사각등"
      ]
    },
    {
      "key": "ac:wall",
      "group": "ac",
      "name": "벽걸이 무시동 에어컨 (마감재 포함)",
      "price": 1900000,
      "qtyMax": 1,
      "aliases": [
        "벽걸이 에어컨",
        "벽걸이 무시동"
      ]
    },
    {
      "key": "ac:oem",
      "group": "ac",
      "name": "순정형 무시동 에어컨 (차량 순정 토출구 연결)",
      "price": 2400000,
      "qtyMax": 1,
      "aliases": [
        "순정형 에어컨",
        "순정 에어컨"
      ]
    },
    {
      "key": "heater:md",
      "group": "heater",
      "name": "무시동 히터 (디젤 · 중국산 MD용)",
      "price": 900000,
      "qtyMax": 1,
      "aliases": [
        "중국산 히터",
        "md 히터",
        "중국산 md"
      ]
    },
    {
      "key": "heater:webasto",
      "group": "heater",
      "name": "무시동 히터 (디젤 · 독일 베바스토)",
      "price": 1500000,
      "qtyMax": 1,
      "aliases": [
        "디젤 베바스토",
        "베바스토 히터"
      ]
    },
    {
      "key": "heater:webasto_g",
      "group": "heater",
      "name": "무시동 히터 (가솔린 · 독일 베바스토)",
      "price": 1800000,
      "qtyMax": 1,
      "aliases": [
        "가솔린 베바스토",
        "가솔린 히터"
      ]
    },
    {
      "key": "heater:lpg220",
      "group": "heater",
      "name": "무시동 히터 (LPG · 히터 본체 · 기름통 · 센서 포함)",
      "price": 2200000,
      "qtyMax": 1,
      "aliases": [
        "lpg 히터",
        "엘피지 히터"
      ]
    },
    {
      "key": "tv",
      "group": "tv",
      "name": "스마트 TV (27인치 · 삼성/LG · 브라켓 포함)",
      "price": 900000,
      "qtyMax": 1,
      "aliases": [
        "스마트 tv",
        "스마트티비",
        "27인치 tv",
        "티비"
      ]
    },
    {
      "key": "fridge:coolrun45",
      "group": "fridge",
      "name": "쿨원 냉장고 45L (쇼바 포함)",
      "price": 429000,
      "qtyMax": 1,
      "aliases": [
        "쿨원 45",
        "냉장고 45"
      ]
    },
    {
      "key": "fridge:coolrun55",
      "group": "fridge",
      "name": "쿨원 냉장고 55L (쇼바 포함)",
      "price": 479000,
      "qtyMax": 1,
      "aliases": [
        "쿨원 55",
        "냉장고 55"
      ]
    },
    {
      "key": "fridge:door3",
      "group": "fridge",
      "name": "3도어 고급형 냉장고 45L (쇼바 포함)",
      "price": 780000,
      "qtyMax": 1,
      "aliases": [
        "3도어 냉장고",
        "고급형 냉장고"
      ]
    },
    {
      "key": "rail_normal:one",
      "group": "rail_normal",
      "name": "일반 타프 레일 (한쪽)",
      "price": 300000,
      "qtyMax": 1,
      "aliases": [
        "일반 타프 레일 한쪽",
        "일반 레일 한쪽"
      ]
    },
    {
      "key": "rail_normal:both",
      "group": "rail_normal",
      "name": "일반 타프 레일 (양쪽)",
      "price": 600000,
      "qtyMax": 1,
      "aliases": [
        "일반 타프 레일 양쪽",
        "일반 레일 양쪽"
      ]
    },
    {
      "key": "rail_led:one",
      "group": "rail_led",
      "name": "LED 타프 레일 (한쪽)",
      "price": 400000,
      "qtyMax": 1,
      "aliases": [
        "led 타프 레일 한쪽",
        "led 레일 한쪽"
      ]
    },
    {
      "key": "rail_led:both",
      "group": "rail_led",
      "name": "LED 타프 레일 (양쪽)",
      "price": 800000,
      "qtyMax": 1,
      "aliases": [
        "led 타프 레일 양쪽",
        "led 레일 양쪽"
      ]
    },
    {
      "key": "tarp",
      "group": "tarp",
      "name": "타프",
      "price": 440000,
      "qtyMax": 1,
      "aliases": [
        "타프"
      ]
    },
    {
      "key": "roomtent",
      "group": "roomtent",
      "name": "룸텐트 (4면)",
      "price": 440000,
      "qtyMax": 1,
      "aliases": [
        "룸텐트 4면",
        "룸텐트"
      ]
    },
    {
      "key": "poles",
      "group": "poles",
      "name": "폴대",
      "price": 64000,
      "qtyMax": 1,
      "aliases": [
        "폴대"
      ]
    },
    {
      "key": "mesh_roomtent",
      "group": "mesh_roomtent",
      "name": "모기장식 4면 룸텐트",
      "price": 380000,
      "qtyMax": 1,
      "aliases": [
        "모기장식 룸텐트",
        "모기장 룸텐트"
      ]
    }
  ],
  "rules": [
    "시트 선택 시 레일 50만+구조변경 50만+안전벨트 경고등 10만 자동 포함, 실내 문 열림 스위치·트렁크 손잡이 서비스",
    "구조변경만 50만, 시트 선택 시 중복 계산 안 함",
    "2열 시트 제거 시 에어백 센서 해제 15만",
    "3밴 엠보 200만, 5밴 엠보 190만 자동 필수, 승합 불필요",
    "MKG 멀티시트와 올 철제 사이드 파츠 불가",
    "EV는 인산철 배터리·인버터·알터 부스터·무시동 히터 제외, EV 풀 전기 100만, 스텝 45만(내연 40만)",
    "히터 디젤 MD 90만/베바스토 150만, 가솔린 베바스토 180만, LPG 220만",
    "배터리 기타 용량 120/200/240/300/360/400/460/600Ah, 1Ah=7,000원",
    "타프 레일 양쪽 10만 할인, 레일+타프+룸텐트+폴대 풀세트 10만 할인 중복 없음"
  ]
};
const log=document.getElementById('mcbot-log'),quick=document.getElementById('mcbot-quick');
const man=w=>{let v=w/10000;return (Number.isInteger(v)?v.toLocaleString():v.toFixed(2).replace(/0+$/,'').replace(/\.$/,'').replace(/\B(?=(\d{3})+(?!\d))/g,','))+'만 원'};
const won=w=>Math.round(w).toLocaleString()+'원';
function add(t,c){let d=document.createElement('div');d.className='mcbot-msg mcbot-'+c;d.textContent=t;log.appendChild(d);log.scrollTop=log.scrollHeight}
function norm(s){return s.toLowerCase().replace(/\s+/g,'')}
function findItems(q){
 let n=norm(q),hits=[];
 KB.items.forEach(it=>{let best=0;it.aliases.forEach(a=>{if(n.includes(norm(a)))best=Math.max(best,a.length)});if(best)hits.push({it,best})});
 hits.sort((a,b)=>b.best-a.best);
 // remove generic tarp if specific rail/fullset context handled, keep tarp only if standalone or fullset words
 let out=[],groups={};
 hits.forEach(h=>{
   if(h.it.key==='tarp'&&hits.some(x=>x.it.key.startsWith('rail_'))&&!/타프랑|타프와|타프,|타프\+|풀세트/.test(q))return;
   if(h.it.key==='roomtent'&&hits.some(x=>x.it.key==='mesh_roomtent'))return;
   if(h.it.key==='side_sink:sink'&&hits.some(x=>x.it.key==='side_sink:sink_table'))return;
   if(groups[h.it.group]&&h.it.group.includes(':')===false&&['seat','floor','front_panel','side_parts','side_sink','popup','battery','inverter','solar','ac','heater','fridge','rail_normal','rail_led'].includes(h.it.group))return;
   groups[h.it.group]=1;out.push(h.it)});
 return out}
function qtyFor(q,it){
 if(it.qtyMax<=1)return 1;let m=q.match(/(\d+)\s*(개|쪽|한쪽|세트)/);if(!m)return 1;return Math.min(it.qtyMax,Math.max(1,+m[1]))}
function generic(q){
 let n=norm(q),lines=[];
 const has=s=>n.includes(norm(s));
 const list=(title,keys)=>{lines.push(title);keys.forEach(k=>{let it=KB.items.find(x=>x.key===k);if(it)lines.push('- '+it.name+': '+man(it.price))})};
 if(has('팝업')&&!has('수동')&&!has('전동'))list('4주 팝업 가격입니다.',['popup:manual','popup:auto']);
 else if((has('시트')&&!/(신상|mkg|천성|s테크|회전|가죽|독립|제거)/i.test(q)))list('멀티시트 가격입니다. 시트 선택 시 레일 50만 원+구조변경 50만 원+안전벨트 경고등 처리 10만 원이 자동 포함됩니다.',['seat:shinsang','seat:mkg','seat:cheonseong2','seat:cheonseong3','seat:stech']);
 else if(has('구조변경')&&!has('구조변경만'))lines.push('구조변경 비용은 50만 원입니다.\n시트를 교체하면 구조변경 50만 원이 자동 포함돼 중복 계산하지 않습니다. 시트 교체 없이 구조변경만 해도 50만 원입니다.');
 else if(has('배터리')&&!/\d+\s*ah/i.test(q))list('인산철 배터리 가격입니다. 기타 용량은 1Ah당 7,000원(120/200/240/300/360/400/460/600Ah)입니다.',['battery:b200','battery:b300','battery:b600']);
 else if(has('히터')&&!/(중국산|베바스토|lpg|가솔린|디젤)/i.test(q))lines.push('무시동 히터는 연료에 따라 다릅니다.\n- 디젤 중국산 MD: 90만 원\n- 디젤 독일 베바스토: 150만 원\n- 가솔린 독일 베바스토: 180만 원\n- LPG(본체·기름통·센서 포함): 220만 원\nEV는 무시동 히터가 제외됩니다.');
 else if(has('에어컨')&&!has('벽걸이')&&!has('순정'))list('무시동 에어컨 가격입니다.',['ac:wall','ac:oem']);
 else if(has('바닥')&&!/(요트|풀시공|대리석|복합패널)/.test(q))list('바닥 마감 가격입니다.',['floor:yacht_basic','floor:yacht_full','floor:alu_panel']);
 else if(has('전면장')&&!has('풀')&&!has('단순')&&!has('수납'))list('전면장 가격입니다.',['front_panel:simple','front_panel:full']);
 else if(has('타프')&&!has('레일')&&!has('룸텐트')&&!has('폴대'))lines.push('타프 44만 원, 룸텐트(4면) 44만 원, 폴대 6.4만 원입니다.\n일반 레일 한쪽 30만 원까지 풀세트로 하면 124.4만 원에서 10만 원 할인돼 114.4만 원입니다.');
 else if(has('냉장고')&&!/(45|55|3도어|받침대)/.test(q))list('냉장고 가격입니다.',['fridge:coolrun45','fridge:coolrun55','fridge:door3']);
 else if(has('태양광')&&!has('하드')&&!has('플렉시블'))list('태양광 가격입니다.',['solar:hard','solar:flex']);
 else if(has('커튼')&&!has('1열')&&!has('2열')&&!has('3열'))list('프라이버시 커튼 가격입니다.',['curtain1','curtain23']);
 if(lines.length)return lines.join('\n')+'\n부가세 별도입니다.';
 return null}
function answer(q){
 let g=generic(q);if(g)return g;
 let items=findItems(q),n=norm(q),warn=[],lines=[],total=0;
 let ev=/\bev\b|전기차|스타리아 ev/i.test(q),van3=q.includes('3밴'),van5=q.includes('5밴');
 if(/풀세트/.test(q)&&!items.length){items=['rail_normal:one','tarp','roomtent','poles'].map(k=>KB.items.find(x=>x.key===k))}
 if(!items.length){
   if(/위치|주소|어디/.test(q))return '경남 김해시 호계로 277, 대로변 현대오일뱅크 옆입니다.\n문의는 전화 010-5151-3630으로 주세요.';
   if(/부가세/.test(q))return '견적 프로그램 금액은 부가세 별도 기준입니다. 부가세 포함 금액은 별도 금액 × 1.1입니다.';
   return '그 내용은 견적 프로그램에 없어 정확히 답하기 어렵습니다.\n전화 010-5151-3630으로 문의 주시면 바로 확인해 드리겠습니다.'}
 let seat=items.find(x=>x.key.startsWith('seat:'));
 if(seat&&items.some(x=>x.key==='side_parts:steel')&&seat.key==='seat:mkg'){warn.push('MKG 멀티시트는 올 철제 사이드 파츠와 함께 시공할 수 없어 철제 파츠는 합계에서 제외했습니다.');items=items.filter(x=>x.key!=='side_parts:steel')}
 if(ev){let ex=items.filter(x=>x.key.startsWith('battery:')||x.key.startsWith('inverter:')||x.key==='alt_booster'||x.key.startsWith('heater:'));
   if(ex.length){warn.push('EV는 인산철 배터리·인버터·알터 부스터·무시동 히터가 제외돼 합계에서 뺐습니다.');items=items.filter(x=>!ex.includes(x))}}
 items.forEach(it=>{
   let price=it.price,name=it.name;
   if(it.key==='step'&&ev){price=450000;name='고정식 스텝 발판 (전기차)'}
   if(it.key==='battery:custom'){let m=q.match(/(\d+)\s*ah/i);let ah=m?+m[1]:120;price=ah*7000;name='인산철 배터리 '+ah+'Ah'}
   let qty=qtyFor(q,it),amt=price*qty;total+=amt;
   lines.push('- '+name+(qty>1?' × '+qty:'')+': '+man(amt))});
 if(seat){lines.push('- 시트 레일 교체(자동 포함): 50만 원','- 구조변경 비용(자동 포함): 50만 원','- 안전벨트 경고등 처리(자동 포함): 10만 원','- 실내 문 열림 스위치·트렁크 손잡이: 서비스 0원');total+=1100000;
   if(items.some(x=>x.key==='structural_only'))warn.push('시트 선택 시 구조변경이 자동 포함돼 구조변경만 항목은 중복 계산하지 않았습니다.')}
 // remove structural_only double count from total if seat present
 if(seat&&items.some(x=>x.key==='structural_only'))total-=500000;
 if(van3){lines.push('- 3밴 실내 엠보 레자 시공(자동 필수): 200만 원');total+=2000000}
 if(van5){lines.push('- 5밴 실내 엠보 레자 시공(자동 필수): 190만 원');total+=1900000}
 let railBoth=items.some(x=>x.key.endsWith(':both')),fullset=items.some(x=>x.key.startsWith('rail_'))&&items.some(x=>x.key==='tarp')&&items.some(x=>x.key==='roomtent')&&items.some(x=>x.key==='poles');
 if(fullset){lines.push('- 타프 풀세트 할인: -10만 원');total-=100000}
 else if(railBoth){lines.push('- 타프 레일 양쪽 할인: -10만 원');total-=100000}
 let out=(warn.length?'⚠️ '+warn.join('\n⚠️ ')+'\n\n':'')+lines.join('\n');
 out+='\n\n합계(부가세 별도): '+man(total)+' ('+won(total)+')\n부가세 포함: '+man(Math.round(total*1.1));
 return out}
function ask(q){let panel=document.getElementById('mcbot-panel');if(panel)panel.classList.add('open');add(q,'me');let typing=document.createElement('div');typing.className='mcbot-msg mcbot-bot';typing.textContent='답변을 확인하고 있습니다…';log.appendChild(typing);log.scrollTop=log.scrollHeight;setTimeout(()=>{let out;try{out=answer(q)}catch(err){out='죄송합니다. 답변 중 오류가 생겼습니다. 전화 010-5151-3630으로 문의해 주세요.'}typing.textContent=out;log.scrollTop=log.scrollHeight},250)}
let savedScrollY=0;
function lockScroll(on){if(on){savedScrollY=window.scrollY;document.documentElement.style.overflow='hidden';document.body.style.overflow='hidden'}else{document.documentElement.style.overflow='';document.body.style.overflow='';window.scrollTo(0,savedScrollY)}}
function fitPanel(){let panel=document.getElementById('mcbot-panel');if(!panel||window.innerWidth>640)return;let vv=window.visualViewport;let h=vv?vv.height:window.innerHeight;let top=vv?vv.offsetTop:0;let left=vv?vv.offsetLeft:0;let w=vv?vv.width:window.innerWidth;panel.style.top=top+'px';panel.style.left=left+'px';panel.style.width=w+'px';panel.style.height=h+'px';panel.style.maxHeight=h+'px';panel.classList.toggle('kb-open',h<window.innerHeight*0.85);requestAnimationFrame(()=>{log.scrollTop=log.scrollHeight})}
function fitSoon(){[0,60,150,300,500].forEach(t=>setTimeout(fitPanel,t))}
if(window.visualViewport){window.visualViewport.addEventListener('resize',fitPanel);window.visualViewport.addEventListener('scroll',fitPanel)}
window.addEventListener('resize',fitPanel);window.addEventListener('orientationchange',fitSoon);
document.getElementById('mcbot-fab').addEventListener('click',()=>{let panel=document.getElementById('mcbot-panel');panel.classList.toggle('open');let open=panel.classList.contains('open');if(window.innerWidth<=640)lockScroll(open);fitSoon()});
document.getElementById('mcbot-close').addEventListener('click',()=>{document.getElementById('mcbot-panel').classList.remove('open');lockScroll(false)});
let qInput=document.getElementById('mcbot-q');qInput.addEventListener('focus',fitSoon);qInput.addEventListener('blur',fitSoon);
let sending=false;
function submitQuestion(e){if(e){e.preventDefault();e.stopPropagation()}if(sending)return;let input=document.getElementById('mcbot-q');let q=input.value.trim();if(!q)return;sending=true;input.value='';ask(q);setTimeout(()=>{sending=false;fitPanel()},350)}
document.getElementById('mcbot-form').addEventListener('submit',submitQuestion);
document.getElementById('mcbot-send').addEventListener('click',submitQuestion);
document.getElementById('mcbot-q').addEventListener('keydown',e=>{if(e.key==='Enter')submitQuestion(e)});
['팝업 얼마예요?','신상 멀티시트랑 요트 바닥 기본 합치면?','타프 풀세트 얼마예요?','배터리 600Ah랑 벽걸이 에어컨 얼마예요?','캠핑용품 중에 일산화탄소 경보기 있나요?','차박 가면 너무 추워요','차박 먹거리 추천해줘'].forEach(q=>{let b=document.createElement('button');b.textContent=q;b.onclick=()=>ask(q);quick.appendChild(b)});
add('안녕하세요, 몬스터캠핑입니다.\n캠핑카 제작 견적부터 차박 불편 해결 제품·먹거리 추천까지 도와드릴게요.','bot');

const VIDEOS={"팝업": [["팝업·전면장·타프레일 풀옵션 영상", "https://www.youtube.com/watch?v=cU2IXaCt3dQ"]], "전면장": [["팝업·전면장·타프레일 풀옵션 영상", "https://www.youtube.com/watch?v=cU2IXaCt3dQ"]], "타프": [["타프레일·룸텐트 세팅 영상", "https://www.youtube.com/watch?v=5tI-cJ8WCXM"], ["팝업·전면장·타프레일 풀옵션 영상", "https://www.youtube.com/watch?v=cU2IXaCt3dQ"]], "시트": [["6인승 구조변경·전동시트 영상", "https://www.youtube.com/watch?v=OV1yFWIysrA"], ["MKG 시트·5인승 구조변경 영상", "https://www.youtube.com/watch?v=Vocdx0D-dkM"]], "구조변경": [["6인승 구조변경 영상", "https://www.youtube.com/watch?v=OV1yFWIysrA"], ["9인승 구조변경 영상", "https://www.youtube.com/watch?v=QQV6bJQUARA"]], "배터리": [["인산철 600Ah·히터·에어컨 풀옵션 영상", "https://www.youtube.com/watch?v=JhLKhFD1eZM"], ["인산철 900Ah 전기 풀옵션 영상", "https://www.youtube.com/watch?v=nTeXHwctWI4"]], "히터": [["인산철 600Ah·베바스토 히터 영상", "https://www.youtube.com/watch?v=JhLKhFD1eZM"], ["MD 히터·인산철 300Ah 영상", "https://www.youtube.com/watch?v=nFdHhVN2kjc"]], "에어컨": [["인산철 600Ah·에어컨 풀옵션 영상", "https://www.youtube.com/watch?v=JhLKhFD1eZM"], ["팝업 2층 에어컨·히터 영상", "https://www.youtube.com/watch?v=cU2IXaCt3dQ"]], "바닥": [["요트바닥 영상", "https://www.youtube.com/shorts/1rvtd9NOHXM"], ["대리석 알루미늄 복합패널 바닥 영상", "https://www.youtube.com/shorts/Elgnzpsigvs"]]};
let LEARNED=[];
fetch('/api/chatbot/kb').then(r=>r.ok?r.json():[]).then(d=>{LEARNED=Array.isArray(d)?d:(d.items||[])}).catch(()=>{});
let pendingVideo=null;
function videoLinks(q){for(let k of Object.keys(VIDEOS)){if(q.includes(k)){pendingVideo=VIDEOS[k][0];return '\n\n이해가 안 되시면 관련 영상 링크 하나 보내드릴까요?'}}return ''}
function learnedAnswer(q){let n=norm(q);for(let x of LEARNED){let keys=x.keywords||[];if(keys.some(k=>n.includes(norm(k))))return x.answer}return null}
function logUnknown(q){try{let a=JSON.parse(localStorage.getItem('chatbot_unknown')||'[]');a.push({q:q.slice(0,300),at:new Date().toISOString()});localStorage.setItem('chatbot_unknown',JSON.stringify(a.slice(-50)))}catch(e){}
 fetch('/api/chatbot/unknown',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q.slice(0,300)})}).catch(()=>{})}
const _answer=answer;
answer=function(q){if(pendingVideo&&/^(네|예|좋아|좋아요|보내|보내줘|보내주세요|응|ㅇㅇ|yes)/i.test(q.trim())){let v=pendingVideo;pendingVideo=null;return '🎬 '+v[0]+'\n'+v[1]}
 if(pendingVideo&&/아니|괜찮|필요없/.test(q)){pendingVideo=null;return '알겠습니다. 다른 궁금한 점 있으시면 물어보세요.'}
 let learned=learnedAnswer(q);if(learned)return learned+videoLinks(q);
 let out=_answer(q);
 if(out.includes('견적 프로그램에 없어')){logUnknown(q);return out+'\n\n이 질문은 기록해 대표님께 확인 후 다음 상담부터 답할 수 있게 배우겠습니다.'}
 return out+videoLinks(q)};
window.__botAnswer=answer;window.__videos=VIDEOS;


const PRODUCTS=[{"name": "KFI 인증 일산화탄소 경보기", "aliases": ["일산화탄소 경보기", "co 경보기", "co경보기", "일산화탄소"], "url": "https://link.coupang.com/a/jHHE5bpkjY", "source": "monstercamping /picks picks-co-alarm"}, {"name": "차박 자충매트", "aliases": ["자충매트", "차박 매트", "카템 매트", "카템 베이직"], "url": "https://link.coupang.com/a/jHHHOpJ2kK", "source": "monstercamping /picks picks-smat"}, {"name": "스타리아 차박 암막커튼", "aliases": ["암막커튼", "차박 커튼", "스타리아 커튼"], "url": "https://link.coupang.com/a/jHHJ26n4sm", "source": "monstercamping /picks picks-curtain"}, {"name": "캠핑용 인산철 파워뱅크", "aliases": ["파워뱅크", "보조배터리", "캠핑 배터리"], "url": "https://link.coupang.com/a/jHHLPNz2OW", "source": "monstercamping /picks picks-powerbank"}, {"name": "DC-DC 주행충전기", "aliases": ["dc-dc", "dcdc", "주행충전기"], "url": "https://link.coupang.com/a/jHHOeggqw8", "source": "monstercamping /picks picks-dcdc"}, {"name": "플렉스몰 차량용 냉장고·온장고 16L", "aliases": ["차량용 냉장고", "플렉스몰 냉장고", "16l 냉장고"], "url": "https://link.coupang.com/a/jC33m0QsDc", "source": "monstercamping /picks picks-fridge"}, {"name": "12V 차량용 차박 전기 매트", "aliases": ["전기 매트", "전기매트", "12v 매트"], "url": "https://link.coupang.com/a/jC4uF53ay4", "source": "monstercamping /picks picks-emat"}, {"name": "아이카 차량용 3구 시거잭 멀티소켓", "aliases": ["시거잭", "멀티소켓", "3구 소켓"], "url": "https://link.coupang.com/a/jC4ASb1bZ6", "source": "monstercamping /picks picks-socket"}, {"name": "에스엠지냄새제로 하수구용 트랩 50mm", "aliases": ["하수구 트랩", "배수구 트랩", "냄새제로"], "url": "https://link.coupang.com/a/jLpE4wl2DA", "source": "2026-12-25 검증 기록"}];
const AFFILIATE_DISCLOSURE='이 링크는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.';
let pendingProductAsk=false;
function findProduct(q){let n=norm(q);return PRODUCTS.find(p=>p.aliases.some(a=>n.includes(norm(a))))}
function productIntent(q){return /캠핑용품|차박용품|제품|상품|링크|추천|구매|사고\s*싶|있나요|있어요|파나요|어디서\s*사/.test(q)}
function queueProductRequest(q){try{let a=JSON.parse(localStorage.getItem('chatbot_product_requests')||'[]');a.push({product:q.slice(0,300),at:new Date().toISOString(),status:'대기'});localStorage.setItem('chatbot_product_requests',JSON.stringify(a.slice(-50)))}catch(e){}
 fetch('/api/chatbot/product-request',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({product:q.slice(0,300)})}).catch(()=>{})}
function productAnswer(q){
 let p=findProduct(q);
 if(p)return '잠시만요, 고객님. 찾으시는 제품 링크 드리겠습니다.\n\n🛒 '+p.name+'\n'+p.url+'\n\n'+AFFILIATE_DISCLOSURE;
 if(/캠핑용품|차박용품/.test(q)&&/그거|그것|이거|저거/.test(q)){pendingProductAsk=true;return '잠시만요, 고객님. 찾으시는 제품이 어떤 건지 이름이나 용도를 알려주시면 링크 찾아 드리겠습니다.'}
 queueProductRequest(q);
 return '잠시만요, 고객님. 찾으시는 제품 링크를 확인해 드리겠습니다.\n\n지금 바로 드릴 수 있는 제휴링크가 없어 요청을 기록했습니다. 김부장·김팀장이 쿠팡 파트너스 링크를 찾아 상담봇에 등록하겠습니다. 급하시면 문의방이나 전화 010-5151-3630으로 제품명을 남겨주세요.'}
const _answerV3=answer;
answer=function(q){
 if(pendingProductAsk){pendingProductAsk=false;return productAnswer(q)}
 if(productIntent(q)&&(findProduct(q)||/캠핑용품|차박용품|제품|상품/.test(q)))return productAnswer(q);
 return _answerV3(q)};
window.__products=PRODUCTS;

// 중고 정박형 카라반: 제목에 거래완료/거래 완료 있는 영상은 절대 링크 금지 (2026-12-26 대표님 지시, 채널 최근 400개 중 거래완료 14건 제외)
const USED_CARAVANS=[
 {price:'800만 원',title:'중고 정박형 카라반 800만 원 매물',url:'https://www.youtube.com/watch?v=nukfvafYZJQ'},
 {price:'950만 원',title:'중고 정박형 카라반 15대 950만 원 매물 모아보기',url:'https://www.youtube.com/watch?v=6PEiZMESuvM'},
 {price:'990만 원',title:'중고 정박형 카라반 5대 990만 원',url:'https://www.youtube.com/watch?v=lhHeUCjoJQY'},
 {price:'990만 원부터',title:'990만 원 가성비부터 8m 특A급 프리미엄까지 중고 정박형 카라반 몰아보기',url:'https://www.youtube.com/watch?v=dXKiyOyC0Ck'},
 {price:'가격은 전화 확인',title:'초A급 중고 정박형 카라반 총 4대 럭셔리 버전',url:'https://www.youtube.com/watch?v=xNriVmq-ad8'},
 {price:'가격은 전화 확인',title:'최상급 중고 정박형 카라반 총 12대',url:'https://www.youtube.com/watch?v=zd6CX9mLf0Q'},
 {price:'가격은 전화 확인',title:'급처분 중고 정박형 카라반 (집기 포함)',url:'https://www.youtube.com/watch?v=s3-yongFiEo'},
 {price:'가격은 전화 확인',title:'8m 정박형 카라반 위탁 매물 (즉시 출고 표기)',url:'https://www.youtube.com/watch?v=MHJEVoq-vVs'}];
let pendingCaravanLinks=false;
function caravanIntent(q){return /카라반/.test(q)&&/중고|정박|매물|얼마|있나요|있어요|재고/.test(q)}
function caravanAnswer(){
 pendingCaravanLinks=true;
 let lines=USED_CARAVANS.map((c,i)=>(i+1)+'. '+c.title+' — '+c.price);
 return '네, 고객님. 거래완료 표시가 없는 중고 정박형 카라반 매물 영상만 추렸습니다.\n\n'+lines.join('\n')+'\n\n영상은 촬영 시점 기준이라 실제 재고는 달라질 수 있습니다. 마음에 드는 매물이 있으면 전화 010-5151-3630으로 재고부터 확인해 주세요.\n\n이해가 안 되시면 매물 영상 링크 보내드릴까요?'}
const _answerV4=answer;
answer=function(q){
 if(pendingCaravanLinks&&/^(네|예|좋아|좋아요|보내|보내줘|보내주세요|응|ㅇㅇ|yes)/i.test(q.trim())){pendingCaravanLinks=false;
  return USED_CARAVANS.map((c,i)=>(i+1)+'. '+c.title+' ('+c.price+')\n'+c.url).join('\n\n')+'\n\n실제 재고는 전화 010-5151-3630으로 확인해 주세요.'}
 if(pendingCaravanLinks&&/아니|괜찮|필요없/.test(q)){pendingCaravanLinks=false;return '알겠습니다. 실제 재고 확인은 전화 010-5151-3630으로 문의해 주세요.'}
 if(caravanIntent(q))return caravanAnswer();
 return _answerV4(q)};
window.__usedCaravans=USED_CARAVANS;

// v6: 차박 불편 해결·먹거리 추천 (먼저 의사 묻고, 오케이 하면 검증된 파트너스 링크+고지, 없으면 요청 큐)
const RECOMMEND_CATS={"추위": {"label": "추위 해결", "keywords": ["추워", "춥", "추위", "한기", "바닥이 차", "입김"], "products": [{"name": "12V 차량용 차박 전기 매트", "url": "https://link.coupang.com/a/jC4uF53ay4", "why": "차 안에서 바닥 냉기를 줄이는 데 도움"}, {"name": "차박 자충매트", "url": "https://link.coupang.com/a/jHHHOpJ2kK", "why": "바닥 단열과 쿠션 보완"}, {"name": "스타리아 차박 암막커튼", "url": "https://link.coupang.com/a/jHHJ26n4sm", "why": "창쪽 냉기와 빛 차단 보완"}]}, "더위": {"label": "더위 해결", "keywords": ["더워", "덥", "더위", "열기", "햇빛", "눈부"], "products": [{"name": "스타리아 차박 암막커튼", "url": "https://link.coupang.com/a/jHHJ26n4sm", "why": "햇빛과 창쪽 열기 차단 보완"}], "queue": "차박용 선풍기/서큘레이터"}, "벌레": {"label": "벌레·모기 해결", "keywords": ["벌레", "모기", "방충", "해충"], "products": [{"name": "미소모기장 오픈형지퍼 트렁크모기장", "url": "https://link.coupang.com/a/jMLyWAv1lk", "why": "트렁크 개방 시 모기·벌레 차단"}]}, "냄새": {"label": "냄새 해결", "keywords": ["냄새", "악취", "쿰쿰"], "products": [{"name": "코코도르 시그니처 디퓨저", "url": "https://link.coupang.com/a/jEUjXphLgH", "why": "차 안 향 보완용 (악취 원인 제거 후 사용)"}]}, "전기": {"label": "전기 부족 해결", "keywords": ["전기 부족", "전기가 부족", "충전", "배터리 방전", "콘센트 부족", "시거잭 부족"], "products": [{"name": "캠핑용 인산철 파워뱅크", "url": "https://link.coupang.com/a/jHHLPNz2OW", "why": "차박 전기 사용 보완"}, {"name": "DC-DC 주행충전기", "url": "https://link.coupang.com/a/jHHOeggqw8", "why": "이동 중 보조배터리 충전"}, {"name": "아이카 차량용 3구 시거잭 멀티소켓", "url": "https://link.coupang.com/a/jC4ASb1bZ6", "why": "차량 전원 포트 확장"}]}, "수납": {"label": "수납 해결", "keywords": ["수납", "짐 정리", "공간 부족", "정리 안"], "products": [{"name": "코멧 아웃도어 캠핑테이블 캠핑폴딩박스 + 식탁매트", "url": "https://link.coupang.com/a/jMLIYKo9sG", "why": "짐 정리와 공간 활용"}]}, "조리": {"label": "조리·보관 해결", "keywords": ["조리", "요리", "음식 보관", "냉장", "쿨러"], "products": [{"name": "플렉스몰 차량용 냉장고·온장고 16L", "url": "https://link.coupang.com/a/jC33m0QsDc", "why": "음식·음료 냉장 보관"}, {"name": "스탠리 퀜처 텀블러", "url": "https://link.coupang.com/a/jEUnVmeCcu", "why": "음료 휴대용"}], "queue": "차박 조리도구/버너/테이블"}, "먹거리": {"label": "간편식·밀키트 먹거리", "keywords": ["먹거리", "간편식", "밀키트", "음식 추천", "뭐 먹", "캠핑 음식", "차박 음식"], "products": [{"name": "프레시밀 청도미나리 돼지불고기 2인분 720g", "url": "https://link.coupang.com/a/jMLK04KPyS", "why": "차박에서 구워 먹는 2인분 밀키트"}]}};
let pendingRecommend=null, pendingRecommendPick=false;
function recommendCategory(q){let n=norm(q);for(let k of Object.keys(RECOMMEND_CATS)){if(RECOMMEND_CATS[k].keywords.some(w=>n.includes(norm(w))))return k}return null}
function recommendIntent(q){
 if(/얼마|견적|구조변경|팝업|시트/.test(q)&&!/추워|더워|벌레|모기|냄새|먹거리|간편식|밀키트|불편/.test(q))return false;
 return !!recommendCategory(q)||/차박.*불편|캠핑.*불편|불편.*해결|추천해|추천해줘|추천해 주/.test(q)}
function recommendAsk(cat){pendingRecommend=cat;return '고객님, '+RECOMMEND_CATS[cat].label+' 제품 추천해드릴까요?'}
function recommendAnswer(cat){
 let c=RECOMMEND_CATS[cat];
 if(c.products.length){
   let lines=c.products.map(p=>'🛒 '+p.name+'\n'+p.why+'\n'+p.url).join('\n\n');
   let extra=c.queue?'\n\n'+c.queue+'는 검증된 제휴링크를 확인 중이라 요청을 기록했습니다.':'';
   if(c.queue)queueProductRequest(c.queue);
   return '잠시만요, 고객님. '+c.label+' 추천 링크 드리겠습니다.\n\n'+lines+extra+'\n\n'+AFFILIATE_DISCLOSURE;
 }
 queueProductRequest(c.queue||c.label);
 return '잠시만요, 고객님. '+c.label+' 추천을 찾아드리겠습니다.\n\n지금 바로 드릴 수 있는 검증된 쿠팡 파트너스 링크가 없어 요청을 기록했습니다. 김부장·김팀장이 링크를 찾아 상담봇에 등록하겠습니다. 급하시면 문의방이나 전화 010-5151-3630으로 남겨주세요.'}
const _answerV5=answer;
answer=function(q){
 let t=q.trim();
 if(pendingRecommend&&/^(네|예|좋아|좋아요|오케이|ok|보내|보내줘|보내주세요|응|ㅇㅇ|yes|추천해)/i.test(t)){let cat=pendingRecommend;pendingRecommend=null;return recommendAnswer(cat)}
 if(pendingRecommend&&/아니|괜찮|필요없|하지마/.test(t)){pendingRecommend=null;return '알겠습니다. 필요하시면 언제든 말씀해 주세요.'}
 if(pendingRecommendPick){let cat=recommendCategory(q);if(cat){pendingRecommendPick=false;return recommendAsk(cat)}}
 if(recommendIntent(q)){
   let cat=recommendCategory(q);
   if(cat)return recommendAsk(cat);
   pendingRecommendPick=true;
   return '고객님, 어떤 불편부터 해결해 드릴까요? 추위, 더위, 벌레, 냄새, 전기, 수납, 조리, 먹거리 중에서 골라주세요.'}
 return _answerV5(q)};
window.__recommendCats=RECOMMEND_CATS;

})();
