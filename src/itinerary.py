"""추천 목록을 근거로 변경안을 만들고 사용자 확인 후 적용한다."""
from copy import deepcopy
from uuid import uuid4
from src.attractions import load_attractions


def ensure_schedule_ids(itinerary):
    """이전 세션의 일정에도 고유 ID를 부여한다."""
    seen = set()
    for item in itinerary:
        if not item.get('일정ID') or item['일정ID'] in seen:
            item['일정ID'] = uuid4().hex
        seen.add(item['일정ID'])


def propose_itinerary_change(schedule_id, recommendation_rank, itinerary, agent_state):
    """마지막 추천의 순위로 변경안을 만든다. 이 함수는 일정을 수정하지 않는다."""
    saved = agent_state.get('last_recommendation')
    if not saved or saved['snapshot'] != itinerary:
        raise ValueError('현재 일정으로 추천을 먼저 받아 주세요. 일정이 바뀌었다면 다시 추천받아야 합니다.')
    matches = [item for item in itinerary if item.get('일정ID') == schedule_id]
    if len(matches) != 1:
        raise ValueError('변경할 일정을 하나로 지정해 주세요.')
    item = matches[0]
    args = saved['arguments']
    if args.get('attraction_id') != item['관광지ID']:
        raise ValueError('이 일정의 관광지를 기준으로 받은 추천이 아닙니다.')
    if saved['tool'] == 'recommend_weather_places' and (
        args.get('visit_date') != item['날짜'] or args.get('visit_time') != item['시간']
    ):
        raise ValueError('추천을 조회한 날짜·시간이 일정과 다릅니다. 다시 추천받아 주세요.')
    candidates = saved['items']
    valid_rank = (
        not isinstance(recommendation_rank, bool)
        and isinstance(recommendation_rank, int)
        and 1 <= recommendation_rank <= len(candidates)
    )
    if not valid_rank:
        raise ValueError('실제 추천 목록에 있는 순위를 선택해 주세요.')
    candidate = candidates[recommendation_rank - 1]
    place_id = candidate['관광지ID']
    names = load_attractions().set_index('관광지ID')['관광지명']
    if place_id not in names or place_id == item['관광지ID']:
        raise ValueError('변경 가능한 새 관광지를 확인할 수 없습니다.')
    changed_item = item.copy()
    changed_item['관광지ID'] = place_id
    changed_item['관광지명'] = str(names[place_id])
    # 추천 당시 일정과 비교해서 오래된 변경안이 적용되는 것을 막는다.
    proposal = {
        'schedule_id': schedule_id,
        'before': deepcopy(item),
        'after': changed_item,
        'snapshot': deepcopy(itinerary),
        'rank': recommendation_rank,
    }
    agent_state['pending_change'] = proposal
    return {'before': proposal['before'], 'after': proposal['after'],
            'message': '변경안만 만들었습니다. 화면의 변경 적용 버튼을 눌러야 저장됩니다.'}


def apply_itinerary_change(itinerary, proposal):
    """확인 버튼에서만 호출한다. 제안 후 일정이 달라졌다면 적용하지 않는다."""
    if not proposal or itinerary != proposal['snapshot']:
        raise ValueError('변경안 생성 이후 일정이 달라졌습니다. 다시 추천받아 주세요.')
    updated = deepcopy(itinerary)
    matches = [i for i, row in enumerate(updated) if row.get('일정ID') == proposal['schedule_id']]
    if len(matches) != 1:
        raise ValueError('변경 대상 일정이 없습니다.')
    names = load_attractions().set_index('관광지ID')['관광지명']
    place_id = proposal['after']['관광지ID']
    if place_id not in names:
        raise ValueError('새 관광지가 목록에 없습니다.')
    updated[matches[0]].update({'관광지ID': place_id, '관광지명': str(names[place_id])})
    return updated


def save_itinerary_draft(itinerary, draft):
    """확인한 초안을 기존 일정에 추가한다. 중간에 일정이 바뀌면 다시 생성한다."""
    if not draft or draft['snapshot'] != itinerary:
        raise ValueError('초안 생성 후 일정이 바뀌었습니다. 다시 만들어 주세요.')
    items = draft['result']['items']
    if not items:
        raise ValueError('저장할 관광지가 없습니다.')
    places = load_attractions().set_index('관광지ID')
    occupied = {(row['날짜'], row['시간']) for row in itinerary}
    updated = deepcopy(itinerary)
    for item in items:
        place_id = item['관광지ID']
        slot = (item['날짜'], item['시간'])
        if place_id not in places.index:
            raise ValueError('관광지 목록에 없는 장소가 포함되어 있습니다.')
        if slot in occupied:
            raise ValueError(f'{slot[0]} {slot[1]}에 이미 일정이 있습니다. 기존 일정을 편집한 후 다시 생성해 주세요.')
        occupied.add(slot)
        updated.append({'일정ID': uuid4().hex, '날짜': item['날짜'], '시간': item['시간'],
                        '관광지ID': place_id, '관광지명': str(places.loc[place_id, '관광지명'])})
    return updated
