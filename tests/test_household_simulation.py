from datetime import datetime,timedelta
from decimal import Decimal
import pytest
from prototype import generate
from insights import analyze

END='2025-01-08T00:00:00+04:00'
START=datetime.fromisoformat(END)-timedelta(days=7)
def temperatures(daytemp): return {(START+timedelta(hours=i)).isoformat(): (daytemp if 8<=i%24<23 else 20) for i in range(168)}
def series(rows,utility): return [x for x in rows if x.utility==utility]
def test_profile_bill_totals_and_weather_effect():
    cold=generate(END,'30','1200','60',temperatures=temperatures(20))
    hot=generate(END,'30','1200','60',temperatures=temperatures(40))
    assert len(hot)==336
    for u,total in [('electricity',Decimal('280')),('water',Decimal('14'))]: assert sum(Decimal(r.value) for r in series(hot,u))==total
    elec=series(hot,'electricity'); water=series(hot,'water')
    assert Decimal(elec[20].value)>Decimal(elec[2].value)
    assert Decimal(water[7].value)>Decimal(water[2].value)*10
    assert Decimal(water[20].value)>Decimal(water[2].value)*10
    assert Decimal(elec[12].value)>Decimal(series(cold,'electricity')[12].value)
    missing=temperatures(30); missing.pop(next(iter(missing)))
    with pytest.raises(ValueError,match='Missing matched'): generate(END,'30','1200','60',temperatures=missing)
def test_night_only_anomalies_are_not_rescaled():
    base=generate(END,'30','1200','60',temperatures=temperatures(30))
    test=generate(END,'30','1200','60','both',temperatures(30))
    for b,t in zip(base,test):
        if t.event:
            assert 1<=datetime.fromisoformat(t.timestamp).hour<5
            assert Decimal(t.value)>Decimal(b.value)
        else: assert t.value==b.value
    assert len([x for x in test if x.event])==24
    result=analyze(test,{})
    assert 'Sustained elevated' in result['utilities']['electricity']['night']
    assert 'Sustained elevated' in result['utilities']['water']['night']
