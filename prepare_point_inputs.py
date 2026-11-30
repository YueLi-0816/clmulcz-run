#!/usr/bin/env python3
"""Standalone data preparation adapted from the retired package's point workflow.

This is a script, not an importable replacement package. It preserves the old
urban/soil mapping and ERA5-to-CLM1PT calculations while using a CLM 5.1 surface
fixture supplied by the model image.
"""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import xarray as xr

LEGACY_ERA5_LAND_VARIABLES = [
    '10m_u_component_of_wind', '10m_v_component_of_wind',
    '2m_dewpoint_temperature', '2m_temperature', 'surface_pressure',
    'surface_solar_radiation_downwards', 'surface_thermal_radiation_downwards',
    'total_precipitation',
]


def get_soil_params(ds: xr.Dataset, lat: float, lon: float) -> tuple[np.ndarray, np.ndarray]:
    """Old package's nearest valid soil map-unit lookup (1/120-degree steps)."""
    ds = ds.assign_coords(lat=ds.LAT, lon=ds.LON)
    search_range = 180 / 21600
    while True:
        for lat_offset in (0, 1, -1):
            for lon_offset in (0, 1, -1):
                point = ds.sel(lat=lat + lat_offset * search_range,
                               lon=lon + lon_offset * search_range, method='nearest')
                mapunit = int(point['MAPUNITS'].values)
                sand = np.asarray(point['PCT_SAND'].sel(max_value_mapunit=mapunit).values)
                clay = np.asarray(point['PCT_CLAY'].sel(max_value_mapunit=mapunit).values)
                if not (np.all(sand == 0) or np.all(clay == 0)):
                    return sand, clay
        search_range += 180 / 21600


USURF_VARIABLES = (
    'ALB_ROOF', 'EM_ROOF', 'ALB_IMPROAD', 'EM_IMPROAD',
    'ALB_PERROAD', 'EM_PERROAD', 'ALB_WALL', 'EM_WALL',
    'HT_ROOF', 'CANYON_HWR', 'WTLUNIT_ROOF', 'WTROAD_PERV',
    'WIND_HGT_CANYON',
)
LEGACY_URBAN_VARIABLES = (
    'CANYON_HWR', 'HT_ROOF', 'THICK_ROOF', 'THICK_WALL',
    'WTLUNIT_ROOF', 'WTROAD_PERV', 'WIND_HGT_CANYON',
    'TK_ROOF', 'TK_WALL', 'TK_IMPROAD', 'CV_ROOF', 'CV_WALL',
    'CV_IMPROAD', 'EM_IMPROAD', 'EM_PERROAD', 'EM_ROOF', 'EM_WALL',
    'ALB_IMPROAD_DIR', 'ALB_IMPROAD_DIF', 'ALB_PERROAD_DIR',
    'ALB_PERROAD_DIF', 'ALB_ROOF_DIR', 'ALB_ROOF_DIF',
    'ALB_WALL_DIR', 'ALB_WALL_DIF', 'T_BUILDING_MIN',
)


def _usurf_source_path(usurf_dir: Path, variable: str) -> Path:
    suffix = 'masked_QC' if variable in ('WTLUNIT_ROOF', 'WTROAD_PERV') else 'masked_gapfilled_QC'
    return usurf_dir / f'global_{variable}_1km_{suffix}_lon360_v1.1.nc'


def get_usurf_params(usurf_dir: Path, lat: float, lon: float) -> dict[str, float]:
    """Read the legacy website's nearest U-Surf cell for one requested point."""
    lon360 = lon if lon >= 0 else lon + 360
    params: dict[str, float] = {}
    for variable in USURF_VARIABLES:
        path = _usurf_source_path(usurf_dir, variable)
        with xr.open_dataset(path) as source:
            point = source.sel(lat=lat, lon=lon360, method='nearest')
            values = np.asarray(point[variable].values).squeeze()
        if values.size != 1 or not np.isfinite(values).all():
            raise ValueError(f'U-Surf lookup for {variable} at ({lat}, {lon}) is not one finite value: {values}')
        value = float(values.reshape(-1)[0])
        if variable.startswith('ALB_'):
            # The old /query endpoint writes one U-Surf albedo into both CLM directions.
            params[f'{variable}_DIF'] = value
            params[f'{variable}_DIR'] = value
        else:
            params[variable] = value
    return params


