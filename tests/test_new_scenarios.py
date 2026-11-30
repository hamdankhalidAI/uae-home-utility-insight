import csv
from datetime import datetime,timedelta
from decimal import Decimal
from pathlib import Path
import pytest
from prototype import generate
from simulate_scenarios import run

END='2025-01-08T00:00:00+04:00'
START=datetime.fromisoformat(END)-timedelta(days=7)
TEMPS={(START+timedelta(hours=i)).isoformat(): (34 if 8<=i%24<23 else 20) for i in range(168)}

def test_temperature_increase_matches_hot_hours_and_preserves_baseline():
    baseline=generate(END,30,1200,60,temperatures=TEMPS)
    changed=generate(END,30,1200,60,'temperature_increase',TEMPS)
    events=[r for r in changed if r.event]
    assert len(events)==45
    assert all(r.utility=='electricity' and 8<=datetime.fromisoformat(r.timestamp).hour<23 for r in events)
    for b,r in zip(baseline,changed):
        assert Decimal(r.value)>Decimal(b.value) if r.event else r.value==b.value
    with pytest.raises(ValueError,match='requires matched'): generate(END,30,1200,60,'temperature_increase')
    cool={k:20 for k in TEMPS}; assert not any(r.event for r in generate(END,30,1200,60,'temperature_increase',cool))

def test_party_evening_spike_has_onset_peak_and_decline():
    baseline=generate(END,30,1200,60,temperatures=TEMPS)
    changed=generate(END,30,1200,60,'party_spike',TEMPS)
    for u in ('electricity','water'):
        events=[(b,r) for b,r in zip(baseline,changed) if r.utility==u and r.event]
        assert [datetime.fromisoformat(r.timestamp).hour for b,r in events]==list(range(18,24))
        delta=[Decimal(r.value)-Decimal(b.value) for b,r in events]
        assert delta[0]<delta[1]<delta[2]<delta[3] and delta[3]>delta[4]>delta[5]

def test_python_cli_function_writes_hourly_grid_and_protects_files(tmp_path):
    weather=tmp_path/'weather.csv'
    with weather.open('w',newline='') as f:
        writer=csv.writer(f); writer.writerow(['timestamp','temperature_c']); writer.writerows(TEMPS.items())
    folder=run(END,30,1200,60,weather,'party_spike',tmp_path/'result')
    detail=(folder/'hourly_grids.svg').read_text()
    assert '24 hourly grid columns' in detail
    assert detail.count('Electricity kWh/hour')==7 and detail.count('Outdoor temperature °C')==7
    assert 'party_spike' in detail and 'Outdoor temperature' in detail
    with pytest.raises(FileExistsError): run(END,30,1200,60,weather,'party_spike',folder)
