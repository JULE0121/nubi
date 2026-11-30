from html import escape
from pathlib import Path
import base64
from copy import deepcopy
from uuid import uuid4
from src.itinerary import ensure_schedule_ids, apply_itinerary_change, save_itinerary_draft, propose_itinerary_change
from datetime import date, time, datetime, timedelta

import pandas as pd

import streamlit as st

from src.chatbot import create_chat_session, send_message, ToolCallLimitError, CHAT_MODEL
from src.map_view import show_recommendation_map
from src.weather_api import get_attraction_weather, KST
from src.weather import judge_hourly
from src.agent_tools import recommend_weather_places
from src.attractions import DATA_PATH, load_attractions
from src.recommend import THEME_WEIGHT, DISTANCE_WEIGHT, recommend_attractions, recommend_trip_candidates

# 1. 페이지 설정
st.set_page_config(
    page_title="NUBI | 나에게 맞는 여행",
    page_icon=":material/travel_explore:",
    layout="wide",
)

# 고정된 디자인만 HTML/CSS로 작성한다.
# CSV에서 가져온 글자는 아래에서 escape()로 처리한다.
st.markdown(
    """

<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.css');

/* 전체 페이지 */
html,body,.stApp,button,input,textarea {
    font-family:Pretendard,sans-serif;
    color:#17251E;
}

.stApp {background:#F8F6F2;}

.block-container {
    max-width:1200px;
    padding:24px 32px 40px;
}

header[data-testid="stHeader"],
[data-testid="stToolbar"],
#MainMenu,footer {
    display:none;
}

h1,h2,h3,h4,
.stMarkdown h1,.stMarkdown h2,.stMarkdown h3 {
    color:#194C3B!important;
    margin:0!important;
    padding:6px 0!important;
}

h1,h2 {font-size:20px!important;}
h3 {font-size:15px!important;}

p,li,label,
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li {
    font-size:14px;
    line-height:1.65;
}

[data-testid="stCaptionContainer"] p {
    font-size:12px;
    color:#59665C;
}

[data-testid="stWidgetLabel"] p {
    color:#59665C!important;
}

hr {
    border-color:#DEDED5;
    margin:14px 0 18px;
}

[data-testid="stVerticalBlock"] {
    gap:12px;
}

/* 상단 로고와 메뉴 */
.brand {
    font-size:36px;
    font-weight:800;
    letter-spacing:-2px;
    color:#194C3B;
}

.st-key-navigation {margin-left:auto;}

.st-key-navigation [role="radiogroup"] {
    justify-content:flex-end;
}

.st-key-navigation button {
    background:transparent!important;
    border:0!important;
    border-radius:0!important;
    color:#789680!important;
    min-height:32px;
    padding:4px 12px;
}

.st-key-navigation button p {
    font-size:14px!important;
}

.st-key-navigation button[aria-checked="true"] {
    color:#194C3B!important;
    border-bottom:2px solid #194C3B!important;
    font-weight:700;
}

/* 공통 카드 */
[class*="st-key-place_"],
[class*="st-key-home_region_"],
.st-key-ai_trip,
.st-key-add_card,
.st-key-settings_card,
.st-key-ai_panel,
[class*="st-key-stop_"] {
    border:1px solid #DEDED5!important;
    border-radius:12px!important;
    background:#FFFDF9;
    padding:18px;
}

/* 공통 버튼 */
button[kind="secondary"],
button[kind="primary"],
[data-testid="stFormSubmitButton"] button {
    min-height:34px;
    border-radius:8px;
    border:1px solid #CDD8CE;
    font-size:14px;
    padding:4px 10px;
}

button[kind="secondary"] {
    background:#FFFDF9;
    color:#194C3B;
}

button[kind="secondary"]:hover {
    background:#EDF1E9;
    border-color:#789680;
}

button[kind="primary"] {
    background:#194C3B;
    color:white;
    border-color:#194C3B;
}

/* 공통 입력창 */
[data-baseweb="select"]>div,
[data-baseweb="input"],
[data-baseweb="textarea"] {
    background:#FFFDF9!important;
    border-color:#CDD8CE!important;
    border-radius:8px!important;
    min-height:34px;
    color:#194C3B!important;
}

[data-baseweb="select"] span,input,textarea {
    color:#194C3B!important;
    -webkit-text-fill-color:#194C3B;
}

/* 홈 화면 및 페이지 제목 */
.hero {margin:8px 0 20px;}

.hero-label,.page-kicker {
    font-size:11px;
    letter-spacing:3px;
    color:#789680;
    margin:6px 0 10px;
}

.hero-title {
    font-size:26px;
    font-weight:700;
    color:#194C3B;
    margin:0 0 12px;
}

.hero-description,.step-description {
    font-size:14px;
    line-height:1.65;
    color:#59665C;
}

.hero-steps {
    display:grid;
    grid-template-columns:repeat(3,1fr);
    gap:12px;
    margin-top:20px;
}

.hero-step {
    background:#FFFDF9;
    border:1px solid #DEDED5;
    border-radius:12px;
    padding:18px;
    min-height:100px;
}

.step-number {
    font-size:12px;
    color:#789680;
}

.step-title {
    font-size:18px;
    font-weight:650;
    color:#194C3B;
    margin:10px 0;
}

/* 지역 탐색 조건 */
.st-key-region_picker {
    background:#FFFDF9;
    border:1px solid #DEDED5;
    border-radius:12px;
    padding:16px;
    margin-bottom:14px;
}

.st-key-region_picker [data-testid="stVerticalBlock"],
.st-key-region_picker [data-testid="stHorizontalBlock"] {
    gap:8px;
}

.st-key-region_picker button[kind] {
    min-height:30px;
    height:30px;
    padding:4px 8px;
    border-radius:8px;
    width:100%;
}

.st-key-region_picker button [data-testid="stMarkdownContainer"] p {
    font-size:13px;
}

.st-key-region_picker [data-baseweb="input"] {
    min-height:34px;
    height:34px;
}

.st-key-region_picker input {
    min-height:0;
    height:32px;
    padding-top:4px;
    padding-bottom:4px;
}

.st-key-region_picker hr {
    margin:6px 0;
}

/* 관광지 사진 및 정보 */
.place-photo,.place-art {
    height:140px;
    border-radius:10px;
}

.place-photo {
    width:100%;
    object-fit:cover;
    display:block;
}

.place-art {
    background:#E1E8DD;
    display:flex;
    align-items:center;
    justify-content:center;
    color:#59665C;
}

.destination-body {
    padding:10px 0 4px;
}

.place-title {
    font-size:16px;
    font-weight:700;
    color:#194C3B;
    line-height:1.4;
    margin-bottom:6px;
}

.place-tags {
    display:flex;
    gap:6px;
    flex-wrap:wrap;
    min-height:22px;
}

.place-tag {
    font-size:12px;
    color:#59665C;
    background:#EDF1E9;
    border-radius:6px;
    padding:3px 6px;
}

/* 홈 및 지역 탐색 AI 안내 */
.st-key-home_ai,.st-key-explore_ai {
    border-radius:12px;
    padding:20px;
    margin-top:24px;
}

.st-key-home_ai {
    background:#194C3B;
}

.st-key-home_ai h3,.st-key-home_ai p {
    color:white!important;
}

.st-key-home_ai button[kind="secondary"] p {
    color:#194C3B!important;
}

.st-key-explore_ai {
    background:#FFFDF9;
    border:1px solid #DEDED5;
}

/* 내 여행 요약 */
.trip-summary {
    display:grid;
    grid-template-columns:repeat(3,1fr);
    background:#FFFDF9;
    border:1px solid #DEDED5;
    border-radius:12px;
    padding:18px;
    margin:10px 0 20px;
}

.trip-summary>div {
    padding:0 12px;
    border-right:1px solid #DEDED5;
}

.trip-summary>div:last-child {border:0;}

.trip-summary small {
    display:block;
    color:#789680;
    font-size:12px;
    margin-bottom:8px;
}

.trip-summary strong {
    font-size:20px;
    color:#194C3B;
    line-height:1.5;
}

/* 여행 일정 타임라인 */
.day-label {
    display:flex;
    align-items:center;
    justify-content:space-between;
    background:#194C3B;
    color:white;
    padding:10px 14px;
    border-radius:10px;
    font-size:16px;
    font-weight:650;
}

.day-label small {
    display:block;
    font-size:12px;
    font-weight:400;
    margin:0;
}

.timeline-time {
    color:#789680;
    font-size:12px;
}

.st-key-trip_timeline [class*="st-key-stop_"] {
    margin-left:14px;
    border-left:2px solid #CDD8CE!important;
    padding:14px!important;
    position:relative;
}

.st-key-trip_timeline [class*="st-key-stop_"]::before {
    content:"";
    position:absolute;
    left:-5px;
    top:16px;
    width:8px;
    height:8px;
    border-radius:50%;
    background:#194C3B;
}

.st-key-trip_timeline .destination-body {
    padding:0;
}

.st-key-trip_timeline .place-title {
    font-size:17px;
}

.st-key-trip_timeline [data-testid="stVerticalBlock"] {
    gap:8px;
}

/* 여행지 추천 패널 */
.st-key-recommend_panel {
    background:#FFFDF9;
    border:1px solid #DEDED5;
    border-radius:12px;
    padding:16px;
}

.st-key-recommend_purpose button {
    border-radius:8px;
    min-height:32px;
    background:#FFFDF9;
    color:#194C3B;
}

.st-key-recommend_purpose button[aria-checked="true"] {
    background:#194C3B!important;
    color:white!important;
}

.st-key-recommend_panel button[kind] {
    min-height:32px;
    border-radius:8px;
}

.st-key-recommend_panel [data-baseweb="input"],
.st-key-recommend_panel [data-baseweb="select"]>div {
    min-height:34px;
}

.st-key-recommend_panel [data-testid="stVerticalBlock"] {
    gap:10px;
}

.st-key-similar_results .place-photo,
.st-key-similar_results .place-art {
    height:110px;
}

.st-key-similar_results [data-testid="stVerticalBlock"] {
    gap:8px;
}

.st-key-similar_results .destination-body {
    padding:8px 0 2px;
}

.st-key-similar_results hr {
    margin:10px 0;
}

/* AI 채팅 */
.st-key-chat_messages {
    overflow-x:hidden;
    border:0!important;
    gap:16px;
}

[data-testid="stChatMessage"] {
    width:fit-content;
    max-width:88%;
    padding:14px 16px;
    border-radius:12px;
    background:#EEEEEC;
    color:#26332B;
    gap:0;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    margin-left:auto;
    max-width:80%;
    background:#DFE9DB;
    color:#194C3B;
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"])
[data-testid="stChatMessageContent"]::before {
    content:"NUBI AI";
    display:block;
    font-size:13px;
    font-weight:700;
    margin-bottom:6px;
}

[data-testid="stChatMessageAvatarUser"],
[data-testid="stChatMessageAvatarAssistant"] {
    display:none;
}

[data-testid="stChatMessageContent"] {
    min-width:0;
    overflow-wrap:anywhere;
}

[data-testid="stChatMessageContent"] p,
[data-testid="stChatMessageContent"] li {
    line-height:1.7;
    color:inherit;
}

[data-testid="stChatMessageContent"] table,
[data-testid="stChatMessageContent"] pre {
    max-width:100%;
    overflow-x:auto;
    display:block;
}

.st-key-chat_composer {
    border-top:1px solid #DEDED5;
    padding-top:14px;
}

[data-testid="stChatInput"] {
    background:#FFFDF9;
    border:1px solid #CDD8CE;
    border-radius:8px;
}

[data-testid="stChatInput"] textarea {
    background:#FFFDF9;
}

.st-key-chat_messages .place-photo,
.st-key-chat_messages .place-art {
    height:100px;
}

.st-key-chat_messages .place-title {
    font-size:14px;
}

.st-key-chat_messages .place-tag {
    font-size:12px;
    padding:3px;
}

.st-key-chat_messages .destination-body {
    padding:8px 0 2px;
}

/* AI 내 여행 요약 */
.mini-day {
    padding:10px;
    background:#EDF1E9;
    color:#194C3B;
    font-weight:700;
    border-radius:8px;
}

.mini-stop {
    border-left:2px solid #CDD8CE;
    padding:7px 10px;
    color:#194C3B;
    line-height:1.6;
}

.mini-stop small {
    color:#789680;
    display:block;
}

/* 하단 공통 안내 */
.footer-brand {
    font-size:20px;
    font-weight:800;
    color:#194C3B;
}

.st-key-nubi_footer button[kind="secondary"] {
    background:transparent;
    border:none;
    color:#789680;
    font-size:13px;
    font-weight:400;
}

.st-key-nubi_footer button[kind="secondary"]:hover {
    background:transparent;
    color:#194C3B;
    text-decoration:underline;
}
</style>
    """,
    unsafe_allow_html=True,
)