def _copy_legacy_template_values(schema: xr.Dataset, legacy: xr.Dataset) -> set[str]:
    """Seed matching CLM 5.1 fields from the old package's default CLM5 surface."""
    copied: set[str] = set()
    for name in set(schema.data_vars).intersection(legacy.data_vars):
        source, target = legacy[name], schema[name]
        if source.dims == target.dims and source.shape == target.shape:
            target.values[...] = source.values
            copied.add(name)
    return copied


URBAN_LAYER_FIELDS = {
    'TK_ROOF', 'TK_WALL', 'TK_IMPROAD',
    'CV_ROOF', 'CV_WALL', 'CV_IMPROAD',
}

def _map_urban_layer_profile(urban: xr.Dataset, variable: str, target_nlev: int) -> tuple[np.ndarray, np.ndarray | None]:
    """Copy the legacy ten-layer urban profile without vertical coarsening."""
    source = urban[variable]
    if 'nlevurb' not in source.dims or 'density_class' not in source.dims:
        raise ValueError(f'{variable} lacks expected c170724 layer dimensions: {source.dims}')
    source_nlev = source.sizes['nlevurb']
    if source_nlev % target_nlev:
        raise ValueError(f'Cannot map {source_nlev} c170724 layers to {target_nlev} model layers')
    if source_nlev != target_nlev:
        raise ValueError(
            f'{variable} has {source_nlev} c170724 layers but the prepared surface schema '
            f'has {target_nlev}; preserve all source layers and do not coarsen them'
        )
    values = np.asarray(source.transpose('nlevurb', 'density_class').values, dtype=np.float64)
    active_counts = None
    if variable.endswith('IMPROAD'):
        active_counts = np.asarray(urban['NLEV_IMPROAD'].values, dtype=np.int32)
    for density in range(values.shape[1]):
        if variable.endswith('IMPROAD'):
            active = int(active_counts[density])
            check_values = values[:active, density]
        else:
            check_values = values[:, density]
        if not np.isfinite(check_values).all() or np.any(check_values <= 0):
            raise ValueError(f'{variable} has invalid active values in density class {density + 1}')
    return values, active_counts


def _assign_urban_class(ds: xr.Dataset, variable: str, value: float | list[float], urban_class: int = 2) -> None:
    if variable not in ds or 'numurbl' not in ds[variable].dims:
        raise ValueError(f'CLM 5.1 surface schema is missing the expected urban field {variable}')
    data = ds[variable].values
    index = [slice(None)] * data.ndim
    index[ds[variable].dims.index('numurbl')] = urban_class
    target = data[tuple(index)]
    values = np.asarray(value, dtype=np.float64)
    try:
        if values.size == target.size:
            assigned = values.reshape(target.shape)
        else:
            assigned = np.broadcast_to(values, target.shape)
        data[tuple(index)] = assigned
    except ValueError as exc:
        raise ValueError(f'Cannot write {variable} value shape {values.shape} into urban class shape {target.shape}') from exc


def _legacy_config_from_surface(ds: xr.Dataset) -> dict[str, float | list[float]]:
    """Mirror /query: return CLM urban fields, except NLEV_IMPROAD, as JSON values."""
    config: dict[str, float | list[float]] = {}
    for variable in LEGACY_URBAN_VARIABLES:
        if variable not in ds:
            continue
        da = ds[variable]
        selection = {dim: 2 for dim in da.dims if dim == 'numurbl'}
        selection.update({dim: 0 for dim in ('lsmlat', 'lsmlon') if dim in da.dims})
        values = np.asarray(da.isel(selection).values).squeeze()
        config[variable] = float(values) if values.size == 1 else [float(v) for v in values.reshape(-1)]
    return config


