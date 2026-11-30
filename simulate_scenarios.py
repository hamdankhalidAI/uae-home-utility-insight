"""Generate bill-anchored scenarios and detailed plots from a matched weather CSV."""
import argparse
import csv
import shutil
from pathlib import Path
from prototype import generate, write_csv
from plot_simulated_tests import plot, plot_detailed

SCENARIOS=('none','night_water_leak','night_elec_increase','both','temperature_increase','party_spike')

def run(end,days,electricity,water,weather_path,scenario,output_dir,garden=True):
    with Path(weather_path).open(encoding='utf-8',newline='') as stream:
        weather={row['timestamp']:row['temperature_c'] for row in csv.DictReader(stream)}
    baseline=generate(end,days,electricity,water,'none',weather,garden)
    test=generate(end,days,electricity,water,scenario,weather,garden)
    out=Path(output_dir); out.mkdir(parents=True,exist_ok=False)
    base=out/'baseline.csv'; test_file=out/'simulated_tests.csv'; temp=out/'temperature.csv'
    write_csv(base,baseline); write_csv(test_file,test); shutil.copyfile(weather_path,temp)
    plot(test_file,out/'overview.svg',base,temp); plot_detailed(test_file,out/'hourly_grids.svg',base,temp)
    return out

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Generate synthetic seven-day household scenarios from bill totals and matched hourly weather.')
    parser.add_argument('--end',required=True,help='Exclusive bill end, ISO 8601 with offset, at midnight')
    parser.add_argument('--days',required=True,help='Bill period days')
    parser.add_argument('--electricity',default='',help='Bill kWh total')
    parser.add_argument('--water',default='',help='Bill water m3 total')
    parser.add_argument('--weather',required=True,help='CSV with timestamp and temperature_c columns')
    parser.add_argument('--scenario',choices=SCENARIOS,default='none')
    parser.add_argument('--output-dir',required=True,help='New directory; existing files are never overwritten')
    parser.add_argument('--no-garden',action='store_true')
    args=parser.parse_args(); result=run(args.end,args.days,args.electricity,args.water,args.weather,args.scenario,args.output_dir,not args.no_garden); print('Created',result)
