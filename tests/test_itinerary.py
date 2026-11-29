import unittest
from copy import deepcopy
from unittest.mock import patch
from src.itinerary import ensure_schedule_ids, propose_itinerary_change, apply_itinerary_change
from src.agent_tools import execute_tool
from src.attractions import load_attractions


class ItineraryTests(unittest.TestCase):
    def setUp(self):
        places=load_attractions()
        self.a,self.b=places.iloc[0],places.iloc[1]
        self.trip=[{'날짜':'2026-12-01','시간':'10:00','관광지ID':self.a['관광지ID'],'관광지명':self.a['관광지명']}]
        ensure_schedule_ids(self.trip)
        self.sid=self.trip[0]['일정ID']
        self.state={'last_recommendation':{'snapshot':deepcopy(self.trip),'tool':'recommend_places',
            'arguments':{'attraction_id':self.a['관광지ID']},'items':[{'관광지ID':self.b['관광지ID']}]}}

    def test_propose_then_apply(self):
        original=deepcopy(self.trip)
        result=execute_tool('propose_itinerary_change',{'schedule_id':self.sid,'recommendation_rank':1},self.trip,self.state)
        self.assertTrue(result['ok'])
        self.assertEqual(self.trip,original)
        updated=apply_itinerary_change(self.trip,self.state['pending_change'])
        self.assertEqual(updated[0]['관광지ID'],self.b['관광지ID'])
        for key in ('날짜','시간','일정ID'): self.assertEqual(updated[0][key],original[0][key])
        with self.assertRaises(ValueError): apply_itinerary_change(updated,self.state['pending_change'])

    def test_stale_and_removed(self):
        propose_itinerary_change(self.sid,1,self.trip,self.state)
        changed=deepcopy(self.trip);changed[0]['시간']='11:00'
        for trip in (changed,[]):
            with self.assertRaises(ValueError): apply_itinerary_change(trip,self.state['pending_change'])

    def test_invalid_rank_and_target(self):
        for rank in (0,2,True):
            with self.assertRaises(ValueError): propose_itinerary_change(self.sid,rank,self.trip,self.state)
        with self.assertRaises(ValueError): propose_itinerary_change('wrong',1,self.trip,self.state)
        self.state['last_recommendation']['arguments']['attraction_id']='wrong'
        with self.assertRaises(ValueError): propose_itinerary_change(self.sid,1,self.trip,self.state)

    def test_weather_time_mismatch(self):
        self.state['last_recommendation']['tool']='recommend_weather_places'
        self.state['last_recommendation']['arguments'].update(visit_date='2026-12-01',visit_time='11:00')
        with self.assertRaises(ValueError): propose_itinerary_change(self.sid,1,self.trip,self.state)

    def test_ids_stable_and_unique(self):
        ensure_schedule_ids(self.trip);self.assertEqual(self.trip[0]['일정ID'],self.sid)
        self.trip.append(deepcopy(self.trip[0]));ensure_schedule_ids(self.trip)
        self.assertNotEqual(self.trip[0]['일정ID'],self.trip[1]['일정ID'])


