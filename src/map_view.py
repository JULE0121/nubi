"""추천 결과의 관광지ID로 좌표를 찾아 Folium 지도를 만든다."""
from html import escape
from math import isfinite

import folium

from src.attractions import load_attractions


def _text(value):
    # 팝업 HTML과 Leaflet 템플릿에 데이터가 코드로 들어가지 않게 한다.
    return escape(str(value)).replace('`', '&#96;').replace('$', '&#36;')


def build_recommendation_map(attraction_id, candidates, user_location=None, connect_order=False):
    """기준 장소는 빨간색, 후보는 녹색 번호로 표시한다. 누락된 좌표는 따로 알린다."""
    places = load_attractions().set_index('관광지ID')
    result = folium.Map(location=[37.8, 128.2], zoom_start=8, tiles='OpenStreetMap')
    points, skipped = [], []
    visit_points = []

    def add_place(place_id, label, judgement='', reasons=(), rank=None):
        if place_id not in places.index:
            skipped.append(str(place_id))
            return
        place = places.loc[place_id]
        try:
            lat, lon = float(place['위도(도)']), float(place['경도(도)'])
            if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
        except (TypeError, ValueError):
            skipped.append(str(place['관광지명']))
            return
        title = f"{label} · {place['관광지명']}"
        details = '<br>'.join(_text(reason) for reason in reasons)
        popup = folium.Popup(f'<b>{_text(title)}</b><br>{_text(judgement)}<br>{details}', max_width=320)
        if rank is None:
            icon = folium.Icon(color='red', icon='info-sign')
        else:
            icon = folium.DivIcon(html=f'<div style="background:#194C3B;color:white;border:2px solid white;border-radius:50%;width:30px;height:30px;text-align:center;line-height:26px;font-weight:bold">{rank}</div>', icon_size=(30,30), icon_anchor=(15,15))
        folium.Marker([lat, lon], tooltip=_text(title), popup=popup, icon=icon).add_to(result)
        points.append([lat,lon])
        if rank is not None:
            visit_points.append([lat, lon])

    if attraction_id is not None:
        add_place(attraction_id, '기존 관광지')
    for rank, candidate in enumerate(candidates, 1):
        label = f'추천 {rank}'
        if '날짜' in candidate and '시간' in candidate:
            label = f"방문 {rank} · {candidate['날짜']} {candidate['시간']}"
        reasons = candidate.get('suitability', {}).get('이유', candidate.get('날씨이유', []))
        add_place(candidate['관광지ID'], label, candidate.get('날씨적합도', '날씨 미반영'),
                  reasons, rank)
    if connect_order and len(visit_points) > 1:
        folium.PolyLine(visit_points, color='#194C3B', dash_array='6,8',
                        tooltip='방문 순서 · 실제 도로 경로 아님').add_to(result)
    if user_location is not None:
        lat, lon = user_location
        if isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            folium.Marker([lat,lon],tooltip='입력한 위치',icon=folium.Icon(color='green')).add_to(result)
            points.append([lat,lon])
    if points:
        result.fit_bounds(points, padding=(35,35), max_zoom=14)
    return result, skipped


def show_recommendation_map(attraction_id, candidates, key, user_location=None, height=280, connect_order=False):
    """지도 조작으로 Streamlit이 재실행되지 않도록 반환 이벤트를 비운다."""
    import streamlit as st
    from streamlit_folium import st_folium

    map_object, skipped = build_recommendation_map(attraction_id, candidates, user_location, connect_order)
    st_folium(map_object, key=key, height=height, use_container_width=True, returned_objects=[])
    st.caption('빨강: 기존 관광지 · 녹색 번호: 추천 순위 또는 일정 방문 순서 · 초록: 입력한 위치. 지도는 위치 비교용이며 도로 경로·이동시간은 제공하지 않습니다.')
    if skipped:
        st.warning('좌표를 확인할 수 없어 지도에서 제외한 장소: ' + ', '.join(skipped))
