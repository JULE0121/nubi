"""챗봇에서 사용할 일정 조회와 관광지 추천 도구.

일정은 app.py에서 st.session_state.itinerary를 전달받는다.
이 파일에서는 Gemini를 호출하거나 저장된 일정을 변경하지 않는다.
"""

import json
from datetime import date, datetime, timedelta

import pandas as pd
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

from src.itinerary import propose_itinerary_change
from src.attractions import load_attractions
from src.weather import judge_hourly, HOURLY_VERSION

from src.recommend import recommend_attractions, recommend_trip_candidates
from src.weather_api import get_attraction_weather, KST


def get_itinerary(itinerary: list[dict]) -> dict:
    """현재 세션의 일정을 복사해서 반환한다. 빈 목록이면 일정이 없는 상태다."""
    return {
        "count": len(itinerary),
        "items": deepcopy(itinerary),
        "message": "저장된 여행 일정입니다." if itinerary else "저장된 여행 일정이 없습니다.",
    }


def recommend_places(
    attraction_id: str | None = None,
    top_n: int = 5,
    location_mode: str = "itinerary",
    user_lat: float | None = None,
    user_lon: float | None = None,
    max_distance_km: float | None = 10.0,
    indoor_preference: str | None = None,
    month: str | None = None,
    include_normal: bool = False,
) -> dict:
    """기존 알고리즘으로 대체 관광지를 추천한다. 일정은 변경하지 않는다.

    attraction_id에는 실제 관광지ID를 사용한다.
    location_mode는 itinerary, current, both 중 하나다.
    indoor_preference는 실내, 실외 또는 None(전체)이다.
    month는 과거 월별 초안 테스트용 YYYY-MM이며 실제 여행일의 예보가 아니다.
    """
    result = recommend_attractions(
        attraction_id=attraction_id,
        top_n=top_n,
        location_mode=location_mode,
        user_lat=user_lat,
        user_lon=user_lon,
        max_distance_km=max_distance_km,
        indoor_preference=indoor_preference,
        month=month,
        include_normal=include_normal,
    )
    # DataFrame을 일반 목록으로 바꾸며, 결측값은 JSON의 null로 처리한다.
    items = json.loads(result.to_json(orient="records", force_ascii=False))
    return {
        "count": len(items),
        "items": items,
        "weather_basis": (
            f"{month} 월별 초안 테스트. 실제 여행 날짜의 예보가 아닙니다."
            if month else "날씨 미반영. 실시간 날씨를 조회하지 않았습니다."
        ),
        "distance_basis": "좌표로 계산한 직선거리이며 실제 도로 이동거리가 아닙니다.",
        "message": (
            "추천 후보입니다. 저장된 일정은 변경하지 않았습니다."
            if items else "조건에 맞는 후보가 없습니다. 거리나 실내외 조건을 조정해 주세요."
        ),
    }


def execute_tool(name: str, arguments: dict, itinerary: list[dict], agent_state=None) -> dict:
    """허용한 도구만 실행한다. itinerary는 모델이 아닌 앱에서 전달한다.

    잘못된 호출 조건은 챗봇이 설명할 수 있도록 오류로 반환한다.
    파일 누락 등 실행 환경의 오류는 숨기지 않고 호출한 쪽에 전달한다.
    """
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "도구 인자는 딕셔너리여야 합니다."}
    try:
        if name == "propose_itinerary_change":
            if agent_state is None:
                raise ValueError("대화의 추천 기록이 없습니다.")
            if set(arguments) != {"schedule_id", "recommendation_rank"}:
                raise ValueError("일정ID와 추천 순위만 전달해 주세요.")
            result = propose_itinerary_change(arguments["schedule_id"], arguments["recommendation_rank"], itinerary, agent_state)
        elif name == "generate_itinerary":
            if agent_state is None:
                raise ValueError("일정 초안을 보관할 대화 상태가 없습니다.")
            result = generate_itinerary(**arguments)
            agent_state.pop("pending_change", None)
            agent_state.pop("last_recommendation", None)
            agent_state['pending_itinerary'] = {
                'snapshot': deepcopy(itinerary), 'result': deepcopy(result)
            }
        elif name == "get_itinerary":
            if arguments:
                raise ValueError("일정 조회에는 추가 인자가 필요하지 않습니다.")
            result = get_itinerary(itinerary)
        elif name == "get_attraction_weather":
            result = get_attraction_weather(**arguments)
        elif name == "check_itinerary_weather":
            result = check_itinerary_weather(**arguments)
        elif name == "recommend_weather_places":
            result = recommend_weather_places(**arguments)
        elif name == "recommend_places":
            result = recommend_places(**arguments)
        else:
            return {"ok": False, "error": f"지원하지 않는 도구입니다: {name}"}
    except (ValueError, TypeError) as error:
        return {"ok": False, "error": str(error)}
    if agent_state is not None and name in ("recommend_places", "recommend_weather_places"):
        agent_state["last_recommendation"] = {
            "tool": name, "arguments": deepcopy(arguments), "items": deepcopy(result["items"]),
            "snapshot": deepcopy(itinerary),
        }
        agent_state.pop("pending_change", None)
    return {"ok": True, "result": result}


