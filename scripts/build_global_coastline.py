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
NULL_ISLAND = "Null island"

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
        has no island names, so name is empty, and group is the layer the
        polygon came from ("Land" or "Minor island"). There is no outlying
        column: no island is left out. Null Island is dropped.
    """
    land = gpd.read_file(land_ffp).to_crs(LATLON)
    land = land[land["featurecla"] != NULL_ISLAND]
    minor_islands = gpd.read_file(minor_islands_ffp).to_crs(LATLON)
    # Split the continent-sized multipolygons so that a bbox clip reads less
    land_polygons = shapely.get_parts(land.geometry.to_numpy())
    minor_island_polygons = shapely.get_parts(minor_islands.geometry.to_numpy())
    polygons = np.concatenate([land_polygons, minor_island_polygons])
    # The group is the layer and not featurecla, which is null for one land
    # feature (2773 islands in version 5.1.1)
    gdf = gpd.GeoDataFrame(
        {
            "name": np.full(len(polygons), ""),
            "group": np.repeat(
                ["Land", "Minor island"],
                [len(land_polygons), len(minor_island_polygons)],
            ),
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
) -> None:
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
