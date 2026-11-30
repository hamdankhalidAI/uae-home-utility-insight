import tempfile
import unittest
from decimal import Decimal
from datetime import datetime, timedelta
from unittest.mock import patch
from insights import load_csv, simulate, analyze, fetch_weather, weather_compare

class InsightsTests(unittest.TestCase):
    def test_csv_units_zero_and_cumulative(self):
        csv='timestamp,utility,value,unit,kind\n2025-01-01T00:00:00+04:00,electricity,1000,Wh,cumulative\n2025-01-01T01:00:00+04:00,electricity,1000,Wh,cumulative\n2025-01-01T02:00:00+04:00,electricity,2000,Wh,cumulative\n2025-01-01T00:00:00+04:00,water,1000,L,interval\n'
        rows,issues=load_csv(csv); self.assertEqual([r.value for r in rows],['0.000','1.000','1.000']); self.assertFalse(issues)
    def test_csv_errors_and_gaps(self):
        head='timestamp,utility,value,unit,kind\n'; line='2025-01-01T00:00:00+04:00,water,1,m3,interval\n'
        with self.assertRaisesRegex(ValueError,'duplicate'): load_csv(head+line+line)
        with self.assertRaises(ValueError): load_csv(head+line.replace(',1,',',-1,'))
        rows,issues=load_csv(head+line+line.replace('T00:', 'T02:')); self.assertTrue(issues); self.assertTrue(analyze(rows,{})['utilities']['water']['gaps'])
        with self.assertRaisesRegex(ValueError,'decreased'): load_csv(head+line.replace('interval','cumulative')+line.replace('T00:','T01:').replace(',1,',',0,').replace('interval','cumulative'))
    def test_simulated_totals_and_scenarios(self):
        from prototype import generate
        for scenario in ('none','night_water_leak','night_elec_increase','both'):
            rows=generate('2025-01-08T00:00:00+04:00','7','12064','73',scenario)
            if scenario=='none':
                for u,total in [('electricity',Decimal('12064')),('water',Decimal('73'))]: self.assertEqual(sum(Decimal(r.value) for r in rows if r.utility==u),total)
            self.assertEqual(any(r.event for r in rows),scenario!='none')
            self.assertTrue(all(1<=datetime.fromisoformat(r.timestamp).hour<5 for r in rows if r.event))
        with self.assertRaises(ValueError): generate('2025-01-08T00:00:00+04:00','7','100','20','ac_degradation')
    def test_projection_and_tariff_confirmation(self):
        rows=simulate('2025-01-01T00:00:00+04:00','2025-01-02T00:00:00+04:00','12','2','none')
        cfg={'confirmed':True,'category':'residential_national_villa','period_days':'2','effective_to':'2025-01-02','vat_treatment':'exclusive'}
        result=analyze(rows,cfg); self.assertIn('1.69 AED',result['utilities']['electricity']['projection']); self.assertIn('within',result['utilities']['electricity']['allowance']); self.assertIn('8.78 AED',result['utilities']['water']['projection'])
        cfg['confirmed']=False; self.assertIn('Confirm tariff',analyze(rows,cfg)['utilities']['electricity']['projection'])
    def test_sustained_detection_and_insufficient_history(self):
        from prototype import generate
        rows=generate('2025-01-08T00:00:00+04:00','7','100','100','night_water_leak')
        self.assertIn('Sustained elevated',analyze(rows,{})['utilities']['water']['night'])
        self.assertIn('Insufficient',analyze(rows[:24],{})['utilities']['electricity']['night'])
    def test_weather_missing_and_failure(self):
        rows=simulate('2025-01-01T00:00:00+04:00','2025-01-11T00:00:00+04:00','100','30','none')
        self.assertIn('missing',weather_compare(rows,{}))
        with tempfile.TemporaryDirectory() as temp:
            with patch('insights.urlopen', side_effect=OSError('offline')):
                self.assertIn('error',fetch_weather(rows,24,54,'Asia/Dubai',True, __import__('pathlib').Path(temp)))
            with self.assertRaisesRegex(ValueError,'Confirm'): fetch_weather(rows,24,54,'Asia/Dubai',False)
            with self.assertRaisesRegex(ValueError,'offsets'): fetch_weather(rows,24,54,'Europe/London',True)
        weather={(datetime(2025,1,1)+timedelta(days=i)).date().isoformat():25 for i in range(10)}
        self.assertIn('mean of 9',weather_compare(rows,weather))
if __name__=='__main__': unittest.main()
