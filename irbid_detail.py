"""Deterministic local materials, architecture and roadside detail for the box."""
from collections import Counter, defaultdict
import math
import random

import numpy as np
from PIL import Image
import shapely as sh
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points

from build_irbid_world import ROAD_STYLES, parts, rng_for, tags


def textures(folder):
    """Generate repeating surface samples in metres. Satellite UVs stay independent."""
    rng = np.random.default_rng(157)
    y,x = np.indices((1024,1024))
    grain = rng.normal(0,1,x.shape)
    def write(name, rgb, detail):
        pixels = np.array(rgb) + detail[:,:,None]
        Image.fromarray(np.clip(pixels,0,255).astype('uint8')).save(folder/(name+".png"))

    write("asphalt",(221,224,228),grain*12 + 5*np.sin(y*math.pi/32))
    write("pavers",(237,234,228),grain*5-43*((x%64<2)|(y%64<2)))
    write("concrete",(235,231,224),grain*6-16*((x%256<2)|(y%256<2)))
    write("lawn",(187,228,132),grain*22+9*np.sin((x+y)*math.pi/64))
    x,y = x//2,y//2
    row = y//32
    joints = (y%32<2)|((x+row*64)%128<2)
    write("limestone",(247,242,232),grain*4-28*joints)
    finishes = {k:("asphalt.png",4) for k in ROAD_STYLES}
    finishes.update(sidewalk=("pavers.png",4),grass=("lawn.png",6),pitch=("lawn.png",5))
    for i in range(3):
        finishes[f"roof_{i}"] = ("concrete.png",8)
        for style in ("residential","institutional","commercial"):
            finishes[f"{style}_{i}"] = ("limestone.png",0)
    return finishes


def solid(mesh, shape, bottom, top):
    mesh.walls(shape,bottom,top)
    mesh.surface(shape,top)
    mesh.surface(shape,bottom,reverse=True)


def rectangle(x,y,angle,length,width):
    c,s = math.cos(angle),math.sin(angle)
    return sh.Polygon([(x+a*length*c-b*width*s,y+a*length*s+b*width*c)
                       for a,b in ((-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5))])


def frontage(a,b,terrain,meshes,shop,shade):
    """Build one street-facing entrance and modular glazed shop bays."""
    length = math.dist(a,b)
    dx,dy = (b[0]-a[0])/length,(b[1]-a[1])/length
    angle = math.atan2(dy,dx)
    bays = min(10,max(1,int(length/4))) if shop else 1
    width = min(5.4,length/bays-.25) if shop else 1.65
    for i in range(bays):
        distance = (i+.5)*length/bays
        x,y = a[0]+dx*distance,a[1]+dy*distance
        if not terrain.clip.contains(sh.Point(x,y).buffer(width/2+1)):
            continue
        z = terrain.z(x,y)
        def panel(name,along,out,w,depth,low,high):
            rect = rectangle(x+dx*along+dy*out,y+dy*along-dx*out,angle,w,depth)
            solid(meshes[name],rect,z+low,z+high)
        panel("door",0,.05,width,.1,.08,2.54)
        panel("trim",0,.13,width+.12,.28,2.54,2.69)
        panel("trim",0,.15,width+.08,.3,-.08,.08)
        panel("metal",0,.115,.06,.04,.08,2.54)
        panel("metal",.13,.16,.04,.08,.95,1.33)
        if shop:
            for sign in (-1,1):
                panel("trim",sign*width*.31,.12,.085,.06,.08,2.54)
            panel(shade,0,.37,width+.14,.76,2.7,2.83)
            panel(shade,0,.72,width+.14,.07,2.48,2.7)
            panel("trim",0,.13,width,.14,2.85,3.15)


