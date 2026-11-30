import unittest
from datetime import datetime, timedelta
from unittest.mock import patch, Mock

import requests
from src import weather_api as w
from src.agent_tools import execute_tool


class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.day = (datetime.now(w.KST) + timedelta(days=1)).date().isoformat()
        self.payload = {
            'hourly': {'time': [self.day + 'T10:00'], **{key: [0] for key in w.VARIABLES}},
            'hourly_units': dict(zip(w.VARIABLES, ['°C', '%', 'mm', 'mm', 'cm', 'wmo code', 'm/s'])),
        }

    def query(self):
        return w.get_weather(37.88, 127.73, self.day, '10:30')

    @patch.object(w.requests, 'get')
    def test_time_units_and_parameters(self, get):
        get.return_value = Mock(json=Mock(return_value=self.payload))
        result = self.query()
        self.assertEqual(result['status'], 'ok')
        self.assertIn('T10:00', result['forecast_time'])
        self.assertIn('T09:00', result['precipitation_period']['start'])
        self.assertEqual(get.call_args.kwargs['params']['wind_speed_unit'], 'ms')
        self.assertEqual(get.call_args.kwargs['timeout'], 15)

    @patch.object(w.requests, 'get')
    def test_missing_value_is_not_zero(self, get):
        self.payload['hourly']['precipitation'] = [None]
        get.return_value = Mock(json=Mock(return_value=self.payload))
        result = self.query()
        self.assertEqual(result['status'], 'partial')
        self.assertIsNone(result['values']['precipitation'])

    @patch.object(w.requests, 'get')
    def test_missing_hour(self, get):
        self.payload['hourly']['time'] = []
        get.return_value = Mock(json=Mock(return_value=self.payload))
        self.assertEqual(self.query()['reason'], 'missing_forecast')

    @patch.object(w.requests, 'get', side_effect=requests.Timeout)
    def test_timeout(self, get):
        self.assertEqual(self.query()['reason'], 'api_error')

    @patch.object(w.requests, 'get')
    def test_range_without_network(self, get):
        for delta, reason in [(-1, 'past'), (16, 'out_of_range')]:
            day = (datetime.now(w.KST) + timedelta(days=delta)).date().isoformat()
            self.assertEqual(w.get_weather(37, 127, day, '10:00')['reason'], reason)
        get.assert_not_called()

    def test_invalid_input_and_tool(self):
        with self.assertRaises(ValueError):
            w.get_weather(float('nan'), 127, self.day, '10:00')
        with self.assertRaises(ValueError):
            w.get_weather(37, 127, self.day, '25:00')
        self.assertFalse(execute_tool('get_attraction_weather', {
            'attraction_id': 'invalid', 'visit_date': self.day, 'visit_time': '10:00'}, [])['ok'])

    @patch.object(w.requests, 'get')
    def test_registered_tool(self, get):
        get.return_value = Mock(json=Mock(return_value=self.payload))
        place_id = w.load_attractions().iloc[0]['관광지ID']
        result = execute_tool('get_attraction_weather', {
            'attraction_id': place_id, 'visit_date': self.day, 'visit_time': '10:30'}, [])
        self.assertTrue(result['ok'])
        self.assertEqual(result['result']['status'], 'ok')


if __name__ == '__main__':
    unittest.main()