def make_surface(urban_path: Path, soil_path: Path, schema_path: Path,
                 legacy_template_path: Path, usurf_dir: Path,
                 lat: float, lon: float, output: Path, config_output: Path) -> dict:
    """Reproduce /query + /simulate surface generation, using the new image schema."""
    with xr.open_dataset(urban_path) as source, xr.open_dataset(soil_path) as soils, \
         xr.open_dataset(schema_path) as schema_source, \
         xr.open_dataset(legacy_template_path) as legacy_source:
        lon_for_source = lon - 360 if lon > 180 else lon
        urban = source.assign_coords(lat=source.LAT, lon=source.LON).sel(
            lat=lat, lon=lon_for_source, method='nearest')
        region_id = int(urban['REGION_ID'].values)
        urban = urban.sel(region=region_id - 1).copy()
        for name in ('ROOF', 'WALL', 'IMPROAD', 'PERROAD'):
            urban[f'ALB_{name}_DIF'] = urban[f'ALB_{name}'].sel(numsolar=0)
            urban[f'ALB_{name}_DIR'] = urban[f'ALB_{name}'].sel(numsolar=1)

        # Keep the CTSM 5.1 schema, but expand its urban profile dimension to
        # the ten layers required by the legacy CLM SourceMods and c170724 data.
        template = schema_source.load().copy(deep=True)
        source_nlevurb = urban.sizes['nlevurb']
        if 'nlevurb' not in template.sizes:
            raise ValueError('The CTSM 5.1 surface schema has no nlevurb dimension')
        if template.sizes['nlevurb'] != source_nlevurb:
            template = template.assign_coords(
                nlevurb=np.arange(template.sizes['nlevurb'])
            ).reindex(nlevurb=np.arange(source_nlevurb), fill_value=0)
        for name in template.data_vars:
            template[name].values[...] = 0
        legacy = legacy_source.load()
        copied = _copy_legacy_template_values(template, legacy)
        for dim in ('lsmlat', 'lsmlon'):
            if dim in template.dims and dim in legacy.coords and template.sizes[dim] == legacy.sizes[dim]:
                template = template.assign_coords({dim: legacy[dim].values})

        # Copy the old package's c170724 urban parameters at full ten-layer
        # resolution. The compatible SourceMods set nlevurb=10 in CTSM 5.1.
        nlev_improad_51 = None
        for name in set(urban.variables).intersection(template.variables):
            if name in ('lsmlat', 'lsmlon', 'PCT_URBAN', 'REGION_ID'):
                continue
            target = template[name]
            try:
                if name in URBAN_LAYER_FIELDS and 'nlevurb' in target.dims:
                    profile, active_counts = _map_urban_layer_profile(
                        urban, name, template.sizes['nlevurb'])
                    if name.endswith('IMPROAD'):
                        nlev_improad_51 = active_counts
                    target.loc[dict(
                        lsmlat=target['lsmlat'].values.item(),
                        lsmlon=target['lsmlon'].values.item(),
                    )] = profile
                elif name == 'NLEV_IMPROAD' and nlev_improad_51 is not None:
                    target.loc[dict(
                        lsmlat=target['lsmlat'].values.item(),
                        lsmlon=target['lsmlon'].values.item(),
                    )] = nlev_improad_51
                elif 'lsmlat' in target.dims and 'lsmlon' in target.dims:
                    target.loc[dict(
                        lsmlat=target['lsmlat'].values.item(),
                        lsmlon=target['lsmlon'].values.item(),
                    )] = urban[name].values
                elif target.shape == urban[name].shape:
                    target.values[...] = urban[name].values
                template[name] = target.fillna(0)
            except (ValueError, IndexError, KeyError):
                if name in URBAN_LAYER_FIELDS:
                    raise
                continue
        if nlev_improad_51 is not None:
            template['NLEV_IMPROAD'].values[:, 0, 0] = nlev_improad_51
        template['URBAN_REGION_ID'].values[...] = region_id
        template['PCT_URBAN'].values[:, 0, 0] = [0.0, 0.0, 100.0]

        sand, clay = get_soil_params(soils, lat, lon_for_source)
        template['PCT_SAND'].values[:, 0, 0] = sand
        template['PCT_CLAY'].values[:, 0, 0] = clay

        # The web code updates these payloads to the requested coordinates but
        # leaves the one-cell template's lsmlat/lsmlon coordinate labels intact.
        template['LATIXY'].values[...] = lat
        template['LONGXY'].values[...] = lon if lon >= 0 else lon + 360

        # Preserve old template defaults for shared fields; provide the old
        # known defaults only when the CLM 5.1 schema adds/requires a field.
        template['LANDFRAC_PFT'].values[...] = 1.0
        template['PFTDATA_MASK'].values[...] = 1
        for name in ('PCT_NATVEG', 'PCT_CROP', 'PCT_WETLAND', 'PCT_LAKE', 'PCT_GLACIER'):
            if name in template and name not in copied:
                template[name].values[...] = 0.0
        if 'PCT_NAT_PFT' in template and 'PCT_NAT_PFT' not in copied:
            template['PCT_NAT_PFT'].values[...] = 0.0
            template['PCT_NAT_PFT'].values[0, ...] = 100.0
        if 'PCT_CFT' in template and 'PCT_CFT' not in copied:
            template['PCT_CFT'].values[...] = 0.0
            template['PCT_CFT'].values[0, ...] = 100.0
        if 'PCT_GLC_MEC' in template and 'PCT_GLC_MEC' not in copied:
            template['PCT_GLC_MEC'].values[:, 0, 0] = [
                0.0, 0.0, 0.0, 0.0, 1.71138188, 10.95555692,
                66.35680023, 19.44466580, 1.53159517, 0.0,
            ]
        if 'mxsoil_color' in template and 'mxsoil_color' not in copied:
            template['mxsoil_color'].values[...] = 20
        if 'SOIL_COLOR' in template and 'SOIL_COLOR' not in copied:
            template['SOIL_COLOR'].values[...] = 19
        if 'AREA' in template and 'AREA' not in copied:
            radius_km = 6371.0
            lat1, lat2 = math.radians(lat - .05), math.radians(lat + .05)
            dlon = math.radians(.1)
            template['AREA'].values[...] = radius_km**2 * dlon * abs(math.sin(lat2) - math.sin(lat1))

        # /query returns CLM values then overlays the nearest U-Surf values.
        config = _legacy_config_from_surface(template)
        config.update(get_usurf_params(usurf_dir, lat, lon))
        for variable, value in config.items():
            _assign_urban_class(template, variable, value)
        output.parent.mkdir(parents=True, exist_ok=True)
        template.to_netcdf(output)
        config_output.parent.mkdir(parents=True, exist_ok=True)
        config_output.write_text(json.dumps(config, indent=2, sort_keys=True) + '\n')
        return config