# 2. 관광지 데이터와 화면 상태
@st.cache_data
def get_attractions():
    return load_attractions().copy()

@st.cache_data
def get_local_image(image_path):
    path = Path(image_path)
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


@st.cache_data
def get_image_sources():
    path = Path(__file__).resolve().parent / "assets/images/image_sources.csv"
    if not path.is_file():
        return {}
    return pd.read_csv(path, dtype=str, keep_default_na=False).set_index("관광지ID").to_dict("index")

def show_place(place, compact=False, region_title=None):
    place_id = str(place["관광지ID"])
    name = escape(str(place["관광지명"]))
    image_dir = Path(__file__).resolve().parent / "assets/images"
    path = next((image_dir / f"{place_id}{ext}" for ext in (".jpg", ".png")
                 if (image_dir / f"{place_id}{ext}").is_file()), None)
    photo = (f'<img class="place-photo" src="{get_local_image(str(path))}" alt="{name}">'
             if path else '<div class="place-art">사진 준비 중</div>')

    if compact:
        photo = ''

    st.html(photo + '<div class="destination-body">'
            f'<div class="place-title">{escape(region_title) if region_title else name}</div><div class="place-tags">'
            f'<span class="place-tag">{escape(str(place.get("테마명", "")))}</span>'
            f'<span class="place-tag">{escape(str(place.get("실내구분", "")))}</span>'
            '</div></div>')


