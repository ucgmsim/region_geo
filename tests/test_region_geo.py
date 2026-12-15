from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import shapely

import region_geo
import region_geo.regions
from region_geo.regions import DEFAULT_REGION_ENV, REGIONS, Region

CHRISTCHURCH = (172.63, -43.53)
TASMAN_SEA = (170.0, -40.0)
CHATHAM = (-176.507, -43.912)
PARIS = (2.35, 48.85)
BAY_OF_BISCAY = (-5.0, 45.0)
SANTIAGO = (-70.65, -33.45)
MENDOZA = (-68.84, -32.89)
CASTRO = (-73.77, -42.48)
PUNTA_ARENAS = (-70.91, -53.16)
GULF_OF_ANCUD = (-73.0, -42.1)
OFF_VALPARAISO = (-72.5, -33.0)
EASTER_ISLAND = (-109.35, -27.1)

# A 2 x 2 degree island with a 1 x 1 degree outlying island to its east, and a
# back-arc over the western half of the main island
MAIN_ISLAND = shapely.box(10.0, 10.0, 12.0, 12.0)
OUTLYING_ISLAND = shapely.box(20.0, 10.0, 21.0, 11.0)
BACKARC = shapely.box(9.0, 9.0, 11.0, 13.0)


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give each test its own copy of the region registry."""
    monkeypatch.setattr(region_geo.regions, "REGIONS", dict(REGIONS))


def write_coastline(path: Path, outlying: bool = True) -> Path:
    gdf = gpd.GeoDataFrame(
        {
            "name": ["Main", "Outer"],
            "group": ["Main", "Outer"],
            "geometry": [MAIN_ISLAND, OUTLYING_ISLAND],
        }
    )
    gdf.crs = "EPSG:4326"
    if outlying:
        gdf["outlying"] = [False, True]
    gdf.to_file(path, driver="GPKG", layer="coastline")
    return path


def write_backarc(path: Path) -> Path:
    path.write_text(shapely.to_geojson(BACKARC))
    return path


def test_default_region_is_nz(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv(DEFAULT_REGION_ENV, raising=False)
    assert region_geo.get_default_region() == "nz"
    assert region_geo.get_region().name == "New Zealand"


def test_default_region_env_override(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(DEFAULT_REGION_ENV, "nowhere")
    with pytest.raises(KeyError):
        region_geo.get_region()


def test_points_on_land():
    lons, lats = zip(CHRISTCHURCH, TASMAN_SEA, CHATHAM)
    np.testing.assert_array_equal(
        region_geo.points_on_land(lons, lats), [True, False, False]
    )


def test_points_on_land_outlying():
    on_land = region_geo.points_on_land(
        [CHATHAM[0]], [CHATHAM[1]], include_outlying=True
    )
    assert on_land[0]


def test_coastline_outlying_filter():
    main = region_geo.get_coastline()
    full = region_geo.get_coastline(include_outlying=True)
    assert len(full) > len(main)
    assert not main["outlying"].any()


def test_coastline_crs_and_bbox():
    gdf = region_geo.get_coastline(bbox=(172.0, -44.0, 173.0, -43.0), crs="EPSG:2193")
    assert gdf.crs.to_epsg() == 2193
    assert not gdf.empty


def test_list_regions():
    assert {"nz", "cl", "global"} <= set(region_geo.list_regions())


def test_in_backarc():
    # Taupo, New Plymouth, Wellington, Napier, Christchurch
    lons = [176.07, 174.08, 174.78, 176.91, 172.64]
    lats = [-38.69, -39.06, -41.29, -39.49, -43.53]
    np.testing.assert_array_equal(
        region_geo.in_backarc(lons, lats), [True, True, False, False, False]
    )
    backarc = region_geo.get_backarc()
    assert backarc is not None
    assert backarc.geom_type == "Polygon"


def test_in_backarc_missing_polygon(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setitem(
        REGIONS, "xx", Region(key="xx", name="Nowhere", coastline_file="none.gpkg")
    )
    assert region_geo.get_backarc("xx") is None
    np.testing.assert_array_equal(
        region_geo.in_backarc([0.0, 1.0], [0.0, 1.0], region="xx"), [False, False]
    )
    assert region_geo.in_backarc(0.0, [0.0, 1.0, 2.0], region="xx").shape == (3,)


def test_register_region_from_files(registry: None, tmp_path: Path):
    region_geo.register_region(
        Region(
            key="xx",
            name="Nowhere",
            coastline_file=write_coastline(tmp_path / "xx_coastline.gpkg"),
            backarc_file=write_backarc(tmp_path / "xx_backarc.geojson"),
        )
    )
    assert "xx" in region_geo.list_regions()
    assert region_geo.get_region("XX").name == "Nowhere"

    coast = region_geo.get_coastline("xx")
    assert list(coast["name"]) == ["Main"]
    assert len(region_geo.get_coastline("xx", include_outlying=True)) == 2

    lons, lats = [10.5, 11.5, 20.5, 15.0], [10.5, 10.5, 10.5, 10.5]
    np.testing.assert_array_equal(
        region_geo.points_on_land(lons, lats, region="xx"), [True, True, False, False]
    )
    np.testing.assert_array_equal(
        region_geo.points_on_land(lons, lats, region="xx", include_outlying=True),
        [True, True, True, False],
    )
    np.testing.assert_array_equal(
        region_geo.in_backarc(lons, lats, region="xx"), [True, False, False, False]
    )


def test_register_region_default_env(
    registry: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    region_geo.register_region(
        Region(
            key="xx",
            name="Nowhere",
            coastline_file=write_coastline(tmp_path / "xx_coastline.gpkg"),
        )
    )
    monkeypatch.setenv(DEFAULT_REGION_ENV, "xx")
    assert region_geo.points_on_land([10.5], [10.5])[0]
    assert region_geo.get_backarc() is None


def test_register_region_existing_key(registry: None, tmp_path: Path):
    coastline_ffp = write_coastline(tmp_path / "nz_coastline.gpkg")
    nz = Region(key="nz", name="Not New Zealand", coastline_file=coastline_ffp)
    # Fill the caches from the packaged region, whatever order the tests run in
    assert not region_geo.points_on_land([10.5], [10.5], region="nz")[0]
    assert region_geo.get_backarc("nz") is not None
    with pytest.raises(ValueError, match="already exists"):
        region_geo.register_region(nz)
    assert region_geo.get_region("nz").name == "New Zealand"

    region_geo.register_region(nz, replace=True)
    assert region_geo.get_region("nz").name == "Not New Zealand"
    # The caches follow the replaced region rather than the old file
    assert region_geo.points_on_land([10.5], [10.5], region="nz")[0]
    assert region_geo.get_backarc("nz") is None


def test_register_region_invalid(registry: None, tmp_path: Path):
    with pytest.raises(ValueError, match="lowercase"):
        region_geo.register_region(
            Region(key="XX", name="Nowhere", coastline_file="nz_coastline.gpkg")
        )
    with pytest.raises(FileNotFoundError):
        region_geo.register_region(
            Region(key="xx", name="Nowhere", coastline_file=tmp_path / "none.gpkg")
        )
    with pytest.raises(FileNotFoundError):
        region_geo.register_region(
            Region(
                key="xx",
                name="Nowhere",
                coastline_file=write_coastline(tmp_path / "xx_coastline.gpkg"),
                backarc_file=tmp_path / "none.geojson",
            )
        )
    assert "xx" not in region_geo.list_regions()


def test_coastline_without_outlying_column(registry: None, tmp_path: Path):
    region_geo.register_region(
        Region(
            key="xx",
            name="Nowhere",
            coastline_file=write_coastline(
                tmp_path / "xx_coastline.gpkg", outlying=False
            ),
        )
    )
    coast = region_geo.get_coastline("xx")
    assert len(coast) == 2
    assert not coast["outlying"].any()
    np.testing.assert_array_equal(
        region_geo.points_on_land([10.5, 20.5], [10.5, 10.5], region="xx"),
        [True, True],
    )


def test_global_points_on_land():
    # (0, 0) is Natural Earth's Null Island, which the build leaves out
    lons, lats = zip(PARIS, BAY_OF_BISCAY, (0.0, 0.0))
    np.testing.assert_array_equal(
        region_geo.points_on_land(lons, lats, region="global"), [True, False, False]
    )


def test_global_groups():
    groups = region_geo.get_coastline("global")["group"]
    assert set(groups) == {"Land", "Minor island"}


def test_global_has_no_backarc():
    assert region_geo.get_backarc("global") is None
    assert not region_geo.in_backarc(*PARIS, region="global")


def test_cl_points_on_land():
    lons, lats = zip(
        SANTIAGO, CASTRO, PUNTA_ARENAS, GULF_OF_ANCUD, OFF_VALPARAISO, EASTER_ISLAND
    )
    np.testing.assert_array_equal(
        region_geo.points_on_land(lons, lats, region="cl"),
        [True, True, True, False, False, False],
    )


def test_cl_has_no_coast_along_the_border():
    assert region_geo.points_on_land(*MENDOZA, region="cl")
    # Both sides of the Andes
    inland = shapely.box(-69.5, -38.0, -63.5, -18.5)
    assert shapely.covers(region_geo.get_land("cl"), inland)


def test_cl_outlying_islands():
    assert region_geo.points_on_land(*EASTER_ISLAND, region="cl", include_outlying=True)
    full = region_geo.get_coastline("cl", include_outlying=True)
    outlying = full[full["outlying"]]
    assert {"Easter", "Robinson Crusoe", "San Felix"} <= set(outlying["name"])
    assert outlying.bounds["maxx"].max() < full[~full["outlying"]].total_bounds[0]


def test_cl_geometry_is_valid():
    coast = region_geo.get_coastline("cl", include_outlying=True)
    assert coast.geometry.is_valid.all()
    assert set(coast.geom_type) == {"Polygon"}
    assert set(coast["group"]) == {"Mainland", "Island", "Small island"}
    assert (coast["group"] == "Mainland").sum() == 1


def test_cl_has_no_backarc():
    assert region_geo.get_backarc("cl") is None
