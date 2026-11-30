from __future__ import annotations
import csv, io, json, hashlib, math
from dataclasses import dataclass, asdict
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from tariffs import banded_tariff, load_taqa_tariffs

D = Decimal
@dataclass
class Reading:
    timestamp: str  # start of the hour, ISO 8601 with offset
    utility: str
    value: str       # interval consumption in kWh or m3
    source: str
    event: str = ''

def number(value, name):
    try:
        result = D(str(value).replace(',', '').strip())
        if not result.is_finite() or result < 0: raise ValueError()
        return result
    except (InvalidOperation, ValueError, TypeError): raise ValueError(f'{name} must be a finite non-negative number.')

def parse_time(value):
    try:
        t = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if t.utcoffset() is None or t.minute or t.second or t.microsecond: raise ValueError()
        return t
    except (ValueError, TypeError, AttributeError): raise ValueError('Timestamps must be ISO 8601 with a UTC offset, aligned to the hour.')

def load_csv(text):
    reader=csv.DictReader(io.StringIO(text, newline=''))
    required={'timestamp','utility','value','unit','kind'}
    if not reader.fieldnames or not required.issubset(reader.fieldnames): raise ValueError('CSV needs timestamp, utility, value, unit, kind columns.')
    groups={'electricity':[], 'water':[]}; issues=[]; sources=set()
    for line,row in enumerate(reader,2):
        if line>200002: raise ValueError('CSV exceeds 200,000 rows.')
        u=(row['utility'] or '').strip().lower(); kind=(row['kind'] or '').strip().lower(); unit=(row['unit'] or '').strip().lower()
        if u not in groups or kind not in ('interval','cumulative'): raise ValueError(f'Row {line}: utility or kind is invalid.')
        units={'electricity':{'kwh':D(1),'wh':D('.001')},'water':{'m3':D(1),'m³':D(1),'l':D('.001'),'litre':D('.001'),'liter':D('.001')}}
        if unit not in units[u]: raise ValueError(f'Row {line}: unit is invalid for {u}.')
        t=parse_time(row['timestamp']); v=number(row['value'], f'Row {line} value')*units[u][unit]
        source=(row.get('source') or 'user-provided').strip().lower()
        if source not in ('simulated','user-provided'): raise ValueError(f'Row {line}: invalid source.')
        sources.add(source)
        groups[u].append((t,v,kind,(row.get('event') or '')[:50],source))
    if len(sources)>1: raise ValueError('Do not mix simulated and user-provided readings.')
    readings=[]
    for u, rows in groups.items():
        rows.sort(key=lambda x:x[0].astimezone(timezone.utc))
        kinds={x[2] for x in rows}
        if len(kinds)>1: raise ValueError(f'{u}: do not mix interval and cumulative rows.')
        for i,(t,v,kind,event,source) in enumerate(rows):
            if i:
                delta=t.astimezone(timezone.utc)-rows[i-1][0].astimezone(timezone.utc)
                if delta == timedelta(0): raise ValueError(f'{u}: duplicate timestamp.')
                if delta != timedelta(hours=1):
                    issues.append(f'{u}: missing hourly periods before {t.isoformat()}.')
                    if kind=='cumulative': raise ValueError(f'{u}: missing cumulative readings; hourly consumption cannot be reconstructed across the gap.')
            if kind=='cumulative':
                if i==0: continue
                v-=rows[i-1][1]
                if v<0: raise ValueError(f'{u}: cumulative meter reading decreased; check reset or rollover.')
                t=rows[i-1][0]
            readings.append(Reading(t.isoformat(),u,str(v),source,event))
    if not readings: raise ValueError('No complete hourly intervals found.')
    return readings, issues

# Relative hourly weights are illustrative household profiles, not measured usage.
ELECTRIC_PROFILE = tuple(map(D, ['0.55','0.48','0.44','0.42','0.42','0.45','0.55','0.65','0.72','0.80','0.86','0.92','0.98','1.00','1.00','1.03','1.10','1.25','1.60','1.85','1.95','1.90','1.70','1.10']))
WATER_PROFILE = tuple(map(D, ['0.08','0.02','0.02','0.02','0.03','0.50','1.50','2.20','1.80','0.75','0.35','0.35','0.40','0.40','0.40','0.40','0.45','0.55','0.75','1.50','1.85','1.65','1.10','0.30']))

