#!/usr/bin/env python3
"""Prepare one LCZ-enabled CLMU point using the published model image's Python."""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import xarray as xr

# These are visible script helpers from the non-LCZ workflow: the ERA5-Land
# request/transform and 0.1-degree point-domain writer are common to both runs.
from prepare_point_inputs import make_domain, make_forcing, download_era5_land_timeseries

URBAN_PARAMETER_NAMES = (
    'CANYON_HWR', 'HT_ROOF', 'THICK_ROOF', 'THICK_WALL', 'WTLUNIT_ROOF',
    'WTROAD_PERV', 'WIND_HGT_CANYON', 'TK_ROOF', 'TK_WALL', 'TK_IMPROAD',
    'CV_ROOF', 'CV_WALL', 'CV_IMPROAD', 'EM_IMPROAD', 'EM_PERROAD',
    'EM_ROOF', 'EM_WALL', 'ALB_IMPROAD_DIR', 'ALB_IMPROAD_DIF',
    'ALB_PERROAD_DIR', 'ALB_PERROAD_DIF', 'ALB_ROOF_DIR', 'ALB_ROOF_DIF',
    'ALB_WALL_DIR', 'ALB_WALL_DIF', 'T_BUILDING_MIN',
)


def nearest_grid_cell(ds: xr.Dataset, lat: float, lon: float) -> tuple[int, int]:
    """Select the closest 0.9x1.25 cell using spherical distance and wrapped longitude."""
    grid_lat = np.asarray(ds['LATIXY'].values, dtype=np.float64)
    grid_lon = np.asarray(ds['LONGXY'].values, dtype=np.float64)
    delta_lon = (grid_lon - lon + 180.0) % 360.0 - 180.0
    lat1, lat0 = np.deg2rad(grid_lat), math.radians(lat)
    dlon = np.deg2rad(delta_lon)
    haversine = np.sin((lat1 - lat0) / 2.0) ** 2 + np.cos(lat1) * math.cos(lat0) * np.sin(dlon / 2.0) ** 2
    return tuple(int(v) for v in np.unravel_index(np.nanargmin(haversine), haversine.shape))


def json_value(value: np.ndarray | float | int) -> float | list[float]:
    arr = np.asarray(value).squeeze()
    if arr.ndim == 0:
        return float(arr)
    return [float(v) for v in arr.reshape(-1)]


def copy_compatible_fields(target: xr.Dataset, source_cell: xr.Dataset) -> list[str]:
    """Copy same-named source fields when all non-horizontal dimensions match."""
    copied: list[str] = []
    horizontal = {'lsmlat', 'lsmlon'}
    for name in sorted(set(target.data_vars).intersection(source_cell.data_vars)):
        dst = target[name]
        src = source_cell[name]
        dst_dims = tuple(dim for dim in dst.dims if dim not in horizontal)
        if set(src.dims) != set(dst_dims):
            continue
        src = src.transpose(*dst_dims) if dst_dims else src
        expected = tuple(target.sizes[d] for d in dst_dims)
        if src.shape != expected:
            continue
        index = tuple(0 if dim in horizontal else slice(None) for dim in dst.dims)
        dst.values[index] = np.asarray(src.values)
        copied.append(name)
    return copied