def check_itinerary_weather(attraction_id: str, visit_date: str, visit_time: str) -> dict:
    """실제 관광지ID와 방문 날짜(YYYY-MM-DD)·시간(HH:MM)의 예보와 적합도를 반환한다."""
    places = load_attractions()
    selected = places[places["관광지ID"] == attraction_id]
    if selected.empty:
        raise ValueError(f"관광지를 찾을 수 없습니다: {attraction_id}")
    forecast = get_attraction_weather(attraction_id, visit_date, visit_time)
    return {"forecast": forecast, "suitability": judge_hourly(forecast, selected.iloc[0]["실내구분"])}


def recommend_weather_places(
    attraction_id: str, visit_date: str, visit_time: str,
    top_n: int = 4, max_distance_km: float = 10.0,
    indoor_preference: str | None = None, include_normal: bool = True,
) -> dict:
    """방문 시간의 후보별 예보로 필터링하여 추천한다. 일정은 변경하지 않는다.

    기존 점수 상위 20곳에 같은 거리 안의 실내 후보 최대 5곳을 보완한다. 적합 우선이며 부족할 때만 보통으로 보충한다.
    부적합·판단보류는 제외한다. 날짜는 YYYY-MM-DD, 시간은 한국 HH:MM이다.
    """
    if isinstance(top_n, bool) or not isinstance(top_n, int) or not 1 <= top_n <= 10:
        raise ValueError("추천 개수는 1~10 사이의 정수여야 합니다.")
    if not isinstance(include_normal, bool):
        raise ValueError("보통 후보 포함 여부는 True 또는 False여야 합니다.")
    source = check_itinerary_weather(attraction_id, visit_date, visit_time)
    if source["forecast"]["status"] == "unavailable":
        return {"source": source, "items": [], "count": 0, "message": "원래 일정의 예보를 조회할 수 없어 날씨 기반 추천을 진행하지 않았습니다."}
    candidates = recommend_attractions(
        attraction_id, top_n=20, max_distance_km=max_distance_km, indoor_preference=indoor_preference,
    )
    if indoor_preference is None:
        indoor = recommend_attractions(
            attraction_id, top_n=5, max_distance_km=max_distance_km, indoor_preference="실내",
        )
        candidates = pd.concat([candidates, indoor]).drop_duplicates('관광지ID')
        candidates = candidates.sort_values(['추천점수', '거리_km', '관광지ID'], ascending=[False, True, True])
    rows = json.loads(candidates.to_json(orient="records", force_ascii=False))
    def assess(row):
        forecast = get_attraction_weather(row["관광지ID"], visit_date, visit_time)
        judgement = judge_hourly(forecast, row["실내구분"])
        return {**row, "날씨적합도": judgement["판정"], "suitability": judgement, "forecast": forecast}
    # 한 번에 최대 4개 요청. map은 기존 점수 순서를 유지한다.
    with ThreadPoolExecutor(max_workers=4) as pool:
        checked = list(pool.map(assess, rows))
    suitable = [r for r in checked if r["날씨적합도"] == "적합"]
    normal = []
    if include_normal:
        normal = [row for row in checked if row["날씨적합도"] == "보통"]
    items = (suitable + normal)[:top_n]
    excluded_counts = {"부적합": 0, "판단보류": 0}
    for row in checked:
        label = row["날씨적합도"]
        if label in excluded_counts:
            excluded_counts[label] += 1
    return {
        "source": source, "count": len(items), "items": items,
        "checked_count": len(checked),
        "excluded_counts": excluded_counts,
        "scope": "거리·테마 상위 20곳과 실내 보완 후보를 합친 최대 25곳의 예보를 확인했습니다. 전체 관광지의 최적 결과를 보장하지 않습니다.",
        "message": "적합 우선, 같은 판정에서는 기존 테마·거리 점수순입니다. 일정은 변경하지 않았습니다.",
        "source_url": "https://open-meteo.com/", "rule_version": HOURLY_VERSION,
    }