@st.dialog("사진 출처 및 이용 안내", width="large")
def show_photo_sources():
    sources = get_image_sources()

    st.caption("NUBI에서 사용하는 관광지 사진의 출처 및 이용 조건입니다.")

    keyword = st.text_input("관광지 검색", placeholder="관광지명을 입력하세요")

    for source in sources.values():
        name = source.get("관광지명", "")

        if keyword.strip() not in name:
            continue

        st.markdown(f"**{name}**")
        st.caption(f'저작자: {source.get("저작자", "")}')
        st.caption(f'이용 조건: {source.get("이용조건", "")}')

        st.markdown(
            f'[사진 원본]({source.get("출처URL", "")}) · '
            f'[이용 조건 자세히 보기]({source.get("이용조건URL", "")})'
        )
        st.divider()

# 위젯과 별도 키에 저장하여 페이지를 이동해도 선택을 유지한다.
if "travel_start" not in st.session_state:
    st.session_state.travel_start = datetime.now(KST).date()
    st.session_state.travel_end = st.session_state.travel_start
if "explore_theme" not in st.session_state:
    st.session_state.explore_theme = "전체"


def save_travel_dates():
    st.session_state.travel_start = st.session_state.travel_start_input
    st.session_state.travel_end = max(st.session_state.travel_start, st.session_state.travel_end_input)
    st.session_state.travel_end_input = st.session_state.travel_end
    st.session_state.pop("similar_places", None)


def change_theme(theme):
    st.session_state.explore_theme = theme
    st.session_state.visible_places = 6


def add_schedule(place_id, visit_date, visit_time):
    st.session_state.itinerary.append({
        "일정ID": uuid4().hex, "날짜": visit_date.isoformat(),
        "시간": visit_time.strftime("%H:%M"),
        "관광지ID": place_id, "관광지명": names[place_id],
    })
    st.session_state.editor_version += 1
    clear_result()
    st.session_state.pop("similar_places", None)


attractions = get_attractions()

# 현재 CSV의 "(고성)봉포해변" 같은 이름에서 지역을 추출한다.
# 별도 지역 컬럼을 정리하면 그 컬럼을 사용하도록 바꾸면 된다.
attractions["지역"] = (
    attractions["관광지명"]
    .str.extract(r"^\(([^)]+)\)", expand=False)
    .fillna("기타")
)

name_counts = attractions["관광지명"].value_counts()
labels = {
    row["관광지ID"]: row["관광지명"] if name_counts[row["관광지명"]] == 1
    else f"{row['관광지명']} ({row['관광지ID']})"
    for _, row in attractions.iterrows()
}
ids_by_label = {label: place_id for place_id, label in labels.items()}
names = dict(zip(attractions["관광지ID"], attractions["관광지명"]))


# 2. 화면이 다시 실행돼도 일정과 마지막 결과 유지
for key, value in {
    "itinerary": [], "recommendation_result": None,
    "recommendation_conditions": None, "editor_version": 0,
}.items():
    if key not in st.session_state:
        st.session_state[key] = value


ensure_schedule_ids(st.session_state.itinerary)
if "agent_state" not in st.session_state:
    st.session_state.agent_state = {}


def clear_result():
    st.session_state.agent_state = {}
    st.session_state.design_recommendations = None
    st.session_state.design_recommendation_source = None
    st.session_state.pop("weather_map_result", None)
    st.session_state.recommendation_result = None
    st.session_state.recommendation_conditions = None



regions = sorted(attractions["지역"].unique())

if "explore_region" not in st.session_state:
    st.session_state.explore_region = (
        "속초" if "속초" in regions else regions[0]
    )

if "design_recommendations" not in st.session_state:
    st.session_state.design_recommendations = None

if "design_recommendation_source" not in st.session_state:
    st.session_state.design_recommendation_source = None

if "visible_places" not in st.session_state:
    st.session_state.visible_places = 6




model_changed = st.session_state.get("chat_model") != CHAT_MODEL
if "chat_session" not in st.session_state or st.session_state.get("chat_tools_version") != 6 or model_changed:
    old_chat = st.session_state.get("chat_session")
    # 모델을 바꾸면 이전 모델의 도구 호출 이력을 새 모델에 전달하지 않는다.
    st.session_state.chat_session = create_chat_session(
        history=old_chat.get_history() if old_chat and not model_changed else None
    )
    st.session_state.chat_tools_version = 6
    st.session_state.chat_model = CHAT_MODEL
    if old_chat and model_changed:
        st.session_state.chat_messages = []
        st.info("모델 변경으로 새 대화를 시작합니다. 저장된 여행 일정은 유지됩니다.")

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []


def show_chat_trip_map(items, key, height=240):
    dates = sorted({item['날짜'] for item in items})
    day = st.selectbox('지도에서 볼 날짜', dates, key=f'{key}_date')
    day_items = sorted([item for item in items if item['날짜'] == day],
                       key=lambda item: item['시간'])
    place_ids = '_'.join(item['관광지ID'] for item in day_items)
    show_recommendation_map(None, day_items, key=f'{key}_{day}_{place_ids}', height=height, connect_order=True)


def close_trip_dialog():
    st.session_state.pop('editing_schedule', None)
    st.session_state.pop('delete_confirm', None)


@st.dialog("일정 수정", on_dismiss=close_trip_dialog)
def edit_trip_item(schedule_id):
    item = next((row for row in st.session_state.itinerary if row['일정ID'] == schedule_id), None)
    if item is None:
        st.info('이미 삭제된 일정입니다.')
        return
    st.write(item['관광지명'])
    left, right = st.columns(2)
    with left:
        new_date = st.date_input('방문 날짜', date.fromisoformat(item['날짜']), key=f'edit_date_{schedule_id}')
    with right:
        new_time = st.time_input('방문 시간', time.fromisoformat(item['시간']), key=f'edit_time_{schedule_id}')
    delete, cancel, save = st.columns([1.2, 1, 1])
    if delete.button('관광지 삭제', key=f'delete_open_{schedule_id}'):
        st.session_state.delete_confirm = schedule_id
    if cancel.button('취소', key=f'edit_cancel_{schedule_id}'):
        close_trip_dialog()
        st.rerun()
    if save.button('변경 저장', type='primary', key=f'edit_save_{schedule_id}'):
        item.update({'날짜': new_date.isoformat(), '시간': new_time.strftime('%H:%M')})
        st.session_state.editor_version += 1
        clear_result()
        close_trip_dialog()
        st.rerun()
    if st.session_state.get('delete_confirm') == schedule_id:
        st.warning('이 관광지를 일정에서 삭제할까요?')
        yes, no = st.columns(2)
        if yes.button('삭제 확인', key=f'delete_yes_{schedule_id}'):
            st.session_state.itinerary = [row for row in st.session_state.itinerary if row['일정ID'] != schedule_id]
            st.session_state.editor_version += 1
            clear_result()
            close_trip_dialog()
            st.rerun()
        if no.button('삭제 취소', key=f'delete_no_{schedule_id}'):
            st.session_state.pop('delete_confirm', None)
            st.rerun()