def extract_surface(source_path: Path, schema_path: Path, legacy_path: Path,
                    lat: float, lon: float, output: Path) -> dict:
    with xr.open_dataset(source_path) as src, xr.open_dataset(schema_path) as schema_ds, \
            xr.open_dataset(legacy_path) as legacy_ds:
        i, j = nearest_grid_cell(src, lat, lon)
        selected = src.isel(lsmlat=i, lsmlon=j, drop=True).load()
        selected_lat = float(src['LATIXY'].isel(lsmlat=i, lsmlon=j).values)
        selected_lon = float(src['LONGXY'].isel(lsmlat=i, lsmlon=j).values)

        target = schema_ds.load().copy(deep=True)
        # The model branch's SourceMod changes nlevurb from 5 to 10; this
        # schema expansion preserves the source profiles layer-for-layer.
        for dim, length in (('numurbl', 10), ('nlevurb', 10)):
            if dim not in target.sizes:
                raise ValueError(f'Model schema lacks required {dim} dimension')
            if target.sizes[dim] != length:
                # The extracted blank schema has dimensions but no coordinate
                # index; assign an explicit positional index before reindexing.
                target = target.assign_coords({dim: np.arange(target.sizes[dim])})
                target = target.reindex({dim: np.arange(length)}, fill_value=0)
        legacy = legacy_ds.load()
        copy_compatible_fields(target, legacy)
        copied = copy_compatible_fields(target, selected)
        if 'PCT_URBAN' not in copied:
            raise ValueError('Could not map LCZ source PCT_URBAN into the 10-class model schema')
        urban = np.asarray(target['PCT_URBAN'].values).reshape(10, -1)[:, 0]
        if not np.isfinite(urban).all() or np.any(urban < 0) or urban.sum() <= 0:
            raise ValueError(f'Invalid LCZ urban fractions at selected cell: {urban}')
        target['LATIXY'].values[...] = lat
        target['LONGXY'].values[...] = lon if lon >= 0 else lon + 360.0
        target['LANDFRAC_PFT'].values[...] = 1.0
        if 'PFTDATA_MASK' in target:
            target['PFTDATA_MASK'].values[...] = 1
        # The source is CTSM 5.3 (64 crop functional types); this image's
        # CTSM 5.1 scaffold has two CFT slots, so the source crop profile cannot
        # be copied by index. Keep the existing single-crop fallback used by
        # the non-LCZ workflow while preserving the source crop area fraction.
        if 'PCT_CFT' in target and not np.isclose(float(target['PCT_CFT'].sum()), 100.0):
            target['PCT_CFT'].values[...] = 0.0
            target['PCT_CFT'].values[0, ...] = 100.0
        output.parent.mkdir(parents=True, exist_ok=True)
        target.to_netcdf(output)

        params: dict[str, object] = {
            'requested_point': {'latitude': lat, 'longitude': lon},
            'lcz_source_grid_cell': {
                'latitude': selected_lat, 'longitude': selected_lon,
                'latitude_index': i, 'longitude_index': j,
                'distance_km': float(6371.0 * 2.0 * np.arcsin(np.sqrt(
                    np.sin((math.radians(selected_lat) - math.radians(lat)) / 2.0) ** 2
                    + math.cos(math.radians(selected_lat)) * math.cos(math.radians(lat))
                    * math.sin(math.radians((selected_lon - lon + 180.0) % 360.0 - 180.0) / 2.0) ** 2
                )))
            },
            'lcz_percent_of_grid_cell': {},
            'urban_parameters_by_lcz': {},
            'source_fields_copied_to_model_schema': copied,
        }
        for k in range(10):
            label = f'LCZ{k + 1}'
            params['lcz_percent_of_grid_cell'][label] = float(urban[k])
            params['urban_parameters_by_lcz'][label] = {
                name: json_value(selected[name].isel(numurbl=k).values)
                for name in URBAN_PARAMETER_NAMES
                if name in selected and 'numurbl' in selected[name].dims
            }
        if 'HT_ROOF' in selected:
            heights = np.asarray(selected['HT_ROOF'].values).reshape(10, -1)[:, 0]
            total = urban.sum()
            zbot = float(np.dot(urban, heights) / total + 10.0)
        else:
            zbot = 40.0
        params['forcing_height_zbot_m'] = zbot
        return params


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('--surfdata', type=Path, required=True)
    p.add_argument('--tbuildmax', type=Path, required=True)
    p.add_argument('--schema', type=Path, required=True)
    p.add_argument('--legacy-template', type=Path, required=True)
    p.add_argument('--era5-dir', type=Path, required=True)
    p.add_argument('--output-dir', type=Path, required=True)
    p.add_argument('--lat', type=float, required=True)
    p.add_argument('--lon', type=float, required=True)
    p.add_argument('--start-date', required=True)
    p.add_argument('--duration', type=int, required=True)
    args = p.parse_args()
    if args.duration < 1:
        p.error('--duration must be at least one day')
    if not args.tbuildmax.is_file():
        p.error(f'Missing LCZ urban-temperature stream: {args.tbuildmax}')

    args.output_dir.mkdir(parents=True, exist_ok=True)
    info = extract_surface(args.surfdata, args.schema, args.legacy_template,
                           args.lat, args.lon, args.output_dir / 'surfdata.nc')
    (args.output_dir / 'lcz_params.json').write_text(json.dumps(info, indent=2) + '\n')
    make_domain(args.lat, args.lon, args.output_dir / 'domain.nc')
    start = date.fromisoformat(args.start_date)
    forcing_start, forcing_end = start - timedelta(days=1), start + timedelta(days=args.duration)
    raw = download_era5_land_timeseries(
        args.lat, args.lon, forcing_start.isoformat(), forcing_end.isoformat(), args.era5_dir
    )
    make_forcing([raw], args.lat, args.lon, float(info['forcing_height_zbot_m']),
                 args.output_dir / 'forcing.nc')
    print(f'LCZ source grid cell: {info["lcz_source_grid_cell"]}')
    print(f'LCZ class fractions (% grid cell): {info["lcz_percent_of_grid_cell"]}')
    print(f'Prepared LCZ point inputs: {args.output_dir}')


if __name__ == '__main__':
    main()
