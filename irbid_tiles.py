"""Stitch a licensed orthophoto XYZ service. Supply IRBID_XYZ_URL in the environment."""
from io import BytesIO
import math
import os
import argparse
from urllib.request import urlopen

import numpy as np
from PIL import Image
import rasterio
from rasterio.transform import from_bounds
from rasterio.warp import transform_bounds

from irbid_geo import ROOT, fetch, register


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zoom", type=int, choices=range(14,20), default=18)
    args = parser.parse_args()
    template = os.environ.get("IRBID_XYZ_URL","")
    if not template.startswith("https://") or not all(k in template for k in ("{x}","{y}","{z}")):
        parser.error("Set IRBID_XYZ_URL to an authorized label-free HTTPS XYZ template with {x}, {y}, {z}")
    bounds, _ = register(fetch())
    left,bottom,right,top = transform_bounds("EPSG:4326","EPSG:3857",*bounds)
    limit = math.pi * 6378137
    span = 2*limit / 2**args.zoom
    x0,x1 = math.floor((left+limit)/span), math.ceil((right+limit)/span)
    y0,y1 = math.floor((limit-top)/span), math.ceil((limit-bottom)/span)
    result = ROOT/"irbid_xyz.tif"
    temporary = result.with_suffix(".partial.tif")
    size = 256
    width,height = (x1-x0)*size,(y1-y0)*size
    transform = from_bounds(x0*span-limit,limit-y1*span,x1*span-limit,limit-y0*span,width,height)
    with rasterio.open(temporary,"w",driver="GTiff",width=width,height=height,count=3,
                       dtype="uint8",crs="EPSG:3857",transform=transform,compress="deflate",
                       tiled=True,blockxsize=size,blockysize=size) as dst:
        for y in range(y0,y1):
            for x in range(x0,x1):
                try:
                    with urlopen(template.format(x=x,y=y,z=args.zoom),timeout=30) as response:
                        image = Image.open(BytesIO(response.read())).convert("RGBA")
                    if image.size != (size,size) or image.getchannel("A").getextrema()[0] != 255:
                        raise ValueError("Missing pixels")
                except Exception:
                    raise RuntimeError(f"Missing or invalid 256px tile {args.zoom}/{x}/{y}") from None
                dst.write(np.asarray(image)[:,:,:3].transpose(2,0,1),
                          window=rasterio.windows.Window((x-x0)*size,(y-y0)*size,size,size))
    temporary.replace(result)
    print("Run pixi run python boxed_world.py --rgb irbid_xyz.tif to clip and build")


if __name__=="__main__":
    main()
