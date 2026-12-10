"""Coastline and back-arc geometry for a region (New Zealand by default)."""

from region_geo.backarc import get_backarc, in_backarc
from region_geo.coastline import LATLON, get_coastline, get_land, points_on_land
from region_geo.regions import (
    Region,
    get_default_region,
    get_region,
    list_regions,
    register_region,
)

__all__ = [
    "LATLON",
    "Region",
    "get_backarc",
    "get_coastline",
    "get_default_region",
    "get_land",
    "get_region",
    "in_backarc",
    "list_regions",
    "points_on_land",
    "register_region",
]
