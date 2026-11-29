"""위치·테마 기반 추천. 월별 초안과 테스트 날씨 판정은 선택해서 적용한다."""

import argparse
from functools import lru_cache
from pathlib import Path

import pandas as pd
from math import isfinite
from numbers import Real

from src.attractions import load_attractions
from src.distance import calculate_distance
from src.similarity import get_theme_similarity
from src.weather import get_monthly_suitability


THEME_WEIGHT = 0.6
DISTANCE_WEIGHT = 0.4


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
        raise ValueError(f"{label}은 유한한 숫자여야 합니다.")
    return float(value)


def _coordinates(lat, lon):
    lat, lon = _number(lat, "위도"), _number(lon, "경도")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("위도·경도 범위를 확인해 주세요.")
    return lat, lon


def recommend_attractions(
    attraction_id=None, top_n=5, *, user_lat=None, user_lon=None,
    location_mode="itinerary", max_distance_km=None,
    indoor_preference=None, weather=None, month=None, include_normal=False,
):
    """적합 후보를 우선 추천하고, 선택 시 부족한 자리를 보통 후보로 채운다.

    weather는 {관광지ID: 판정} 형태의 테스트 입력이며 실시간 예보가 아니다.
    month는 YYYY-MM 형식의 월별 초안 검증 옵션이다. 둘은 함께 쓸 수 없다.
    both의 평가 거리는 두 거리의 평균이며, 최대 거리는 양쪽에 각각 적용한다.
    """
    if isinstance(top_n, bool) or not isinstance(top_n, int) or top_n < 1:
        raise ValueError("추천 개수는 1 이상의 정수여야 합니다.")
    if not isinstance(include_normal, bool):
        raise ValueError("include_normal은 True 또는 False여야 합니다.")
    if location_mode not in ("current", "itinerary", "both"):
        raise ValueError("위치 기준은 current, itinerary, both 중 하나입니다.")
    if indoor_preference not in (None, "실내", "실외"):
        raise ValueError("실내외 조건은 실내, 실외 또는 None입니다.")
    if max_distance_km is not None:
        max_distance_km = _number(max_distance_km, "최대 거리")
        if max_distance_km <= 0:
            raise ValueError("최대 거리는 0보다 커야 합니다.")
    if month is not None and weather is not None:
        raise ValueError("month와 weather는 동시에 사용할 수 없습니다.")
    if weather is not None:
        allowed = ("적합", "보통", "부적합", "판단보류")
        if not isinstance(weather, dict) or any(v not in allowed for v in weather.values()):
            raise ValueError("weather는 관광지ID와 적합·보통·부적합·판단보류 판정을 담은 딕셔너리입니다.")
    if location_mode in ("current", "both"):
        user_lat, user_lon = _coordinates(user_lat, user_lon)

    attractions = load_attractions()
    source = None
    if attraction_id is not None:
        selected = attractions[attractions["관광지ID"] == attraction_id]
        if selected.empty:
            raise ValueError(f"관광지를 찾을 수 없습니다: {attraction_id}")
        source = selected.iloc[0]
    if location_mode in ("itinerary", "both") and source is None:
        raise ValueError("기존 일정의 관광지ID가 필요합니다.")

    candidates = attractions[attractions["관광지ID"] != attraction_id].copy()
    if indoor_preference is not None:
        candidates = candidates[candidates["실내구분"] == indoor_preference].copy()

    if month is not None or weather is not None:
        suitability = get_monthly_suitability(month) if month is not None else weather
        candidates["날씨적합도"] = candidates["관광지ID"].map(suitability).astype("string").fillna("판단보류")
        accepted = ["적합", "보통"] if include_normal else ["적합"]
        candidates = candidates[candidates["날씨적합도"].isin(accepted)].copy()
        candidates["날씨우선순위"] = candidates["날씨적합도"].map({"적합": 0, "보통": 1})
    else:
        candidates["날씨적합도"] = "날씨 미반영"
        candidates["날씨우선순위"] = 0

    # 좌표가 없거나 범위를 벗어난 후보는 제외한다.
    valid = candidates["위도(도)"].between(-90, 90) & candidates["경도(도)"].between(-180, 180)
    candidates = candidates[valid].copy()
    distance_columns = []
    origins = []
    if location_mode in ("current", "both"):
        origins.append(("현재위치거리_km", user_lat, user_lon))
    if location_mode in ("itinerary", "both"):
        lat, lon = _coordinates(source["위도(도)"], source["경도(도)"])
        origins.append(("일정위치거리_km", lat, lon))
    for column, lat, lon in origins:
        candidates[column] = [
            calculate_distance(lat, lon, other_lat, other_lon)
            for other_lat, other_lon in zip(candidates["위도(도)"], candidates["경도(도)"])
        ]
        distance_columns.append(column)
    if max_distance_km is not None:
        candidates = candidates[candidates[distance_columns].le(max_distance_km).all(axis=1)].copy()
    candidates["거리_km"] = candidates[distance_columns].mean(axis=1)
    candidates["거리점수"] = 1 / (1 + candidates["거리_km"] / 10)

    if source is not None:
        theme_scores = {
            theme: get_theme_similarity(source["테마명"], theme)
            for theme in candidates["테마명"].unique()
        }
        candidates["테마유사도"] = candidates["테마명"].map(theme_scores).astype(float)
        candidates["추천점수"] = THEME_WEIGHT * candidates["테마유사도"] + DISTANCE_WEIGHT * candidates["거리점수"]
    else:
        candidates["테마유사도"] = float("nan")
        candidates["추천점수"] = candidates["거리점수"]
    columns = ["관광지ID", "관광지명", "테마명", "실내구분", "날씨적합도",
               *distance_columns, "거리_km", "테마유사도", "추천점수"]
    return (candidates.sort_values(
        ["날씨우선순위", "추천점수", "거리_km", "관광지ID"], ascending=[True, False, True, True]
    ).head(top_n)[columns].reset_index(drop=True))


