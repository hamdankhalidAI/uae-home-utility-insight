from __future__ import annotations
import copy
import io
import json
import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from pypdf import PdfReader
import insights
import advisor
import llm_extract
import prototype
import bill_visual
import csv
from datetime import datetime, timedelta
from plot_simulated_tests import plot, plot_detailed
import geocoding
from config import load_config
import os
load_config()
from urllib.parse import urlencode
from urllib.request import urlopen

@dataclass
class Field:
    value: Optional[str] = None
    page: Optional[int] = None
    evidence: Optional[str] = None
    status: str = 'missing'

NAMES = ['provider','issue_date','period_start','period_end','days','property_type','location','electricity_previous','electricity_current','electricity_consumption','electricity_unit','electricity_green_quantity','electricity_green_rate','electricity_green_charge','electricity_red_quantity','electricity_red_rate','electricity_red_charge','electricity_before_vat','electricity_vat','electricity_total','electricity_yoy','water_previous','water_current','water_consumption','water_unit','water_green_quantity','water_green_rate','water_green_charge','water_red_quantity','water_red_rate','water_red_charge','water_before_vat','water_vat','water_total','water_yoy','current_charges','previous_balance','payments','previous_balance_after_payments','adjustments','final_balance','historical_values']
NUM = r'-?[\d,]+(?:\.\d+)?'

def extract(pages: list[str]) -> dict[str, Field]:
    fields = {n: Field() for n in NAMES}
    def setfield(key: str, value: str, page: int, evidence: str, status: str = 'extracted') -> None:
        fields[key] = Field(value.strip(), page, evidence.strip(), status)
    def match(key: str, pattern: str, line: str, page: int, status: str = 'extracted') -> None:
        m = re.search(pattern, line, re.I)
        if m: setfield(key, m.group(1), page, line, status)
    for page, text in enumerate(pages, 1):
        lines = text.splitlines()
        section = None
        for i, line in enumerate(lines):
            s = line.strip()
            if re.fullmatch(r'Electricity', s, re.I): section = 'electricity'
            elif re.fullmatch(r'Water', s, re.I): section = 'water'
            if 'TAQA Distribution' in line: setfield('provider', 'TAQA Distribution', page, line)
            match('issue_date', r'ISSUE DATE\s+(\d{1,2}\s+\w+\s+\d{4})', line, page)
            match('property_type', r'PROPERTY TYPE\s+([A-Za-z ]+)', line, page)
            # Address extraction is deliberately restricted to the readable city/country fragment.
            match('location', r'\b(ABU DHABI, UAE)\b', line, page)
            match('previous_balance', r'Previous balance\s+(' + NUM + r')', line, page)
            match('payments', r'payment on\s+[^–\n]+[–-]\s*thank you\s+(' + NUM + r')', line, page)
            match('previous_balance_after_payments', r'Balance from your previous bill\s+AED\s+(' + NUM + r')', line, page)
            match('current_charges', r'Total charges this period\s+AED\s+(' + NUM + r')', line, page)
            match('final_balance', r'TOTAL IN CREDIT\s+AED\s+(' + NUM + r')', line, page)
            if re.search(r'TOTAL IN CREDIT', line, re.I) and fields['final_balance'].value and not fields['final_balance'].value.startswith('-'):
                fields['final_balance'].status = 'uncertain'
            if section:
                m = re.search(r'\b(Up|Down)\s+(\d+(?:\.\d+)?%)', line, re.I)
                if m and any('compared to' in x.lower() for x in lines[i:i+3]): setfield(section+'_yoy', m.group(1)+' '+m.group(2), page, line + ' / ' + ' '.join(x.strip() for x in lines[i+1:i+3]))
                dates = re.findall(r'\b\d{1,2}\s+[A-Za-z]{3}\s+\d{2}\b', line)
                if len(dates) >= 2:
                    setfield('period_start', dates[0], page, line); setfield('period_end', dates[1], page, line)
                m = re.search(r'(Green|Red) band\s*\([^)]*\)\s+(' + NUM + r')\s+(.+)$', line, re.I)
                if m:
                    band, rate, tail = m.groups(); band = band.lower()
                    parts = re.findall(NUM + r'|(?<!\S)-(?!\S)', tail)
                    # Layout text places previous, current, days, quantity, charge in fixed columns.
                    if len(parts) == 5:
                        prev, curr, days, qty, charge = parts
                        setfield(section+'_'+band+'_rate', rate, page, line)
                        setfield(section+'_'+band+'_quantity', qty, page, line)
                        setfield(section+'_'+band+'_charge', charge, page, line)
                        if prev != '-': setfield(section+'_previous', prev, page, line)
                        if curr != '-': setfield(section+'_current', curr, page, line)
                        if days != '-': setfield('days', days, page, line)
                        setfield(section+'_unit', 'kWh' if section == 'electricity' else 'm³', page, line, 'uncertain')
                match(section+'_before_vat', r'Total \(before VAT\).*?(' + NUM + r')\s*$', line, page)
                match(section+'_vat', r'VAT at\s+\d+(?:\.\d+)?%\s+(' + NUM + r')', line, page)
                match(section+'_total', r'TOTAL\s+INCL VAT\s+AED\s+(' + NUM + r')', line, page)
                if section == 'electricity':
                    m = re.search(r'Total \(before VAT\)\s+(' + NUM + r')\s+(' + NUM + r')\s+(' + NUM + r')', line, re.I)
                    if m: setfield('electricity_consumption', m.group(2), page, line)
                elif re.search(r'Green band', line, re.I) and fields['water_green_quantity'].value:
                    # A single band does not prove the total; verify via reconciliation and review.
                    setfield('water_consumption', fields['water_green_quantity'].value, page, line, 'uncertain')
            if re.search(r'^\s*Adjustments\s*$', line, re.I): section = None
            if section is None and re.search(r'^\s*TOTAL\s+AED\s+', line, re.I): match('adjustments', r'TOTAL\s+AED\s+(' + NUM + r')', line, page)
    fields['historical_values'] = Field(None, None, 'Historical charts are not exact tables.', 'unavailable')
    return fields

