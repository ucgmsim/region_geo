"""Build the packaged Chile coastline file from the USGS and Esri Global Islands polygons."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Annotated, Any

import geopandas as gpd
import numpy as np
import shapely
import typer

from qcore import cli
from region_geo import LATLON, get_region

app = typer.Typer(pretty_exceptions_enable=False)

# Feature service of the Global Islands data release, https://doi.org/10.5066/P91ZCSGM
SERVICE = (
    "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services"
    "/Global_Islands/FeatureServer"
)
# Layers of the service, and the group their polygons get. Islands are over 1 km2
# and small islands 0.0036 to 1 km2. The layer of smaller rocks is left out.
LAYERS = {3: "Mainland", 0: "Island", 1: "Small island"}
PAGE_SIZE = 2000
# The mainland is one polygon of the Americas, which takes the service about a
# minute to simplify. It often times out first (HTTP 504).
ATTEMPTS = 6
RETRY_DELAY = 20.0

# Min lon, min lat, max lon, max lat. It takes in all of Chile but Antarctica, and
# the land of its neighbours, so that the Andes are not a coast. The edges in the
# north and east cut the continent, and those cuts do count as coast.
EXTENT = (-110.0, -58.0, -56.0, -14.0)

# Shorelines are simplified by this many degrees, at most 33 m. The source was
# mapped from 30 m satellite images.
TOLERANCE = 0.0003

# Islands west of this longitude are outlying: Easter Island, Salas y Gomez, the
# Desventuradas and the Juan Fernandez Islands. Every other island is on the
# continental shelf.
OUTLYING_LON = -77.0

OUTPUT_FFP = get_region("cl").coastline_path


def query(layer: int, **params: str | int) -> dict[str, Any]:
    """
    Query the polygons of a layer that meet the extent.

    Parameters
    ----------
    layer : int
        Layer number of the service
    **params : str | int
        More query parameters

    Returns
    -------
    dict[str, Any]
        The reply

    Raises
    ------
    ValueError
        If the service replied with an error, which can come with HTTP status 200
    """
    url = f"{SERVICE}/{layer}/query?" + urllib.parse.urlencode(
        {
            "where": "1=1",
            "geometry": ",".join(str(bound) for bound in EXTENT),
            "geometryType": "esriGeometryEnvelope",
            "spatialRel": "esriSpatialRelIntersects",
            "inSR": 4326,
            "outSR": 4326,
            **params,
        }
    )
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(url, timeout=600) as response:
                reply = json.load(response)
            break
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == ATTEMPTS:
                raise
            time.sleep(RETRY_DELAY)
    if "error" in reply:
        raise ValueError(f"Layer {layer}: {reply['error']}")
    return reply


def download_layer(layer: int, output_ffp: Path) -> None:
    """
    Download the polygons of a layer that meet the extent, simplified.

    Parameters
    ----------
    layer : int
        Layer number of the service
    output_ffp : Path
        Output GeoJSON file

    Raises
    ------
    ValueError
        If the service did not return every polygon
    """
    count = query(layer, returnCountOnly="true", f="json")["count"]
    fields = "OBJECTID_1" if layer == 3 else "OBJECTID_1,Name_USGSO,NAME_wcmcI"
    features = []
    for offset in range(0, count, PAGE_SIZE):
        features += query(
            layer,
            outFields=fields,
            orderByFields="OBJECTID_1",
            resultOffset=offset,
            resultRecordCount=PAGE_SIZE,
            maxAllowableOffset=str(TOLERANCE),
            geometryPrecision=6,
            f="geojson",
        )["features"]
    ids = {feature["properties"]["OBJECTID_1"] for feature in features}
    if not len(ids) == len(features) == count:
        raise ValueError(f"Layer {layer}: got {len(ids)} of {count} polygons")
    output_ffp.write_text(
        json.dumps({"type": "FeatureCollection", "features": features})
    )


def build_coastline(layer_ffps: dict[str, Path]) -> gpd.GeoDataFrame:
    """
    Build the coastline from the polygons of each layer.

    Parameters
    ----------
    layer_ffps : dict[str, Path]
        GeoJSON file of each group

    Returns
    -------
    gpd.GeoDataFrame
        One polygon per row with columns name, group, outlying in EPSG:4326,
        clipped to the extent. The mainland has no name, nor do most small islands.
    """
    layers = []
    for group, layer_ffp in layer_ffps.items():
        layer = gpd.read_file(layer_ffp)
        names = np.full(len(layer), "")
        for column in ("NAME_wcmcI", "Name_USGSO"):
            if column in layer:
                # Blank names are a space
                given = layer[column].fillna("").str.strip().to_numpy(dtype=str)
                names = np.where(given != "", given, names)
        layers.append((names, np.full(len(layer), group), layer.geometry.to_numpy()))
    names, groups, polygons = (np.concatenate(column) for column in zip(*layers))
    # Simplifying a shoreline can make it cross itself
    polygons = shapely.intersection(shapely.make_valid(polygons), shapely.box(*EXTENT))
    gdf = gpd.GeoDataFrame({"name": names, "group": groups, "geometry": polygons})
    gdf.crs = LATLON
    gdf = gdf.explode(ignore_index=True)
    # Where a shoreline crossed itself, it can leave a line or a point behind
    gdf = gdf[(gdf.geom_type == "Polygon") & ~gdf.is_empty].reset_index(drop=True)
    gdf["outlying"] = gdf.bounds["maxx"].to_numpy() < OUTLYING_LON
    if not np.all(gdf.is_valid):
        raise ValueError("Some polygons are invalid")
    return gpd.GeoDataFrame(gdf[["name", "group", "outlying", "geometry"]])


@cli.from_docstring(app)
def build_cl_coastline(
    download_dir: Annotated[Path, typer.Argument(file_okay=False)],
    output_ffp: Annotated[Path, typer.Option(dir_okay=False)] = OUTPUT_FFP,
) -> None:
    """
    Build the Chile coastline file.

    Parameters
    ----------
    download_dir : Path
        Directory for the polygons from the service. A layer that is already there
        is not downloaded again.
    output_ffp : Path, optional
        Output GeoPackage, by default the packaged region_geo/data/cl_coastline.gpkg
    """
    download_dir.mkdir(parents=True, exist_ok=True)
    layer_ffps = {}
    for layer, group in LAYERS.items():
        layer_ffps[group] = download_dir / f"layer_{layer}.geojson"
        if not layer_ffps[group].exists():
            download_layer(layer, layer_ffps[group])
    gdf = build_coastline(layer_ffps)
    output_ffp.unlink(missing_ok=True)
    gdf.to_file(output_ffp, driver="GPKG", layer="coastline")
    print(f"{output_ffp}: {len(gdf)} polygons")


if __name__ == "__main__":
    app()
