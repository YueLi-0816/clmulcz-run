#!/usr/bin/env python3
"""Create a local review plot and CSV matching the old /simulate chart."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import xarray as xr


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--history', type=Path, required=True)
    parser.add_argument('--era5', type=Path, required=True)
    parser.add_argument('--start-date', required=True)
    parser.add_argument('--duration', type=int, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    start = date.fromisoformat(args.start_date)
    end = start + timedelta(days=args.duration)

    with xr.open_dataset(args.history) as ds:
        model = ds[['TSA', 'HIA', 'SWBGT', 'WBT', 'HUMIDEX']].to_dataframe().reset_index()
    model['time'] = pd.to_datetime(model['time'])
    model = model.loc[(model.time >= pd.Timestamp(start)) &
                      (model.time <= pd.Timestamp(end))].copy()
    if model.empty:
        raise RuntimeError(f'No CLM history samples between {start} and {end}')
    model['TSA_C'] = model['TSA'] - 273.15

    with xr.open_dataset(args.era5) as ds:
        if 'valid_time' in ds.coords or 'valid_time' in ds.dims:
            ds = ds.rename({'valid_time': 'time'})
        era5 = ds['t2m'].to_series().rename('ERA5_Land_2m_Temperature_K').reset_index()
    era5['time'] = pd.to_datetime(era5['time'])
    era5 = era5.loc[(era5.time >= pd.Timestamp(start)) &
                    (era5.time <= pd.Timestamp(end))].copy()
    era5['ERA5_Land_2m_Temperature_C'] = era5['ERA5_Land_2m_Temperature_K'] - 273.15
    era5_hourly = era5.set_index('time')['ERA5_Land_2m_Temperature_C']
    model = model.set_index('time')
    # CLM writes half-hourly timestamps with small floating-point offsets,
    # while ERA5-Land is hourly. Align each model sample to the nearest ERA5
    # hour so those representation differences do not leave gaps in the chart.
    era5_aligned = era5_hourly.reindex(
        model.index, method='nearest', tolerance=pd.Timedelta('31min')
    )
    plot_data = model[['TSA_C', 'HIA', 'SWBGT', 'WBT', 'HUMIDEX']].join(
        era5_aligned.rename('ERA5_Land_2m_Temperature_C'), how='left'
    ).reset_index()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / 'simulate_timeseries.csv'
    png_path = args.output_dir / 'simulate_timeseries.png'
    plot_data.to_csv(csv_path, index=False)

    fig, ax = plt.subplots(figsize=(13, 6.5), constrained_layout=True)
    lines = [
        ('TSA_C', 'Urban Canyon Air Temperature', 'tab:blue'),
        ('ERA5_Land_2m_Temperature_C', 'ERA5 Land Air Temperature', 'black'),
        ('HIA', 'NWS Heat Index', 'tab:red'),
        ('SWBGT', 'Simplified Wet-bulb Globe Temperature', 'tab:green'),
        ('WBT', 'Wet-bulb Temperature', 'tab:orange'),
        ('HUMIDEX', 'HUMIDEX', 'tab:purple'),
    ]
    for column, label, color in lines:
        ax.plot(plot_data['time'], plot_data[column], label=label, color=color, linewidth=1.6)
    ax.set_ylabel('Index (°C)')
    ax.set_xlabel('')
    ax.grid(True, alpha=.25)
    ax.legend(loc='best', ncol=2)
    fig.savefig(png_path, dpi=160)
    plt.close(fig)
    print(f'Wrote {png_path}')
    print(f'Wrote {csv_path}')


if __name__ == '__main__':
    main()
