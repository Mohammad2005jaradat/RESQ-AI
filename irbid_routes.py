"""Directed OSM routes with right-hand offsets and roundabout speed limits."""
import math

import networkx as nx
import shapely as sh


def plan_routes(ways, terrain, pavement):
    network = nx.DiGraph()
    circles = set()
    portals = set()
    for line, info, width, one in ways:
        ring = info.get("junction") == "roundabout"
        points = list(line.coords)
        if one == "-1":
            points.reverse()
        for a,b in zip(points,points[1:]):
            if a == b:
                continue
            speed = 5.5 if ring else (11 if width>=9 else 8)
            attrs = dict(weight=math.dist(a,b)/speed, speed=speed,
                         offset=min(1.65,width/4) if one=="no" else 0)
            network.add_edge(a,b,**attrs)
            if one=="no":
                network.add_edge(b,a,**attrs)
            if ring:
                circles.add(a)
        for point in (points[0],points[-1]):
            if terrain.clip.boundary.distance(sh.Point(point)) < 0.01:
                portals.add(point)
    portals = sorted(portals)
    safe = pavement.buffer(-1.05)
    sh.prepare(safe)
    routes = []
    for entry in portals:
        paths = nx.single_source_dijkstra_path(network,entry,weight="weight")
        choices = [paths[p] for p in portals if p in paths and math.dist(entry,p)>800]
        choices.sort(key=lambda path: (len(circles.intersection(path)), math.dist(entry,path[-1])), reverse=True)
        for path in choices[:5]:
            samples = []
            for a,b in zip(path,path[1:]):
                edge = network[a][b]
                length = math.dist(a,b)
                dx,dy = (b[0]-a[0])/length,(b[1]-a[1])/length
                steps = max(1,math.ceil(length/3))
                for i in range(steps):
                    s = length*(i+0.5)/steps
                    x = a[0]+dx*s+dy*edge["offset"]
                    y = a[1]+dy*s-dx*edge["offset"]
                    samples.append((x,y,edge["speed"]))
            # Reject routes leaving pavement, including turns through islands.
            if len(samples)<10:
                continue
            smooth = []
            for a,b,c in zip(samples,samples[1:],samples[2:]):
                x,y = [(a[i]+2*b[i]+c[i])/4 for i in range(2)]
                if not terrain.clip.contains(sh.Point(x,y).buffer(5.8)):
                    continue
                smooth.append([round(x,3),round(y,3),round(terrain.z(x,y),3),min(a[2],b[2],c[2])])
            if len(smooth)>5 and safe.covers(sh.LineString([p[:2] for p in smooth])):
                routes.append(smooth)
                break

    if not routes:
        raise ValueError("No driveable boundary routes")
    return routes
