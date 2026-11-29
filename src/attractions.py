
from functools import lru_cache
from pathlib import Path

import pandas as pd


DATA_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "processed"
    / "weather_suitability_monthly_draft.csv"
)

# 이름의 띄어쓰기만 다르고 좌표·테마·실내외가 같은 확인된 중복.
# 원본 ID는 기존 일정과 CSV 연결을 위해 남겨 둔다.
ATTRACTION_ALIASES = {"T010": "T006"}


ATTRACTION_COLUMNS = [
    "관광지ID",
    "관광지명",
    "테마명",
    "실내구분",
    "위도(도)",
    "경도(도)",
]


@lru_cache(maxsize=1)
def load_attractions():
    df = pd.read_csv(
        DATA_PATH,
        usecols=ATTRACTION_COLUMNS,
        encoding="utf-8",
    )

    attractions = df.drop_duplicates(subset=["관광지ID"])

    return attractions.reset_index(drop=True)


if __name__ == "__main__":
    attractions = load_attractions()

    print(f"관광지 수: {len(attractions)}")
    print(attractions.head(5).to_string(index=False))
