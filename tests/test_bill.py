import os
import unittest
from pypdf import PdfReader
from app import extract, reconcile

SAMPLE = ['''Your TAQA Distribution account is in credit
PROPERTY TYPE  Villa
ISSUE DATE 31 JAN 2025
''','''Previous balance -39.44
You’ve made a payment on 15 Jan 25 – thank you -1,000.00
Balance from your previous bill AED -1,039.44
Total charges this period AED 1,009.44
TOTAL IN CREDIT AED -30.00''','''Electricity
Up 11%   Your consumption compared to
Previous reading 01 Jan 25 Current reading 31 Jan 25
Green band (up to 400 kWh daily) 0.067 1,000.00 - - 12,000.00 804.00
Red band (Above 400 kWh daily) 0.075 - 13,064.00 30 64.00 4.80
Total (before VAT) 30 12,064.00 808.80
VAT at 5% 40.44
TOTAL INCL VAT AED 849.24''','''Water
Down 3% Your consumption compared to
Green band (up to 7 m3 daily) 2.090 500.00 573.00 30 73.00 152.57
Total (before VAT) 152.57
VAT at 5% 7.63
TOTAL INCL VAT AED 160.20''','''Adjustments
TOTAL AED 0.00''']
EXPECTED={'days':'30','electricity_consumption':'12,064.00','electricity_green_quantity':'12,000.00','electricity_green_rate':'0.067','electricity_red_quantity':'64.00','electricity_red_rate':'0.075','electricity_before_vat':'808.80','electricity_vat':'40.44','electricity_total':'849.24','water_consumption':'73.00','water_green_rate':'2.090','water_before_vat':'152.57','water_vat':'7.63','water_total':'160.20','current_charges':'1,009.44'}
class BillTests(unittest.TestCase):
    def verify(self, pages):
        f=extract(pages)
        for key,value in EXPECTED.items(): self.assertEqual(f[key].value,value,key)
        self.assertEqual(f['electricity_green_quantity'].page,3)
        self.assertIsNotNone(f['electricity_green_quantity'].evidence)
        checks=reconcile(f)
        self.assertFalse([c for c in checks if c['status']=='mismatch'])
        self.assertEqual(f['historical_values'].status,'unavailable')
        return f
    def test_synthetic(self):
        f=self.verify(SAMPLE); self.assertEqual(f["final_balance"].value, "-30.00")
    def test_mismatch_and_missing(self):
        f=self.verify(SAMPLE); f['electricity_total'].value='850.24'
        checks=reconcile(f)
        self.assertEqual(next(c for c in checks if c['label']=='electricity VAT total')['status'],'mismatch')
        self.assertEqual(next(c for c in checks if c['label']=='water band quantities')['status'],'needs review')
    @unittest.skipUnless(os.getenv('BILL_PATH'), 'private reference bill not supplied')
    def test_private_reference(self):
        pdf=PdfReader(os.environ['BILL_PATH']); f=self.verify([p.extract_text(extraction_mode='layout') or '' for p in pdf.pages]); self.assertEqual(f['final_balance'].value, '-78.12')
if __name__=='__main__': unittest.main()
