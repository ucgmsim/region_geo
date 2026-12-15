# region_geo

Coastline and back-arc geometry for a region. New Zealand is the default region, so calls need no region argument. Chile and the land around it is the `cl` region. A coarse `global` coastline covers everywhere else, and you can register your own region at run time. More regions and layers (boundaries, basins, subduction interfaces) can be added later without changing the API.

Replaces `nzgeom` in NZGMDB.

## Install

```
pip install git+https://github.com/ucgmsim/region_geo.git
```

## Development

CI uses the shared [meta-ci-action](https://github.com/ucgmsim/meta-ci-action) workflows: ruff, deptry, npdlint, ty and pytest (95% coverage). To run the same checks as git hooks:

```
uv sync --all-groups --all-extras
uvx lefthook install
```

## Usage

```python
import region_geo

# Which points are on land (main islands of the default region)
on_land = region_geo.points_on_land(df["lon"], df["lat"])

# Coastline polygons as a GeoDataFrame (EPSG:4326 by default)
coast = region_geo.get_coastline(include_outlying=True, crs="EPSG:2193")

# Land as one shapely geometry
land = region_geo.get_land()

# Which points (e.g. sites) are inside the back-arc, and the polygon itself
backarc = region_geo.in_backarc(df["lon"], df["lat"])
polygon = region_geo.get_backarc()
```

For a region without a back-arc polygon, `in_backarc` is all False and `get_backarc` returns `None`.

Pick another region with `region="xx"`, or set `REGION_GEO_REGION=xx` for the whole process. An unknown key raises `KeyError`.

`include_outlying` adds islands left out by default. For NZ these are the Chatham and Kermadec Islands, which sit across 180 degrees. For `cl` they are the oceanic islands: Easter Island, Salas y Gómez, the Desventuradas and the Juan Fernández Islands.

Longitudes are -180 to 180. They are not wrapped, so a point at 190 is never on land.

### Chile: the `cl` region

`region="cl"` is the land from 14°S to 58°S and west of 56°W, whichever country it is in. **It is not Chile's national territory**, so a point in Mendoza is on land here. Cutting it at the border would put a coast along the Andes.

The continent is cut at 14°S and at 56°W. Those edges count as coast, so a distance to the coast is wrong near them. Chilean Antarctica is left out.

```python
on_land = region_geo.points_on_land(df["lon"], df["lat"], region="cl")
```

The shoreline is simplified by 0.0003 degrees, so it is within 33 m of its source, which was mapped from 30 m satellite images. Islands under 0.0036 km² are left out. It has no back-arc.

### Anywhere else: the `global` region

`region="global"` is a coastline for the whole world, for places that have no region of their own. It is never used unless asked for: the default stays `nz`, and an unknown key raises rather than falling back to it.

```python
on_land = region_geo.points_on_land(df["lon"], df["lat"], region="global")
```

It is much coarser than a national coastline (1:10m, so small islands can be missing or misplaced), it has no back-arc, and no island is outlying. Natural Earth warns that its coastline in southern Chile is unreliable, so use `cl` there.

### Replacing nzgeom

```python
# Before
nz_coast = nzgeom.coastlines.get_NZ_coastlines().to_crs("EPSG:4326").union_all()
points = gpd.GeoSeries([Point(lon, lat) for lon, lat in zip(df["lon"], df["lat"])])
df = df[points.within(nz_coast).to_numpy()]

# After
df = df[region_geo.points_on_land(df["lon"], df["lat"])]
```

Same result on 5000 random points across NZ, about twice as fast. The merged land polygon is cached, so later calls are almost instant.

## Data

| Region | File | Source |
| --- | --- | --- |
| nz | `region_geo/data/nz_coastline.gpkg` | LINZ NZ Coastlines and Islands Polygons (Topo 1:50k), layer 51153, CC BY 4.0 |
| nz | `region_geo/data/nz_backarc.geojson` | Back-arc polygon of the 2022 NZ NSHM (Lee et al. 2024), a site-location test expected to change in the next NSHM revision |
| cl | `region_geo/data/cl_coastline.gpkg` | [Global Islands](https://doi.org/10.5066/P91ZCSGM) (Sayre 2023), U.S. Geological Survey data release with Esri, US public domain. Simplified and clipped. The mainland, islands and small islands layers, as last edited in January 2025 |
| global | `region_geo/data/global_coastline.gpkg` | [Natural Earth](https://www.naturalearthdata.com/downloads/10m-physical-vectors/) 1:10m Land (version 5.1.1) and Minor Islands (version 4.1.0), public domain. Null Island at (0, 0) is left out |

Coastline files are GeoPackages in EPSG:4326 with columns `name`, `group` and optionally `outlying` (False when absent). Rebuild the NZ file with:

```
uv sync --extra scripts
python scripts/build_nz_coastline.py nz-coastlines-and-islands-polygons-topo-150k.gpkg
```

Rebuild the Chile file, which downloads about 27 MB from the Global Islands feature service into a directory first, with:

```
python scripts/build_cl_coastline.py downloads/
```

Rebuild the global file from `ne_10m_land.zip` and `ne_10m_minor_islands.zip` (from the Natural Earth page above) with:

```
python scripts/build_global_coastline.py ne_10m_land.zip ne_10m_minor_islands.zip
```

## Adding a region

A coastline file is any file `geopandas` can read (it is projected to EPSG:4326), with columns `name`, `group` and optionally `outlying`. A back-arc file is optional: one GeoJSON geometry in EPSG:4326.

### At run time, without changing this package

Register a `Region` whose files are absolute paths, then use its key like a built-in one:

```python
from pathlib import Path

import region_geo

region_geo.register_region(
    region_geo.Region(
        key="xx",
        name="Somewhere",
        coastline_file=Path("/data/xx_coastline.gpkg").resolve(),
        backarc_file=None,  # or the path to a GeoJSON polygon
    )
)
region_geo.points_on_land(lons, lats, region="xx")
```

Keys are lowercase and share one namespace with the built-in regions. Registering a key that exists (built-in or registered) raises `ValueError` unless you pass `replace=True`. Missing files raise `FileNotFoundError` at registration. A relative file name is looked up in `region_geo/data`, so files elsewhere must be absolute paths. The registration lasts for the process, so `REGION_GEO_REGION` can name the key once it is registered.

### In this package

1. Write `region_geo/data/<key>_coastline.gpkg` with the standard columns, from a build script in `scripts/`
2. Optionally write `region_geo/data/<key>_backarc.geojson`, a GeoJSON polygon in EPSG:4326
3. Add a `Region` to `REGIONS` in `region_geo/regions.py`, with file names relative to `region_geo/data`
4. Record the source and licence under Data
