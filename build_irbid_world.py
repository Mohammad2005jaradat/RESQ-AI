"""Build irbid_city.sdf and its relative OBJ meshes from OpenStreetMap.

Run with pixi run python build_irbid_world.py. Keep irbid_meshes beside the SDF.
OSM data © OpenStreetMap contributors, ODbL 1.0.
"""

import hashlib
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union


ROOT = Path(__file__).resolve().parent
BBOX = (32.5315, 35.8540, 32.5415, 35.8725)
CENTER = (32.5365, 35.86325)
ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright"
LAND = "grass|park|forest|recreation_ground|meadow|village_green"
NATURAL = "wood|tree|scrub"
LEISURE = "park|garden"
ROAD_STYLES = {
    "avenue": (12.0, 0.044, "0.16 0.16 0.16 1"),
    "street": (7.0, 0.036, "0.23 0.23 0.22 1"),
    "lane": (4.5, 0.028, "0.29 0.28 0.26 1"),
    "path": (1.8, 0.022, "0.55 0.49 0.39 1"),
}


def ecef(lat, lon):
    phi, lam = map(math.radians, (lat, lon))
    radius = 6378137 / math.sqrt(1 - 0.00669437999014 * math.sin(phi)**2)
    return (radius * math.cos(phi) * math.cos(lam),
            radius * math.cos(phi) * math.sin(lam),
            radius * (1 - 0.00669437999014) * math.sin(phi))


ORIGIN = ecef(*CENTER)
PHI, LAMBDA = map(math.radians, CENTER)


def project(lat, lon):
    """Convert WGS84 coordinates at ellipsoid height zero to local ENU."""
    dx, dy, dz = (a - b for a, b in zip(ecef(lat, lon), ORIGIN))
    return (-math.sin(LAMBDA) * dx + math.cos(LAMBDA) * dy,
            -math.sin(PHI) * (math.cos(LAMBDA) * dx + math.sin(LAMBDA) * dy)
            + math.cos(PHI) * dz)


SOUTH, WEST, NORTH, EAST = BBOX
CLIP = Polygon([project(SOUTH, WEST), project(SOUTH, EAST),
                project(NORTH, EAST), project(NORTH, WEST)])


def load_osm():
    local = ROOT / "map.osm"
    if local.is_file():
        print(f"Reading {local.name}")
        return ET.parse(local).getroot()

    bounds = "(" + ",".join(map(str, BBOX)) + ")"
    query = (f'[out:xml][timeout:65];(way[highway]{bounds};nwr[building]{bounds};'
             f'nwr[landuse~"^({LAND})$"]{bounds};nwr[natural~"^({NATURAL})$"]{bounds};'
             f'nwr[leisure~"^({LEISURE})$"]{bounds};);(._;>>;);out body;')
    params = urlencode({"data": query})
    urls = [
        f"https://overpass-api.de/api/interpreter?{params}",
        f"https://overpass.kumi.systems/api/interpreter?{params}",
        f"https://api.openstreetmap.org/api/0.6/map?bbox={WEST},{SOUTH},{EAST},{NORTH}",
    ]
    for url in urls:
        host = url.split("/")[2]
        try:
            request = Request(url, headers={"User-Agent": "IrbidGazeboWorld/1.0 (OSM extract)"})
            with urlopen(request, timeout=80) as response:
                data = response.read()
            root = ET.fromstring(data)
            if root.tag != "osm" or root.find("remark") is not None or root.find("way") is None:
                raise ValueError("Response did not contain a complete OSM extract")
            local.write_bytes(data)
            print(f"Downloaded map.osm from {host}")
            return root
        except (OSError, URLError, ET.ParseError, ValueError) as error:
            print(f"{host}: {error}")
    raise SystemExit("Unable to download the Irbid extract. Supply a local map.osm and rerun.")


def tags(element):
    return {tag.attrib["k"]: tag.attrib["v"] for tag in element.findall("tag")}


def parts(geometry, kind):
    if not geometry.is_empty:
        if geometry.geom_type == kind:
            yield geometry
        elif hasattr(geometry, "geoms"):
            for child in geometry.geoms:
                yield from parts(child, kind)