def make_domain(lat: float, lon: float, output: Path) -> None:
    """Create the same 1x1, ±0.05° point domain represented by the old template."""
    west_lon = lon if lon >= 0 else lon + 360
    lat_edges = [lat - .05, lat - .05, lat + .05, lat + .05]
    lon_edges = [west_lon - .05, west_lon + .05, west_lon + .05, west_lon - .05]
    coords = [(math.radians(y), math.radians(x)) for y, x in zip(lat_edges, lon_edges)]
    area_sr = abs(sum((coords[(i + 1) % 4][1] - coords[i][1]) *
                      (2 + math.sin(coords[i][0]) + math.sin(coords[(i + 1) % 4][0]))
                      for i in range(4)) / 2)
    ds = xr.Dataset(
        data_vars={
            'xc': (('nj', 'ni'), [[west_lon]], {'long_name': 'longitude of grid cell center', 'units': 'degrees_east', 'bounds': 'xv'}),
            'yc': (('nj', 'ni'), [[lat]], {'long_name': 'latitude of grid cell center', 'units': 'degrees_north', 'bounds': 'yv'}),
            'xv': (('nj', 'ni', 'nv'), [[lon_edges]], {'long_name': 'longitude of grid cell vertices', 'units': 'degrees_east'}),
            'yv': (('nj', 'ni', 'nv'), [[lat_edges]], {'long_name': 'latitude of grid cell vertices', 'units': 'degrees_north'}),
            'mask': (('nj', 'ni'), [[1]], {'long_name': 'domain mask', 'note': 'unitless'}),
            'area': (('nj', 'ni'), [[area_sr]], {'long_name': 'area of grid cell in radians squared', 'units': 'radian2'}),
            'frac': (('nj', 'ni'), [[1.0]], {'long_name': 'fraction of grid cell that is active', 'note': 'unitless'}),
        },
        coords={'ni': [0], 'nj': [0], 'nv': [0, 1, 2, 3]},
        attrs={'title': 'CESM domain data', 'Conventions': 'CF-1.0'},
    )
    ds.to_netcdf(output)


