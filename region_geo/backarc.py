"""
Back-arc region of a region's subduction zone, and which points are inside it.

For NZ this is the back-arc polygon of the 2022 NZ National Seismic Hazard
Model (NSHM), whose use there is described by Lee et al. (2024). The NSHM
applies its back-arc attenuation adjustment to subduction earthquakes when the
site is inside this fixed polygon, regardless of the source or path. That test
is known to be simplistic, and the polygon is expected to change in the next
NSHM revision.
"""

from functools import lru_cache

import numpy as np
import numpy.typing as npt
import shapely
from shapely.geometry.base import BaseGeometry

from region_geo.regions import Region, get_region


@lru_cache(maxsize=8)
def _backarc(region: Region) -> BaseGeometry | None:
    """
    Read the back-arc polygon of a region once per process.

    Parameters
    ----------
    region : Region
        Region definition (the cache key, so a replaced region is read again)

    Returns
    -------
    BaseGeometry or None
        Back-arc polygon in EPSG:4326, prepared for fast point tests, or None if
        the region has no back-arc
    """
    backarc_path = region.backarc_path
    if backarc_path is None:
        return None
    backarc = shapely.from_geojson(backarc_path.read_text())
    shapely.prepare(backarc)
    return backarc


def get_backarc(region: str | None = None) -> BaseGeometry | None:
    """
    Get the back-arc polygon of a region.

    Parameters
    ----------
    region : str, optional
        Region key, by default None (uses the default region)

    Returns
    -------
    BaseGeometry or None
        Back-arc polygon in EPSG:4326 (do not modify, it is cached), or None if
        the region has no back-arc
    """
    return _backarc(get_region(region))


def in_backarc(
    lons: npt.ArrayLike, lats: npt.ArrayLike, region: str | None = None
) -> np.ndarray:
    """
    Test which points are inside the back-arc.

    Parameters
    ----------
    lons : npt.ArrayLike
        Longitudes of the points, in -180 to 180 (not wrapped)
    lats : npt.ArrayLike
        Latitudes of the points
    region : str, optional
        Region key, by default None (uses the default region)

    Returns
    -------
    np.ndarray
        Boolean array, True where the point is inside the back-arc. All False if
        the region has no back-arc.
    """
    lons, lats = np.asarray(lons), np.asarray(lats)
    backarc = get_backarc(region)
    if backarc is None:
        return np.zeros(np.broadcast_shapes(lons.shape, lats.shape), dtype=bool)
    return shapely.contains_xy(backarc, lons, lats)