def is_green(properties):
    return (properties.get("landuse") in LAND.split("|")
            or properties.get("natural") in {"wood", "scrub"}
            or properties.get("leisure") in LEISURE.split("|"))


def is_building(properties):
    return properties.get("building", "no") not in {"no", "demolished", "ruins"}


def read_features(root, projection=project):
    if root.tag != "osm":
        raise ValueError("map.osm must contain an <osm> root element")
    nodes = {node.attrib["id"]: projection(float(node.attrib["lat"]), float(node.attrib["lon"]))
             for node in root.findall("node")}
    ways = {}
    for way in root.findall("way"):
        refs = [nd.attrib["ref"] for nd in way.findall("nd")]
        if len(refs) >= 2 and all(ref in nodes for ref in refs):
            ways[way.attrib["id"]] = (LineString([nodes[ref] for ref in refs]), tags(way))

    buildings, greens, roads, trees = [], [], [], []
    consumed = set()
    for relation in root.findall("relation"):
        properties = tags(relation)
        if properties.get("type") != "multipolygon":
            continue
        members = [(member.get("ref"), member.get("role", ""))
                   for member in relation.findall("member") if member.get("type") == "way"]
        if not members or any(ref not in ways for ref, _ in members):
            continue
        if not (is_building(properties) or is_green(properties)):
            outer_tags = [ways[ref][1] for ref, role in members
                          if role != "inner" and (is_building(ways[ref][1]) or is_green(ways[ref][1]))]
            if not outer_tags:
                continue
            properties = outer_tags[0] | properties
        outer = list(polygonize([ways[ref][0] for ref, role in members if role != "inner"]))
        inner = list(polygonize([ways[ref][0] for ref, role in members if role == "inner"]))
        if outer:
            area = unary_union(outer).difference(unary_union(inner))
            target = buildings if is_building(properties) else greens
            target.append(("r" + relation.attrib["id"], area, properties))
            consumed.update(ref for ref, _ in members)

    for ref, (line, properties) in ways.items():
        if "highway" in properties:
            roads.append((line, properties))
        if ref not in consumed and line.is_closed and len(line.coords) >= 4:
            if is_building(properties) or is_green(properties):
                target = buildings if is_building(properties) else greens
                target.append(("w" + ref, shapely.make_valid(Polygon(line)), properties))

    for node in root.findall("node"):
        if any(tag.get("k") == "natural" and tag.get("v") == "tree" for tag in node.findall("tag")):
            trees.append(Point(nodes[node.attrib["id"]]))
    return buildings, greens, roads, trees


class Mesh:
    def __init__(self):
        self.vertices = {}
        self.normals = {}
        self.faces = []

    def face(self, *points):
        a, b, c = [tuple(round(value, 4) for value in point) for point in points]
        ux, uy, uz = (end - start for start, end in zip(a, b))
        vx, vy, vz = (end - start for start, end in zip(a, c))
        normal = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        length = math.hypot(*normal)
        if length < 1e-10:
            return
        normal = tuple(round(value / length, 5) + 0.0 for value in normal)
        normal_id = self.normals.setdefault(normal, len(self.normals) + 1)
        ids = tuple(self.vertices.setdefault(point, len(self.vertices) + 1) for point in (a, b, c))
        self.faces.append((ids, normal_id))

    def surface(self, polygon, z, reverse=False):
        for triangle in shapely.constrained_delaunay_triangles(polygon).geoms:
            points = [(x, y, z) for x, y in orient(triangle).exterior.coords[:-1]]
            self.face(*(points[::-1] if reverse else points))

    def walls(self, polygon, bottom, top):
        polygon = orient(polygon)
        for ring in (polygon.exterior, *polygon.interiors):
            for a, b in zip(ring.coords, list(ring.coords)[1:]):
                self.face((*a, bottom), (*b, bottom), (*b, top))
                self.face((*a, bottom), (*b, top), (*a, top))

    def save(self, path, uv=None, facade=False):
        with path.open("w", encoding="utf-8", newline="\n") as output:
            output.write(f"# {ATTRIBUTION}\no {path.stem}\ns off\n")
            for vertex in self.vertices:
                output.write("v " + " ".join(f"{value:.4f}" for value in vertex) + "\n")
            if facade:
                # A corner shared by two walls needs independent UV coordinates.
                vertices = list(self.vertices)
                normals = list(self.normals)
                for face, normal_id in self.faces:
                    nx, ny, _ = normals[normal_id-1]
                    for index in face:
                        x,y,z = vertices[index-1]
                        output.write(f"vt {(-ny*x+nx*y)/4:.6f} {z/3.2:.6f}\n")
            elif uv:
                for x, y, _ in self.vertices:
                    u, v = uv(x, y)
                    output.write(f"vt {u:.9f} {v:.9f}\n")
            for normal in self.normals:
                output.write("vn " + " ".join(f"{value:.5f}" for value in normal) + "\n")
            for i, (face, normal_id) in enumerate(self.faces):
                indices = range(3*i+1, 3*i+4) if facade else face if uv else ("", "", "")
                output.write("f " + " ".join(f"{v}/{t}/{normal_id}" for v,t in zip(face,indices)) + "\n")


