import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from insights import bill_benchmark, fetch_weather
from prototype import generate

class Response(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self,*a): self.close()

class WeatherAndBillTests(unittest.TestCase):
    def test_bill_cost_is_scaled_without_manual_tariffs(self):
        rows=generate('2025-01-08T00:00:00+04:00','28','280','56')
        out=bill_benchmark(rows,{'days':'28','electricity_consumption':'280','electricity_total':'140','water_consumption':'56','water_total':'28'})
        self.assertIn('AED 140.00',out['electricity']); self.assertIn('AED 28.00',out['water']); self.assertIn('not an exact bill',out['water'])
        self.assertIn('unavailable',bill_benchmark(rows,{})['electricity'])
    def test_missing_weather_hours_are_visible(self):
        payload={'hourly':{'time':['2025-01-01T00:00'],'temperature_2m':[20]}}
        with tempfile.TemporaryDirectory() as tmp, patch('insights.urlopen',return_value=Response(json.dumps(payload).encode())):
            out=fetch_weather([],24,55,'Asia/Dubai',True,Path(tmp),start_date='2025-01-01',end_date='2025-01-01')
            self.assertEqual(len(out['hourly']),24); self.assertEqual(out['missing_hours'],23)
    def test_bad_cache_refetches(self):
        payload={'hourly':{'time':['2025-01-01T00:00'],'temperature_2m':[20]}}
        with tempfile.TemporaryDirectory() as tmp, patch('insights.urlopen',side_effect=lambda *a,**k:Response(json.dumps(payload).encode())) as mock:
            kw={'start_date':'2025-01-01','end_date':'2025-01-01'}
            fetch_weather([],24,55,'Asia/Dubai',True,Path(tmp),**kw)
            next(Path(tmp).glob('*.json')).write_text('bad')
            out=fetch_weather([],24,55,'Asia/Dubai',True,Path(tmp),**kw)
            self.assertFalse(out['cached']); self.assertEqual(mock.call_count,2)
if __name__=='__main__': unittest.main()