def download_era5_land_timeseries(lat: float, lon: float, start_date: str,
                                  end_date: str, raw_dir: Path) -> Path:
    """Use the same point time-series product as the legacy website."""
    import cdsapi

    point_lat, point_lon = round(float(lat), 1), round(float(lon), 1)
    target = raw_dir / (
        f'era5_land_timeseries_{point_lat}_{point_lon}_{start_date}_{end_date}.nc'
    )
    if target.is_file():
        return target
    partial = target.with_suffix('.download')
    request = {
        'variable': LEGACY_ERA5_LAND_VARIABLES,
        'location': {'longitude': point_lon, 'latitude': point_lat},
        'date': [f'{start_date}/{end_date}'],
        'data_format': 'netcdf',
    }
    try:
        cdsapi.Client().retrieve(
            'reanalysis-era5-land-timeseries', request
        ).download(str(partial))
        if zipfile.is_zipfile(partial):
            with tempfile.TemporaryDirectory(dir=raw_dir) as extracted:
                with zipfile.ZipFile(partial) as archive:
                    archive.extractall(extracted)
                netcdfs = sorted(Path(extracted).rglob('*.nc'))
                if not netcdfs:
                    raise RuntimeError('CDS ERA5-Land response archive contains no NetCDF file')
                opened = [xr.open_dataset(path) for path in netcdfs]
                try:
                    merged = opened[0] if len(opened) == 1 else xr.merge(opened)
                    merged.to_netcdf(target)
                finally:
                    for dataset in opened:
                        dataset.close()
        else:
            partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def saturation_vapour_pressure(temp_c: xr.DataArray) -> xr.DataArray:
    # Flatau et al. polynomial used by the old package.
    a = [6.11213476, .444007856, .0143064234, .000264461437,
         .00000305903558, .0000000196237241, 8.92344772e-10,
         -3.73208410e-13, 2.09339997e-16]
    c = [6.11123516, .503109514, .0188369801, .000420547422,
         .00000614396778, .0000000602780717, 3.87940929e-10,
         1.49436277e-12, 2.62655803e-15]
    def poly(coeff):
        value = xr.zeros_like(temp_c) + coeff[-1]
        for coef in reversed(coeff[:-1]):
            value = value * temp_c + coef
        return value * 100
    return xr.where(temp_c >= 0, poly(a), poly(c))