def show_chat_results(message):
    result_state = message.get('results', {})
    message_id = message['id']
    recommendation = result_state.get('last_recommendation')
    if recommendation and recommendation['items']:
        st.markdown('**추천 여행지**')
        candidates = recommendation['items']
        for offset in range(0, len(candidates), 4):
            for column, (rank, candidate) in zip(st.columns(4), enumerate(candidates[offset:offset + 4], offset + 1)):
                with column, st.container(border=True, key=f'chat_place_{message_id}_{rank}'):
                    st.caption(f'추천 {rank}')
                    place = attractions[attractions['관광지ID'] == candidate['관광지ID']]
                    if not place.empty:
                        show_place(place.iloc[0])
                    if '거리_km' in candidate:
                        st.caption(f"{candidate['거리_km']:.1f}km")
                    st.caption(candidate.get('날씨적합도', '날씨 미반영'))
                    reasons = candidate.get('suitability', {}).get('이유', candidate.get('날씨이유', []))
                    if reasons:
                        with st.expander('추천 이유'):
                            st.write(' · '.join(reasons))
        with st.expander('추천 지도'):
            args = recommendation['arguments']
            location = (args['user_lat'], args['user_lon']) if args.get('location_mode') in ('current','both') else None
            show_recommendation_map(args.get('attraction_id'), candidates, key=f'chat_recommendation_{message_id}', user_location=location, height=240)
    draft = result_state.get('pending_itinerary')
    if draft:
        st.markdown('**새 여행 일정 확인**')
        result = draft['result']
        for notice in result['notices']:
            st.caption(notice)
        if result['items']:
            show_chat_trip_map(result['items'], f'chat_draft_{message_id}')
            display = pd.DataFrame(result['items'])
            display['과거 적합 비율'] = display['과거적합비율'].map(lambda value: f'{value:.1%}' if pd.notna(value) else '자료 부족 · 미반영')
            st.dataframe(display[['날짜','시간','관광지명','날씨적합도','과거 적합 비율','사용일수']], hide_index=True)
        st.caption('과거 비율은 미래 예보 확률이 아닙니다. 방문 시각은 임시이며 영업시간·도로 이동시간은 별도 확인이 필요합니다.')
        status = message.get('draft_status')
        active = not status and draft == st.session_state.agent_state.get('pending_itinerary') and draft['snapshot'] == st.session_state.itinerary
        if status:
            st.caption(status)
        elif not active:
            st.caption('이전 초안 · 현재 일정이나 요청이 달라 저장할 수 없습니다.')
        else:
            save, cancel = st.columns(2)
            if save.button('확인 후 일정 저장', key=f'save_draft_{message_id}', disabled=not result['items']):
                try:
                    st.session_state.itinerary = save_itinerary_draft(st.session_state.itinerary, draft)
                    st.session_state.editor_version += 1
                    message['draft_status'] = '저장 완료'
                    clear_result()
                    st.session_state.chat_session = create_chat_session()
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
            if cancel.button('초안 취소', key=f'cancel_draft_{message_id}'):
                message['draft_status'] = '취소됨'
                st.session_state.agent_state.pop('pending_itinerary', None)
                st.rerun()
    proposal = result_state.get('pending_change')
    if proposal:
        st.markdown('**일정 변경 제안**')
        st.write(f"{proposal['before']['날짜']} {proposal['before']['시간']} · {proposal['before']['관광지명']} → {proposal['after']['관광지명']}")
        preview = [proposal['after'].copy() if row['일정ID'] == proposal['schedule_id'] else row.copy()
                   for row in proposal['snapshot'] if row['날짜'] == proposal['before']['날짜']]
        preview.sort(key=lambda row:row['시간'])
        show_recommendation_map(proposal['before']['관광지ID'], preview, key=f'change_preview_{message_id}', height=240, connect_order=True)
        for order, row in enumerate(preview, 1):
            st.caption(f"{order}. {row['시간']} · {row['관광지명']}")
        status = message.get('change_status')
        active = not status and proposal == st.session_state.agent_state.get('pending_change') and proposal['snapshot'] == st.session_state.itinerary
        if status:
            st.caption(status)
        elif not active:
            st.caption('이전 변경안 · 현재 일정이나 요청이 달라 적용할 수 없습니다.')
        else:
            apply, cancel = st.columns(2)
            if apply.button('변경 적용', key=f'confirm_change_{message_id}', type='primary'):
                try:
                    st.session_state.itinerary = apply_itinerary_change(st.session_state.itinerary, proposal)
                    st.session_state.editor_version += 1
                    message['change_status'] = '적용 완료'
                    clear_result()
                    st.session_state.chat_session = create_chat_session()
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
            if cancel.button('변경 취소', key=f'cancel_change_{message_id}'):
                message['change_status'] = '취소됨'
                st.session_state.agent_state.pop('pending_change', None)
                st.rerun()


def show_chatbot():
    title_column, reset_column = st.columns([3, 1.4])
    with title_column:
        st.subheader("NUBI와 대화하기")
    with reset_column:
        if st.button("새 대화 시작", key="reset_chat"):
            st.session_state.agent_state = {}
            st.session_state.chat_session = create_chat_session()
            st.session_state.chat_messages = []
            st.rerun()
    if not st.session_state.get('chat_results_migrated'):
        previous_answers = [row for row in st.session_state.chat_messages if row['role'] == 'assistant']
        if previous_answers and 'results' not in previous_answers[-1]:
            previous_answers[-1]['results'] = deepcopy(st.session_state.agent_state)
        st.session_state.chat_results_migrated = True
    messages = st.container(height=520, autoscroll=True, key="chat_messages")
    with messages:
        if not st.session_state.chat_messages:
            with st.chat_message("assistant"):
                st.write("안녕하세요. 어떤 여행을 계획하고 계신가요?")
        for message in st.session_state.chat_messages:
            message.setdefault('id', uuid4().hex)
            with st.chat_message(message["role"]):
                st.write(message["content"])
            if message['role'] == 'assistant':
                show_chat_results(message)

    with st.container(key="chat_composer"):
        user_query = st.chat_input("여행 날짜, 지역, 원하는 여행을 알려주세요")

    if user_query:
        st.session_state.chat_messages.append({
            "role": "user",
            "content": user_query
        })

        with messages, st.chat_message("user"):
            st.write(user_query)

        # 요청 전 정상 대화만 보관한다. 실패한 도구 호출은 복원하지 않는다.
        previous_history = st.session_state.chat_session.get_history()
        working_agent_state = deepcopy(st.session_state.agent_state)
        working_agent_state.pop("pending_change", None)
        working_agent_state.pop("pending_itinerary", None)
        previous_recommendation = working_agent_state.get("last_recommendation")
        try:
            with messages, st.spinner("NUBI가 답변을 작성하고 있어요..."):
                answer = send_message(
                    st.session_state.chat_session,
                    (f"화면에서 선택한 여행 기간: {st.session_state.travel_start.isoformat()} ~ "
                     f"{st.session_state.travel_end.isoformat()}. 새 일정 생성 시 사용자가 날짜를 말하지 않으면 이 기간을 사용하세요. "
                     f"사용자가 명시한 날짜가 우선입니다.\n사용자 질문: {user_query}"),
                    st.session_state.itinerary,
                    working_agent_state,
                )
            st.session_state.agent_state = working_agent_state

            # 답변별 결과를 복사해 다음 추천이 과거 카드를 덮어쓰지 않게 한다.
            attached = {key: deepcopy(working_agent_state[key])
                        for key in ('pending_itinerary', 'pending_change') if key in working_agent_state}
            latest = working_agent_state.get('last_recommendation')
            if latest and latest is not previous_recommendation:
                attached['last_recommendation'] = deepcopy(latest)
            message = {'id': uuid4().hex, 'role': 'assistant', 'content': answer, 'results': attached}
            st.session_state.chat_messages.append(message)
            with messages:
                with st.chat_message('assistant'):
                    st.write(answer)
                show_chat_results(message)

        except Exception as error:
            st.session_state.chat_session = create_chat_session(history=previous_history)
            # 실패한 질문만 제거하고 이전 답변과 여행 일정은 유지한다.
            st.session_state.chat_messages.pop()
            with messages:
                error_code = getattr(error, "code", None)
                if isinstance(error, ToolCallLimitError):
                    st.warning(str(error))
                elif error_code == 429:
                    st.warning("Gemini 이용 한도를 초과했습니다(429). 잠시 후 재시도하거나 Google AI Studio에서 일일·분당 사용 한도를 확인해 주세요. 이전 대화와 일정은 유지했습니다.")
                    st.info("[Google AI Studio 사용량 확인](https://ai.dev/rate-limit) · ‘내 여행’의 날씨 조회와 추천 버튼은 Gemini 없이 사용할 수 있습니다.")
                elif error_code in (401, 403):
                    st.error(f"Gemini 인증 또는 접근 권한 오류({error_code})입니다. API 키와 프로젝트 권한을 확인해 주세요.")
                elif error_code == 404:
                    st.error("설정한 Gemini 모델을 찾을 수 없거나 사용할 수 없습니다(404).")
                elif error_code == 400:
                    st.error("Gemini 요청 형식 또는 도구 설정 오류(400)입니다.")
                    detail = str(getattr(error, "message", "") or "상세 오류 메시지가 없습니다.")
                    api_key = st.secrets.get("GEMINI_API_KEY", "")
                    if api_key:
                        detail = detail.replace(api_key, "[API 키 숨김]")
                    with st.expander("오류 상세 보기", expanded=True):
                        st.text(detail)
                elif error_code in (503, 504):
                    st.warning("Gemini 응답이 지연되고 있어요. 이전 대화와 일정은 유지했습니다. 잠시 후 질문을 다시 보내 주세요.")
                    st.info("날씨만 바로 확인하려면 ‘내 여행’에서 일정을 선택하고 ‘선택한 일정 날씨 조회’를 눌러 주세요.")
                else:
                    st.error(f"답변을 받지 못했습니다. 이전 대화와 일정은 유지했습니다. ({type(error).__name__}, 코드: {error_code or '없음'})")