def generate_itinerary(region: str, start_date: str, end_date: str,
                       preferred_theme: str | None = None, places_per_day: int = 3) -> dict:
    """시군·기간(YYYY-MM-DD)·테마로 1~7일 일정 초안을 만든다. 저장하지 않는다.

    하루 1~3곳, 방문 시각은 10시·13시·16시이다. 실제 영업시간과 도로 이동시간은 미확인이다.
    선호 테마는 자연/힐링, 캠핑/스포츠, 종교/역사/전통, 문화/예술, 체험/학습/산업, 쇼핑/놀이 중 선택한다.
    """
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    now = datetime.now(KST)
    days = (end - start).days + 1
    if start < now.date() or not 1 <= days <= 7:
        raise ValueError('오늘 이후의 날짜로 1~7일 여행을 지정해 주세요.')
    if isinstance(places_per_day, bool) or not isinstance(places_per_day, int) or not 1 <= places_per_day <= 3:
        raise ValueError('하루 방문 수는 1~3곳으로 지정해 주세요.')
    items = []
    used = []
    notices = []
    previous_id = None
    for offset in range(days):
        day = start + timedelta(days=offset)
        for visit_time in ['10:00', '13:00', '16:00'][:places_per_day]:
            visit = datetime.fromisoformat(f'{day}T{visit_time}').replace(tzinfo=KST)
            if visit <= now:
                notices.append(f'{day} {visit_time}: 이미 지난 시각이라 제외했습니다.')
                continue
            candidates = recommend_trip_candidates(region, day.isoformat(), preferred_theme, previous_id, used)
            if candidates.empty:
                notices.append(f'{day} {visit_time}: 중복 없이 넣을 관광지가 부족합니다.')
                continue
            chosen = None
            weather_label = '예보 범위 밖'
            reasons = []
            if day <= now.date() + timedelta(days=15):
                # 요청 수를 제한하되 실내 후보가 빠지지 않도록 따로 포함한다.
                shortlist = pd.concat([candidates.head(3),
                    candidates[candidates['실내구분'] == '실내'].head(2)])
                shortlist = shortlist.drop_duplicates('관광지ID')
                records = json.loads(shortlist.to_json(orient='records', force_ascii=False))
                def assess_plan(row):
                    forecast = get_attraction_weather(row['관광지ID'], day.isoformat(), visit_time)
                    judgement = judge_hourly(forecast, row['실내구분'])
                    return row, judgement
                with ThreadPoolExecutor(max_workers=4) as pool:
                    checked = list(pool.map(assess_plan, records))
                # 적합 우선, 같은 판정에서는 과거·테마·거리 점수순이다.
                for label in ['적합', '보통']:
                    accepted = [(row, judgement) for row, judgement in checked if judgement['판정'] == label]
                    if accepted:
                        chosen, judgement = max(accepted, key=lambda pair: pair[0]['추천점수'])
                        weather_label = label
                        reasons = judgement['이유']
                        break
                if chosen is None:
                    unknown = [row for row, judgement in checked if judgement['판정'] == '판단보류']
                    if unknown:
                        chosen = max(unknown, key=lambda row: row['추천점수'])
                        weather_label = '판단보류'
                        notices.append(f'{day} {visit_time}: 예보 확인이 필요합니다. 임시 후보입니다.')
                    else:
                        notices.append(f'{day} {visit_time}: 확인한 후보가 모두 부적합이라 비워 두었습니다.')
                        continue
            else:
                chosen = json.loads(candidates.head(1).to_json(orient='records', force_ascii=False))[0]
            items.append({
                '날짜': day.isoformat(), '시간': visit_time,
                '관광지ID': chosen['관광지ID'], '관광지명': chosen['관광지명'],
                '테마명': chosen['테마명'], '실내구분': chosen['실내구분'],
                '날씨적합도': weather_label, '날씨이유': reasons,
                '과거적합비율': chosen['과거적합비율'], '사용일수': chosen['사용일수'],
                '전체기록일수': chosen['전체기록일수'], '거리_km': chosen['거리_km'],
                '추천점수': chosen['추천점수'],
            })
            previous_id = chosen['관광지ID']
            used.append(previous_id)
    return {'items': items, 'count': len(items), 'notices': notices,
            'requested_count': days * places_per_day,
            'message': '일정 초안입니다. 확인 후 저장 버튼을 눌러야 기존 일정에 추가됩니다.',
            'basis': '과거 방문 월 적합 비율은 참고값이며 예보 확률이 아닙니다. 자료가 부족하면 점수 반영을 생략합니다. 예보 범위 안에서는 각 방문 시각 상위 최대 5곳을 확인합니다.',
            'limitations': '시각은 임시 배정입니다. 영업시간·도로 이동시간·식사·숙소는 반영하지 않았습니다.',
            'weather_source': 'https://open-meteo.com/'}
