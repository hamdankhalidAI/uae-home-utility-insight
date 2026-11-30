"""Create seven-day prototypes from a reviewed bill's average, never chart estimates."""
import csv
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from dataclasses import replace
from insights import number, simulate

def generate(end, days, electricity, water, scenario='none', temperatures=None, garden=True):
    try:
        dt=datetime.fromisoformat(end.replace('Z','+00:00'))
        if dt.utcoffset() is None or dt.hour or dt.minute or dt.second or dt.microsecond: raise ValueError()
    except (ValueError,AttributeError): raise ValueError('Bill period end must be a midnight ISO timestamp with offset.')
    n=number(days,'Bill days')
    if n<7 or n>366: raise ValueError('Bill period must have at least seven days.')
    if not str(electricity or '').strip() and not str(water or '').strip(): raise ValueError('Provide at least one bill consumption total.')
    e=number(electricity,'Electricity total')*Decimal(7)/n if str(electricity or '').strip() else None
    w=number(water,'Water total')*Decimal(7)/n if str(water or '').strip() else None
    rows=simulate((dt-timedelta(days=7)).isoformat(),dt.isoformat(),str(e if e is not None else 0),str(w if w is not None else 0),scenario,temperatures,garden)
    return [r for r in rows if (r.utility=='electricity' and e is not None) or (r.utility=='water' and w is not None)]

def write_csv(path, readings):
    # Exclusive create protects user edits from accidental replacement.
    with Path(path).open('x',newline='',encoding='utf-8') as f:
        writer=csv.writer(f); writer.writerow(['timestamp','utility','value','unit','kind','source','event'])
        for r in readings: writer.writerow([r.timestamp,r.utility,r.value,'kWh' if r.utility=='electricity' else 'm3','interval','simulated',r.event])
