"""월별 KNIME 초안과 별도의 시간별 예보 적합도 규칙."""

from functools import lru_cache
from math import isfinite
from numbers import Real

import pandas as pd

from src.attractions import DATA_PATH


def classify_monthly_weather(indoor_type, monthly_avg_temp, monthly_rainfall):
    """Rule Engine (#39)의 순서와 경계값을 그대로 적용한다.

    기온 단위는 ℃, 강수량은 월 합계 mm이다. 최고기온 조건은 없다.
    기온 결측만으로 판단보류하지 않는 것 역시 기존 초안의 동작이다.
    """
    if indoor_type == "실내":
        return "적합"

    has_temp = pd.notna(monthly_avg_temp)
    has_rain = pd.notna(monthly_rainfall)
    if indoor_type == "실외":
        if has_rain and monthly_rainfall >= 200:
            return "부적합"
        if has_temp and (monthly_avg_temp < 0 or monthly_avg_temp > 30):
            return "부적합"
        if has_temp and has_rain and 10 <= monthly_avg_temp <= 25 and monthly_rainfall < 100:
            return "적합"

    if not has_rain:
        return "판단보류"
    return "보통"


@lru_cache(maxsize=1)
def _load_monthly_weather():
    return pd.read_csv(
        DATA_PATH,
        usecols=["관광지ID", "일시", "실내구분", "평균기온(°C)", "월합강수량(00~24h만)(mm)"],
        encoding="utf-8",
    )


def get_monthly_suitability(month):
    """지정한 월(YYYY-MM)의 관광지별 적합도를 Python 규칙으로 계산한다."""
    data = _load_monthly_weather()
    rows = data[data["일시"] == month]
    if rows.empty:
        raise ValueError(f"월별 기상 자료가 없습니다: {month} (YYYY-MM)")
    if rows["관광지ID"].duplicated().any():
        raise ValueError(f"관광지ID·월 중복 자료가 있습니다: {month}")

    return pd.Series(
        [classify_monthly_weather(indoor, temp, rain)
         for indoor, temp, rain in zip(
             rows["실내구분"], rows["평균기온(°C)"], rows["월합강수량(00~24h만)(mm)"]
         )],
        index=rows["관광지ID"],
        name="날씨적합도",
    )


# 공식 특보 판정이 아닌 관광 추천용 자체 초기 기준이다.
HOURLY_VERSION = "v0.1"
THRESHOLDS = {
    "precipitation": (0.1, 5), "precipitation_probability": 50,
    "snowfall": 1, "wind_speed_10m": (8, 14),
    "temperature_2m": (-12, -5, 30, 35),
}
WEATHER_CODES = {
    "적합": {0, 1, 2, 3},
    "보통": {45, 51, 53, 55, 61, 63, 71, 73, 77, 80, 81, 85},
    "부적합": {48, 56, 57, 65, 66, 67, 75, 82, 86, 95, 96, 99},
}


def judge_hourly(forecast, indoor_outdoor):
    """예보를 판정하는 순수 함수. 실내 적합은 이동 안전·운영 여부를 보장하지 않는다."""
    def answer(label, reasons, factors=None):
        return {"판정": label, "이유": reasons, "요인별": factors or {}, "기준버전": HOURLY_VERSION}

    if indoor_outdoor not in ("실내", "실외") or forecast.get("status") not in ("ok", "partial"):
        return answer("판단보류", ["예보 또는 실내외 정보를 확인할 수 없습니다."])
    if indoor_outdoor == "실내":
        return answer("적합", ["실내 활동은 날씨의 직접 영향을 덜 받는다는 가정입니다. 이동 안전과 운영 여부는 미확인입니다."])
    values = forecast.get("values", {})
    units = forecast.get("units", {})
    specs = {
        "temperature_2m": ("기온", "°C"), "precipitation": ("직전 1시간 강수량", "mm"),
        "precipitation_probability": ("강수확률", "%"), "snowfall": ("직전 1시간 강설량", "cm"),
        "wind_speed_10m": ("풍속", "m/s"), "weather_code": ("날씨코드", "wmo code"),
    }
    factors = {}
    missing = []
    for key, (name, unit) in specs.items():
        value = values.get(key)
        valid = (
            not isinstance(value, bool)
            and isinstance(value, Real)
            and isfinite(value)
            and units.get(key) == unit
        )
        if valid and key != "temperature_2m":
            valid = value >= 0
        if valid and key == "precipitation_probability":
            valid = value <= 100
        if valid and key == "weather_code":
            valid = any(value in codes for codes in WEATHER_CODES.values())
        if not valid:
            missing.append(name)
            factors[key] = {"판정": "판단보류", "이유": f"{name}: 값 또는 단위를 확인할 수 없습니다."}
            continue
        label = "적합"
        if key in ("precipitation", "wind_speed_10m"):
            normal, bad = THRESHOLDS[key]
            if value >= bad:
                label = "부적합"
            elif value >= normal:
                label = "보통"
        elif key == "snowfall":
            if value >= THRESHOLDS[key]:
                label = "부적합"
            elif value > 0:
                label = "보통"
        elif key == "precipitation_probability":
            if value >= THRESHOLDS[key]:
                label = "보통"
        elif key == "temperature_2m":
            cold, cool, warm, hot = THRESHOLDS[key]
            if value <= cold or value >= hot:
                label = "부적합"
            elif value <= cool or value >= warm:
                label = "보통"
        else:
            for code_label, codes in WEATHER_CODES.items():
                if value in codes:
                    label = code_label
                    break
        factors[key] = {"판정": label, "이유": f"{name} {value}{unit}: 자체 기준 {HOURLY_VERSION}에서 {label}"}
    bad = [f["이유"] for f in factors.values() if f["판정"] == "부적합"]
    normal = [f["이유"] for f in factors.values() if f["판정"] == "보통"]
    if bad:
        return answer("부적합", bad, factors)
    if missing:
        return answer("판단보류", ["필수 정보 부족: " + ", ".join(missing)], factors)
    if normal:
        return answer("보통", normal, factors)
    return answer("적합", ["모든 요인이 자체 적합 기준을 충족합니다."], factors)
