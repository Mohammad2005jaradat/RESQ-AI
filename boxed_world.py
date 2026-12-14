"""Build the registered Irbid world. Run pixi run python boxed_world.py."""
import argparse
import gzip
from collections import defaultdict
import json
import math
import xml.etree.ElementTree as ET

import numpy as np
import shapely as sh
from shapely.geometry.polygon import orient

import build_irbid_world as base
from build_irbid_world import Mesh, element, parts, meters, tags
from irbid_detail import architecture, streetscape, textures
from irbid_geo import OUT, ROOT, fetch, register, rasters
from irbid_routes import plan_routes


class Terrain:
    """Local east/north axes, with a single elevation datum for all geometry."""
    def __init__(self, bounds, report, rgb):
        west, south, east, north = bounds
        self.lat, self.lon = (north+south)/2, (west+east)/2
        phi = math.radians(self.lat)
        d = 1 - 0.00669437999 * math.sin(phi)**2
        self.mx = math.radians(6378137 * math.cos(phi) / math.sqrt(d))
        self.my = math.radians(6335439.327 / d**1.5)
        self.w, self.h = (east-west)*self.mx, (north-south)*self.my
        self.clip = sh.box(-self.w/2, -self.h/2, self.w/2, self.h/2)
        self.dem = rasters(bounds, report, self.w, self.h, rgb).astype(float)
        self.origin = float(np.median(self.dem))
        self.dem -= self.origin
        self.rows, self.cols = self.dem.shape

    def project(self, lat, lon):
        return (lon-self.lon)*self.mx, (lat-self.lat)*self.my

    def uv(self, x, y):
        return x/self.w + 0.5, y/self.h + 0.5

    def z(self, x, y):
        u, v = self.uv(x, y)
        a = max(0, min(self.cols-1, u*self.cols-0.5))
        b = max(0, min(self.rows-1, (1-v)*self.rows-0.5))
        i, j = min(int(a), self.cols-2), min(int(b), self.rows-2)
        dx, dy = a-i, b-j
        grid = self.dem
        return float((1-dy)*((1-dx)*grid[j,i]+dx*grid[j,i+1])
                     + dy*((1-dx)*grid[j+1,i]+dx*grid[j+1,i+1]))


def supplement(features,terrain,roads,protected):
    """Fill gaps only. Prioritize existing OSM buildings and mapped public space."""
    occupied = sh.STRtree([g for _,g,_ in features])
    exclusion = sh.union_all([roads,protected])
    sh.prepare(exclusion)
    additions = []
    with gzip.open(ROOT/"jordan_122112233.gz","rt",encoding="utf8") as stream:
        for i,line in enumerate(stream):
            record = json.loads(line)
            geometry = record["geometry"]
            if geometry["type"] != "Polygon":
                continue
            ring = geometry["coordinates"][0]
            x,y = terrain.project(ring[0][1],ring[0][0])
            if abs(x)>terrain.w/2+120 or abs(y)>terrain.h/2+120:
                continue
            poly = sh.Polygon([terrain.project(lat,lon) for lon,lat in ring])
            if not poly.is_valid or poly.area<32 or not terrain.clip.intersects(poly):
                continue
            if len(occupied.query(poly.buffer(1),predicate="intersects")):
                continue
            prop = record["properties"]
            if 0<=prop["confidence"]<.7:
                continue
            info = {"building":"yes"}
            if 2.5<=prop["height"]<=100:
                info["height"] = str(prop["height"])
            if exclusion.intersects(poly):
                remain = poly.difference(exclusion)
                if remain.area<.86*poly.area:
                    continue
                poly = max(parts(remain,"Polygon"),key=lambda p:p.area)
            additions.append((f"ms{i}",poly,info))
    print("Additional Microsoft footprints",len(additions))
    return features+additions


