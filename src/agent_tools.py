"""챗봇에서 사용할 일정 조회와 관광지 추천 도구.

일정은 app.py에서 st.session_state.itinerary를 전달받는다.
이 파일에서는 Gemini를 호출하거나 저장된 일정을 변경하지 않는다.
"""

from copy import deepcopy
import json

from src.recommend import recommend_attractions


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
    max_distance_km: float | None = 30.0,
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


def execute_tool(name: str, arguments: dict, itinerary: list[dict]) -> dict:
    """허용한 도구만 실행한다. itinerary는 모델이 아닌 앱에서 전달한다.

    잘못된 호출 조건은 챗봇이 설명할 수 있도록 오류로 반환한다.
    파일 누락 등 실행 환경의 오류는 숨기지 않고 호출한 쪽에 전달한다.
    """
    if not isinstance(arguments, dict):
        return {"ok": False, "error": "도구 인자는 딕셔너리여야 합니다."}
    try:
        if name == "get_itinerary":
            if arguments:
                raise ValueError("일정 조회에는 추가 인자가 필요하지 않습니다.")
            result = get_itinerary(itinerary)
        elif name == "recommend_places":
            result = recommend_places(**arguments)
        else:
            return {"ok": False, "error": f"지원하지 않는 도구입니다: {name}"}
    except (ValueError, TypeError) as error:
        return {"ok": False, "error": str(error)}
    return {"ok": True, "result": result}
