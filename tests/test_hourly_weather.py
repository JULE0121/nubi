import unittest
from unittest.mock import patch
from copy import deepcopy
import pandas as pd
from src.weather import judge_hourly
from src.agent_tools import recommend_weather_places, execute_tool


def forecast(**changes):
    values = dict(temperature_2m=18, precipitation=0, precipitation_probability=0,
                  snowfall=0, wind_speed_10m=2, weather_code=0)
    values.update(changes)
    return dict(status='ok', values=values, units=dict(temperature_2m='°C',precipitation='mm',
        precipitation_probability='%',snowfall='cm',wind_speed_10m='m/s',weather_code='wmo code'))


class HourlyRulesTests(unittest.TestCase):
    def test_scenarios_and_boundaries(self):
        cases = [({},'적합'),
                 ({'precipitation':6},'부적합'),({'precipitation':2},'보통'),
                 ({'precipitation':0.1},'보통'),({'precipitation':5},'부적합'),
                 ({'wind_speed_10m':8},'보통'),({'wind_speed_10m':14},'부적합'),
                 ({'weather_code':95},'부적합'),({'weather_code':45},'보통'),
                 ({'weather_code':61},'보통'),({'precipitation_probability':90},'보통'),
                 ({'temperature_2m':35},'부적합'),({'temperature_2m':30},'보통'),
                 ({'temperature_2m':-12},'부적합'),({'temperature_2m':-5},'보통'),
                 ({'snowfall':1},'부적합'),({'snowfall':0.1},'보통')]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                self.assertEqual(judge_hourly(forecast(**changes),'실외')['판정'],expected)

    def test_missing_and_indoor_precedence(self):
        f=forecast(temperature_2m=None);f['status']='partial'
        self.assertEqual(judge_hourly(f,'실외')['판정'],'판단보류')
        self.assertEqual(judge_hourly(f,'실내')['판정'],'적합')
        f['values']['precipitation']=6
        self.assertEqual(judge_hourly(f,'실외')['판정'],'부적합')
        self.assertEqual(judge_hourly({'status':'unavailable'},'실내')['판정'],'판단보류')
        self.assertEqual(judge_hourly(forecast(weather_code=95),'실내')['판정'],'적합')

    def test_invalid_and_pure(self):
        for changes in ({'precipitation':-1},{'weather_code':999},{'temperature_2m':float('nan')},
                        {'precipitation_probability':101},{'wind_speed_10m':True}):
            self.assertEqual(judge_hourly(forecast(**changes),'실외')['판정'],'판단보류')
        f=forecast();f['units']['wind_speed_10m']='km/h'; before=deepcopy(f)
        self.assertEqual(judge_hourly(f,'실외')['판정'],'판단보류')
        self.assertEqual(f,before)

    @patch('src.agent_tools.recommend_attractions')
    @patch('src.agent_tools.get_attraction_weather')
    @patch('src.agent_tools.check_itinerary_weather')
    def test_candidates_individual_weather_and_order(self, source, weather, recommend):
        source.return_value={'forecast':forecast(),'suitability':judge_hourly(forecast(),'실외')}
        rows=[{'관광지ID':str(i),'관광지명':str(i),'실내구분':'실외','추천점수':1-i/10,'거리_km':float(i)} for i in range(4)]
        recommend.return_value=pd.DataFrame(rows)
        responses={'0':forecast(precipitation=6),'1':forecast(precipitation=2),
                   '2':forecast(),'3':{'status':'unavailable'}}
        weather.side_effect=lambda place,*args: responses[place]
        r=recommend_weather_places('T039','2026-12-01','10:00',top_n=2)
        self.assertEqual([v['관광지ID'] for v in r['items']],['2','1'])
        self.assertEqual(r['excluded_counts'],{'부적합':1,'판단보류':1})
        self.assertEqual(weather.call_count,4)
        r=recommend_weather_places('T039','2026-12-01','10:00',include_normal=False)
        self.assertEqual([v['관광지ID'] for v in r['items']],['2'])

    @patch('src.agent_tools.check_itinerary_weather')
    def test_unavailable_stops_recommendation(self, source):
        source.return_value={'forecast':{'status':'unavailable'}}
        with patch('src.agent_tools.recommend_attractions') as recommend:
            r=execute_tool('recommend_weather_places',dict(attraction_id='T039',visit_date='2026-12-01',visit_time='10:00'),[])
            self.assertEqual(r['result']['items'],[])
            recommend.assert_not_called()