def change_region(region):
    st.session_state.explore_region = region
    st.session_state.visible_places = 6


def find_alternatives(place_id, place_name):
    """실제 추천 함수를 호출하고 결과를 화면 상태에 보관한다."""
    try:
        result = recommend_attractions(
            attraction_id=place_id,
            top_n=5,
            max_distance_km=30,
        )

        st.session_state.design_recommendations = result
        st.session_state.design_recommendation_source = place_name

    except ValueError as error:
        st.error(str(error))


def go_to_page(page, region=None):
    if region:
        change_region(region)
    st.session_state.navigation = page


def select_trip_target(schedule_id):
    st.session_state.trip_mode = "기존 일정 위치"
    st.session_state.trip_use_schedule = True
    st.session_state.trip_target = next(i for i, row in enumerate(st.session_state.itinerary) if row['일정ID'] == schedule_id)


# 3. 상단 로고와 메뉴
logo, space, menu = st.columns(
    [1, 1, 3],
    vertical_alignment="center"
)

with logo:
    st.markdown(
        """
        <div class="brand">nubi.</div>
        """,
        unsafe_allow_html=True,
    )

with menu:
    page = st.segmented_control(
        "메뉴",
        ["홈", "지역 탐색", "내 여행", "AI"],
        default="홈",
        label_visibility="collapsed",
        key="navigation",
    ) or "홈"

st.divider()

# 4. 홈 화면
if page == "홈":
    st.html("""
        <div class="hero">
            <div class="hero-label">PLAN YOUR TRIP</div>
            <div class="hero-title">어디로 떠나볼까요?</div>
            <div class="hero-description">
                날씨와 취향에 맞춰 나만의 여행을 완성하세요.
            </div>

            <div class="hero-steps">
                <div class="hero-step">
                    <div class="step-number">STEP 01</div>
                    <div class="step-title">지역 탐색</div>
                    <div class="step-description">
                        여행할 지역을 선택하고 관광지를 둘러보세요.
                    </div>
                </div>

                <div class="hero-step">
                    <div class="step-number">STEP 02</div>
                    <div class="step-title">일정 만들기</div>
                    <div class="step-description">
                        여행 날짜를 정하고 관광지를 담아보세요.
                    </div>
                </div>

                <div class="hero-step">
                    <div class="step-number">STEP 03</div>
                    <div class="step-title">AI 추천</div>
                    <div class="step-description">
                        날씨에 맞는 관광지를 추천받고 일정을 조정하세요.
                    </div>
                </div>
            </div>
        </div>
    """)
    st.subheader("지역 탐색")
    for column, region_name, description in zip(st.columns(3), ['춘천', '강릉', '속초'], ['호수와 자연', '바다와 여유', '산과 바다']):
        with column, st.container(border=True, key=f"home_region_{region_name}"):
            local_places = attractions[attractions['지역'] == region_name]
            image_dir = Path(__file__).resolve().parent / 'assets/images'
            for _, place in local_places.iterrows():
                if any((image_dir / f"{place['관광지ID']}{ext}").is_file() for ext in ('.jpg', '.png')):
                    show_place(place, region_title=region_name)
                    break
            st.button(region_name, key=f'home_{region_name}', on_click=go_to_page,
                      args=('지역 탐색', region_name), use_container_width=True)
            st.caption(description)
    with st.container(key='home_ai'):
        st.caption('NUBI AI')
        st.subheader('여행 계획이 고민되나요?')
        st.button('AI에게 물어보기', key='home_ai_button', on_click=go_to_page, args=('AI',))

