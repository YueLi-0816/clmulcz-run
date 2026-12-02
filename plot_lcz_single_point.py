#!/usr/bin/env python3
"""Make LCZ-by-LCZ CLMU time series and CSV from landunit history tape 2."""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr


def write_interactive_plot(model: pd.DataFrame, metrics: list[tuple[str, str]],
                           output: Path) -> None:
    """Write a self-contained SVG dashboard with drag-to-zoom charts."""
    columns = ['time', 'ERA5_Land_2m_Temperature_C'] + [
        f'LCZ{n}_{suffix}' for n in range(1, 11) for suffix, _ in metrics
    ]
    records = model[columns].astype(object).where(pd.notna(model[columns]), None)
    records['time'] = records['time'].map(lambda value: pd.Timestamp(value).isoformat())
    data = records.to_dict(orient='records')
    data_json = json.dumps(data, separators=(',', ':'), allow_nan=False)
    metrics_json = json.dumps(metrics, separators=(',', ':'))
    template = r'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LCZ single-point time series</title>
<style>
  :root { color-scheme: light; font: 14px system-ui, sans-serif; }
  body { margin: 1rem; color: #17212b; }
  h1 { font-size: 1.25rem; margin: 0 0 .5rem; }
  .toolbar { display:flex; flex-wrap:wrap; gap:.5rem 1rem; align-items:center; margin:.75rem 0; }
  button { padding:.35rem .7rem; cursor:pointer; }
  #charts { display:grid; grid-template-columns:repeat(2,minmax(320px,1fr)); gap:1rem; }
  #legend { grid-column:2; display:flex; flex-wrap:wrap; gap:.35rem .5rem; align-content:center; align-items:center; margin:0; }
  figure { margin:0; min-width:0; }
  svg { width:100%; height:auto; touch-action:none; user-select:none; }
  .axis { stroke:#607080; stroke-width:1; fill:none; }
  .grid { stroke:#dce2e8; stroke-width:1; }
  .tick, .xlabel, .ylabel { fill:#3c4854; font-size:15px; }
  .title { fill:#17212b; font-size:19px; font-weight:600; }
  .series { fill:none; stroke-width:1.5; }
  .selection { fill:#527da8; fill-opacity:.18; stroke:#527da8; stroke-dasharray:4 3; }
  .legend-item { border:0; background:none; padding:.2rem; display:flex; gap:.4rem; align-items:center; font-size:12px; }
  .swatch { width:1.2rem; height:3px; display:inline-block; }
  #tip { position:fixed; display:none; background:#fff; border:1px solid #9aa8b5; padding:.4rem .55rem; pointer-events:none; white-space:pre; font:14px ui-monospace,monospace; }
  @media(max-width:700px) { #charts { grid-template-columns:1fr; } #legend { grid-column:1; } }
</style>
<h1>LCZ single-point time series</h1>
<div class="toolbar"><button id="reset" type="button">Reset zoom</button><span>Drag across a chart to zoom in; reset to restore the full period.</span></div>
<main id="charts"><section id="legend" aria-label="Series legend"></section></main><div id="tip" role="status"></div>
<script>
const rows = __DATA__;
const metrics = __METRICS__;
const colors = ['#1f77b4','#ff7f0e','#2ca02c','#d62728','#9467bd','#8c564b','#e377c2','#7f7f7f','#bcbd22','#17becf'];
const times = rows.map(r => Date.parse(r.time));
let view = [Math.min(...times), Math.max(...times)];
const hidden = new Set();
const legend = document.getElementById('legend');
for (let n=1;n<=10;n++) {
  const b=document.createElement('button'); b.type='button'; b.className='legend-item';
  b.innerHTML='<span class="swatch" style="background:'+colors[n-1]+'"></span>LCZ '+n;
  b.setAttribute('aria-pressed','true'); b.onclick=()=>{ if(hidden.has(n)) hidden.delete(n); else hidden.add(n); b.setAttribute('aria-pressed',String(!hidden.has(n))); render(); };
  legend.appendChild(b);
}
const eb=document.createElement('button'); eb.type='button'; eb.className='legend-item';
eb.innerHTML='<span class="swatch" style="background:#111;border-top:1px dashed #111"></span>ERA5-Land 2 m';
eb.setAttribute('aria-pressed','true'); eb.onclick=()=>{if(hidden.has(0))hidden.delete(0);else hidden.add(0);eb.setAttribute('aria-pressed',String(!hidden.has(0)));render();}; legend.appendChild(eb);
document.getElementById('reset').onclick=()=>{view=[Math.min(...times),Math.max(...times)];render();};
const ns='http://www.w3.org/2000/svg', tip=document.getElementById('tip');
function el(tag,attrs={},parent){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);if(parent)parent.appendChild(e);return e;}
function render(){
 const root=document.getElementById('charts');root.replaceChildren();
 const active=rows.map((r,i)=>({r,t:times[i]})).filter(o=>o.t>=view[0]&&o.t<=view[1]);
 let ymin=Infinity,ymax=-Infinity;
 for(const {r} of active) for(const [key] of metrics) {
  for(let n=1;n<=10;n++) if(!hidden.has(n)) {
   const value=r['LCZ'+n+'_'+key];if(Number.isFinite(value)){ymin=Math.min(ymin,value);ymax=Math.max(ymax,value);}
  }
  if(key==='TSA_C'&&!hidden.has(0)&&Number.isFinite(r.ERA5_Land_2m_Temperature_C)) {
   ymin=Math.min(ymin,r.ERA5_Land_2m_Temperature_C);ymax=Math.max(ymax,r.ERA5_Land_2m_Temperature_C);
  }
 }
 if(!Number.isFinite(ymin)||!Number.isFinite(ymax)){ymin=0;ymax=1;}
 if(ymin===ymax){ymin-=.5;ymax+=.5;}
 const ypad=(ymax-ymin)*.05;ymin-=ypad;ymax+=ypad;
 metrics.forEach(([key,title],mi)=>{
  const fig=document.createElement('figure');root.appendChild(fig);
  const svg=el('svg',{viewBox:'0 0 720 310',role:'img','aria-label':title+' by LCZ and time'},fig);
  const desc=el('title',{},svg);desc.textContent=title+'; drag to zoom';
  const L=64,R=14,T=29,B=45,W=720-L-R,H=310-T-B;
  const names=Array.from({length:10},(_,i)=>'LCZ'+(i+1)+'_'+key).filter((_,i)=>!hidden.has(i+1));
  const x=t=>L+(t-view[0])/(view[1]-view[0]||1)*W, y=v=>T+(ymax-v)/(ymax-ymin)*H;
  for(let j=0;j<=4;j++){const yy=T+j*H/4,val=ymax-j*(ymax-ymin)/4;el('line',{x1:L,y1:yy,x2:L+W,y2:yy,class:'grid'},svg);const tx=el('text',{x:L-8,y:yy+4,'text-anchor':'end',class:'tick'},svg);tx.textContent=val.toFixed(1);}
  el('path',{d:`M${L} ${T}V${T+H}H${L+W}`,class:'axis'},svg);
  const showDate=(mi===3||mi===4), tickCount=4;for(let j=0;j<=tickCount;j++){const t=view[0]+(view[1]-view[0])*j/tickCount,xx=x(t);el('line',{x1:xx,y1:T+H,x2:xx,y2:T+H+4,class:'axis'},svg);if(showDate){const tx=el('text',{x:xx,y:T+H+18,'text-anchor':'middle',class:'tick'},svg);tx.textContent=new Date(t).toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});}}
  const titleEl=el('text',{x:L,y:18,class:'title'},svg);titleEl.textContent=title;
  const yl=el('text',{x:14,y:T+H/2,transform:`rotate(-90 14 ${T+H/2})`,'text-anchor':'middle',class:'ylabel'},svg);yl.textContent='°C';
  if(showDate){const xl=el('text',{x:L+W/2,y:302,'text-anchor':'middle',class:'xlabel'},svg);xl.textContent='Date';}
  names.forEach((name,i)=>drawSeries(svg,active,name,colors[Number(name.match(/^LCZ(\d+)/)[1])-1],false,x,y));
  if(mi===0&&!hidden.has(0))drawSeries(svg,active,'ERA5_Land_2m_Temperature_C','#111',true,x,y);
  const select=el('rect',{x:L,y:T,width:0,height:H,class:'selection',visibility:'hidden'},svg);let down=null;
  svg.addEventListener('pointerdown',e=>{const b=svg.getBoundingClientRect(),sx=(e.clientX-b.left)*720/b.width;down=Math.max(L,Math.min(L+W,sx));select.setAttribute('x',down);select.setAttribute('width',0);select.setAttribute('visibility','visible');svg.setPointerCapture(e.pointerId);});
  svg.addEventListener('pointermove',e=>{const b=svg.getBoundingClientRect(),sx=(e.clientX-b.left)*720/b.width;if(down!==null){select.setAttribute('x',Math.min(down,Math.max(L,Math.min(L+W,sx))));select.setAttribute('width',Math.abs(Math.max(L,Math.min(L+W,sx))-down));return;}const t=view[0]+(sx-L)/W*(view[1]-view[0]),idx=times.reduce((best,v,i)=>Math.abs(v-t)<Math.abs(times[best]-t)?i:best,0);let lines=[new Date(times[idx]).toLocaleString()];for(let n=1;n<=10;n++){const v=rows[idx]['LCZ'+n+'_'+key];if(Number.isFinite(v))lines.push('LCZ '+n+': '+v.toFixed(2)+' °C');}if(mi===0&&Number.isFinite(rows[idx].ERA5_Land_2m_Temperature_C))lines.push('ERA5-Land: '+rows[idx].ERA5_Land_2m_Temperature_C.toFixed(2)+' °C');tip.textContent=lines.join('\n');tip.style.display='block';tip.style.left=(e.clientX+12)+'px';tip.style.top=(e.clientY+12)+'px';});
  svg.addEventListener('pointerup',e=>{if(down===null)return;const b=svg.getBoundingClientRect(),sx=(e.clientX-b.left)*720/b.width,lo=Math.max(L,Math.min(L+W,Math.min(down,sx))),hi=Math.max(L,Math.min(L+W,Math.max(down,sx)));select.setAttribute('visibility','hidden');if(hi-lo>8){const a=view[0]+(lo-L)/W*(view[1]-view[0]),z=view[0]+(hi-L)/W*(view[1]-view[0]);view=[a,z];render();}down=null;});
  svg.addEventListener('pointerleave',()=>{tip.style.display='none';});
 });
 root.appendChild(legend);
}
function drawSeries(svg,active,key,color,dashed,x,y){let d='',started=false;for(const o of active){const v=o.r[key];if(!Number.isFinite(v)){started=false;continue;}d+=(started?'L':'M')+x(o.t)+' '+y(v);started=true;}el('path',{d,stroke:color,class:'series',...(dashed?{'stroke-dasharray':'6 4'}:{})},svg);}
render();
</script>
</html>'''
    output.write_text(template.replace('__DATA__', data_json).replace('__METRICS__', metrics_json))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('--history', type=Path, required=True)
    p.add_argument('--era5', type=Path, required=True)
    p.add_argument('--lcz-params', type=Path)
    p.add_argument('--start-date', required=True)
    p.add_argument('--duration', type=int, required=True)
    p.add_argument('--output-dir', type=Path, required=True)
    a = p.parse_args()
    start = date.fromisoformat(a.start_date)
    end = start + timedelta(days=a.duration)
    fractions = {}
    if a.lcz_params:
        params = json.loads(a.lcz_params.read_text())
        fractions = params.get('lcz_percent_of_grid_cell', {})

    frames = []
    with xr.open_dataset(a.history) as ds:
        if 'land1d_ityplunit' not in ds:
            raise RuntimeError('History tape lacks land1d_ityplunit; expected hist_type1d_pertape="LAND".')
        land_dim = ds['land1d_ityplunit'].dims[0]
        land_type = np.asarray(ds['land1d_ityplunit'].values).astype(int)
        for n in range(1, 11):
            type_code = int(ds.attrs.get(f'ltype_urban_lcz{n}', 6 + n))
            matches = np.flatnonzero(land_type == type_code)
            if len(matches) > 1:
                raise RuntimeError(f'Expected one landunit for LCZ{n} (type {type_code}); found {len(matches)}')
            series = {}
            for var in ('TSA', 'HIA', 'SWBGT', 'WBT', 'HUMIDEX'):
                if var not in ds:
                    raise RuntimeError(f'History tape is missing {var}')
                da = ds[var]
                if land_dim not in da.dims:
                    raise RuntimeError(f'{var} is not written per landunit: dimensions={da.dims}')
                if len(matches) == 0:
                    # A zero-fraction class has no active landunit in CLM and
                    # therefore correctly has no simulated time series.
                    series[var] = np.full(ds.sizes['time'], np.nan)
                    continue
                selected = da.isel({land_dim: int(matches[0])}).squeeze(drop=True)
                if selected.ndim != 1:
                    raise RuntimeError(f'Expected a time series for {var}/LCZ{n}, got {selected.dims}')
                series[var] = np.asarray(selected.values, dtype=float)
            times = pd.to_datetime(ds['time'].values)
            frame = pd.DataFrame({'time': times})
            frame[f'LCZ{n}_TSA_C'] = series['TSA'] - 273.15
            for var in ('HIA', 'SWBGT', 'WBT', 'HUMIDEX'):
                frame[f'LCZ{n}_{var}'] = series[var]
            frames.append(frame)
    model = frames[0]
    for frame in frames[1:]:
        model = model.merge(frame, on='time', how='outer')
    model = model.loc[(model.time >= pd.Timestamp(start)) & (model.time <= pd.Timestamp(end))].copy()
    if model.empty:
        raise RuntimeError(f'No model output between {start} and {end}')

    with xr.open_dataset(a.era5) as ds:
        if 'valid_time' in ds.coords or 'valid_time' in ds.dims:
            ds = ds.rename({'valid_time': 'time'})
        era5 = ds['t2m'].to_series().rename('ERA5_Land_2m_Temperature_K').reset_index()
    era5['time'] = pd.to_datetime(era5['time'])
    era5 = era5.loc[(era5.time >= pd.Timestamp(start)) & (era5.time <= pd.Timestamp(end))].copy()
    era5['ERA5_Land_2m_Temperature_C'] = era5['ERA5_Land_2m_Temperature_K'] - 273.15
    aligned = era5.set_index('time')['ERA5_Land_2m_Temperature_C'].reindex(
        model.set_index('time').index, method='nearest', tolerance=pd.Timedelta('31min'))
    model = model.set_index('time')
    model['ERA5_Land_2m_Temperature_C'] = aligned
    model = model.reset_index()

    a.output_dir.mkdir(parents=True, exist_ok=True)
    csv = a.output_dir / 'lcz_timeseries.csv'
    png = a.output_dir / 'lcz_timeseries.png'
    html = a.output_dir / 'lcz_timeseries_interactive.html'
    model.to_csv(csv, index=False)
    metrics = [('TSA_C', '2 m air temperature (°C)'), ('HIA', 'NWS heat index (°C)'),
               ('SWBGT', 'Simplified wet-bulb globe temperature (°C)'),
               ('WBT', 'Wet-bulb temperature (°C)'), ('HUMIDEX', 'Humidex (°C)')]
    colors = plt.get_cmap('tab10').colors
    all_values = np.concatenate([
        model[f'LCZ{n}_{suffix}'].to_numpy(dtype=float)
        for suffix, _ in metrics for n in range(1, 11)
    ] + [model['ERA5_Land_2m_Temperature_C'].to_numpy(dtype=float)])
    all_values = all_values[np.isfinite(all_values)]
    y_min, y_max = float(all_values.min()), float(all_values.max())
    y_padding = (y_max - y_min) * .05 or .5
    y_min, y_max = y_min - y_padding, y_max + y_padding
    fig, axes = plt.subplots(3, 2, figsize=(15, 10))
    legend_handles = None
    for metric_index, (ax, (suffix, title)) in enumerate(zip(axes.flat, metrics)):
        for n, color in enumerate(colors, 1):
            col = f'LCZ{n}_{suffix}'
            fraction = float(fractions.get(f'LCZ{n}', 0.0))
            series_label = f'LCZ {n} (0%; inactive)' if fraction == 0 else f'LCZ {n}'
            line, = ax.plot(model.time, model[col], color=color, lw=1.2, label=series_label)
            if legend_handles is None:
                legend_handles = []
            if suffix == 'TSA_C':
                legend_handles.append(line)
        if suffix == 'TSA_C':
            era5_line, = ax.plot(model.time, model['ERA5_Land_2m_Temperature_C'], color='black',
                                 lw=1.3, linestyle='--', label='ERA5-Land 2 m')
            legend_handles.append(era5_line)
        ax.set_title(title)
        ax.grid(True, alpha=.25)
        ax.set_ylim(y_min, y_max)
        ax.set_xlim(model.time.min(), model.time.max())
        is_bottom_of_column = metric_index in (3, 4)
        ax.set_xlabel('Date' if is_bottom_of_column else '')
        ax.tick_params(axis='x', labelbottom=is_bottom_of_column,
                       labelrotation=30 if is_bottom_of_column else 0)
        ax.set_ylabel('°C')
    legend_ax = axes[2, 1]
    legend_ax.axis('off')
    legend_labels = [handle.get_label() for handle in legend_handles]
    legend_ax.legend(legend_handles, legend_labels, loc='center', ncol=2,
                     fontsize=9, title='Series', frameon=False)
    fig.tight_layout()
    fig.savefig(png, dpi=160)
    plt.close(fig)
    write_interactive_plot(model, metrics, html)
    print(f'Wrote {png}')
    print(f'Wrote {csv}')
    print(f'Wrote {html}')


if __name__ == '__main__':
    main()