# 과거 날씨는 보조 점수로만 사용한다. 예보 확률이 아니다.
HISTORY_WEIGHT = 0.2
MIN_HISTORY_DAYS = 10
MIN_HISTORY_COVERAGE = 0.5


@lru_cache(maxsize=1)
def load_daily_history():
    root = Path(__file__).resolve().parent.parent
    daily = pd.read_csv(root / 'data/processed/weather_suitability_daily.csv')
    raw_path = root / 'data/raw/asos_daily_raw.csv'
    try:
        raw = pd.read_csv(raw_path, encoding='utf-8-sig')
    except UnicodeDecodeError:
        raw = pd.read_csv(raw_path, encoding='cp949')

    keys = ['지점', '일시']
    required = ['평균기온(°C)', '1시간 최다강수량(mm)',
                '최대 풍속(m/s)', '합계 3시간 신적설(cm)']
    if raw.duplicated(keys).any() or daily.duplicated(['관광지ID', '일시']).any():
        raise ValueError('일별 자료의 관광지·관측소·날짜 중복을 확인해 주세요.')
    observed = raw[keys].copy()
    observed['원본확인'] = raw[required].notna().all(axis=1)
    daily = daily.merge(observed, on=keys, how='left', validate='many_to_one')
    daily['일시'] = pd.to_datetime(daily['일시'])
    daily['사용가능'] = daily['원본확인'].eq(True)
    # 실내 판정은 기상값이 아닌 실내 활동 가정에 따른다.
    daily.loc[daily['실내구분'] == '실내', '사용가능'] = True
    daily['사용가능'] &= daily['날씨적합도'].isin(['적합', '보통', '부적합'])
    return daily