# 5. 지역 탐색 화면
elif page == "지역 탐색":
    st.html('<div class="page-kicker">EXPLORE DESTINATIONS</div>')
    st.header("새로운 여행지를 발견하세요.")
    st.write("마음이 향하는 지역을 선택하고 여행을 시작해 보세요.")
    region = st.session_state.explore_region
    with st.container(key="region_picker"):
        st.markdown("**여행 날짜**")
        st.session_state.travel_start_input = st.session_state.travel_start
        st.session_state.travel_end_input = st.session_state.travel_end
        start_column, end_column = st.columns(2)
        with start_column:
            st.date_input("여행 시작일", key="travel_start_input", on_change=save_travel_dates)
        with end_column:
            st.date_input("여행 종료일", key="travel_end_input", min_value=st.session_state.travel_start,
                          on_change=save_travel_dates)
        st.divider()
        st.markdown("**여행 지역**")
        for offset in range(0, len(regions), 7):
            columns = st.columns(7)
            for column, region_name in zip(columns, regions[offset:offset + 7]):
                with column:
                    st.button(region_name, key=f"region_{region_name}",
                              type="primary" if region_name == region else "secondary",
                              on_click=change_region, args=(region_name,), use_container_width=True)
        st.divider()
        st.markdown("**여행 테마**")
        themes = ["전체"] + sorted(attractions["테마명"].dropna().unique())
        theme = st.session_state.explore_theme
        for offset in range(0, len(themes), 4):
            for column, theme_name in zip(st.columns(4), themes[offset:offset + 4]):
                with column:
                    st.button(theme_name, key=f"theme_{theme_name}",
                              type="primary" if theme_name == theme else "secondary",
                              on_click=change_theme, args=(theme_name,), use_container_width=True)
    places = attractions[attractions["지역"] == region]
    if theme != "전체":
        places = places[places["테마명"] == theme]
    st.subheader(f"{region} 여행지")
    st.caption(f"{len(places)}곳 · {theme} · {st.session_state.travel_start:%Y.%m.%d} ~ {st.session_state.travel_end:%Y.%m.%d}")
    if places.empty:
        st.info("선택한 테마에 해당하는 관광지가 없습니다.")
    visible = places.head(st.session_state.visible_places)
    with st.container(key="place_grid"):
        for offset in range(0, len(visible), 3):
            columns = st.columns(3, gap="medium")
            for column, (_, place) in zip(columns, visible.iloc[offset:offset + 3].iterrows()):
                place_id, place_name = place["관광지ID"], place["관광지명"]
                with column, st.container(border=True, key=f"place_{place_id}"):
                    show_place(place)
                    already_saved = place_id in {row['관광지ID'] for row in st.session_state.itinerary}
                    if st.button("담기 완료" if already_saved else "내 여행에 담기", key=f"save_{place_id}",
                                 disabled=already_saved, type="primary", use_container_width=True):
                        add_schedule(place_id, st.session_state.travel_start, time(10, 0))
                        st.rerun()


    if len(places) > st.session_state.visible_places:
        if st.button("여행지 더 보기", use_container_width=True):
            st.session_state.visible_places += 6
            st.rerun()
    with st.container(key='explore_ai'):
        st.subheader('다른 여행지도 찾아볼까요?')
        st.write('취향과 거리를 고려해 여행지를 추천해 드려요.')
        st.button('AI에게 물어보기', on_click=go_to_page, args=('AI',), type='primary')