def make_forcing(raw_files: list[Path], lat: float, lon: float, zbot: float, output: Path) -> None:
    datasets = [xr.open_dataset(path) for path in raw_files]
    try:
        ds = datasets[0] if len(datasets) == 1 else xr.concat(datasets, dim='time')
        if 'valid_time' in ds.dims or 'valid_time' in ds.coords:
            ds = ds.rename({'valid_time': 'time'})
        aliases = {
            '2m_temperature': 't2m', '2m_dewpoint_temperature': 'd2m',
            'surface_pressure': 'sp', '10m_u_component_of_wind': 'u10',
            '10m_v_component_of_wind': 'v10',
            'surface_solar_radiation_downwards': 'ssrd',
            'surface_thermal_radiation_downwards': 'strd',
            'total_precipitation': 'tp',
        }
        rename = {source: target for source, target in aliases.items()
                  if source in ds.data_vars and target not in ds.data_vars}
        if rename:
            ds = ds.rename(rename)
        required = ('t2m', 'd2m', 'sp', 'u10', 'v10', 'ssrd', 'strd', 'tp')
        missing = [name for name in required if name not in ds.data_vars]
        if missing:
            raise ValueError('ERA5-Land file is missing variables: ' + ', '.join(missing))
        ds = ds.sortby('time')
        rair = (6.02214e26 * 1.38065e-23) / 28.966
        grav = 9.80616
        # Keep the legacy app's ERA5-Land timeseries height corrections and
        # 1/7 wind profile. The newer implementation previously used ERA5
        # single-levels, a nearest 0.25-degree cell, and a roughness formula.
        tair = ds['t2m'] - .006 * (zbot - 2.0)
        p = ds['sp'] * np.exp(-(zbot - 2) / (rair * tair / grav))
        wind = np.hypot(ds['u10'], ds['v10']) * (zbot / 10.0) ** (1.0 / 7.0)
        dew_c = ds['d2m'] - 273.15 - .0018 * (zbot - 2)
        vapour = saturation_vapour_pressure(dew_c)
        qair = (0.622 * vapour / (p - (1 - 0.622) * vapour)).where(
            0.622 * vapour / (p - (1 - 0.622) * vapour) > 0, 1e-16)
        zbot_field = xr.ones_like(ds['sp']) * zbot
        swdown = (ds['ssrd'] / 3600).where(ds['ssrd'] > 0, 1e-16)
        lwdown = (ds['strd'] / 3600).where(ds['strd'] > 0, 1e-16)
        prectmms = (ds['tp'] * 1000 / 3600).where(ds['tp'] > 0, 1e-16)
        # Legacy descriptive names are retained, with DATM 1PT aliases added
        # for the model image's current stream definition.
        vapour_pressure = qair * p / (0.622 + 0.378 * qair)
        rh = (100.0 * vapour_pressure / saturation_vapour_pressure(tair - 273.15)).clip(0.0, 100.0)
        result = xr.Dataset({
            'Tair': tair, 'PSurf': p, 'Wind': wind, 'Qair': qair,
            'Zbot': zbot_field, 'SWdown': swdown, 'LWdown': lwdown,
            'Prectmms': prectmms,
            'TBOT': tair, 'PSRF': p, 'WIND': wind, 'RH': rh, 'ZBOT': zbot_field,
            'FSDS': swdown, 'FLDS': lwdown, 'PRECTmms': prectmms,
        })
        units = {
            'Tair': 'K', 'TBOT': 'K', 'PSurf': 'Pa', 'PSRF': 'Pa',
            'Wind': 'm s-1', 'WIND': 'm s-1', 'Qair': 'kg kg-1',
            'RH': '%', 'Zbot': 'm', 'ZBOT': 'm', 'SWdown': 'W m-2',
            'FSDS': 'W m-2', 'LWdown': 'W m-2', 'FLDS': 'W m-2',
            'Prectmms': 'mm s-1', 'PRECTmms': 'mm s-1',
        }
        for name in result.data_vars:
            result[name].attrs['_FillValue'] = 1.e36
            result[name].attrs['units'] = units[name]
            result[name].attrs['mode'] = 'time-dependent'
        # The retired DATM stream used x/y dimensions. The current image's 1PT
        # stream expects time/lat/lon and standard DATM aliases, so retain the
        # legacy variables while writing the layout accepted by this image.
        result = result.drop_vars([name for name in ('latitude', 'longitude') if name in result])
        result = result.expand_dims(lat=[0], lon=[0]).transpose('time', 'lat', 'lon')
        requested_lon = lon if lon >= 0 else lon + 360.0
        geometry = xr.Dataset(
            data_vars={
                'EDGEW': (('scalar',), [requested_lon - .05], {'long_name': 'western edge in atmospheric data', 'units': 'degrees E', 'mode': 'time-invariant'}),
                'EDGEE': (('scalar',), [requested_lon + .05], {'long_name': 'eastern edge in atmospheric data', 'units': 'degrees E', 'mode': 'time-invariant'}),
                'EDGES': (('scalar',), [lat - .05], {'long_name': 'southern edge in atmospheric data', 'units': 'degrees N', 'mode': 'time-invariant'}),
                'EDGEN': (('scalar',), [lat + .05], {'long_name': 'northern edge in atmospheric data', 'units': 'degrees N', 'mode': 'time-invariant'}),
                'LONGXY': (('lat', 'lon'), [[requested_lon]], {'long_name': 'longitude', 'units': 'degrees E', 'mode': 'time-invariant'}),
                'LATIXY': (('lat', 'lon'), [[lat]], {'long_name': 'latitude', 'units': 'degrees N', 'mode': 'time-invariant'}),
            },
            coords={'scalar': [0], 'lat': [0], 'lon': [0]},
        )
        result = xr.merge([result, geometry])
        result.attrs.update({
            'case_title': 'Central London ERA5 single-point forcing',
            'conventions': 'CF-1.0',
            'title': 'CLM single point DATM input data',
        })
        result.to_netcdf(output)
    finally:
        for ds in datasets:
            ds.close()


