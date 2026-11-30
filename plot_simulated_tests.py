"""Render baseline, simulated test and matched temperatures as a local SVG."""
import argparse, csv
from html import escape
from datetime import datetime
from pathlib import Path
from insights import load_csv, parse_time


def plot(csv_path, output, baseline_path=None, weather_path=None):
    """Render an SVG and a 300-dpi PNG report without changing the input data."""
    import os, tempfile
    from datetime import timedelta
    from decimal import Decimal
    os.environ.setdefault('MPLCONFIGDIR', str(Path(tempfile.gettempdir())/'utility-matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates
    from matplotlib.patches import FancyBboxPatch
    from matplotlib.lines import Line2D

    rows,issues=load_csv(Path(csv_path).read_text(encoding='utf-8'))
    baseline,baseline_issues=load_csv(Path(baseline_path).read_text(encoding='utf-8')) if baseline_path else ([],[])
    weather={}
    if weather_path:
        with Path(weather_path).open(encoding='utf-8',newline='') as f:
            for row in csv.DictReader(f):
                if row['temperature_c']!='': weather[parse_time(row['timestamp'])]=float(row['temperature_c'])
    times=sorted({parse_time(r.timestamp) for r in rows})
    if len(times)<2: raise ValueError('At least two hourly readings are required to plot.')
    first,last=times[0],times[-1]; timezone=first.tzinfo
    matched_weather={t:v for t,v in weather.items() if first<=t<=last}
    plt.rcParams['svg.fonttype']='none'
    fig=plt.figure(figsize=(15,10.8),facecolor='#F8FAFC')
    fig.text(.065,.956,'HOME UTILITY INSIGHT  /  SIMULATION REPORT',color='#64748B',fontsize=9,fontweight='bold')
    fig.text(.065,.916,'A clearer view of home energy',color='#0F172A',fontsize=24,fontweight='bold')
    fig.text(.065,.885,f'{first:%d %b %Y} – {last:%d %b %Y}  ·  {len(times)} hourly intervals  ·  Location not supplied  ·  Tariff not confirmed',color='#475569',fontsize=9.5)
    fig.text(.065,.862,'Synthetic test readings • Weather is historical reanalysis, not evidence of household use',color='#64748B',fontsize=9)
    def total(u): return sum((Decimal(r.value) for r in rows if r.utility==u),Decimal(0))
    def label_total(u,unit):
        records=[r for r in rows if r.utility==u]
        return f'{total(u):,.2f} {unit}' if records else 'Not available'
    peak=f'{max(matched_weather.values()):.1f} °C' if matched_weather else 'Not available'
    tiles=[('ELECTRICITY',label_total('electricity','kWh')),('WATER',label_total('water','m³')),('PEAK OUTDOOR TEMP',peak),('ESTIMATED COST','Not provided')]
    for i,(title,value) in enumerate(tiles):
        x=.065+i*.222
        fig.add_artist(FancyBboxPatch((x,.775),.208,.065,boxstyle='round,pad=0.008,rounding_size=0.008',transform=fig.transFigure,facecolor='#FFFFFF',edgecolor='#E2E8F0',linewidth=.8))
        fig.text(x+.012,.816,title,color='#64748B',fontsize=8,fontweight='bold')
        fig.text(x+.012,.785,value,color='#0F172A',fontsize=14,fontweight='bold')
    panels=[('electricity','Electricity','kWh / hour','#D97706','#F59E0B'),('water','Water','m³ / hour','#0284C7','#0EA5E9'),('temperature','Outdoor temperature','°C','#6366F1','#6366F1')]
    for index,(u,title,unit,color,basecolor) in enumerate(panels):
        y=.56-index*.225; ax=fig.add_axes([.075,y,.79,.16],facecolor='#FFFFFF')
        for edge in ('top','right'): ax.spines[edge].set_visible(False)
        for edge in ('bottom','left'): ax.spines[edge].set_color('#CBD5E1')
        ax.set_axisbelow(True); ax.grid(axis='y',color='#94A3B8',alpha=.45,linestyle='--',linewidth=.65)
        ax.tick_params(axis='both',colors='#475569',labelsize=8,length=0,pad=6)
        ax.set_ylabel(unit,color='#475569',fontsize=9,labelpad=10)
        ax.set_title(title,loc='left',color='#0F172A',fontsize=12,fontweight='bold',pad=18)
        day=first.date()
        while day<=last.date():
            start=datetime.combine(day,datetime.min.time(),tzinfo=timezone)+timedelta(hours=1)
            ax.axvspan(start,start+timedelta(hours=4),color='#6366F1',alpha=.07,lw=0)
            day+=timedelta(days=1)
        handles=[]
        if u=='temperature':
            if matched_weather:
                t=sorted(matched_weather); ax.plot(t,[matched_weather[x] for x in t],color=color,lw=1.8,label='Outdoor temperature');handles.append(Line2D([0],[0],color=color,lw=1.8,label='Outdoor temperature'))
        else:
            for source,style,c,label in ((baseline,'--',basecolor,'Baseline'),(rows,'-',color,'Simulated test')):
                subset=sorted([r for r in source if r.utility==u],key=lambda r:parse_time(r.timestamp))
                if not subset: continue
                # Insert breaks for missing intervals rather than implying unobserved data.
                xs=[]; ys=[]; previous=None
                for r in subset:
                    t=parse_time(r.timestamp)
                    if previous and t-previous>timedelta(hours=1): xs.append(t);ys.append(float('nan'))
                    xs.append(t);ys.append(float(r.value));previous=t
                ax.plot(xs,ys,style,color=c,lw=1.7,alpha=.8 if label=='Baseline' else 1)
                handles.append(Line2D([0],[0],color=c,lw=1.7,linestyle=style,label=label))
            events=[r for r in rows if r.utility==u and r.event]
            if events:
                ax.scatter([parse_time(r.timestamp) for r in events],[float(r.value) for r in events],color='#DC2626',s=12,zorder=5)
                handles.append(Line2D([0],[0],marker='o',linestyle='',color='#DC2626',markersize=4,label='Injected anomaly'))
                # At most two separate labels, in the right gutter, away from data and legend.
                grouped={}
                for r in events:
                    key=r.event if r.event in ('night_water_leak','night_elec_increase','temperature_increase','party_spike') else 'marked event'
                    if key not in grouped or Decimal(r.value)>Decimal(grouped[key].value): grouped[key]=r
                for j,(name,r) in enumerate(list(grouped.items())[:2]):
                    ax.annotate(name.replace('_',' ').title()+'\n(simulated)',xy=(parse_time(r.timestamp),float(r.value)),xytext=(1.025,.77-j*.35),textcoords='axes fraction',ha='left',va='center',fontsize=7.5,color='#B91C1C',arrowprops={'arrowstyle':'-','color':'#DC2626','lw':.7},annotation_clip=False)
        if handles: ax.legend(handles=handles,loc='upper right',bbox_to_anchor=(1,1.24),frameon=False,ncol=min(3,len(handles)),fontsize=7.5,handlelength=1.8,columnspacing=1.2)
        if not handles: ax.text(.5,.5,'Not available',ha='center',va='center',transform=ax.transAxes,color='#94A3B8',fontsize=10)
        ax.set_xlim(first,last);ax.xaxis.set_major_locator(mdates.DayLocator(tz=timezone));ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b',tz=timezone))
    fig.text(.075,.045,'01:00–05:00 shaded  ·  Figures are illustrative; no appliance fault, leak, or actual event is inferred.',fontsize=8,color='#64748B')
    if issues or baseline_issues: fig.text(.075,.027,'Missing intervals are shown as breaks; review the source data.',fontsize=8,color='#9A3412')
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(output,dpi=300,bbox_inches='tight',pad_inches=.25,facecolor=fig.get_facecolor())
    if output.suffix.lower()=='.svg': fig.savefig(output.with_suffix('.png'),dpi=300,bbox_inches='tight',pad_inches=.25,facecolor=fig.get_facecolor())
    plt.close(fig)

def plot_detailed(csv_path, output, baseline_path, weather_path):
    """Seven daily panels, each with 24 labelled hourly grid columns."""
    rows,_=load_csv(Path(csv_path).read_text(encoding='utf-8'))
    baseline,_=load_csv(Path(baseline_path).read_text(encoding='utf-8'))
    if not all(r.source=='simulated' for r in rows+baseline): raise ValueError('Detailed scenario chart requires simulated readings.')
    weather={}
    with Path(weather_path).open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            if r['temperature_c']!='': weather[parse_time(r['timestamp'])]=float(r['temperature_c'])
    times=sorted({parse_time(r.timestamp) for r in rows}); dates=sorted({t.date() for t in times})
    if len(dates)!=7: raise ValueError('Detailed chart requires seven calendar days.')
    lookup=lambda rr:{(parse_time(r.timestamp),r.utility):r for r in rr}
    test=lookup(rows); base=lookup(baseline)
    width=1900; panel_h=630; height=100+7*panel_h
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="white"/><text x="55" y="35" font-family="sans-serif" font-size="24" font-weight="bold">SIMULATED: detailed hourly baseline and scenario</text><text x="55" y="60" font-family="sans-serif" font-size="15">24 hourly grid columns per day · blue baseline · red simulated test · orange outdoor temperature · hover on points for exact values</text>']
    x0=115; plot_width=1690; step=plot_width/23
    for day_index,day in enumerate(dates):
        y0=95+day_index*panel_h
        parts.append(f'<text x="55" y="{y0}" font-family="sans-serif" font-size="20" font-weight="bold">{escape(day.isoformat())}</text>')
        for j,u in enumerate(('electricity','water','temperature')):
            top=y0+23+j*188; hh=138
            title={'electricity':'Electricity kWh/hour','water':'Water m³/hour','temperature':'Outdoor temperature °C'}[u]
            parts.append(f'<text x="{x0}" y="{top-4}" font-family="sans-serif" font-size="12" font-weight="bold">{title}</text>')
            subset=[t for t in times if t.date()==day];
            if not subset: continue
            def arr(mapping): return [(t,float(mapping[(t,u)].value),mapping[(t,u)].event) for t in subset if (t,u) in mapping]
            sets=[('Weather',[(t,weather[t],'') for t in subset if t in weather],'#6366F1')] if u=='temperature' else [('Baseline',arr(base),'#F59E0B' if u=='electricity' else '#0EA5E9'),('Test',arr(test),'#D97706' if u=='electricity' else '#0284C7')]
            values=[v for _,pts,_ in sets for _,v,_ in pts]
            if not values:
                parts.append(f'<text x="{x0}" y="{top+60}" font-family="sans-serif">Unavailable</text>'); continue
            lo=min(values)-1 if u=='temperature' else min(0,min(values)); hi=max(values)+1 if u=='temperature' else max(values)
            if hi==lo: hi=lo+1
            parts.append(f'<rect x="{x0+step:.1f}" y="{top+5}" width="{4*step:.1f}" height="{hh-5}" fill="#6366F1" fill-opacity="0.07"/>')
            for h in range(24):
                x=x0+h*step
                parts.append(f'<line x1="{x:.1f}" y1="{top+5}" x2="{x:.1f}" y2="{top+hh}" stroke="{"#bac8ce" if h%6==0 else "#e3e9eb"}"/><text x="{x:.1f}" y="{top+hh+18}" text-anchor="middle" font-family="sans-serif" font-size="12">{h:02d}</text>')
            for k in range(5):
                y=top+hh-(hh-5)*k/4; v=lo+(hi-lo)*k/4
                parts.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0+plot_width}" y2="{y:.1f}" stroke="#d4dfe1"/><text x="{x0-8}" y="{y+4:.1f}" text-anchor="end" font-family="sans-serif" font-size="11">{v:.2f}</text>')
            for label,pts,color in sets:
                if not pts: continue
                coords=[(x0+t.hour*step,top+hh-(hh-5)*(v-lo)/(hi-lo),t,v,event) for t,v,event in pts]
                parts.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x,y,*_ in coords)}" fill="none" stroke="{color}" stroke-width="2.3" {"stroke-dasharray=\"6 4\"" if label=="Baseline" else ""}/>')
                for x,y,t,v,event in coords:
                    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{'#DC2626' if event else color}"><title>{escape(label)} {escape(t.isoformat())}: {v:.6f} {escape(event)}</title></circle>')

    Path(output).parent.mkdir(parents=True,exist_ok=True); Path(output).write_text(''.join(parts)+'</svg>',encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('csv',nargs='?',default='simulated_tests.csv'); parser.add_argument('--baseline',default='prototype_readings.csv'); parser.add_argument('--weather',default=None); parser.add_argument('--output',default='outbox/simulation.svg'); parser.add_argument('--detailed-output',default=None); args=parser.parse_args(); plot(args.csv,args.output,args.baseline,args.weather); print('Wrote',args.output);
    if args.detailed_output:
        if not args.weather: parser.error('--detailed-output requires --weather')
        plot_detailed(args.csv,args.detailed_output,args.baseline,args.weather); print('Wrote',args.detailed_output)