def simulate(start, end, electricity, water, scenario='none', temperatures=None, garden=True):
    a=parse_time(start); b=parse_time(end)
    hours=int((b.astimezone(timezone.utc)-a.astimezone(timezone.utc)).total_seconds()/3600)
    if hours < 24 or hours>24*366 or (b.astimezone(timezone.utc)-a.astimezone(timezone.utc)) != timedelta(hours=hours): raise ValueError('Simulation period must be 24–8784 whole hours.')
    if scenario not in ('none','night_water_leak','night_elec_increase','both','temperature_increase','party_spike'): raise ValueError('Unknown simulation scenario.')
    if scenario!='none' and hours!=168: raise ValueError('Test scenarios require exactly seven days.')
    if scenario=='temperature_increase' and temperatures is None: raise ValueError('The temperature increase scenario requires matched hourly weather.')
    temp_by_time={}
    if temperatures is not None:
        for stamp,value in temperatures.items():
            t=parse_time(stamp).astimezone(timezone.utc)
            try: temp=D(str(value))
            except (InvalidOperation,ValueError): raise ValueError('Invalid temperature.')
            if not temp.is_finite() or temp < D('-90') or temp > D('65'): raise ValueError('Invalid temperature.')
            temp_by_time[t]=temp
        required={(a+timedelta(hours=i)).astimezone(timezone.utc) for i in range(hours)}
        if not required.issubset(temp_by_time): raise ValueError('Missing matched hourly temperatures; no values were invented.')
    out=[]
    for u,total in [('electricity',number(electricity,'Electricity total')),('water',number(water,'Water total'))]:
        weights=[]
        for i in range(hours):
            t=a+timedelta(hours=i); h=t.hour
            if u=='electricity':
                w=ELECTRIC_PROFILE[h]
                # Illustrative daytime AC sensitivity above 24°C; calibrated to bill totals below.
                if temperatures is not None and 8<=h<23:
                    w+=max(D(0),temp_by_time[t.astimezone(timezone.utc)]-D(24))*D('0.04')
            else: w=WATER_PROFILE[h] if garden or h!=5 else D('0.03')
            weights.append(w)
        denom=sum(weights,D(0)); cumulative=D(0); allocated=D(0)
        for i,w in enumerate(weights):
            cumulative+=w; target=total if i==hours-1 else (total*cumulative/denom).quantize(D('.00000001'))
            target=min(total,target); value=target-allocated; allocated=target
            t=a+timedelta(hours=i); event=''
            if i>=96 and 1<=t.hour<5:
                if u=='water' and scenario in ('night_water_leak','both'):
                    value+=max(total/D(hours)*D('2'),D('0.02')); event='night_water_leak'
                elif u=='electricity' and scenario in ('night_elec_increase','both'):
                    value+=max(total/D(hours),D('0.25')); event='night_elec_increase'
            if scenario=='temperature_increase' and u=='electricity' and i>=96 and 8<=t.hour<23:
                above=max(D(0),temp_by_time[t.astimezone(timezone.utc)]-D(24))
                if above>0:
                    value+=total/D(hours)*above*D('0.065'); event='temperature_increase'
            # One evening event: a gradual increase, peak, and decline rather than a single implausible impulse.
            if scenario=='party_spike' and i//24==5 and 18<=t.hour<24:
                ramp=tuple(map(D,['0.35','0.65','1.00','1.25','0.90','0.45']))[t.hour-18]
                value+=total/D(hours)*ramp*(D(1) if u=='electricity' else D('0.6'))
                event='party_spike'
            out.append(Reading(t.isoformat(),u,str(value),'simulated',event))
    return out

def validate_readings(items):
    if not isinstance(items,list) or not items or len(items)>200000: raise ValueError('Readings are missing or too large.')
    out=[]; seen=set(); source=None
    for x in items:
        u=x.get('utility'); src=x.get('source'); t=parse_time(x.get('timestamp')); v=number(x.get('value'),'Reading')
        if u not in ('electricity','water') or src not in ('simulated','user-provided'): raise ValueError('Invalid reading source or utility.')
        if source and source!=src: raise ValueError('Do not mix simulated and user-provided readings.')
        source=src; key=(u,t.astimezone(timezone.utc))
        if key in seen: raise ValueError('Duplicate reading.')
        seen.add(key); out.append(Reading(t.isoformat(),u,str(v),src,str(x.get('event',''))[:50]))
    return out

def totals_and_gaps(readings):
    groups={u:sorted([r for r in readings if r.utility==u],key=lambda r:parse_time(r.timestamp).astimezone(timezone.utc)) for u in ('electricity','water')}
    gaps={u:any(parse_time(b.timestamp).astimezone(timezone.utc)-parse_time(a.timestamp).astimezone(timezone.utc)!=timedelta(hours=1) for a,b in zip(rows,rows[1:])) for u,rows in groups.items()}
    return groups,gaps

