"""Build the packaged global coastline file from the Natural Earth 1:10m land and minor islands."""

from pathlib import Path
from typing import Annotated

import geopandas as gpd
import numpy as np
import shapely
import typer

from qcore import cli
from region_geo import LATLON, get_region

app = typer.Typer(pretty_exceptions_enable=False)

# Natural Earth's land has a fictitious 1 km island at (0, 0), a common
# placeholder for missing coordinates, so it is left out
DROP_FEATURE_CLASSES = ("Null island",)

OUTPUT_FFP = get_region("global").coastline_path


def build_coastline(land_ffp: Path, minor_islands_ffp: Path) -> gpd.GeoDataFrame:
    """
    Build the coastline from the Natural Earth land and minor islands polygons.

    Parameters
    ----------
    land_ffp : Path
        Natural Earth ne_10m_land file (the zipped shapefile is fine)
    minor_islands_ffp : Path
        Natural Earth ne_10m_minor_islands file (the zipped shapefile is fine)

    Returns
    -------
    gpd.GeoDataFrame
        One polygon per row with columns name, group in EPSG:4326. Natural Earth
        has no island names, so name is empty, and group is the Natural Earth
        feature class. There is no outlying column: no island is left out.
        Null Island is dropped.
    """
    parts = [gpd.read_file(ffp).to_crs(LATLON) for ffp in (land_ffp, minor_islands_ffp)]
    parts = [part[~part["featurecla"].isin(DROP_FEATURE_CLASSES)] for part in parts]
    # Split the continent-sized multipolygons so that a bbox clip reads less
    polygons, index = shapely.get_parts(
        np.concatenate([part.geometry.to_numpy() for part in parts]), return_index=True
    )
    groups = np.concatenate([part["featurecla"].to_numpy() for part in parts])
    gdf = gpd.GeoDataFrame(
        {
            "name": np.full(len(polygons), ""),
            "group": groups[index],
            "geometry": polygons,
        }
    )
    gdf.crs = LATLON
    return gdf


@cli.from_docstring(app)
def build_global_coastline(
    land_ffp: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    minor_islands_ffp: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    output_ffp: Annotated[Path, typer.Option(dir_okay=False)] = OUTPUT_FFP,
):
    """
    Build the global coastline file.

    Parameters
    ----------
    land_ffp : Path
        Natural Earth ne_10m_land file (the zipped shapefile is fine)
    minor_islands_ffp : Path
        Natural Earth ne_10m_minor_islands file (the zipped shapefile is fine)
    output_ffp : Path, optional
        Output GeoPackage, by default the packaged region_geo/data/global_coastline.gpkg
    """
    gdf = build_coastline(land_ffp, minor_islands_ffp)
    output_ffp.unlink(missing_ok=True)
    gdf.to_file(output_ffp, driver="GPKG", layer="coastline")
    print(f"{output_ffp}: {len(gdf)} polygons")


if __name__ == "__main__":
    app()
