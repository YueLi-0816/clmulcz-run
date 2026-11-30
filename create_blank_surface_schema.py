#!/usr/bin/env python3
"""Create a blank CLM surface schema from the image's compatible NetCDF file.

Only dimensions, variable definitions, and variable attributes are retained.
All data values and geographic coordinate labels are cleared.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import xarray as xr


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with xr.open_dataset(args.source) as source:
        schema = source.load().copy(deep=True)
    for name in schema.data_vars:
        schema[name].values[...] = 0
    coordinate_updates = {}
    if 'lsmlat' in schema.coords:
        coordinate_updates['lsmlat'] = [0.0]
    if 'lsmlon' in schema.coords:
        coordinate_updates['lsmlon'] = [0.0]
    if coordinate_updates:
        schema = schema.assign_coords(coordinate_updates)
    schema.attrs = {
        'title': 'Blank CLM 5.1 one-point surface schema; source data values cleared',
        'source': 'Model-image NetCDF used for dimensions and variable definitions only',
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    schema.to_netcdf(args.output)


if __name__ == '__main__':
    main()