class GeneratedItineraryTests(unittest.TestCase):
    def test_future_plan_and_confirm(self):
        from src.agent_tools import generate_itinerary
        from src.itinerary import save_itinerary_draft
        result = generate_itinerary('강릉', '2090-12-01', '2090-12-05', '자연/힐링')
        self.assertEqual(result['count'], 15)
        self.assertEqual(len({row['관광지ID'] for row in result['items']}), 15)
        self.assertEqual(len({row['날짜'] for row in result['items']}), 5)
        state = {}
        trip = []
        with patch('src.agent_tools.generate_itinerary', return_value=result):
            response = execute_tool('generate_itinerary', {}, trip, state)
        self.assertTrue(response['ok'])
        self.assertEqual(trip, [])
        saved = save_itinerary_draft(trip, state['pending_itinerary'])
        self.assertEqual(len(saved), 15)
        with self.assertRaises(ValueError):
            save_itinerary_draft(saved, state['pending_itinerary'])

    def test_slot_conflict_keeps_existing_trip(self):
        from src.itinerary import save_itinerary_draft
        row = load_attractions().iloc[0]
        trip = [{'날짜': '2090-12-01', '시간': '10:00', '관광지ID': row['관광지ID'], '관광지명': row['관광지명']}]
        original = deepcopy(trip)
        draft = {'snapshot': deepcopy(trip), 'result': {'items': deepcopy(trip)}}
        with self.assertRaises(ValueError):
            save_itinerary_draft(trip, draft)
        self.assertEqual(original, trip)

    def test_forecast_overrides_history_rank(self):
        import pandas as pd
        from datetime import datetime, timedelta
        from src.weather_api import KST
        from src.agent_tools import generate_itinerary
        rows = load_attractions().head(2).copy()
        rows['과거적합비율'] = [1., .5]
        rows['사용일수'] = 60
        rows['전체기록일수'] = 62
        rows['거리_km'] = 0
        rows['추천점수'] = [1., .5]
        day = (datetime.now(KST).date() + timedelta(days=1)).isoformat()
        bad_id = rows.iloc[0]['관광지ID']
        def judge(forecast, indoor):
            return {'판정': '부적합' if forecast['id'] == bad_id else '적합', '이유': ['테스트']}
        with patch('src.agent_tools.recommend_trip_candidates', return_value=rows), \
             patch('src.agent_tools.get_attraction_weather', side_effect=lambda place_id, *args: {'id': place_id}), \
             patch('src.agent_tools.judge_hourly', side_effect=judge):
            result = generate_itinerary('강릉', day, day, places_per_day=1)
        self.assertEqual(result['items'][0]['관광지ID'], rows.iloc[1]['관광지ID'])

    def test_invalid_plan_arguments(self):
        from src.agent_tools import generate_itinerary
        for args in [('강릉', '2090-12-05', '2090-12-01'),
                     ('강릉', '2090-12-01', '2090-12-20'),
                     ('없는지역', '2090-12-01', '2090-12-01')]:
            with self.assertRaises(ValueError):
                generate_itinerary(*args)

    def test_bad_forecasts_do_not_become_historical_recommendations(self):
        from datetime import datetime, timedelta
        from src.weather_api import KST
        from src.agent_tools import generate_itinerary
        rows = load_attractions().head(1).copy()
        for column, value in {'과거적합비율': 1., '사용일수': 62, '전체기록일수': 62,
                              '거리_km': 0., '추천점수': 1.}.items():
            rows[column] = value
        day = (datetime.now(KST).date() + timedelta(days=1)).isoformat()
        with patch('src.agent_tools.recommend_trip_candidates', return_value=rows), \
             patch('src.agent_tools.get_attraction_weather', return_value={}), \
             patch('src.agent_tools.judge_hourly', return_value={'판정': '부적합', '이유': ['강수']}):
            result = generate_itinerary('강릉', day, day, places_per_day=1)
        self.assertEqual(result['count'], 0)
        self.assertTrue(result['notices'])

    def test_unavailable_forecast_is_explicitly_provisional(self):
        from datetime import datetime, timedelta
        from src.weather_api import KST
        from src.agent_tools import generate_itinerary
        rows = load_attractions().head(1).copy()
        for column, value in {'과거적합비율': None, '사용일수': 0, '전체기록일수': 62,
                              '거리_km': 0., '추천점수': 1.}.items():
            rows[column] = value
        day = (datetime.now(KST).date() + timedelta(days=1)).isoformat()
        with patch('src.agent_tools.recommend_trip_candidates', return_value=rows), \
             patch('src.agent_tools.get_attraction_weather', return_value={'status': 'unavailable'}):
            result = generate_itinerary('강릉', day, day, places_per_day=1)
        self.assertEqual(result['items'][0]['날씨적합도'], '판단보류')
        self.assertIn('임시', result['notices'][0])

    def test_chat_tool_limit_has_specific_error(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from src.chatbot import send_message, ToolCallLimitError
        call = SimpleNamespace(name='get_itinerary', args={}, id='test')
        response = SimpleNamespace(function_calls=[call], text=None)
        chat = Mock()
        chat.send_message.return_value = response
        with patch('src.chatbot.execute_tool', return_value={'ok': True}) as execute:
            with self.assertRaisesRegex(ToolCallLimitError, '도구 호출이 반복'):
                send_message(chat, '일정 알려줘', [], {})
            self.assertEqual(execute.call_count, 5)


if __name__ == "__main__":
    unittest.main()
