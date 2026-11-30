import unittest

import pandas as pd

from src.attractions import DATA_PATH, load_attractions, ATTRACTION_ALIASES
from src.recommend import recommend_attractions, THEME_WEIGHT, DISTANCE_WEIGHT
from src.weather import classify_monthly_weather, get_monthly_suitability


class RecommendationTests(unittest.TestCase):
    def test_current_and_both_distance(self):
        result = recommend_attractions(user_lat=38.25, user_lon=128.56, location_mode="current", top_n=1000)
        self.assertTrue(result["거리_km"].is_monotonic_increasing)
        self.assertTrue(result["테마유사도"].isna().all())
        result = recommend_attractions("T039", user_lat=38.25, user_lon=128.56,
                                      location_mode="both", max_distance_km=30, top_n=1000)
        self.assertNotIn("T039", set(result["관광지ID"]))
        self.assertTrue((result[["현재위치거리_km", "일정위치거리_km"]] <= 30).all().all())
        expected = (result["현재위치거리_km"] + result["일정위치거리_km"]) / 2
        pd.testing.assert_series_equal(result["거리_km"], expected, check_names=False)

    def test_weather_priority_and_optional_fallback(self):
        candidates = recommend_attractions("T039", top_n=1000)
        best, worst = candidates.iloc[0]["관광지ID"], candidates.iloc[-1]["관광지ID"]
        weather = {best: "보통", worst: "적합"}
        self.assertEqual(recommend_attractions("T039", weather=weather)["관광지ID"].tolist(), [worst])
        self.assertEqual(recommend_attractions("T039", weather=weather, include_normal=True)["관광지ID"].tolist(), [worst, best])
        self.assertEqual(recommend_attractions("T039", top_n=1, weather=weather, include_normal=True)["관광지ID"].tolist(), [worst])
        self.assertTrue(recommend_attractions("T039", weather={}).empty)
        self.assertTrue(recommend_attractions("T039", weather={best: "부적합", worst: "판단보류"}, include_normal=True).empty)

    def test_filters_and_empty_candidates(self):
        result = recommend_attractions("T039", indoor_preference="실내")
        self.assertTrue(result["실내구분"].eq("실내").all())
        self.assertTrue(recommend_attractions("T039", max_distance_km=0.000001).empty)
        self.assertTrue(recommend_attractions("T039", location_mode="both", user_lat=0, user_lon=0, max_distance_km=1).empty)

    def test_invalid_inputs(self):
        cases = [{"top_n": 0}, {"top_n": True}, {"max_distance_km": "30"},
                 {"max_distance_km": float("inf")}, {"location_mode": "bad"},
                 {"location_mode": "current", "user_lat": "38", "user_lon": 128},
                 {"location_mode": "current", "user_lat": 91, "user_lon": 128},
                 {"weather": {}, "month": "2025-02"}, {"weather": {"T001": "不明"}},
                 {"month": "1900-01"}, {"indoor_preference": "unknown"}]
        for options in cases:
            with self.subTest(options=options), self.assertRaises(ValueError):
                recommend_attractions("T039", **options)
        with self.assertRaises(ValueError):
            recommend_attractions()
        with self.assertRaises(ValueError):
            recommend_attractions("unknown")

    def test_monthly_rules_match_knime(self):
        rows = pd.read_csv(DATA_PATH)
        actual = [classify_monthly_weather(i, t, r) for i, t, r in zip(
            rows["실내구분"], rows["평균기온(°C)"], rows["월합강수량(00~24h만)(mm)"])]
        self.assertEqual(actual, rows["날씨적합도"].tolist())
        for month in rows["일시"].unique():
            result = recommend_attractions("T039", top_n=1000, month=month, max_distance_km=None)
            scores = get_monthly_suitability(month)
            self.assertEqual(set(result["관광지ID"]), set(scores[scores == "적합"].index) - {"T039"} - set(ATTRACTION_ALIASES))

    def test_monthly_boundaries(self):
        for temp, rain, expected in [(10, 99, "적합"), (25, 99, "적합"), (20, 100, "보통"),
                                     (20, 200, "부적합"), (0, 0, "보통"), (30, 0, "보통"),
                                     (-1, None, "부적합"), (31, 0, "부적합"), (20, None, "판단보류")]:
            self.assertEqual(classify_monthly_weather("실외", temp, rain), expected)

    def test_score_and_cached_data_unchanged(self):
        before = load_attractions().copy(deep=True)
        result = recommend_attractions("T039", top_n=1000)
        expected = THEME_WEIGHT * result["테마유사도"] + DISTANCE_WEIGHT / (1 + result["거리_km"] / 10)
        pd.testing.assert_series_equal(result["추천점수"], expected, check_names=False)
        self.assertTrue(result["추천점수"].is_monotonic_decreasing)
        pd.testing.assert_frame_equal(before, load_attractions())