def reconcile(fields: dict[str, Field]) -> list[dict[str, str]]:
    def val(key: str) -> Optional[Decimal]:
        try:
            v = fields[key].value
            return Decimal(v.replace(',', '')) if v is not None and v.strip() else None
        except (InvalidOperation, ValueError): return None
    checks = []
    def check(label: str, keys: list[str], fn, tolerance: str = '0.01') -> None:
        values = [val(k) for k in keys]
        if any(v is None for v in values): checks.append({'label': label, 'status':'needs review', 'detail':'Required values are missing or not numeric.'}); return
        expected, actual = fn(*values)
        delta = actual - expected
        checks.append({'label':label, 'status':'match' if abs(delta) <= Decimal(tolerance) else 'mismatch', 'detail':f'Expected {expected}; reported {actual}; difference {delta} (tolerance {tolerance}).'})
    for u in ('electricity','water'):
        check(u+' meter readings', [u+'_previous',u+'_current',u+'_consumption'], lambda a,b,c:(b-a,c))
        # Missing bands are not implicitly zero; a missing red band remains unresolved.
        bands = [u+'_green_quantity', u+'_red_quantity', u+'_consumption']
        if fields[u+'_red_quantity'].value is None:
            checks.append({'label':u+' band quantities','status':'needs review','detail':'Red band not explicitly extracted; confirm whether it is zero.'})
        else: check(u+' band quantities', bands, lambda a,b,c:(a+b,c))
        for b in ('green','red'):
            check(u+' '+b+' charge', [u+'_'+b+'_quantity',u+'_'+b+'_rate',u+'_'+b+'_charge'], lambda a,b,c:(a*b,c), '0.01')
        check(u+' VAT total',[u+'_before_vat',u+'_vat',u+'_total'],lambda a,b,c:(a+b,c))
    check('Current-period utilities',['electricity_total','water_total','current_charges'],lambda a,b,c:(a+b,c))
    check('Previous balance and payments',['previous_balance','payments','previous_balance_after_payments'],lambda a,b,c:(a+b,c))
    check('Final account balance',['previous_balance_after_payments','current_charges','adjustments','final_balance'],lambda a,b,c,d:(a+b+c,d))
    return checks

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None: pass
    def send_json(self, data: object, status: int = 200) -> None:
        body=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self) -> None:
        static_files={'/static/vendor/pico.min.css':Path(__file__).parent/'static/vendor/pico.min.css', '/static/app.css':Path(__file__).parent/'static/app.css'}
        if self.path in static_files:
            body=static_files[self.path].read_bytes(); self.send_response(200); self.send_header('Content-Type','text/css; charset=utf-8'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path.startswith('/charts/'):
            name=self.path.removeprefix('/charts/')
            if not re.fullmatch(r'simulation(?:_\d+)?(?:_detailed)?\.(?:svg|png)',name): self.send_error(404); return
            chart=Path(__file__).parent/'outbox'/name
            if not chart.is_file(): self.send_error(404); return
            body=chart.read_bytes(); self.send_response(200); self.send_header('Content-Type','image/png' if name.endswith('.png') else 'image/svg+xml'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path != '/': self.send_error(404); return
        body=Path(__file__).with_name('index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self) -> None:
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length <= 0 or length > 15_000_000: raise ValueError('File or request exceeds the 15 MB limit.')
            data=self.rfile.read(length)
            if self.path == '/extract':
                if not data.startswith(b'%PDF-'): raise ValueError('Please select a PDF file.')
                reader=PdfReader(io.BytesIO(data))
                if reader.is_encrypted: raise ValueError('Password-protected PDFs are not supported.')
                if len(reader.pages)>50: raise ValueError('PDF exceeds the 50-page limit.')
                pages=[p.extract_text(extraction_mode='layout') or '' for p in reader.pages]
                raw=extract(pages)
                mode='local text extraction'; notices=[]
                if pages and bill_visual.corrupted(pages[0]):
                    crop=bill_visual.render_page(data,0,crop_address=True)
                    ocr=bill_visual.local_location_ocr(crop)
                    if ocr:
                        raw['location']=Field(ocr[0],1,'Local visual OCR: '+ocr[1],'uncertain')
                        notices.append('Page 1 contains corrupted PDF text; address-region local OCR is uncertain and needs review.')
                    elif os.environ.get('OPENAI_API_KEY'):
                        try:
                            visual=llm_extract.extract_visual(crop,1,['location'])
                            if 'location' in visual: raw['location']=Field(**visual['location'])
                            mode+=' + OpenAI vision'; notices.append('Page 1 address crop sent to OpenAI; review visual result.')
                        except ValueError: notices.append('OpenAI visual fallback failed; review page 1 location manually.')
                    else: notices.append('Address text may be corrupted. Local OCR unavailable and no OpenAI key configured; review page 1 manually.')
                for index,page in enumerate(pages):
                    if len(page.strip())<40 and os.environ.get('OPENAI_API_KEY'):
                        try:
                            image=bill_visual.render_page(data,index)
                            visual=llm_extract.extract_visual(image,index+1,[n for n in NAMES if n!='historical_values'])
                            for name,field in visual.items():
                                if not raw[name].value: raw[name]=Field(**field)
                                elif raw[name].value != field['value']:
                                    raw[name].status='uncertain'; raw[name].evidence=(raw[name].evidence or '')+' / Conflicting visual reading: '+field['value']
                            mode+=' + OpenAI vision'; notices.append('A text-poor page was sent to OpenAI; review visual values.')
                        except ValueError: notices.append('OpenAI visual fallback failed for a text-poor page.')
                notice=' '.join(notices) or 'Text extraction complete. Review values and billing assumptions.'
                self.send_json({'fields':{k:asdict(v) for k,v in raw.items()}, 'checks':reconcile(raw), 'text_found':any(p.strip() for p in pages),'extraction_mode':mode,'notice':notice})
            elif self.path == '/reconcile':
                payload=json.loads(data); fields={n:Field(value=payload.get(n)) for n in NAMES}; self.send_json({'checks':reconcile(fields)})
            elif self.path in ('/readings/csv', '/readings/analyze', '/readings/weather', '/readings/prototype', '/readings/advice', '/geocode'):
                payload=json.loads(data)
                if self.path == '/readings/advice':
                    if not os.environ.get('OPENAI_API_KEY'): raise ValueError('OpenAI API key not configured. Add OPENAI_API_KEY to the project .env and restart the app.')
                    bill=payload.get('bill') or {}
                    if not isinstance(bill,dict): raise ValueError('Invalid bill data.')
                    bill={k:(str(v) if v is not None else None) for k,v in bill.items() if k in NAMES}
                    readings=insights.validate_readings(payload.get('readings')) if payload.get('readings') else []
                    fields={n:Field(value=bill.get(n)) for n in NAMES}; checks=reconcile(fields)
                    weather=None
                    if readings and payload.get('location_confirmed') is True:
                        try: weather=insights.fetch_weather(readings,payload.get('latitude'),payload.get('longitude'),payload.get('timezone'),True)
                        except ValueError: weather=None
                    context=advisor.prepare_context(readings,bill,checks,weather)
                    response=advisor.generate_advice(context)
                    self.send_json({'advice':response,'data_source':context['readings']['source'] if context['readings'] else 'bill only','weather_used':context['weather']['status']!='unavailable or not requested','simulated':bool(readings and readings[0].source=='simulated')})
                elif self.path == '/geocode':
                    location=payload.get('location','').strip()
                    self.send_json({'options':geocoding.lookup(location)})
                elif self.path == '/readings/prototype':
                    end=payload.get('end'); days=payload.get('days'); e=payload.get('electricity'); w=payload.get('water'); scenario=payload.get('scenario','none')
                    try:
                        end_time=datetime.fromisoformat(end.replace('Z','+00:00'))
                    except (ValueError,AttributeError): raise ValueError('Review the bill period end before generating.')
                    if not payload.get('confirmed'): raise ValueError('Select and confirm the bill location before fetching matched weather.')
                    weather=insights.fetch_weather([],payload.get('latitude'),payload.get('longitude'),payload.get('timezone'),True,start_date=(end_time.date()-timedelta(days=7)).isoformat(),end_date=(end_time.date()-timedelta(days=1)).isoformat())
                    if weather.get('error'): raise ValueError(weather['error']+' Matched weather is required for this test.')
                    if weather.get('missing_hours'): raise ValueError('Matched weather is incomplete; retry later. No temperatures were invented.')
                    temperatures={x['timestamp']:x['temperature_c'] for x in weather['hourly']}
                    baseline=prototype.generate(end,days,e,w,'none',temperatures,payload.get('garden',True))
                    test=prototype.generate(end,days,e,w,scenario,temperatures,payload.get('garden',True))
                    folder=Path(__file__).parent; outbox=folder/'outbox'; outbox.mkdir(exist_ok=True)
                    i=0
                    while True:
                        suffix='' if i==0 else '_'+str(i)
                        first=folder/('prototype_readings'+suffix+'.csv'); second=folder/('simulated_tests'+suffix+'.csv'); third=folder/('temperature'+suffix+'.csv'); chart=outbox/('simulation'+suffix+'.svg'); detailed=outbox/('simulation'+suffix+'_detailed.svg')
                        if not any(p.exists() for p in (first,second,third,chart,chart.with_suffix('.png'),detailed)): break
                        i+=1
                    prototype.write_csv(first,baseline); prototype.write_csv(second,test)
                    with third.open('x',encoding='utf-8',newline='') as f:
                        writer=csv.DictWriter(f,fieldnames=['timestamp','temperature_c']); writer.writeheader(); writer.writerows(weather['hourly'])
                    plot(second,chart,first,third); plot_detailed(second,detailed,first,third)
                    self.send_json({'readings':[asdict(r) for r in test], 'files':[first.name,second.name,third.name,str(chart.relative_to(folder)),str(detailed.relative_to(folder)),str(chart.with_suffix('.png').relative_to(folder))], 'weather_source':weather['source']})
                elif self.path == '/readings/csv':
                    readings, issues=insights.load_csv(payload.get('csv',''))
                    self.send_json({'readings':[asdict(r) for r in readings], 'issues':issues})
                else:
                    items=payload.get('readings')
                    if self.path == '/readings/analyze':
                        readings=insights.validate_readings(items)
                        result=insights.analyze(readings,{})
                        estimates=insights.bill_benchmark(readings,payload.get('bill',{}))
                        for u,item in result['utilities'].items(): item['projection']=estimates.get(u,''); item.pop('allowance',None)
                        self.send_json(result)
                    else:
                        readings=insights.validate_readings(items) if items else []
                        self.send_json(insights.fetch_weather(readings,payload.get('latitude'),payload.get('longitude'),payload.get('timezone'),payload.get('confirmed') is True,start_date=payload.get('start_date'),end_date=payload.get('end_date')))
            else: self.send_error(404)
        except Exception as exc:
            self.send_json({'error': 'Unable to process this file. Check that it is a readable PDF.' if self.path == '/extract' and not isinstance(exc, ValueError) else str(exc) if isinstance(exc, (ValueError, KeyError)) else 'Unable to process request.'},400)

if __name__ == '__main__':
    print('Open http://127.0.0.1:8765')
    ThreadingHTTPServer(('127.0.0.1',8765), Handler).serve_forever()