# 6. 일정 입력, 수정과 대체 관광지 추천
elif page == "내 여행":
    if "trip_notice" in st.session_state:
        st.success(st.session_state.pop("trip_notice"))
    st.html('<div class="page-kicker">MY JOURNEY</div>')
    st.header("나의 여행")
    st.write("여행의 흐름을 한눈에 보고, 날씨와 취향에 맞게 일정을 다듬어보세요.")
    trip = st.session_state.itinerary
    if trip:
        days = sorted({item["날짜"] for item in trip})
        trip_regions = sorted({str(attractions.loc[attractions["관광지ID"] == item["관광지ID"], "지역"].iloc[0])
                               for item in trip if item["관광지ID"] in names})
        st.html('<div class="trip-summary">'
                f'<div><small>여행 기간</small><strong>{escape(days[0])} — {escape(days[-1])}</strong></div>'
                f'<div><small>방문 관광지</small><strong>{len(trip)}곳</strong></div>'
                f'<div><small>여행 지역</small><strong>{escape(" · ".join(trip_regions))}</strong></div></div>')
    timeline, settings_column = st.columns([62, 38], gap="large")
    with settings_column, st.container(key='recommend_panel'):
        st.subheader('여행지 추천')
        purpose = st.segmented_control('추천 목적', ['새로운 여행지', '대체 여행지'], default='새로운 여행지', key='recommend_purpose', label_visibility='collapsed', width='stretch') or '새로운 여행지'
        is_new = purpose == '새로운 여행지'
        st.caption('담아둔 여행지와 비슷한 새로운 장소를 찾아보세요.' if is_new else '기존 일정의 관광지를 다른 장소로 변경합니다.')
        if not trip:
            st.info('지역 탐색에서 여행지를 먼저 담아주세요.')
        else:
            saved_ids = list(dict.fromkeys(row['관광지ID'] for row in trip))
            mode, user_lat, user_lon = 'itinerary', None, None
            item = None
            if is_new:
                basis = st.selectbox('기준 관광지', ['all'] + saved_ids, format_func=lambda value: '담은 관광지 전체' if value == 'all' else names[value])
                selected_date = st.date_input('방문 예정 날짜', value=st.session_state.travel_start, min_value=st.session_state.travel_start, max_value=st.session_state.travel_end, key='plan_date')
                visit_time = '10:00'
                source_ids = saved_ids if basis == 'all' else [basis]
            else:
                sid = st.selectbox('변경할 기존 일정', [row['일정ID'] for row in trip],
                                  format_func=lambda value: next(f"{row['날짜']} {row['시간']} · {row['관광지명']}" for row in trip if row['일정ID'] == value))
                item = next(row for row in trip if row['일정ID'] == sid)
                basis = sid
                source_ids = [item['관광지ID']]
                selected_date, visit_time = date.fromisoformat(item['날짜']), item['시간']
                modes = {'기존 관광지 주변':'itinerary', '현재 위치 주변':'current', '두 위치 모두 고려':'both'}
                mode = modes[st.radio('추천 위치 기준', list(modes), key='replacement_location')]
                if mode in ('current', 'both'):
                    st.caption('실제 현재 위치의 좌표를 입력하세요. 자동으로 수집하지 않습니다.')
                    lat_column, lon_column = st.columns(2)
                    user_lat = lat_column.number_input('위도', -90.0, 90.0, 38.244892, format='%.6f')
                    user_lon = lon_column.number_input('경도', -180.0, 180.0, 128.572088, format='%.6f')
                if st.button('선택한 일정 날씨 조회'):
                    with st.spinner('방문 시간의 예보를 확인하고 있어요...'):
                        forecast = get_attraction_weather(item['관광지ID'], item['날짜'], item['시간'])
                    st.session_state.setdefault('trip_weather', {})[(item['관광지ID'], item['날짜'], item['시간'])] = forecast
                forecast = st.session_state.get('trip_weather', {}).get((item['관광지ID'], item['날짜'], item['시간']))
                if forecast:
                    with st.expander('조회한 날씨'):
                        if forecast['status'] == 'unavailable':
                            st.info(forecast['message'])
                        else:
                            st.write(forecast['weather_description'])
                            st.caption(f"예보 {forecast['forecast_time']} · 출처 Open-Meteo")
                            st.dataframe(pd.DataFrame([{'항목': key, '값': str(value), '단위':forecast['units'].get(key, '')} for key, value in forecast['values'].items()]), hide_index=True)
            if is_new:
                max_distance = 30.0
                indoor = '전체'
            else:
                max_distance = None
                if st.checkbox('최대 거리 설정', value=True):
                    max_distance = st.number_input('최대 거리(km)', min_value=1.0, value=30.0, step=5.0)

                indoor = st.segmented_control('실내외 조건', ['전체', '실내', '실외'],
                                  default='전체', key='recommend_indoor', width='stretch') or '전체'
            weather_supported = mode == 'itinerary'
            use_weather = st.checkbox('방문 날짜의 날씨 반영', value=False, disabled=not weather_supported)
            use_weather = use_weather and weather_supported
            if not weather_supported:
                st.caption('현재 위치 기반 추천에서는 날씨를 반영하지 않습니다.')
            top_n = st.slider('추천 개수', 1, 10, 4)
            month, include_normal = None, False
            if not is_new and not use_weather:
                with st.expander('과거 월별 규칙 테스트'):
                    if st.checkbox('과거 월별 날씨 조건 적용'):
                        available = sorted(pd.read_csv(DATA_PATH, usecols=['일시'])['일시'].dropna().unique())
                        month = st.selectbox('참고할 월', available)
                        include_normal = st.checkbox('보통 후보로 보충')
                        st.caption('방문 날짜의 예보가 아닌 과거 월별 규칙 테스트입니다.')
            context = (purpose, deepcopy(trip), basis, selected_date.isoformat(), mode, user_lat, user_lon, max_distance, indoor, use_weather, top_n, month, include_normal)
            if st.button(f'{purpose} 추천받기', type='primary', use_container_width=True):
                combined, notices = [], []
                now = datetime.now(KST)
                visit = datetime.combine(selected_date, time.fromisoformat(visit_time), tzinfo=KST)
                forecast_range = visit > now and selected_date <= now.date() + timedelta(days=15)
                try:
                    with st.spinner('추천 관광지를 찾고 있어요...'):
                        for source_id in source_ids:
                            source = attractions[attractions['관광지ID'] == source_id].iloc[0]
                            if use_weather and forecast_range:
                                weather_result = recommend_weather_places(source_id, selected_date.isoformat(), visit_time,
                                    top_n=10 if is_new else top_n, max_distance_km=max_distance,
                                    indoor_preference=None if indoor == '전체' else indoor)
                                rows = weather_result['items']
                                notices.append(f"{visit_time} 시간별 예보 · Open-Meteo · " + weather_result['message'])
                                # 조회 실패를 과거 예보나 적합으로 바꾸지 않는다.
                            elif is_new or (use_weather and not forecast_range):
                                candidates = recommend_trip_candidates(source['지역'], selected_date.isoformat(),
                                    preferred_theme=source['테마명'], previous_id=source_id,
                                    excluded_ids=saved_ids if is_new else [source_id])
                                if not use_weather:
                                    candidates['추천점수'] = candidates['기본점수']
                                    candidates = candidates.sort_values(['추천점수', '거리_km', '관광지ID'], ascending=[False, True, True])
                                    candidates['과거적합비율'] = None
                                if max_distance is not None:
                                    candidates = candidates[candidates['거리_km'] <= max_distance]
                                if indoor != '전체':
                                    candidates = candidates[candidates['실내구분'] == indoor]
                                rows = candidates.head(top_n).to_dict('records')
                                notices.append('같은 지역의 과거 적합 비율·테마·거리 기반 추천입니다. 과거 비율은 미래 예보 확률이 아닙니다.' if use_weather else '같은 지역의 테마·거리 기반 추천입니다. 날씨는 반영하지 않았습니다.')
                            else:
                                rows = recommend_attractions(source_id, top_n=top_n, location_mode=mode,
                                    user_lat=user_lat, user_lon=user_lon, max_distance_km=max_distance,
                                    indoor_preference=None if indoor == '전체' else indoor,
                                    month=month, include_normal=include_normal).to_dict('records')
                                notices.append(f'{month} 과거 월별 규칙 테스트' if month else '테마·거리 기반 추천 · 날씨 미반영')
                            for row in rows:
                                if not is_new or row['관광지ID'] not in saved_ids:
                                    row['기준관광지명'] = source['관광지명']
                                    combined.append(row)
                    if is_new and combined:
                        # 각 기준 장소의 기존 순위를 합치고, 같은 후보는 한 번만 보여준다.
                        combined.sort(key=lambda row: (0 if row.get('날씨적합도') == '적합' else 1, -row['추천점수'], row['거리_km']))
                        seen, unique = set(), []
                        for row in combined:
                            if row['관광지ID'] not in seen:
                                unique.append(row)
                                seen.add(row['관광지ID'])
                        combined = unique[:top_n]
                    st.session_state.trip_recommendation = {'context':context, 'items':combined, 'notices':list(dict.fromkeys(notices))}
                    st.session_state.pop('similar_add_open', None)
                    st.session_state.pop('trip_change_proposal', None)
                except ValueError as error:
                    st.error(str(error))
                    st.session_state.pop('trip_recommendation', None)
            stored = st.session_state.get('trip_recommendation')
            if stored and stored['context'] == context:
                with st.container(height=420, key='similar_results'):
                    for notice in stored['notices']:
                        st.caption(notice)
                    if not stored['items']:
                        st.info('조건에 맞는 관광지가 없습니다.')
                    for rank, candidate in enumerate(stored['items'], 1):
                        place_id = candidate['관광지ID']
                        show_place(attractions[attractions['관광지ID'] == place_id].iloc[0])
                        st.caption(f"추천 {rank} · {candidate['거리_km']:.1f}km · 테마 유사도 {candidate['테마유사도']:.2f}")
                        st.caption(candidate.get('날씨적합도', '과거 자료 참고' if use_weather else '날씨 미반영'))
                        ratio = candidate.get('과거적합비율')
                        if pd.notna(ratio):
                            st.caption(f'과거 적합 비율 {ratio:.1%} · 미래 예보 확률 아님')
                        reasons = candidate.get('suitability', {}).get('이유', [])
                        if reasons:
                            st.caption(' · '.join(reasons))
                        if is_new:
                            added = place_id in saved_ids
                            if st.button('추가 완료' if added else '내 여행에 추가', key=f'open_similar_{place_id}', disabled=added):
                                st.session_state.similar_add_open = place_id
                            if not added and st.session_state.get('similar_add_open') == place_id:
                                with st.form(f'similar_add_{place_id}'):
                                    add_date = st.date_input('방문 날짜', value=selected_date, min_value=st.session_state.travel_start, max_value=st.session_state.travel_end)
                                    add_time = st.time_input('방문 시간', value=time(10, 0))
                                    if st.form_submit_button('일정에 추가하기'):
                                        add_schedule(place_id, add_date, add_time)
                                        new_context = list(context)
                                        new_context[1] = deepcopy(st.session_state.itinerary)
                                        stored['context'] = tuple(new_context)
                                        st.session_state.trip_recommendation = stored
                                        st.session_state.pop('similar_add_open', None)
                                        st.rerun()
                        elif st.button('일정 변경', key=f'replace_{place_id}'):
                            temporary_state = {'last_recommendation': {'snapshot':deepcopy(trip), 'items':stored['items'],
                                'arguments':{'attraction_id':item['관광지ID']}, 'tool':'recommend_places'}}
                            propose_itinerary_change(item['일정ID'], rank, trip, temporary_state)
                            st.session_state.trip_change_proposal = temporary_state['pending_change']
                        st.divider()
                    proposal = st.session_state.get('trip_change_proposal')
                    if not is_new and proposal:
                        st.write(f"{proposal['before']['관광지명']} → {proposal['after']['관광지명']}")
                        st.caption('날짜와 시간을 유지합니다. 확인해야 변경됩니다.')
                        if st.button('변경 확정', type='primary'):
                            try:
                                st.session_state.itinerary = apply_itinerary_change(trip, proposal)
                                st.session_state.editor_version += 1
                                clear_result()
                                st.session_state.pop('trip_change_proposal', None)
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))
                        if st.button('변경 취소', key='trip_change_cancel'):
                            st.session_state.pop('trip_change_proposal', None)
                            st.rerun()
                    if not is_new and stored['items']:
                        with st.expander('추천 지도'):
                            show_recommendation_map(item['관광지ID'], stored['items'], key='trip_recommend_map', height=260,
                                user_location=(user_lat,user_lon) if mode in ('current','both') else None)


    with timeline, st.container(key="trip_timeline"):
        st.subheader("여행 일정")
        if not st.session_state.itinerary:
            st.info("아직 담은 여행지가 없어요. 지역 탐색이나 일정 추가에서 첫 여행지를 골라보세요.")
        for day_number, day in enumerate(sorted({x["날짜"] for x in st.session_state.itinerary}), 1):
            st.html(f'<div class="day-label">DAY {day_number:02d}<small>{escape(day)} · {"월화수목금토일"[date.fromisoformat(day).weekday()]}요일</small></div>')
            day_items = sorted([x for x in st.session_state.itinerary if x["날짜"] == day], key=lambda x:x["시간"])
            for item in day_items:
                sid = item["일정ID"]
                with st.container(border=True, key=f"stop_{sid}"):
                    st.html(f'<div class="timeline-time">{escape(item["시간"])}</div>')
                    place = attractions[attractions["관광지ID"] == item["관광지ID"]]
                    details, edit_button = st.columns([4, 1.4], vertical_alignment='center')
                    with details:
                        if not place.empty:
                            show_place(place.iloc[0], compact=True)
                    with edit_button:
                        if st.button('일정 수정', key=f'edit_open_{sid}'):
                            st.session_state.pop('delete_confirm', None)
                            st.session_state.editing_schedule = sid
                    forecast = st.session_state.get("trip_weather", {}).get((item["관광지ID"], day, item["시간"]))
                    weather_result = st.session_state.get("weather_map_result")
                    if not forecast and weather_result:
                        context = weather_result["context"]
                        if context[1:] == (day, item["시간"], item["관광지ID"]):
                            forecast = weather_result["result"]["source"]["forecast"]
                    if forecast:
                        if forecast["status"] == "unavailable":
                            st.caption(forecast["message"])
                        elif not place.empty:
                            judgement = judge_hourly(forecast, place.iloc[0]["실내구분"])
                            st.write(f"{forecast['weather_description']} · {judgement['판정']}")
                            st.caption(" · ".join(judgement["이유"]))
                            st.caption(f"예보 {forecast['forecast_time']} · [Open-Meteo](https://open-meteo.com/)")
                    else:
                        st.caption("날씨 미조회")
            with st.expander(f"{day_number}일차 지도", expanded=False):
                show_recommendation_map(None, day_items, key=f"trip_map_{day}", height=280, connect_order=True)
        with st.expander("일정 한 번에 편집"):
            # 4. 일정 수정: 이름을 선택하면 ID도 함께 바꿔서 저장
            if st.session_state.itinerary:
                rows = [{"날짜": date.fromisoformat(item["날짜"]), "시간": item["시간"],
                         "관광지": labels[item["관광지ID"]]} for item in st.session_state.itinerary]
                with st.form("edit_schedule"):
                    edited = st.data_editor(
                        pd.DataFrame(rows), hide_index=True, num_rows="dynamic",
                        key=f"schedule_editor_{st.session_state.editor_version}",
                        column_config={
                            "날짜": st.column_config.DateColumn("날짜", required=True),
                            "시간": st.column_config.TextColumn("시간", help="예: 10:00 (24시간 형식)", required=True),
                            "관광지": st.column_config.SelectboxColumn("관광지", options=list(ids_by_label), required=True),
                        },
                    )
                    save = st.form_submit_button("일정 수정 저장")
                if save:
                    try:
                        updated = []
                        for _, row in edited.iterrows():
                            if row.isna().any():
                                raise ValueError("날짜, 시간, 관광지를 모두 입력해 주세요.")
                            parsed_time = datetime.strptime(str(row["시간"]).strip(), "%H:%M")
                            place_id = ids_by_label.get(row["관광지"])
                            if place_id is None:
                                raise ValueError("목록에 있는 관광지를 선택해 주세요.")
                            updated.append({
                                "일정ID": uuid4().hex, "날짜": pd.Timestamp(row["날짜"]).date().isoformat(),
                                "시간": parsed_time.strftime("%H:%M"),
                                "관광지ID": place_id, "관광지명": names[place_id],
                            })
                        st.session_state.itinerary = updated
                        st.session_state.editor_version += 1
                        clear_result()
                        st.rerun()
                    except (ValueError, TypeError):
                        st.error("날짜와 관광지를 확인하고 시간을 10:00 같은 형식으로 입력해 주세요.")
                st.caption("표를 편집한 뒤 ‘일정 수정 저장’을 눌러 주세요. 일정은 현재 세션에만 저장됩니다.")
            else:
                st.info("일정을 추가하거나 아래에서 기준 관광지를 직접 선택하세요.")




    if st.session_state.get('editing_schedule'):
        edit_trip_item(st.session_state.editing_schedule)