class HistoricalRecommendationTests(unittest.TestCase):
    def test_history_changes_score_without_penalizing_missing(self):
        from unittest.mock import patch
        import pandas as pd
        from src.recommend import recommend_trip_candidates
        baseline = recommend_trip_candidates('강릉', '2090-12-01')
        place_id = baseline.iloc[-1]['관광지ID']
        history = pd.DataFrame([{'관광지ID': place_id, '과거적합비율': 1.,
                                 '사용일수': 62, '전체기록일수': 62, '제외일수': 0}])
        with patch('src.recommend.get_history_scores', return_value=history):
            ranked = recommend_trip_candidates('강릉', '2090-12-01')
        self.assertEqual(ranked.iloc[0]['관광지ID'], place_id)
        missing = ranked[ranked['과거적합비율'].isna()]
        self.assertTrue(missing['기본점수'].eq(missing['추천점수']).all())


    def test_valid_daily_labels(self):
        from src.recommend import load_daily_history, get_history_scores

        daily = load_daily_history()

        expected = daily['날씨적합도'].isin(
            ['적합', '보통', '부적합']
        )

        pd.testing.assert_series_equal(
            daily['사용가능'], expected, check_names=False
        )

        scores = get_history_scores('2090-12-01')

        self.assertTrue(
            (scores['사용일수'] <= scores['전체기록일수']).all()
        )


    def test_history_loader_reads_daily_csv_only(self):
        from pathlib import Path
        from unittest.mock import patch
        from src.recommend import load_daily_history

        original_read = pd.read_csv

        def daily_only(path, *args, **kwargs):
            self.assertEqual(
                Path(path).name,
                'weather_suitability_daily.csv'
            )
            return original_read(path, *args, **kwargs)

        load_daily_history.cache_clear()

        try:
            with patch(
                'src.recommend.pd.read_csv',
                side_effect=daily_only
            ):
                daily = load_daily_history()

            self.assertEqual(
                daily['관광지ID'].nunique(), 323
            )
        finally:
            load_daily_history.cache_clear()



    def test_real_data_history_scores(self):
        from src.recommend import (
            recommend_trip_candidates,
            HISTORY_WEIGHT
        )

        ranked = recommend_trip_candidates(
            '속초', '2026-12-01', '자연/힐링'
        )

        valid = ranked['과거적합비율'].notna()

        self.assertTrue(valid.any())

        outdoor = ranked['실내구분'].eq('실외')
        self.assertTrue((valid & outdoor).any())

        expected = ranked['기본점수'] + HISTORY_WEIGHT * (
            ranked['과거적합비율'] - 0.5
        ).fillna(0)

        pd.testing.assert_series_equal(
            ranked['추천점수'],
            expected,
            check_names=False
        )


    def test_confirmed_duplicate_keeps_old_id_but_not_candidate(self):
        from src.recommend import recommend_trip_candidates
        self.assertIn('T010', load_attractions()['관광지ID'].values)
        daily = recommend_trip_candidates('강릉', '2027-12-01')
        self.assertIn('T006', daily['관광지ID'].values)
        self.assertNotIn('T010', daily['관광지ID'].values)
        excluded = recommend_trip_candidates('강릉', '2027-12-01', excluded_ids=['T010'])
        self.assertNotIn('T006', excluded['관광지ID'].values)
        result = recommend_attractions('T010', top_n=1000)
        self.assertFalse(result['관광지ID'].isin(['T006', 'T010']).any())


if __name__ == "__main__":
    unittest.main()
