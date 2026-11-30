import io, json, tempfile, unittest
from decimal import Decimal
from pathlib import Path
from llm_extract import extract_with_llm
from prototype import generate, write_csv
from insights import load_csv
from plot_simulated_tests import plot

class Response(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
class Tests(unittest.TestCase):
    def test_evidence_verified_and_missing_key(self):
        payload={'output':[{'content':[{'type':'output_text','text':json.dumps({'electricity_consumption':{'value':'100','page':1,'evidence':'Total 100 kWh'},'water_consumption':{'value':'200','page':1,'evidence':'invented evidence'}})}]}]}
        result=extract_with_llm(['Total 100 kWh'],['electricity_consumption','water_consumption'],api_key='test',opener=lambda *a,**k:Response(json.dumps(payload).encode()))
        self.assertIn('electricity_consumption',result); self.assertNotIn('water_consumption',result); self.assertEqual(result['electricity_consumption']['status'],'uncertain')
    def test_prototype_export_and_plot(self):
        rows=generate('2025-01-31T00:00:00+04:00','30','300','60','night_water_leak')
        self.assertEqual(len(rows),336)
        self.assertEqual(sum(Decimal(x.value) for x in rows if x.utility=='electricity'),Decimal('70')); self.assertGreater(sum(Decimal(x.value) for x in rows if x.utility=='water'),Decimal('14'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'simulated_tests.csv'; write_csv(p,rows)
            text=p.read_text(); lines=text.splitlines(); first=lines[1].split(','); first[2]='123.456'; first[-1]='manual_anomaly'; lines[1]=','.join(first); p.write_text('\n'.join(lines)+'\n')
            parsed,issues=load_csv(p.read_text()); self.assertFalse(issues); self.assertTrue(all(r.source=='simulated' for r in parsed)); self.assertTrue(any(r.event=='manual_anomaly' and r.value=='123.456' for r in parsed))
            with self.assertRaises(FileExistsError): write_csv(p,rows)
            svg=Path(d)/'plot.svg'; plot(p,svg); self.assertIn('SIMULATION REPORT',svg.read_text()); self.assertTrue(svg.with_suffix('.png').is_file())
if __name__=='__main__': unittest.main()

def test_executive_report_exports_high_resolution(tmp_path):
    from PIL import Image
    from plot_simulated_tests import plot
    rows=generate('2025-01-08T00:00:00+04:00','30','300','60','night_water_leak')
    baseline=generate('2025-01-08T00:00:00+04:00','30','300','60')
    test_file=tmp_path/'test.csv'; base_file=tmp_path/'base.csv'; output=tmp_path/'report.svg'
    write_csv(test_file,rows); write_csv(base_file,baseline); plot(test_file,output,base_file)
    svg=output.read_text()
    assert 'SIMULATION REPORT' in svg
    assert '01:00–05:00 shaded' in svg
    assert '#dc2626' in svg.lower()
    with Image.open(output.with_suffix('.png')) as image:
        dpi=image.info.get('dpi'); assert dpi and abs(dpi[0]-300)<1
