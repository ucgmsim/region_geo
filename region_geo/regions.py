"""Region definitions and lookup of the default region."""

import os
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

# Environment variable that changes the default region for the whole process
DEFAULT_REGION_ENV = "REGION_GEO_REGION"
FALLBACK_REGION = "nz"


def _data_path(file: str | Path) -> Path:
    """
    Resolve a region data file.

    Parameters
    ----------
    file : str | Path
        Absolute path, or a file name in region_geo/data

    Returns
    -------
    Path
        Path to the file
    """
    if Path(file).is_absolute():
        return Path(file)
    return Path(str(files("region_geo.data").joinpath(str(file))))


@dataclass(frozen=True)
class Region:
    """
    A region (usually a country) and its geometry files.

    A relative file is looked up in region_geo/data, and an absolute path is used
    as given, so a region registered with `register_region` can keep its files
    anywhere on disk.

    Attributes
    ----------
    key : str
        Short lowercase identifier, e.g. "nz"
    name : str
        Full name of the region
    coastline_file : str | Path
        Coastline file, with columns name, group and optionally outlying
    backarc_file : str | Path, optional
        GeoJSON back-arc polygon, by default None (no back-arc)
    """

    key: str
    name: str
    coastline_file: str | Path
    backarc_file: str | Path | None = None

    @property
    def coastline_path(self) -> Path:
        """
        Path to the coastline file.

        Returns
        -------
        Path
            Path to the coastline file
        """
        return _data_path(self.coastline_file)

    @property
    def backarc_path(self) -> Path | None:
        """
        Path to the back-arc file.

        Returns
        -------
        Path or None
            Path to the back-arc file, or None if the region has no back-arc
        """
        if self.backarc_file is None:
            return None
        return _data_path(self.backarc_file)


REGIONS = {
    "nz": Region(
        key="nz",
        name="New Zealand",
        coastline_file="nz_coastline.gpkg",
        backarc_file="nz_backarc.geojson",
    ),
    # All the land around Chile, not its territory: cutting at the border would
    # make a coast of the Andes
    "cl": Region(
        key="cl",
        name="Chile and the land around it",
        coastline_file="cl_coastline.gpkg",
    ),
    # Coarse coastline for any place without its own region. Never the default
    # region (that is FALLBACK_REGION): ask for it with region="global".
    "global": Region(
        key="global",
        name="World (Natural Earth 1:10m)",
        coastline_file="global_coastline.gpkg",
    ),
}


def register_region(region: Region, replace: bool = False) -> None:
    """
    Register a region at run time, e.g. one whose files are outside the package.

    Parameters
    ----------
    region : Region
        The region definition. Use absolute paths for files outside region_geo/data.
    replace : bool, optional
        Replace a region with the same key, built-in or registered, by default False

    Raises
    ------
    ValueError
        If the key is not lowercase, or is taken and replace is False
    FileNotFoundError
        If the coastline or back-arc file does not exist
    """
    if not region.key or region.key != region.key.lower():
        raise ValueError(f"Region key '{region.key}' must be non-empty and lowercase")
    if region.key in REGIONS and not replace:
        raise ValueError(
            f"Region '{region.key}' already exists. Pass replace=True to replace it"
        )
    for path in (region.coastline_path, region.backarc_path):
        if path is not None and not path.is_file():
            raise FileNotFoundError(f"Region '{region.key}': no file {path}")
    REGIONS[region.key] = region


def get_default_region() -> str:
    """
    Get the default region key.

    Returns
    -------
    str
        Value of the REGION_GEO_REGION environment variable, or "nz"
    """
    return os.environ.get(DEFAULT_REGION_ENV, FALLBACK_REGION).lower()


def get_region(region: str | None = None) -> Region:
    """
    Get a region definition.

    Parameters
    ----------
    region : str, optional
        Region key, by default None (uses the default region)

    Returns
    -------
    Region
        The region definition
    """
    key = (region or get_default_region()).lower()
    if key not in REGIONS:
        raise KeyError(f"Unknown region '{key}'. Available: {sorted(REGIONS)}")
    return REGIONS[key]


def list_regions() -> list[str]:
    """
    List the available region keys.

    Returns
    -------
    list[str]
        Sorted region keys
    """
    return sorted(REGIONS)