def rng_for(key):
    return random.Random(int.from_bytes(hashlib.blake2b(str(key).encode(), digest_size=8).digest()))


def meters(value):
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(m|ft|')?\s*", value or "")
    if not match:
        return 0.0
    return float(match[1]) * (0.3048 if match[2] in {"ft", "'"} else 1.0)


def road_class(highway):
    highway = highway.removesuffix("_link")
    if highway in {"motorway", "trunk", "primary"}:
        return "avenue"
    if highway in {"secondary", "tertiary", "unclassified", "residential", "living_street"}:
        return "street"
    if highway in {"footway", "path", "pedestrian", "cycleway", "steps", "bridleway"}:
        return "path"
    if highway in {"service", "track", "road"}:
        return "lane"
    return None


def make_roads(roads, meshes, buildings):
    surfaces = defaultdict(list)
    paint = []
    count = 0
    for line, properties in roads:
        kind = road_class(properties["highway"])
        if (not kind or properties.get("tunnel", "no") != "no"
                or properties.get("area") == "yes"
                or properties.get("construction") == "yes"):
            continue
        default_width, _, _ = ROAD_STYLES[kind]
        if properties["highway"].removesuffix("_link") == "secondary":
            default_width = 9.0
        lanes = meters(properties.get("lanes"))
        width = meters(properties.get("width")) or (lanes * 3.15 if lanes else default_width)
        width = min(40, max(1.2, width))
        clipped = line.intersection(CLIP)
        count += sum(len(segment.coords) - 1 for segment in parts(clipped, "LineString"))
        ribbon = line.buffer(width / 2, quad_segs=3).intersection(CLIP)
        if not ribbon.is_empty:
            surfaces[kind].append(ribbon)
        if kind == "avenue" and properties.get("oneway") not in {"yes", "1", "-1"}:
            for segment in parts(clipped, "LineString"):
                for distance in range(4, int(segment.length) - 5, 12):
                    a, b = segment.interpolate(distance), segment.interpolate(distance + 3)
                    if a.distance(b) > 2.4:
                        paint.append(LineString([a, b]).buffer(0.065, cap_style="flat"))

    occupied = buildings
    markings = unary_union(paint)
    for kind, (_, z, _) in ROAD_STYLES.items():
        area = unary_union(surfaces[kind]).difference(occupied)
        z = 0.04
        for polygon in parts(area, "Polygon"):
            meshes["road_collision"].surface(polygon, z)
        if kind == "avenue":
            for polygon in parts(markings.intersection(area), "Polygon"):
                meshes["markings"].surface(polygon, z)
        paving = area.difference(markings) if kind == "avenue" else area
        for polygon in parts(paving, "Polygon"):
            meshes[kind].surface(polygon, z)
        occupied = occupied.union(area)
    streets = occupied.difference(buildings)
    walks = streets.buffer(1.45, quad_segs=2).intersection(CLIP).difference(occupied)
    for polygon in parts(walks, "Polygon"):
        meshes["sidewalk"].surface(polygon, 0.15)
        meshes["curb"].walls(polygon, 0.04, 0.15)
        meshes["road_collision"].surface(polygon, 0.15)
        meshes["road_collision"].walls(polygon, 0, 0.15)
    paved = streets.union(walks)
    for polygon in parts(paved, "Polygon"):
        meshes["curb"].walls(polygon, 0, 0.04)
    return paved, count


def facade_windows(mesh, polygon, height):
    """Batch inset-colour glazing on the exterior of long facades."""
    ring = orient(polygon).exterior.coords
    floors = min(10, round(height / 3.2))
    if floors < 2:
        return
    for a, b in zip(ring, list(ring)[1:]):
        length = math.dist(a, b)
        bays = int(length / 4.6)
        if not bays:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        for index in range(bays):
            middle = (index + 0.5) * length / bays
            x = a[0] + ux * middle + uy * 0.035
            y = a[1] + uy * middle - ux * 0.035
            left = x - ux * 0.86, y - uy * 0.86
            right = x + ux * 0.86, y + uy * 0.86
            for floor in range(floors):
                sill = (floor + 0.31) * height / floors
                top = (floor + 0.74) * height / floors
                mesh.face((*left, sill), (*right, sill), (*right, top))
                mesh.face((*left, sill), (*right, top), (*left, top))


def make_buildings(buildings, meshes, green_context):
    count = 0
    footprints = []
    for key, geometry, properties in buildings:
        randomizer = rng_for(key)
        category = properties.get("building")
        for polygon in parts(geometry.intersection(CLIP), "Polygon"):
            polygon = polygon.simplify(0.18, preserve_topology=True)
            if polygon.area < 4:
                continue
            center = polygon.representative_point()
            if category in {"commercial", "retail", "office", "industrial", "warehouse"} or "shop" in properties:
                style = "commercial"
            elif category in {"school", "university", "college", "hospital", "mosque", "public", "civic"} or green_context.covers(center):
                style = "institutional"
            else:
                style = "residential"
            levels = meters(properties.get("building:levels"))
            tagged_height = meters(properties.get("height"))
            height = tagged_height or (levels * 3.1 if levels else randomizer.choice([6.2, 9.3, 12.4, 15.5, 18.6, 24.0]))
            if not tagged_height and not levels and category in {"garage", "garages", "shed", "hut", "roof"}:
                height = 3.2
            bottom = 0
            tone = randomizer.randrange(3)
            facade_windows(meshes["windows"], polygon, height)
            meshes[f"{style}_{tone}"].walls(polygon, bottom, height)
            meshes[f"roof_{tone}"].surface(polygon, height)
            collision = meshes["building_collision"]
            collision.walls(polygon, bottom, height)
            collision.surface(polygon, height)
            collision.surface(polygon, bottom, reverse=True)
            footprints.append(polygon)
            count += 1
    return unary_union(footprints), count


def tree(meshes, x, y, randomizer):
    height = randomizer.uniform(3.3, 7.2)
    radius = height * randomizer.uniform(0.21, 0.34)
    sides = 7
    ring = [(math.cos(i * math.tau / sides), math.sin(i * math.tau / sides))
            for i in range(sides)]
    trunk = Polygon([(x + u * height * 0.026, y + v * height * 0.026) for u, v in ring])
    meshes["trunks"].walls(trunk, 0, height * 0.6)
    lower = [(x + u * radius, y + v * radius, height * 0.55) for u, v in ring]
    upper = [(x + u * radius * 0.58, y + v * radius * 0.58, height * 0.87) for u, v in ring]
    mesh = meshes[f"canopy_{randomizer.randrange(3)}"]
    for i in range(sides):
        j = (i + 1) % sides
        mesh.face((x, y, height * 0.31), lower[j], lower[i])
        mesh.face(lower[i], lower[j], upper[j])
        mesh.face(lower[i], upper[j], upper[i])
        mesh.face(upper[i], upper[j], (x, y, height))


def make_greenery(greens, mapped_trees, obstacles, meshes):
    occupied = Polygon()
    tree_clearance = obstacles.buffer(0.8)
    shapely.prepare(tree_clearance)
    bins = defaultdict(list)
    tree_count = 0
    patch_count = 0

    def plant(point, randomizer, clearance):
        nonlocal tree_count
        if tree_clearance.covers(point):
            return
        x, y = point.coords[0]
        i, j = math.floor(x / 8), math.floor(y / 8)
        if any((x - a)**2 + (y - b)**2 < clearance**2
               for u in range(i - 1, i + 2) for v in range(j - 1, j + 2)
               for a, b in bins.get((u, v), ())):
            return
        tree(meshes, x, y, randomizer)
        bins[i, j].append((x, y))
        tree_count += 1

    for point in mapped_trees:
        if CLIP.covers(point):
            plant(point, rng_for(point.wkb_hex), 1)

    for key, geometry, properties in greens:
        area = geometry.intersection(CLIP).difference(obstacles).difference(occupied)
        dense = properties.get("natural") == "wood" or properties.get("landuse") == "forest"
        style = "wood" if dense else "grass"
        randomizer = rng_for(key)
        for polygon in parts(area, "Polygon"):
            if polygon.area < 5:
                continue
            patch_count += 1
            meshes[style].surface(polygon, 0)
            # The terrain plane already provides collision at grade.
            planting_area = polygon.buffer(-1.4)
            if planting_area.is_empty:
                continue
            x0, y0, x1, y1 = planting_area.bounds
            target = min(180, int(polygon.area / (90 if dense else 420)))
            shapely.prepare(planting_area)
            for _ in range(target * 4):
                if not target:
                    break
                point = Point(randomizer.uniform(x0, x1), randomizer.uniform(y0, y1))
                if planting_area.covers(point):
                    previous = tree_count
                    plant(point, randomizer, 4.5 if dense else 7)
                    target -= tree_count - previous
        occupied = occupied.union(area)
    return patch_count, tree_count, occupied


def element(parent, tag, value=None, **attributes):
    node = ET.SubElement(parent, tag, attributes)
    if value is not None:
        node.text = str(value)
    return node


def material(visual, color, roughness=0.88):
    mat = element(visual, "material")
    element(mat, "ambient", color)
    element(mat, "diffuse", color)
    # Low diffuse bounce approximation for the unlit sides of city blocks.
    fill = [float(channel) * 0.12 for channel in color.split()[:3]]
    element(mat, "emissive", " ".join(f"{value:.4f}" for value in fill) + " 1")
    element(mat, "specular", "0.02 0.02 0.02 1")
    metal = element(element(mat, "pbr"), "metal")
    element(metal, "metalness", 0)
    element(metal, "roughness", roughness)


def static_link(world, name):
    model = element(world, "model", name=name)
    element(model, "static", "true")
    return element(model, "link", name="body")


def make_world(meshes, output_dir=ROOT, terrain_uv=None, finishes_by_mesh=None):
    sdf = ET.Element("sdf", version="1.8")
    sdf.append(ET.Comment(f" {ATTRIBUTION} "))
    world = element(sdf, "world", name="irbid_city")
    physics = element(world, "physics", name="default", type="ode")
    element(physics, "max_step_size", 0.004)
    element(physics, "real_time_factor", 1)
    for library, system in (("physics", "Physics"), ("user-commands", "UserCommands"),
                            ("scene-broadcaster", "SceneBroadcaster")):
        element(world, "plugin", name=f"gz::sim::systems::{system}",
                filename=f"gz-sim-{library}-system")
    scene = element(world, "scene")
    element(scene, "ambient", "0.65 0.71 0.80 1")
    element(scene, "background", "0.49 0.69 0.89 1")
    element(scene, "shadows", "true")
    element(scene, "grid", "false")
    coords = element(world, "spherical_coordinates")
    element(coords, "surface_model", "EARTH_WGS84")
    element(coords, "world_frame_orientation", "ENU")
    element(coords, "latitude_deg", CENTER[0])
    element(coords, "longitude_deg", CENTER[1])
    element(coords, "elevation", 0)
    element(coords, "heading_deg", 0)
    sun = element(world, "light", name="sun", type="directional")
    element(sun, "pose", "0 0 500 0 0 0")
    element(sun, "cast_shadows", "true")
    element(sun, "diffuse", "1 0.94 0.83 1")
    element(sun, "specular", "0.22 0.22 0.20 1")
    element(sun, "direction", "0.47 0.39 -0.79")

    ground = static_link(world, "terrain")
    base = element(ground, "collision", name="ground")
    plane = element(element(base, "geometry"), "plane")
    element(plane, "normal", "0 0 1")
    element(plane, "size", "2600 1800")

    links = {name: static_link(world, name) for name in ("roads", "buildings", "greenery")}
    colors = {
        "apron":"0.39 0.34 0.29 1",
        "door":"0.11 0.24 0.31 1", "teal":"0.06 0.36 0.37 1",
        "brick":"0.64 0.21 0.12 1", "ochre":"0.82 0.55 0.2 1",
        "red": "0.9 0.03 0.02 1", "amber": "0.95 0.54 0.04 1", "green": "0.03 0.65 0.16 1",
        "soil": "0.52 0.45 0.35 1",
        "pitch": "0.46 0.69 0.45 1",
        "windows": "0.12 0.20 0.26 1",
        "sidewalk": "0.66 0.68 0.69 1",
        "curb": "0.95 0.90 0.79 1",
        **{name: style[2] for name, style in ROAD_STYLES.items()},
        "markings": "0.73 0.68 0.54 1",
        "wood": "0.23 0.36 0.13 1", "grass": "0.36 0.51 0.20 1",
        "trunks": "0.30 0.22 0.15 1",
    }
    palettes = {
        "residential": ("0.85 0.76 0.62", "0.94 0.90 0.81", "0.72 0.57 0.43"),
        "institutional": ("0.74 0.73 0.64", "0.83 0.79 0.68", "0.68 0.66 0.57"),
        "commercial": ("0.51 0.62 0.65", "0.88 0.83 0.71", "0.69 0.55 0.46"),
        "roof": ("0.74 0.66 0.55", "0.87 0.84 0.76", "0.53 0.54 0.55"),
        "canopy": ("0.26 0.37 0.19", "0.35 0.43 0.23", "0.28 0.34 0.19"),
    }
    for name, palette in palettes.items():
        colors.update({f"{name}_{i}": f"{color} 1" for i, color in enumerate(palette)})

    mesh_dir = output_dir / "irbid_meshes"
    colors.update({"metal": "0.28 0.30 0.31 1", "lamp": "0.96 0.93 0.79 1",
                   "trim": "0.83 0.77 0.67 1", "housing": "0.055 0.062 0.07 1",
                   "solar": "0.10 0.18 0.27 1", "shrub": "0.34 0.46 0.17 1"})
    mesh_dir.mkdir(exist_ok=True)
    for name, mesh in sorted(meshes.items()):
        if not mesh.faces:
            continue
        collision = name.endswith("_collision")
        if name in ROAD_STYLES or name in {"markings", "road_collision", "sidewalk", "curb"}:
            group = "roads"
        elif name.split("_")[0] in {"institutional", "commercial", "residential", "building", "roof", "windows"}:
            group = "buildings"
        else:
            group = "greenery"
        path = mesh_dir / f"{name}.obj"
        finish = (finishes_by_mesh or {}).get(name)
        uv = terrain_uv if name in {"soil", "grass", "wood"} else None
        if finish:
            texture, span = finish
            uv = lambda x,y: (x/span, y/span)
        mesh.save(path, uv, facade=bool(finish and span == 0))
        item = element(ground if name == "soil" else links[group], "collision" if collision else "visual", name=name)
        geometry = element(element(item, "geometry"), "mesh")
        element(geometry, "uri", f"irbid_meshes/{path.name}")
        element(geometry, "scale", "1 1 1")
        if not collision:
            finishes = {"windows": 0.29, "roof": 0.76, "canopy": 0.92, "commercial": 0.63,
                        "curb": 0.81, "sidewalk": 0.86, "grass": 0.97, "markings": 0.68}
            roughness = 0.95 if name in ROAD_STYLES else finishes.get(name.split("_")[0], 0.88)
            material(item, colors[name], roughness)
            if finish:
                element(item.find("material/pbr/metal"), "albedo_map", texture)

    gui = element(world, "gui", fullscreen="0")
    view = element(gui, "plugin", filename="MinimalScene", name="3D View")
    config = element(view, "gz-gui")
    element(config, "title", "3D View")
    element(config, "property", "false", key="showTitleBar", type="bool")
    element(config, "property", "docked", key="state", type="string")
    element(view, "engine", "ogre2")
    element(view, "scene", "scene")
    element(view, "ambient_light", "0.65 0.71 0.80")
    element(view, "background_color", "0.49 0.69 0.89")
    clip = element(view, "camera_clip")
    element(clip, "near", 0.3)
    element(clip, "far", 5000)
    element(view, "horizontal_fov", 68)
    # Look north toward the ENU origin, keeping the wider east-west extent horizontal.
    altitude, south_offset = 260, 260
    pitch = math.atan2(altitude, south_offset)
    element(view, "camera_pose", f"0 {-south_offset} {altitude} 0 {pitch:.8f} {math.pi / 2:.8f}")
    element(view, "view_controller", "orbit")
    for library, title in (("GzSceneManager", "Scene Manager"), ("InteractiveViewControl", "Interactive View Control"),
                           ("CameraTracking", "Camera Pose Control")):
        plugin = element(gui, "plugin", filename=library, name=title)
        config = element(plugin, "gz-gui")
        element(config, "property", "floating", key="state", type="string")
        element(config, "property", "false", key="showTitleBar", type="bool")
        element(config, "property", "false", key="resizable", type="bool")
        element(config, "property", 5, key="width", type="double")
        element(config, "property", 5, key="height", type="double")
    return sdf


def main():
    buildings, greens, roads, trees = read_features(load_osm())
    meshes = defaultdict(Mesh)
    context = unary_union([geometry for _, geometry, _ in greens]).buffer(20)
    footprint_area, building_count = make_buildings(buildings, meshes, context)
    street_area, segments = make_roads(roads, meshes, footprint_area)
    if not segments or not building_count:
        raise SystemExit("The OSM extract has no usable roads or buildings in the requested bounds.")
    obstacles = street_area.union(footprint_area)
    patch_count, tree_count, grass = make_greenery(greens, trees, obstacles, meshes)
    terrain = shapely.box(-1300, -900, 1300, 900).difference(obstacles.union(grass))
    for polygon in parts(terrain, "Polygon"):
        meshes["soil"].surface(polygon, 0)
    sdf = make_world(meshes)
    ET.indent(sdf, space="  ")
    output = ROOT / "irbid_city.sdf"
    temp = output.with_suffix(".sdf.tmp")
    with temp.open("wb") as stream:
        stream.write(b'<?xml version="1.0" ?>\n')
        ET.ElementTree(sdf).write(stream, encoding="utf-8")
        stream.write(b"\n")
    parsed = ET.parse(temp)
    uris = [ROOT / node.text for node in parsed.findall(".//mesh/uri")]
    for node, path in zip(parsed.findall(".//mesh"), uris):
        if not path.is_file() or not path.stat().st_size:
            raise FileNotFoundError(path)
        if node.findtext("scale") != "1 1 1":
            raise ValueError(f"Invalid scale for {path}")
        mesh = meshes[path.stem]
        if any(abs(math.hypot(*normal) - 1) > 0.00002 for normal in mesh.normals):
            raise ValueError(f"Invalid face normal in {path}")
        if any(not all(map(math.isfinite, point)) or point[2] < 0 for point in mesh.vertices):
            raise ValueError(f"Invalid vertex in {path}")
    print(f"Validated {sum(len(mesh.faces) for mesh in meshes.values()):,} triangles")
    temp.replace(output)
    cameras = len(parsed.findall(".//sensor[@type='camera']"))
    models = len(parsed.findall("./world/model"))
    mesh_bytes = sum(path.stat().st_size for path in set(uris))
    print(f"XML validated: {output.name} ({output.stat().st_size:,} bytes)")
    print(f"Buildings: {building_count:,} | Road segments: {segments:,} | "
          f"Trees: {tree_count:,} | Green patches: {patch_count:,} | Cameras: {cameras}")
    print(f"Static models: {models} | Meshes: {len(uris)} ({mesh_bytes:,} bytes)")
    print(ATTRIBUTION)


if __name__ == "__main__":
    main()