# 7. AI 전용 화면
else:
    st.html('<div class="page-kicker">YOUR TRAVEL COMPANION</div>')
    st.header("NUBI AI")
    st.write("여행 일정을 함께 만들고, 날씨에 맞는 대체 여행지를 찾아보세요.")
    trip_panel, chat_panel = st.columns([28, 72], gap='medium')
    with trip_panel, st.container(border=True, key="ai_trip"):
        st.subheader('내 여행')
        saved = st.session_state.itinerary
        if saved:
            saved_regions = sorted({str(attractions.loc[attractions['관광지ID'] == row['관광지ID'], '지역'].iloc[0]) for row in saved if row['관광지ID'] in names})
            st.caption(' · '.join(saved_regions))
            for number, day in enumerate(sorted({row['날짜'] for row in saved}), 1):
                st.html(f'<div class="mini-day">DAY {number:02d} · {escape(day)}</div>')
                rows = sorted([row for row in saved if row['날짜'] == day], key=lambda row: row['시간'])
                for order, row in enumerate(rows, 1):
                    st.html(f'<div class="mini-stop"><small>{order}. {escape(row["시간"])}</small>{escape(row["관광지명"])}</div>')
            show_chat_trip_map(saved, 'chat_saved_map', height=200)
        else:
            st.caption('저장한 일정이 없어요. 여행 날짜와 지역을 알려주세요.')
        st.button('내 여행 자세히 보기', on_click=go_to_page, args=('내 여행',), use_container_width=True)
    with chat_panel, st.container(border=True, key='ai_panel'):
        show_chatbot()
# 페이지 하단 공통 안내
st.divider()

with st.container(key="nubi_footer"):
    left, right = st.columns([7, 3])

    with left:
        st.html('<div class="footer-brand">nubi.</div>')
        st.caption("© 2026 NUBI")

    with right:
        if st.button("사진 출처 및 이용 안내", key="photo_sources"):
            show_photo_sources()