"""Register the supplied 1151 x 727 PNG and warp real rasters to its inner frame."""
import json
import math
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling
from PIL import Image

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "boxed_irbid"
OUT.mkdir(exist_ok=True)
SCENE = "S2A_36SYB_20250928_1_L2A"
DEM = "Copernicus_DSM_COG_10_N32_00_E035_00_DEM"
SOURCES = {
    "jordan_122112233.gz": ("https://minedbuildings.z5.web.core.windows.net/global-buildings/"
                            "2026-02-03/global-buildings.geojsonl/RegionName=Jordan/quadkey=122112233/"
                            "part-00085-4feead82-d499-422b-94cb-c036c212127a.c000.csv.gz"),
    "irbid_source.osm": "https://api.openstreetmap.org/api/0.6/map?bbox=35.855,32.528,35.889,32.547",
    "irbid_36.tif": f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/36/S/YB/2025/9/{SCENE}/TCI.tif",
    "irbid_dem.tif": f"https://copernicus-dem-30m.s3.amazonaws.com/{DEM}/{DEM}.tif",
}


def fetch():
    for name, url in SOURCES.items():
        path = ROOT / name
        if not path.exists():
            temporary = path.with_suffix(".part")
            subprocess.run(["curl", "-fSL", "--retry", "2", url, "-o", str(temporary)], check=True)
            temporary.replace(path)
    return ET.parse(ROOT / "irbid_source.osm").getroot()


def mercator(lat):
    return math.degrees(math.asinh(math.tan(math.radians(lat))))


def latitude(value):
    return math.degrees(math.atan(math.sinh(math.radians(value))))


def register(osm):
    # OSM way envelope centres, manually read on the original map. The park is
    # a holdout. Use the interior of the stroke, not the outer red pixels.
    controls = {276098137: (350, 407), 306329047: (820, 279),
                101717092: (256, 350), 706369062: (950, 574)}
    nodes = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in osm.findall("node")}
    points = []
    for key in controls:
        way = osm.find(f"way[@id='{key}']")
        xy = np.array([nodes[n.get("ref")] for n in way.findall("nd")])
        lon, lat = (xy.min(0) + xy.max(0)) / 2
        points.append((lon, mercator(lat)))
    pixels = np.array(list(controls.values()))
    design = np.array([row for x, y in pixels[:3] for row in ((1,0,x),(0,1,-y))])
    left, top, scale = np.linalg.lstsq(design, np.array(points[:3]).ravel(), rcond=None)[0]
    residuals = np.linalg.norm((np.array(points) - [left, top]) / [scale, -scale] - pixels, axis=1)
    if max(residuals) > 12:
        raise ValueError(f"Control mismatch in source pixels: {residuals}")
    bounds = (left + 134*scale, latitude(top - 653*scale),
              left + 1076*scale, latitude(top - 56*scale))
    report = dict(west_south_east_north=bounds, inner_pixel_edges=[134,56,1076,653],
                  controls=controls, residual_pixels=residuals.tolist(), holdout=706369062,
                  sources=SOURCES)
    print("Registration", bounds, "residuals (px)", residuals)
    return bounds, report


def warp(path, bounds, shape, count, method):
    height, width = shape
    result = np.full((count, height, width), np.nan, dtype="float32")
    transform = from_bounds(*bounds, width, height)
    with rasterio.open(path) as src:
        if not src.crs or src.count < count:
            raise ValueError(f"Expected georeferenced raster: {path}")
        # A zero in one RGB channel is valid. Only the joint nodata tuple
        # represents a missing true-colour pixel.
        reproject(rasterio.band(src, list(range(1,count+1))), result, dst_crs="EPSG:4326",
                  dst_transform=transform, dst_nodata=np.nan, resampling=method,
                  UNIFIED_SRC_NODATA="YES")
    if not np.isfinite(result).all():
        raise ValueError(f"Incomplete coverage: {path}")
    return result, transform


def rasters(bounds, report, width, height, rgb):
    source = Path(rgb) if rgb else ROOT / "irbid_36.tif"
    with rasterio.open(source) as src:
        if src.dtypes[0] != "uint8":
            raise ValueError("True-color input must be 8-bit RGB")
        resolution = abs(src.res[0]) * (93800 if src.crs.is_geographic else 1)
    shape = (round(height / resolution), round(width / resolution))
    data, transform = warp(source, bounds, shape, 3, Resampling.bilinear)
    data = data.round().astype("uint8")
    if np.any(np.all(data == 0, axis=0)):
        raise ValueError("Black no-data pixels detected")
    with rasterio.open(OUT / "satellite.tif", "w", driver="GTiff", crs="EPSG:4326",
                       transform=transform, height=shape[0], width=shape[1], count=3, dtype="uint8") as dst:
        dst.write(data)
    Image.fromarray(data.transpose(1,2,0)).save(OUT / "satellite.png")
    dem, _ = warp(ROOT / "irbid_dem.tif", bounds, (round(height/25), round(width/25)), 1, Resampling.bilinear)
    report.update(rgb_source=source.name, rgb_shape=shape, elevation_range_m=[float(dem.min()),float(dem.max())])
    (OUT / "registration.json").write_text(json.dumps(report, indent=2))
    return dem[0]


if __name__ == "__main__":
    register(fetch())