def analyze(readings, assumptions):
    groups,gaps=totals_and_gaps(readings); result={'source':readings[0].source,'utilities':{},'notes':[]}
    for u,rows in groups.items():
        if not rows: continue
        vals=[number(r.value,'value') for r in rows]; total=sum(vals,D(0)); item={'intervals':len(rows),'total':str(total),'unit':'kWh' if u=='electricity' else 'm³','gaps':gaps[u]}
        if gaps[u]: item['projection']='Unavailable: missing hourly periods.'
        else:
            try:
                if not assumptions.get('confirmed'): raise ValueError('Confirm tariff assumptions to calculate a projection.')
                reference=load_taqa_tariffs(); cfg=banded_tariff(assumptions.get('category',''))[u]; days=number(assumptions.get('period_days'),'Billing days'); allowance=cfg['daily_allowance']; green=cfg['green_rate']; red=cfg['red_rate']; vat=reference['metadata']['vat_rate_percent']
                if days==0 or days>366 or D(len(rows))/24>days: raise ValueError('Billing days must cover the readings and be between 1 and 366.')
                start=date.fromisoformat(reference['metadata']['comparison_effective_from']); end=date.fromisoformat(assumptions['effective_to']); first=parse_time(rows[0].timestamp).date(); last=parse_time(rows[-1].timestamp).date()
                if assumptions.get('vat_treatment') not in ('exclusive','inclusive') or start>first or end<last+timedelta(days=int(math.ceil(float(days-D(len(rows))/24)))): raise ValueError('Confirm VAT treatment and applicability through the projected period.')
                projected=total*days*24/D(len(rows)); threshold=allowance*days; excess=max(D(0),projected-threshold); base=min(projected,threshold)*green+excess*red
                charge=base*(1+vat/100) if assumptions['vat_treatment']=='exclusive' else base
                item['projection']=f'{charge.quantize(D("0.01"))} AED estimated; projected {projected.quantize(D("0.01"))} {item["unit"]}. VAT {assumptions["vat_treatment"]}; excludes other charges.'
                item['allowance']=f'Projected {"above" if projected>threshold else "within"} assumed period allowance of {threshold} {item["unit"]}; based on observed average.'
            except (KeyError,ValueError,TypeError) as e: item['projection']='Unavailable: '+str(e)
        # Compare three most recent complete local nights (01–04) with at least four earlier nights.
        nights={}
        for r in rows:
            t=parse_time(r.timestamp)
            if 1<=t.hour<5: nights.setdefault(t.date(),[]).append(number(r.value,'value'))
        complete=sorted((d,sum(v,D(0))) for d,v in nights.items() if len(v)==4)
        if len(complete)>=7 and all((complete[i+1][0]-complete[i][0]).days==1 for i in range(len(complete)-1)):
            base=sum((v for _,v in complete[:-3]),D(0))/D(len(complete)-3); recent=[v for _,v in complete[-3:]]
            if base>0 and all(v>base*D('1.5') for v in recent): item['night']='Sustained elevated nighttime use: all last 3 nights exceed the earlier-night average by 50%. Possible explanations include schedule or occupancy changes; investigate, not proof of a fault.'
            else: item['night']='No sustained elevation detected against the earlier-night average.'
        else: item['night']='Insufficient complete consecutive nights (need at least 7) for nighttime comparison.'
        result['utilities'][u]=item
    if readings[0].source=='simulated': result['notes'].append('SIMULATED DATA: scenario events are injected and are not real household findings. Totals are held fixed to the supplied bill totals.')
    return result

def bill_benchmark(readings, fields):
    """Scale the bill's observed per-unit cost; this does not assert future tariff terms."""
    groups,gaps=totals_and_gaps(readings); out={}
    for u,rows in groups.items():
        if not rows: continue
        try:
            if gaps[u]: raise ValueError('missing hourly periods')
            bill_usage=number(fields.get(u+'_consumption'),'Bill consumption')
            bill_charge=number(fields.get(u+'_total'),'Bill utility total')
            days=number(fields.get('days'),'Bill days')
            if bill_usage==0 or days==0 or days>366: raise ValueError('bill consumption or days is missing or zero')
            projected=sum((number(x.value,'Reading') for x in rows),D(0))*days*24/D(len(rows))
            estimate=projected*bill_charge/bill_usage
            out[u]=f'Bill-based estimate: AED {estimate.quantize(D("0.01"))} for {days} days, using the bill’s average cost per unit including its displayed VAT. Band rates and other charges can change; this is not an exact bill.'
        except (ValueError,InvalidOperation): out[u]='Estimate unavailable: review bill consumption, utility total and days, and check for missing reading hours.'
    return out

