"""Open-Meteo 시간별 예보를 관광지 방문 날짜와 시간에 연결한다."""
from datetime import datetime, timedelta
from math import isfinite
from numbers import Real
from zoneinfo import ZoneInfo

import requests

from src.attractions import load_attractions

KST = ZoneInfo("Asia/Seoul")
API_URL = "https://api.open-meteo.com/v1/forecast"
SOURCE = "https://open-meteo.com/"
VARIABLES = ["temperature_2m", "precipitation_probability", "precipitation",
             "rain", "snowfall", "weather_code", "wind_speed_10m"]
CODES = {
    0: "맑음", 1: "대체로 맑음", 2: "구름 조금", 3: "흐림", 45: "안개", 48: "착빙 안개",
    51: "약한 이슬비", 53: "이슬비", 55: "강한 이슬비", 56: "약한 어는 이슬비", 57: "강한 어는 이슬비",
    61: "약한 비", 63: "비", 65: "강한 비", 66: "약한 어는 비", 67: "강한 어는 비",
    71: "약한 눈", 73: "눈", 75: "강한 눈", 77: "싸락눈",
    80: "약한 소나기", 81: "소나기", 82: "강한 소나기", 85: "약한 눈 소나기", 86: "강한 눈 소나기",
    95: "뇌우", 96: "우박을 동반한 뇌우", 99: "강한 우박을 동반한 뇌우",
}


def _unavailable(reason, message):
    return {"status": "unavailable", "reason": reason, "message": message, "source": SOURCE}


def get_weather(latitude, longitude, visit_date, visit_time):
    """한국 시간 방문 시각의 직전 정시 예보를 반환한다. 강수는 해당 정시 이전 1시간 값이다.

    예: 10:30 방문 → 기온·풍속은 10:00, 강수는 09:00~10:00.
    보간하지 않으며 요청 시각과 실제 예보 시각을 모두 반환한다.
    """
    for value, limit in ((latitude, 90), (longitude, 180)):
        if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or abs(value) > limit:
            raise ValueError("위도와 경도 범위를 확인해 주세요.")
    try:
        visit = datetime.strptime(f"{visit_date} {visit_time}", "%Y-%m-%d %H:%M").replace(tzinfo=KST)
    except (ValueError, TypeError):
        raise ValueError("방문 날짜는 YYYY-MM-DD, 시간은 HH:MM 형식이어야 합니다.") from None
    now = datetime.now(KST)
    if visit < now:
        return _unavailable("past", "이미 지난 방문 시각은 이 예보 기능에서 조회하지 않습니다.")
    if visit.date() > now.date() + timedelta(days=15):
        return _unavailable("out_of_range", "오늘부터 16일 범위 밖입니다. 방문일이 가까워지면 다시 조회해 주세요.")
    forecast_time = visit.replace(minute=0)
    params = {
        "latitude": float(latitude), "longitude": float(longitude),
        "hourly": ",".join(VARIABLES), "timezone": "Asia/Seoul",
        "wind_speed_unit": "ms", "temperature_unit": "celsius", "precipitation_unit": "mm",
        "start_date": visit.date().isoformat(), "end_date": visit.date().isoformat(),
    }
    try:
        response = requests.get(API_URL, params=params, timeout=15)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError):
        return _unavailable("api_error", "날씨 서버에 연결하지 못했거나 응답을 읽지 못했습니다. 잠시 후 다시 시도해 주세요.")
    try:
        hourly = data["hourly"]
        index = hourly["time"].index(forecast_time.strftime("%Y-%m-%dT%H:%M"))
        values = {key: hourly[key][index] for key in VARIABLES}
        units = {key: data["hourly_units"][key] for key in VARIABLES}
    except (KeyError, IndexError, ValueError, TypeError, AttributeError):
        return _unavailable("missing_forecast", "요청한 시간의 예보 자료가 없습니다.")
    missing = [key for key, value in values.items() if value is None]
    if any(value is not None and (isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value))
           for value in values.values()):
        return _unavailable("invalid_response", "날씨 응답에 올바르지 않은 값이 있습니다.")
    if units["wind_speed_10m"] != "m/s" or units["temperature_2m"] != "°C" or units["precipitation"] != "mm" or units["snowfall"] != "cm":
        return _unavailable("invalid_units", "날씨 응답의 단위가 요청한 단위와 다릅니다.")
    return {
        "status": "partial" if missing else "ok",
        "requested_time": visit.isoformat(), "forecast_time": forecast_time.isoformat(),
        "precipitation_period": {
            "start": (forecast_time - timedelta(hours=1)).isoformat(), "end": forecast_time.isoformat(),
        },
        "values": values, "units": units, "missing_fields": missing,
        "weather_description": CODES.get(values["weather_code"], "알 수 없음"),
        "latitude": float(latitude), "longitude": float(longitude),
        "retrieved_at": datetime.now(KST).isoformat(), "source": SOURCE,
        "note": "Open-Meteo 예보입니다. 분 단위 예보와 적합도 판정은 제공하지 않습니다. 결측값은 맑음이나 0으로 처리하지 않습니다.",
    }


def get_attraction_weather(attraction_id: str, visit_date: str, visit_time: str) -> dict:
    """관광지ID와 한국 시간 YYYY-MM-DD, HH:MM으로 방문 시각의 예보를 조회한다.

    저장된 일정의 ID·날짜·시간을 사용한다. 좌표는 관광지 데이터에서 조회한다.
    예보 범위 밖이나 API 실패는 조회 불가로 반환한다. 적합도 판단이나 일정 변경은 하지 않는다.
    """
    places = load_attractions()
    selected = places[places["관광지ID"] == attraction_id]
    if selected.empty:
        raise ValueError(f"관광지를 찾을 수 없습니다: {attraction_id}")
    place = selected.iloc[0]
    result = get_weather(place["위도(도)"], place["경도(도)"], visit_date, visit_time)
    return {"관광지ID": attraction_id, "관광지명": place["관광지명"], **result}