def architecture(poly, roof, height, style, randomizer, meshes, terrain, compact=False, streets=None):
    """Facade recesses represented by framed glazing, plus bounded roof details."""
    if height<3.2 or poly.area<35:
        return
    floors = max(1,min(16,round(height/3.1)))
    floor_h = height/floors
    ring = orient(poly).exterior.coords
    candidates = []
    for a,b in zip(ring,list(ring)[1:]):
        length = math.dist(a,b)
        if length<3.6:
            continue
        middle = sh.LineString([a,b]).interpolate(.5,normalized=True)
        street = streets.geometries[streets.nearest(middle)]
        target = nearest_points(middle,street)[1]
        facing = ((target.x-middle.x)*(b[1]-a[1])-(target.y-middle.y)*(b[0]-a[0]))/length
        if facing>1:
            candidates.append((middle.distance(target)-min(18,length)*.18,a,b))
    entrance = min(candidates)[1:] if candidates else None
    shop = style=="commercial"
    if entrance:
        frontage(*entrance,terrain,meshes,shop,randomizer.choice(("teal","brick","ochre")))
    for a,b in zip(ring,list(ring)[1:]):
        length = math.dist(a,b)
        bays = int(length/(5.5 if compact else 3.6 if style=="commercial" else 4.4))
        if not bays:
            continue
        dx,dy = (b[0]-a[0])/length,(b[1]-a[1])/length
        for bay in range(bays):
            distance = (bay+.5)*length/bays
            x,y = a[0]+distance*dx,a[1]+distance*dy
            if abs(x)>terrain.w/2-1.6 or abs(y)>terrain.h/2-1.6:
                continue
            for floor in range(floors):
                if entrance==(a,b) and floor==floors-1 and (shop or abs(distance-length/2)<2):
                    continue
                sill = roof-(floor+.7)*floor_h
                for material,half,margin,depth in (("trim",1.02,.09,.032),("windows",.93,0,.055)):
                    if compact and material=="trim":
                        continue
                    if style=="commercial":
                        half += .45
                    left = x-half*dx+depth*dy,y-half*dy-depth*dx
                    right = x+half*dx+depth*dy,y+half*dy-depth*dx
                    low,high = sill-margin,sill+.43*floor_h+margin
                    meshes[material].face((*left,low),(*right,low),(*right,high))
                    meshes[material].face((*left,low),(*right,high),(*left,high))
                if not compact and floor==0:
                    ledge = rectangle(x+dy*.1,y-dx*.1,math.atan2(dy,dx),2.18,.22)
                    solid(meshes["trim"],ledge,sill-.17,sill-.095)
    # A continuous parapet follows the footprint, including courtyards.
    if compact and poly.area<160:
        return
    for edge in parts(poly.difference(poly.buffer(-.21,join_style="mitre")),"Polygon"):
        meshes["trim"].walls(edge,roof,roof+.38)
        meshes["trim"].surface(edge,roof+.38)
    interior = poly.buffer(-1.0)
    if interior.is_empty:
        return
    x,y = interior.representative_point().coords[0]
    tank = sh.Point(x,y).buffer(.65,quad_segs=3)
    if interior.covers(tank):
        solid(meshes["trim"],tank,roof,roof+1.3)
    panel = rectangle(x+2.3,y,0,2.5,1.65)
    if randomizer.random()<.48 and interior.covers(panel):
        solid(meshes["solar"],panel,roof,roof+.22)


def crown(mesh,x,y,z,r,h,rng):
    rings = []
    for dz,width in ((.15,.66),(.48,1),(.80,.76)):
        points = []
        for i in range(7):
            angle = math.tau*i/7
            size = width*r*rng.uniform(.82,1)
            points.append((x+math.cos(angle)*size,y+math.sin(angle)*size,z+dz*h))
        rings.append(points)
    for i in range(7):
        j = (i+1)%7
        mesh.face((x,y,z),rings[0][j],rings[0][i])
        for low,high in zip(rings,rings[1:]):
            mesh.face(low[i],low[j],high[j])
            mesh.face(low[i],high[j],high[i])
        mesh.face(rings[-1][i],rings[-1][j],(x,y,z+h))


