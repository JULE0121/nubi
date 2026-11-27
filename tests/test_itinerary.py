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