def buildings(features, terrain, meshes, streets, shops):
    footprints = []
    measured = 0
    features = sorted(features,key=lambda f: (f[0].startswith("ms"),not ("height" in f[2] or "building:levels" in f[2]),f[0]))
    index = sh.STRtree([g for _,g,_ in features])
    for i,(key, geometry, info) in enumerate(features):
        rng = base.rng_for(key)
        for previous in index.query(geometry,predicate="intersects"):
            if previous<i:
                geometry = geometry.difference(features[previous][1])
        for poly in parts(geometry.intersection(terrain.clip), "Polygon"):
            if poly.area < 4:
                continue
            outline = orient(poly)
            poly = orient(poly.segmentize(4))
            height = meters(info.get("height")) or 3.1*meters(info.get("building:levels"))
            measured += bool(height)
            kind = info.get("building")
            style = "residential"
            if kind in ("retail", "commercial") or "shop" in info or len(shops.query(poly,predicate="intersects")):
                style = "commercial"
            elif kind in ("school", "university", "hospital", "mosque", "public"):
                style = "institutional"
            if not height:
                if kind in ("shed","garage","roof","garages") or poly.area<40:
                    height = 3.2
                elif kind in ("industrial","warehouse"):
                    height = 6.5
                else:
                    height = rng.choice((2,3,3,4,4,5,6) if poly.area>220 else (2,2,3,3,4))*3.1
            roof = max(terrain.z(*p) for p in poly.exterior.coords) + height
            wall = meshes[f"{style}_{rng.randrange(3)}"]
            collision = meshes["building_collision"]
            for ring in (poly.exterior, *poly.interiors):
                for a,b in zip(ring.coords, list(ring.coords)[1:]):
                    for mesh in (wall, collision):
                        mesh.face((*a,terrain.z(*a)), (*b,terrain.z(*b)), (*b,roof))
                        mesh.face((*a,terrain.z(*a)), (*b,roof), (*a,roof))
            meshes[f"roof_{rng.randrange(3)}"].surface(poly, roof)
            architecture(outline,roof,height,style,rng,meshes,terrain,compact=key.startswith("ms"),streets=streets)
            collision.surface(poly, roof)
            footprints.append(poly)
    print("Footprints", len(footprints), "with height or levels", measured)
    return sh.union_all(footprints)


def streets(roads, terrain, footprints):
    layers = defaultdict(list)
    stripes = []
    graph = []
    for line, info in roads:
        kind = base.road_class(info["highway"])
        if not kind or info.get("area") == "yes" or info.get("tunnel") == "yes":
            continue
        width = meters(info.get("width")) or 3.15*meters(info.get("lanes")) or base.ROAD_STYLES[kind][0]
        width = min(32, max(1, width))
        one = info.get("oneway", "yes" if info.get("junction") == "roundabout" else "no")
        for segment in parts(line.intersection(terrain.clip), "LineString"):
            layers[kind].append(segment.buffer(width/2, quad_segs=3))
            if kind in ("avenue", "street") and width >= 5 and info.get("access") not in ("no","private"):
                graph.append((segment, info, width, one))
            if kind == "avenue" and info.get("junction")!="roundabout":
                lanes = max(1,min(6,int(meters(info.get("lanes")) or round(width/3.25))))
                for divider in range(1,lanes):
                    offset = width*(divider/lanes-.5)
                    for lane in parts(segment.offset_curve(offset),"LineString"):
                        for s in range(6, int(lane.length)-6, 12):
                            stripes.append(sh.LineString([lane.interpolate(s),lane.interpolate(s+3)]).buffer(0.085,cap_style="flat"))
    cover = footprints
    result = {}
    for kind in base.ROAD_STYLES:
        area = sh.union_all(layers[kind]).intersection(terrain.clip).difference(cover)
        result[kind] = area
        cover = cover.union(area)
    result["markings"] = sh.union_all(stripes).intersection(result["avenue"])
    result["avenue"] = result["avenue"].difference(result["markings"])
    road = cover.difference(footprints)
    carriageway = sh.union_all([result[k] for k in ("avenue","street","markings")])
    result["sidewalk"] = carriageway.buffer(1.35,quad_segs=3).intersection(terrain.clip).difference(cover)
    return result, road, graph


