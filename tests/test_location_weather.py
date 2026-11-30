import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse, parse_qs
from bill_visual import corrupted, location_from_ocr
from geocoding import lookup
from insights import fetch_weather
from prototype import generate
from llm_extract import extract_visual

class Reply(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
def response(data): return Reply(json.dumps(data).encode())
class LocationWeatherTests(unittest.TestCase):
    def test_corrupted_and_missing_location(self):
        self.assertTrue(corrupted(''))
        self.assertTrue(corrupted('ABC ' + 'ĀĄĔĞ'*10))
        self.assertIsNone(location_from_ocr('garbled text\nproperty type villa'))
        self.assertEqual(location_from_ocr('A Street, Example District\nExample City, UAE')[0], 'Example District, UAE')
    def test_city_and_ambiguous_and_no_result(self):
        x={'display_name':'Example City, Testland','lat':'10','lon':'20','addresstype':'city','address':{'country_code':'tt'}}
        a=lookup('Example City, Testland',lambda *a,**k:response([x])); self.assertIn('city',a[0]['precision'])
        self.assertEqual(len(lookup('Example City',lambda *a,**k:response([x,x]))),2)
        self.assertEqual(lookup('Unknown',lambda *a,**k:response([])),[])
        with self.assertRaisesRegex(ValueError,'unavailable'): lookup('Place',lambda *a,**k: (_ for _ in ()).throw(OSError()))
    def test_weather_coordinates_and_matching(self):
        rows=generate('2025-01-08T00:00:00+04:00','30','300','60')
        stamps=sorted({r.timestamp[:16] for r in rows})
        def fake(url,timeout):
            q=parse_qs(urlparse(url).query)
            self.assertEqual(q['latitude'],['24.3']); self.assertEqual(q['longitude'],['55.8']); self.assertEqual(q['timezone'],['Asia/Dubai']); self.assertEqual(q['hourly'],['temperature_2m'])
            return response({'hourly':{'time':stamps,'temperature_2m':[25]*len(stamps)}})
        with tempfile.TemporaryDirectory() as temp, patch('insights.urlopen',side_effect=fake):
            result=fetch_weather(rows,24.3,55.8,'Asia/Dubai',True,Path(temp)); self.assertEqual(len(result['hourly']),168); self.assertEqual(result['missing_hours'],0)
            cached=fetch_weather(rows,24.3,55.8,'Asia/Dubai',True,Path(temp)); self.assertTrue(cached['cached'])
    def test_weather_without_readings_and_invalid_date_range(self):
        from datetime import datetime, timedelta
        stamps=[(datetime(2026,10,25)+timedelta(hours=i)).isoformat(timespec='minutes') for i in range(168)]
        def fake(url, timeout):
            q=parse_qs(urlparse(url).query)
            self.assertEqual(q['start_date'], ['2026-10-25'])
            self.assertEqual(q['end_date'], ['2026-10-31'])
            return response({'hourly':{'time':stamps,'temperature_2m':[25]*168}})
        with tempfile.TemporaryDirectory() as temp, patch('insights.urlopen', side_effect=fake):
            result=fetch_weather([],24.2248697,55.7452211,'Asia/Dubai',True,Path(temp),start_date='2026-10-25',end_date='2026-10-31')
            self.assertEqual(len(result['hourly']),168)
            self.assertFalse(result['has_readings'])
            self.assertIn('Weather only',result['comparison'])
            self.assertEqual(result['missing_hours'],0)
            with self.assertRaisesRegex(ValueError,'valid start'):
                fetch_weather([],24,55,'Asia/Dubai',True,Path(temp),start_date='2026-11-01',end_date='2026-10-31')
    def test_geocoder_prioritizes_city_over_larger_region(self):
        county={'display_name':'Al Ain Region, UAE','lat':'23.7','lon':'55.2','addresstype':'county','address':{'country_code':'ae'}}
        city={'display_name':'Al Ain City, UAE','lat':'24.2','lon':'55.7','addresstype':'city','address':{'country_code':'ae'}}
        result=lookup('Al Ain',lambda *a,**k:response([county,city]))
        self.assertEqual(result[0]['name'],'Al Ain City, UAE')
        self.assertIn('administrative region',result[1]['precision'])
    def test_one_utility_and_target(self):
        rows=generate('2025-01-08T00:00:00+04:00','28','280',None)
        from decimal import Decimal
        self.assertEqual(len(rows),168); self.assertEqual(sum(Decimal(r.value) for r in rows),Decimal(70))
    def test_visual_evidence_unverified(self):
        result={'output':[{'content':[{'type':'output_text','text':json.dumps({'location':{'value':'Example City','evidence':'Address shows Example City'}})}]}]}
        f=extract_visual(b'png',1,['location'],api_key='dummy',opener=lambda *a,**k:response(result))
        self.assertEqual(f['location']['status'],'uncertain'); self.assertIn('not text-verified',f['location']['evidence'])
if __name__=='__main__': unittest.main()