def weather_compare(readings, weather):
    groups,gaps=totals_and_gaps(readings); rows=groups['electricity']
    if gaps['electricity']: return 'Unavailable: electricity readings have gaps.'
    daily={}
    for r in rows:
        t=parse_time(r.timestamp); daily.setdefault(t.date().isoformat(),[]).append(number(r.value,'value'))
    complete=[(d,sum(v,D(0))) for d,v in sorted(daily.items()) if len(v)==24]
    if not complete or weather.get(complete[-1][0]) is None: return 'Unavailable: weather is missing for the latest complete reading day.'
    usable=[(d,v,weather.get(d)) for d,v in complete if weather.get(d) is not None]
    if len(usable)<8: return 'Insufficient matched complete daily readings and weather (need at least 8 days).'
    target=usable[-1]; peers=[x for x in usable[:-1] if abs(float(x[2])-float(target[2]))<=2]
    if len(peers)<7: return 'Insufficient earlier days within 2°C of the latest day (need 7).'
    base=sum((x[1] for x in peers),D(0))/D(len(peers))
    return f'Latest complete day: {target[1]} kWh; mean of {len(peers)} earlier days within 2°C: {base.quantize(D("0.01"))} kWh. Association only; other factors may explain differences.'

def fetch_weather(readings, latitude, longitude, tz, confirmed, cache_dir=Path('.weather-cache'), start_date=None, end_date=None):
    if not confirmed: raise ValueError('Confirm the coordinates and time zone correspond to the reading location.')
    try:
        lat=float(latitude); lon=float(longitude)
        if not math.isfinite(lat) or not math.isfinite(lon) or not -90<=lat<=90 or not -180<=lon<=180: raise ValueError()
        zone=ZoneInfo(tz)
    except (ValueError, TypeError, ZoneInfoNotFoundError): raise ValueError('Provide valid coordinates and an IANA time zone.')
    for r in readings:
        t=parse_time(r.timestamp)
        if t.utcoffset()!=t.astimezone(zone).utcoffset(): raise ValueError('Reading offsets do not match the confirmed time zone for their dates.')
    if readings:
        dates=[parse_time(r.timestamp).date() for r in readings]
        start=min(dates).isoformat(); end=max(dates).isoformat()
    else:
        try:
            first=date.fromisoformat(start_date); last=date.fromisoformat(end_date)
            if last < first or (last-first).days >= 366: raise ValueError()
        except (ValueError, TypeError):
            raise ValueError('Select a valid start and end date within a 366-day range.')
        start=first.isoformat(); end=last.isoformat()
    params={'latitude':lat,'longitude':lon,'start_date':start,'end_date':end,'hourly':'temperature_2m','timezone':tz}
    key=hashlib.sha256(json.dumps(params,sort_keys=True).encode()).hexdigest(); path=cache_dir/(key+'.json')
    payload=None; cached=False
    if path.exists():
        try:
            payload=json.loads(path.read_text()); assert len(payload['hourly']['time'])==len(payload['hourly']['temperature_2m'])
            cached=True
        except (OSError,ValueError,KeyError,TypeError,AssertionError): payload=None
    if payload is None:
        try:
            with urlopen('https://archive-api.open-meteo.com/v1/archive?'+urlencode(params),timeout=15) as response: payload=json.load(response)
            dates_out=payload['hourly']['time']; temps=payload['hourly']['temperature_2m']
            if not dates_out or len(dates_out)!=len(temps): raise ValueError('Incomplete response')
            cache_dir.mkdir(mode=0o700,parents=True,exist_ok=True); path.write_text(json.dumps(payload)); path.chmod(0o600); cached=False
        except Exception: return {'error':'Weather unavailable. Check connectivity, dates, location, or try again later.'}
    hourly=dict(zip(payload['hourly']['time'],payload['hourly']['temperature_2m']))
    if readings:
        stamps=sorted({r.timestamp for r in readings},key=lambda x:parse_time(x).astimezone(timezone.utc))
    else:
        first=date.fromisoformat(start); last=date.fromisoformat(end); stamps=[]
        while first<=last:
            for hour in range(24): stamps.append(datetime.combine(first,datetime.min.time()).replace(hour=hour,tzinfo=zone).isoformat())
            first+=timedelta(days=1)
    matched=[{'timestamp':t,'temperature_c':hourly.get(parse_time(t).strftime('%Y-%m-%dT%H:%M'))} for t in stamps]
    by_date={}
    for key,value in hourly.items():
        if value is not None: by_date.setdefault(key[:10],[]).append(value)
    daily={k:sum(v)/len(v) for k,v in by_date.items() if len(v)>=24}
    missing=sum(x['temperature_c'] is None for x in matched)
    return {'comparison':weather_compare(readings,daily) if readings else 'Weather only — load or generate readings to compare consumption.', 'has_readings':bool(readings),'hourly':matched,'missing_hours':missing,'matched_weather_days':len(daily),'cached':cached,'source':'Open-Meteo historical reanalysis (hourly temperature)','start':start,'end':end}