def drape(terrain, layers, meshes):
    # Clip each surface to small cells before triangulation. A common height
    # function and a disjoint land partition avoid coincident ground layers.
    for name, area in layers.items():
        target = meshes[name]
        offset = 0.12 if name == "sidewalk" else 0
        for poly in parts(sh.set_precision(area,0.001), "Polygon"):
            x0,y0,x1,y1 = poly.bounds
            for x in range(math.floor(x0/20)*20, math.ceil(x1/20)*20, 20):
                for y in range(math.floor(y0/20)*20, math.ceil(y1/20)*20, 20):
                    try:
                        cut = sh.clip_by_rect(poly, x,y,x+20,y+20)
                    except sh.errors.GEOSException:
                        cut = poly.intersection(sh.box(x,y,x+20,y+20))
                    if cut.is_empty:
                        continue
                    if not cut.is_valid:
                        cut = sh.make_valid(cut)
                    for piece in parts(cut, "Polygon"):
                        for tri in sh.constrained_delaunay_triangles(piece).geoms:
                            face = [(a,b,terrain.z(a,b)+offset) for a,b in orient(tri).exterior.coords[:-1]]
                            target.face(*face)
                            meshes["terrain_collision"].face(*face)
            if offset:
                for ring in (orient(poly).exterior, *orient(poly).interiors):
                    points = list(ring.coords)
                    for a,b in zip(points,points[1:]):
                        low, high = terrain.z(*a), terrain.z(*b)
                        for mesh in (meshes["curb"],meshes["terrain_collision"]):
                            mesh.face((*a,low),(*b,high),(*b,high+offset))
                            mesh.face((*a,low),(*b,high+offset),(*a,low+offset))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rgb", help="Optional licensed true-color georeferenced RGB GeoTIFF")
    parser.add_argument("--no-labels",action="store_true")
    args = parser.parse_args()
    osm = fetch()
    bounds, report = register(osm)
    terrain = Terrain(bounds,report,args.rgb)
    features, greens, roads, _ = base.read_features(osm, terrain.project)
    meshes = defaultdict(Mesh)
    points = {n.get("id"): terrain.project(float(n.get("lat")),float(n.get("lon"))) for n in osm.findall("node")}
    fields = []
    for way in osm.findall("way"):
        if tags(way).get("leisure")!="pitch":
            continue
        ring = [points[n.get("ref")] for n in way.findall("nd")]
        if len(ring)>3 and ring[0]==ring[-1]:
            fields.append(sh.make_valid(sh.Polygon(ring)))
    pitches = sh.union_all(fields).intersection(terrain.clip)
    parks = sh.union_all([g for _,g,_ in greens])
    preliminary, road_area, _ = streets(roads,terrain,sh.Polygon())
    features = supplement(features,terrain,road_area.union(preliminary["sidewalk"]),parks.union(pitches))
    streets_index = sh.STRtree([line for line,info in roads if base.road_class(info["highway"]) in ("street","avenue","lane")])
    shops = sh.STRtree([sh.Point(points[n.get("id")]) for n in osm.findall("node") if "shop" in tags(n)])
    blocks = buildings(features,terrain,meshes,streets_index,shops)
    layers, pavement, graph = streets(roads,terrain,blocks)
    free = terrain.clip.difference(blocks.union(pavement).union(layers["sidewalk"]))
    layers["pitch"] = pitches.intersection(free)
    layers["grass"] = parks.intersection(free).difference(layers["pitch"])
    layers["soil"] = free.difference(layers["grass"].union(layers["pitch"]))
    # Split out a contrasting apron without overlaying road or sidewalk triangles.
    layers["apron"] = layers["soil"].intersection(blocks.buffer(.48,quad_segs=2))
    layers["soil"] = layers["soil"].difference(layers["apron"])
    counts = streetscape(osm,terrain,layers,graph,blocks,meshes)
    (OUT/"detail_counts.json").write_text(json.dumps(counts,indent=2))
    walks = []
    paths = pavement.buffer(.75).boundary.intersection(layers["sidewalk"].buffer(-.29))
    for line in parts(paths,"LineString"):
        if line.length<25:
            continue
        path = []
        for d in np.arange(1,line.length-1,1.2):
            x,y = line.interpolate(d).coords[0]
            path.append([round(x,3),round(y,3),round(terrain.z(x,y)+.12,3),1.4])
        walks.append(path)
    print("Walks",len(walks))
    (OUT/"walks.json").write_text(json.dumps(walks))
    routes = plan_routes(graph, terrain, pavement)
    (OUT/"routes.json").write_text(json.dumps(routes))
    print("Driveable routes",len(routes))
    drape(terrain,layers,meshes)
    sdf = base.make_world(meshes,OUT,terrain.uv,textures(OUT))
    world = sdf.find("world")
    world.set("name","irbid_box")
    coords = world.find("spherical_coordinates")
    for tag,value in (("latitude_deg",terrain.lat),("longitude_deg",terrain.lon),("elevation",terrain.origin)):
        coords.find(tag).text = str(value)
    link = world.find("model[@name='terrain']/link")
    link.remove(link.find("collision"))
    world.find("light/direction").text = "0.58 0.42 -0.69"
    world.find("scene/ambient").text = "0.54 0.59 0.68 1"
    world.find("gui/plugin[@filename='MinimalScene']/ambient_light").text = "0.54 0.59 0.68"
    # Retain the unmodified georeferenced satellite raster for GIS use.
    from PIL import Image
    with Image.open(OUT/"satellite.png") as rgb:
        tint = Image.new("RGB",rgb.size,(189,173,146))
        Image.blend(tint,rgb.convert("RGB"),.24).save(OUT/"parcels.png")
    for name in ("soil",):
        visual = world.find(f".//visual[@name='{name}']")
        if visual is None:
            continue
        visual.remove(visual.find("material"))
        base.material(visual,"1 1 1 1",0.97)
        material = visual.find("material")
        material.remove(material.find("emissive"))
        element(material.find("pbr/metal"),"albedo_map","parcels.png")
    for mesh in meshes.values():
        if any(abs(math.hypot(*n)-1)>0.00002 for n in mesh.normals):
            raise ValueError("Invalid normal")
        if any(abs(x)>terrain.w/2+0.001 or abs(y)>terrain.h/2+0.001 or not math.isfinite(z)
               for x,y,z in mesh.vertices):
            raise ValueError("Out-of-bounds vertex")
    if not args.no_labels:
        from irbid_labels import add_labels
        add_labels(world,osm,terrain,points,meshes,OUT)
    # The Windows viewer streams camera offsets and must not double-handle input.
    gui = ET.fromstring(ET.tostring(world.find("gui")))
    gui.remove(gui.find("plugin[@filename='InteractiveViewControl']"))
    ET.indent(gui)
    (OUT/"orbit.config").write_text("\n".join(ET.tostring(c,encoding="unicode") for c in gui))
    ET.indent(sdf)
    output = OUT/"irbid_city.sdf"
    output.write_bytes(b'<?xml version="1.0" ?>\n'+ET.tostring(sdf,encoding="utf-8"))
    checked = ET.parse(output)
    files = checked.findall(".//uri")+checked.findall(".//albedo_map")
    for item in files:
        if not (OUT/item.text).is_file():
            raise FileNotFoundError(item.text)
    print("Validated",output,len(files),"resources",len(routes),"routes")


if __name__ == "__main__":
    main()