@lru_cache(maxsize=128)
def get_history_scores(visit_date):
    """방문 월의 과거 기록을 집계한다. 미래 관측자료는 사용하지 않는다."""
    visit = pd.Timestamp(visit_date)
    daily = load_daily_history()
    rows = daily[(daily['일시'].dt.month == visit.month) & (daily['일시'] < visit)]
    result = []
    for place_id, group in rows.groupby('관광지ID'):
        valid = group[group['사용가능']]
        count = len(valid)
        coverage = count / len(group)
        ratio = None
        if count >= MIN_HISTORY_DAYS and coverage >= MIN_HISTORY_COVERAGE:
            ratio = float(valid['날씨적합도'].eq('적합').mean())
        result.append({'관광지ID': place_id, '과거적합비율': ratio,
                       '사용일수': count, '전체기록일수': len(group),
                       '제외일수': len(group) - count})
    return pd.DataFrame(result, columns=['관광지ID', '과거적합비율', '사용일수',
                                         '전체기록일수', '제외일수'])


def recommend_trip_candidates(region, visit_date, preferred_theme=None,
                              previous_id=None, excluded_ids=None):
    """지역 후보를 테마·거리와 과거 적합 비율로 정렬한다."""
    places = load_attractions()
    region = region.strip()
    if region.endswith(('시', '군')):
        region = region[:-1]
    regions = places['관광지명'].str.extract(r'^\(([^)]+)\)', expand=False)
    candidates = places[regions == region].copy()
    if candidates.empty:
        raise ValueError('관광지 자료에 있는 시군을 지정해 주세요. 예: 강릉, 속초')
    if preferred_theme is not None and preferred_theme not in places['테마명'].unique():
        raise ValueError('선호 테마는 ' + ', '.join(sorted(places['테마명'].unique())))
    candidates = candidates[~candidates['관광지ID'].isin(excluded_ids or [])].copy()
    candidates = candidates[candidates['위도(도)'].between(-90, 90)
                            & candidates['경도(도)'].between(-180, 180)].copy()
    candidates['테마유사도'] = 1.0
    if preferred_theme is not None:
        candidates['테마유사도'] = [get_theme_similarity(preferred_theme, theme)
                                     for theme in candidates['테마명']]
    candidates['거리_km'] = 0.0
    if previous_id is not None:
        previous = places[places['관광지ID'] == previous_id].iloc[0]
        candidates['거리_km'] = [calculate_distance(previous['위도(도)'], previous['경도(도)'], lat, lon)
                                 for lat, lon in zip(candidates['위도(도)'], candidates['경도(도)'])]
    candidates['기본점수'] = (THEME_WEIGHT * candidates['테마유사도']
                              + DISTANCE_WEIGHT / (1 + candidates['거리_km'] / 10))
    candidates = candidates.merge(get_history_scores(visit_date), on='관광지ID', how='left')
    # 자료 부족은 0점으로 벌점을 주지 않고, 과거 점수 조정 자체를 생략한다.
    adjustment = (pd.to_numeric(candidates['과거적합비율']) - 0.5).fillna(0)
    candidates['추천점수'] = candidates['기본점수'] + HISTORY_WEIGHT * adjustment
    return candidates.sort_values(['추천점수', '거리_km', '관광지ID'],
                                   ascending=[False, True, True]).reset_index(drop=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="위치·테마 기반 관광지 추천")
    parser.add_argument("attraction_id", nargs="?", help="기존 관광지ID (예: T039)")
    parser.add_argument("--top-n", type=int, default=5)
    parser.add_argument("--location-mode", choices=["current", "itinerary", "both"], default="itinerary")
    parser.add_argument("--user-lat", type=float)
    parser.add_argument("--user-lon", type=float)
    parser.add_argument("--max-distance-km", type=float)
    parser.add_argument("--indoor-preference", choices=["실내", "실외"])
    parser.add_argument("--month", help="월별 초안 검증용 YYYY-MM")
    parser.add_argument("--include-normal", action="store_true", help="적합 후보가 부족하면 보통 후보로 보충")
    args = parser.parse_args()
    try:
        result = recommend_attractions(**vars(args))
    except ValueError as error:
        parser.error(str(error))
    print(f"월별 초안 검증: {args.month} — 실시간 예보 아님" if args.month else "날씨 미반영")
    if result.empty:
        print("추천 조건에 맞는 관광지가 없습니다. 거리·실내외·날씨 조건을 확인해 주세요.")
    else:
        print(result.to_string(index=False, na_rep="—", float_format=lambda value: f"{value:.2f}"))