def main() -> None:
    parser = argparse.ArgumentParser(description='Prepare one point using the legacy website field flow.')
    for name in ('urban', 'soil', 'schema', 'legacy-template', 'usurf-dir', 'era5-dir', 'output-dir'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--lat', type=float, required=True)
    parser.add_argument('--lon', type=float, required=True)
    parser.add_argument(
        '--zbot', type=float,
        help='Optional forcing height override; defaults to legacy /simulate HT_ROOF + 10 m (40 m if absent).',
    )
    parser.add_argument('--start-date', required=True, help='Requested simulation start date (YYYY-MM-DD)')
    parser.add_argument('--duration', type=int, required=True, help='Requested simulated days, excluding one spin-up day')
    args = parser.parse_args()
    if args.duration < 1:
        parser.error('--duration must be at least 1 day')

    urban, soil = Path(args.urban), Path(args.soil)
    schema, legacy = Path(args.schema), Path(args.legacy_template)
    usurf_dir, era5_dir = Path(args.usurf_dir), Path(args.era5_dir)
    output_dir = Path(args.output_dir)
    required = [urban, soil, schema, legacy]
    required.extend(_usurf_source_path(usurf_dir, variable) for variable in USURF_VARIABLES)
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError('Required reference datasets are missing; see INPUT_DATA_REFERENCE.md:\n' + '\n'.join(missing))

    era5_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    config = make_surface(
        urban, soil, schema, legacy, usurf_dir, args.lat, args.lon,
        output_dir / 'surfdata.nc', output_dir / 'urban_params.json',
    )
    make_domain(args.lat, args.lon, output_dir / 'domain.nc')

    requested_start = datetime.strptime(args.start_date, '%Y-%m-%d').date()
    forcing_start = requested_start - timedelta(days=1)
    forcing_end = requested_start + timedelta(days=args.duration)
    # The old website sets zbot from the submitted urban configuration. This
    # normally means U-Surf HT_ROOF + 10 m; 40 m is only the legacy fallback.
    zbot = args.zbot if args.zbot is not None else float(config.get('HT_ROOF', 30.0)) + 10.0
    raw_file = download_era5_land_timeseries(
        args.lat, args.lon, forcing_start.isoformat(), forcing_end.isoformat(), era5_dir
    )
    make_forcing([raw_file], args.lat, args.lon, zbot, output_dir / 'forcing.nc')
    print(f'Prepared /query configuration and /simulate inputs for ({args.lat}, {args.lon}) in {output_dir}')


if __name__ == '__main__':
    main()