def streetscape(osm,terrain,layers,graph,buildings,meshes):
    """Allocate collision-free sites on mapped green areas and street verges."""
    counts = Counter()
    rng = random.Random(687)
    cells = defaultdict(list)
    road = sh.union_all([layers[k] for k in (*ROAD_STYLES,"markings")])
    walks = layers["sidewalk"]
    green = layers["grass"]
    available = terrain.clip.difference(sh.union_all([road,walks,buildings,layers["pitch"]]))
    sh.prepare(available)
    sh.prepare(green)
    sh.prepare(walks)
    poles = walks.buffer(-.27,quad_segs=2)
    sh.prepare(poles)
    edges = sh.STRtree([p for p in parts(poles,"Polygon")])
    def reserve(x,y,r):
        i,j = math.floor(x/8),math.floor(y/8)
        for a in range(i-1,i+2):
            for b in range(j-1,j+2):
                if any(math.hypot(x-u,y-v)<r+s for u,v,s in cells.get((a,b),())):
                    return False
        cells[i,j].append((x,y,r))
        return True

    def plant(point,kind):
        x,y = point.coords[0]
        r = rng.uniform(.45,.95) if kind=="shrub" else rng.uniform(1.45,3.25)
        disk = point.buffer(r+.15,quad_segs=5)
        if not available.covers(disk) or not reserve(x,y,r):
            return
        z = terrain.z(x,y)
        if kind=="shrub":
            crown(meshes["shrub"],x,y,z-.08,r,r*1.25,rng)
        else:
            height = r*rng.uniform(2.25,3.1)
            trunk = point.buffer(r*.068,quad_segs=2)
            meshes["trunks"].walls(trunk,z-.12,z+.57*height)
            crown(meshes[f"canopy_{rng.randrange(3)}"],x,y,z+.28*height,r,.72*height,rng)
        counts[kind]+=1

    def pole(point,kind,anchor=None):
        if not len(edges.geometries):
            return
        origin = point if anchor is None else anchor
        site = nearest_points(origin,edges.geometries[edges.nearest(origin)])[1]
        if site.distance(origin)>18:
            return
        x,y = site.coords[0]
        if not terrain.clip.contains(site.buffer(1.9)) or not reserve(x,y,1.4):
            return
        angle = math.atan2(point.y-y,point.x-x)
        c,s = math.cos(angle),math.sin(angle)
        z = terrain.z(x,y)+.12
        top = z+(7.8 if kind=="lamp" else 4.2)
        meshes["metal"].walls(site.buffer(.095,quad_segs=2),z-.14,top)
        def fixture(material,offset,length,width,h,thickness):
            shape = rectangle(x+c*offset,y+s*offset,angle,length,width)
            solid(meshes[material],shape,h,h+thickness)
        if kind=="radar":
            fixture("trim",0,.49,.56,top-.91,.94)
            fixture("housing",.25,.04,.42,top-.72,.55)
            fixture("solar",.29,.07,.25,top-.54,.21)
            fixture("amber",.26,.04,.44,top-.87,.08)
        elif kind=="lamp":
            fixture("metal",.65,1.4,.11,top-.12,.12)
            fixture("lamp",1.4,.71,.31,top-.23,.12)
        else:
            fixture("housing",.14,.32,.47,top-1.12,1.16)
            for i,color in enumerate(("red","amber","green")):
                lens = meshes[color]
                center = x+c*.31,y+s*.31,top-.18-i*.355
                for j in range(10):
                    def rim(k):
                        a = k*math.tau/10
                        return (center[0]-.135*s*math.cos(a),center[1]+.135*c*math.cos(a),
                                center[2]+.135*math.sin(a))
                    lens.face(center,rim(j),rim(j+1))
            fixture("metal",.19,.56,.10,top+.05,.1)
            fixture("lamp",.44,.5,.22,top+.15,.21)
            fixture("housing",.71,.06,.14,top+.17,.16)
            counts["camera_props"]+=1
        counts[kind]+=1
        return site,angle

    # The oblique screenshot is registered to four crosswalks and the island
    # on a north-up 8 px/m view centred on ENU (-1135,-315).
    # Fields: reference pixel, curb pixel, road-facing target pixel.
    marks = [
        ((406,101),(666,186),(718,265)),
        ((1013,111),(1203,194),(1300,260)),
        ((612,340),(856,487),(778,454)),
        ((518,519),(809,633),(715,593)),
        ((849,458),(1019,592),(965,515)),
    ]
    def local(px,py):
        return sh.Point(-1135+(px-800)/8,-315+(510-py)/8)
    placed = []
    for pixel,curb,target in marks:
        anchor = local(*curb)
        result = pole(local(*target),"reference_signal",anchor)
        if not result:
            raise ValueError(f"Blocked marked pole {pixel}")
        site,angle = result
        if site.distance(anchor)>3 or road.distance(site)<.11 or buildings.distance(site)<.11:
            raise ValueError(f"Invalid reference clearance {pixel} {site} {site.distance(anchor)}")
        placed.append(dict(pixel=pixel,x=site.x,y=site.y,lat=terrain.lat+site.y/terrain.my,
                           lon=terrain.lon+site.x/terrain.mx,yaw=angle,
                           curb_snap_m=site.distance(anchor),lane_clearance_m=road.distance(site)-.095))

    crossings = []
    for node in osm.findall("node"):
        info = tags(node)
        point = sh.Point(terrain.project(float(node.get("lat")),float(node.get("lon"))))
        if not terrain.clip.contains(point):
            continue
        if info.get("natural")=="tree":
            plant(point,"mapped_tree")
        if info.get("crossing")=="traffic_signals":
            pole(point,"mapped_crossing")
        if info.get("highway")=="crossing" and info.get("crossing")!="unmarked":
            crossings.append(point)
    junctions = defaultdict(set)
    major = []
    for line,info,width,one in graph:
        if info.get("junction")=="roundabout":
            continue
        for a,b in zip(line.coords,list(line.coords)[1:]):
            junctions[a].add(b)
            junctions[b].add(a)
        if info["highway"] in ("primary","secondary","trunk","tertiary"):
            major.append((line,width))
    radars = []
    for fx,fy in [(-.36,.25),(0,.3),(.35,.25),(-.38,-.19),(-.08,-.22),(.26,-.28),(.08,0)]:
        goal = sh.Point(fx*terrain.w,fy*terrain.h)
        for line,info,width,one in sorted(graph,key=lambda item:item[0].distance(goal)):
            if line.length<65 or info["highway"] not in ("primary","secondary","trunk","tertiary"):
                continue
            d = min(line.length-25,max(25,line.project(goal)))
            anchor = line.interpolate(d)
            if any(anchor.distance(sh.Point(r["x"],r["y"]))<210 for r in radars):
                continue
            sign = -1 if one=="-1" else 1
            a,b = line.interpolate(d-sign),line.interpolate(d+sign)
            angle = math.atan2(b.y-a.y,b.x-a.x)
            side = sh.Point(anchor.x+math.sin(angle)*(width/2+.65),anchor.y-math.cos(angle)*(width/2+.65))
            result = pole(line.interpolate(d-20*sign),"radar",side)
            if result:
                site,yaw = result
                radars.append(dict(x=site.x,y=site.y,yaw=yaw,clearance=road.distance(site)-.095))
                break
    assert len(radars)==7
    bars = []
    used = []
    for line,width in major:
        for p in line.coords:
            if len(junctions[p])<3:
                continue
            center = sh.Point(p)
            if any(center.distance(q)<32 for q in used):
                continue

            at = line.project(center)
            direction = 1 if at<line.length/2 else -1
            dist = at+direction*max(10,width)
            if not 2<dist<line.length-2:
                continue
            crossing = line.interpolate(dist)
            if pole(crossing,"inferred_signal"):
                used.append(center)
            if all(crossing.distance(other)>12 for other in crossings):
                crossings.append(crossing)
        for d in range(14,int(line.length),40):
            pole(line.interpolate(d),"lamp")
        for d in range(6,int(line.length),13):
            a,b = line.interpolate(d-1),line.interpolate(d+1)
            theta = math.atan2(b.y-a.y,b.x-a.x)
            point = line.interpolate(d)
            for side in (-1,1):
                offset = side*(width/2+4.9)
                plant(sh.Point(point.x-offset*math.sin(theta),point.y+offset*math.cos(theta)),"street_tree")
    if major:
        index = sh.STRtree([line for line,_ in major])
        for p in crossings:
            line,width = major[index.nearest(p)]
            if line.distance(p)>6:
                continue
            d = line.project(p)
            a,b = line.interpolate(max(0,d-1)),line.interpolate(d+1)
            angle = math.atan2(b.y-a.y,b.x-a.x)
            center = line.interpolate(d)
            half = max(2,int((width/2-.35)/.8))
            for i in range(-half,half+1):
                offset = i*.8
                bars.append(rectangle(center.x-offset*math.sin(angle),center.y+offset*math.cos(angle),angle,3,.40))
            counts["crossings"]+=1
    paint = sh.union_all(bars).intersection(road)
    for k in ROAD_STYLES:
        layers[k] = layers[k].difference(paint)
    layers["markings"] = layers["markings"].union(paint)
    for poly in parts(green,"Polygon"):
        x0,y0,x1,y1 = poly.bounds
        sh.prepare(poly)
        for _ in range(int((x1-x0)*(y1-y0)/37)):
            point = sh.Point(rng.uniform(x0,x1),rng.uniform(y0,y1))
            if poly.contains(point):
                plant(point,"shrub" if rng.random()<.34 else "park_tree")
    print("Streetscape",dict(counts))
    return dict(counts,reference_sites=placed,radars=radars)

