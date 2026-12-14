"""Windows Harmonic traffic controller. Run alongside the boxed world server."""
import argparse
import bisect
import random
from collections import Counter, defaultdict
from gz.msgs10.entity_factory_v_pb2 import EntityFactory_V
import json
import math
from pathlib import Path
import time
import xml.etree.ElementTree as ET

from gz.transport13 import Node
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.clock_pb2 import Clock
from gz.msgs10.entity_pb2 import Entity
from gz.msgs10.entity_factory_pb2 import EntityFactory
from gz.msgs10.pose_pb2 import Pose
from gz.msgs10.pose_v_pb2 import Pose_V

WORLD = "/world/irbid_box/"
ROOT = Path(__file__).resolve().parent


def actor(name, color, kind):
    """Kinematic street actor. Separation is managed by the route controller."""
    sdf = ET.Element("sdf",version="1.8")
    model = ET.SubElement(sdf,"model",name=name)
    ET.SubElement(model,"static").text = "true"
    link = ET.SubElement(model,"link",name="body")
    def part(label, xyz, size, paint):
        visual = ET.SubElement(link,"visual",name=label)
        ET.SubElement(visual,"pose").text = xyz+" 0 0 0"
        geom = ET.SubElement(visual,"geometry")
        if label.startswith("tire"):
            diameter,width,_ = map(float,size.split())
            visual.find("pose").text = xyz+" 1.5707963 0 0"
            wheel = ET.SubElement(geom,"cylinder")
            ET.SubElement(wheel,"radius").text = str(diameter/2)
            ET.SubElement(wheel,"length").text = str(width)
        elif label in ("head","helmet"):
            ET.SubElement(ET.SubElement(geom,"sphere"),"radius").text = ".15"
        else:
            ET.SubElement(ET.SubElement(geom,"box"),"size").text = size
        mat = ET.SubElement(visual,"material")
        for tag in ("ambient","diffuse"):
            ET.SubElement(mat,tag).text = paint+" 1"
    dark = "0.045 0.05 0.07"
    glass = "0.08 0.15 0.20"
    if kind=="pedestrian":
        part("coat","0 0 1.05",".29 .46 .69",color)
        part("head","0 0 1.55",".24 .24 .30",".60 .38 .26")
        for side in (-1,1):
            part(f"leg{side}",f"{side*.07} {side*.11} .36",".16 .17 .72",dark)
    else:
        if kind=="bus":
            part("body","0 0 .87","9.4 2.25 1.24",color)
            part("windows","0 0 2.01","9.34 2.21 1.04",glass)
            part("roof","0 0 2.66","9.4 2.25 .26",color)
            axle,r,w = 3.15,.44,1.04
        elif kind=="motorcycle":
            part("tank","0 0 .66","1.45 .48 .5",color)
            part("rider","-.1 0 1.18",".4 .5 .7",dark)
            part("helmet",".02 0 1.61",".32 .32 .31",color)
            axle,r,w = .68,.3,0
        else:
            part("body","0 0 .61","4.1 1.75 .72",color)
            part("glass","-.18 0 1.18","2.35 1.55 .48",glass)
            part("roof","-.18 0 1.46","2.22 1.53 .09",color)
            axle,r,w = 1.32,.3,.82
        for i,x in enumerate((-axle,axle)):
            for j,y in enumerate((-w,w) if w else (0,)):
                part(f"tire{i}{j}",f"{x} {y} {r}",f"{2*r} .21 {2*r}",dark)
    return ET.tostring(sdf,encoding="unicode")


class Vehicle:
    def __init__(self, index, path, kind):
        self.name = f"irbid_{kind}_{index}"
        self.kind = kind
        self.radius = {"bus":4.9,"car":2.3,"motorcycle":1.1,"pedestrian":.32}[kind]
        self.phase = index*2.39996
        self.factor = 1+.13*math.sin(self.phase)
        self.brake = {"pedestrian":1.7,"bus":2.1,"car":3.4,"motorcycle":3.8}[kind]
        self.accel = {"pedestrian":1.35,"bus":1.15,"car":2.05,"motorcycle":2.8}[kind]
        self.lean = self.gait = self.pause = 0.
        self.path = path
        self.s = [0.]
        for a,b in zip(path,path[1:]):
            self.s.append(self.s[-1]+math.dist(a[:2],b[:2]))
        self.distance = self.speed = 0.
        self.active = False
        self.direction = 1
        self.waiting = 0.0
        self.xml = actor(self.name,("0.8 0.8 0.76","0.15 0.28 0.46","0.48 0.12 0.08")[index%3],kind)

    def at(self, distance):
        i = min(len(self.path)-2,bisect.bisect_right(self.s,distance)-1)
        a,b = self.path[i:i+2]
        f = min(1,(distance-self.s[i])/max(1e-6,self.s[i+1]-self.s[i]))
        return [a[k]+f*(b[k]-a[k]) for k in range(3)]+[a[3]]

    def pose(self):
        p = self.at(self.distance)
        a,b = self.at(max(0,self.distance-1.5)),self.at(self.distance+1.5)
        if self.direction<0:
            a,b = b,a
        yaw = math.atan2(b[1]-a[1],b[0]-a[0])/2
        pitch = -math.atan2(b[2]-a[2],math.dist(a[:2],b[:2]))/2
        msg = Pose(name=self.name)
        msg.position.x,msg.position.y,msg.position.z = p[:3]
        if self.kind=="pedestrian":
            stride = min(1,self.speed)*math.sin(self.gait)
            msg.position.z += .027*abs(stride)
            yaw += .035*stride
            pitch = 0.
        q = msg.orientation
        q.x,q.y = -math.sin(yaw)*math.sin(pitch), math.cos(yaw)*math.sin(pitch)
        q.z,q.w = math.sin(yaw)*math.cos(pitch), math.cos(yaw)*math.cos(pitch)
        if self.lean:
            a,b = math.cos(self.lean/2),math.sin(self.lean/2)
            q.x,q.y,q.z,q.w = q.x*a+q.w*b,q.y*a+q.z*b,q.z*a-q.y*b,q.w*a-q.x*b
        return msg

    def advance(self, dt, others):
        walking = self.kind=="pedestrian"
        if self.pause>0:
            self.pause -= dt
            return
        target = self.at(self.distance)[3]*self.factor
        if walking:
            remaining = self.s[-1]-self.distance if self.direction>0 else self.distance
            target = min(target,math.sqrt(2*self.brake*max(.02,remaining)))
            self.gait += self.speed*dt*math.tau/1.42
        else:
            # Estimate path curvature at the upcoming turn and limit lateral acceleration.
            a,b,c = (self.at(self.distance+d) for d in (0,5,10))
            u = math.atan2(b[1]-a[1],b[0]-a[0])
            v = math.atan2(c[1]-b[1],c[0]-b[0])
            curve = math.remainder(v-u,math.tau)/5
            target = min(target,b[3],math.sqrt((1.45 if self.kind=="bus" else 2.35)/max(.001,abs(curve))))
            if self.kind=="motorcycle":
                desired = max(-.39,min(.39,-math.atan(self.speed**2*curve/9.81)))
                self.lean += (desired-self.lean)*min(1,dt*5)
            if others:
                for k in range(2,33,2):
                    xy = self.at(self.distance+k)[:2]
                    if any(math.dist(xy,p)<self.radius+r+.45 for p,r in others):
                        gap = max(0,k-2)
                        target = min(target,math.sqrt(2*self.brake*gap),gap/1.25)
                        break
        self.speed += max(-self.brake*dt,min(self.accel*dt,target-self.speed))
        candidate = self.distance+self.direction*self.speed*dt
        if candidate>=self.s[-1] or candidate<0:
            if walking:
                self.direction *= -1
                self.pause = .45+.25*math.sin(self.phase)
                self.speed = 0
                return
            candidate = 0
        xy = self.at(candidate)[:2]
        if all(math.dist(xy,p)>self.radius+r+.2 for p,r in others):
            self.distance = candidate
        else:
            self.speed = 0


COUNTS = {"bus":20,"car":100,"motorcycle":30,"pedestrian":400}


def populate(routes,walks):
    rng = random.Random(872)
    rng.shuffle(walks)
    fleet = []
    used = set()
    occupied = []
    for kind,count in COUNTS.items():
        for i in range(count):
            for attempt in range(500):
                path = walks[(i+attempt)%len(walks)] if kind=="pedestrian" else rng.choice(routes)
                if kind=="pedestrian" and id(path) in used:
                    continue
                v = Vehicle(i,path,kind)
                v.distance = rng.uniform(.06,.94)*v.s[-1]
                xy = v.at(v.distance)[:2]
                if all(math.dist(xy,p)>v.radius+r+3 for p,r in occupied):
                    occupied.append((xy,v.radius))
                    used.add(id(path))
                    fleet.append(v)
                    break
            else:
                raise RuntimeError("Cannot space fleet")
    return fleet


def step(fleet,dt,obstacles=()):
    # Reinsert immediately to reserve new positions within this frame.
    roads, sidewalks = defaultdict(dict), defaultdict(dict)
    def cell(p):
        return math.floor(p[0]/38),math.floor(p[1]/38)
    for i,xy in enumerate(obstacles):
        roads[cell(xy)][i] = xy,1.85
    for v in fleet:
        grid = sidewalks if v.kind=='pedestrian' else roads
        p = v.at(v.distance)[:2]
        grid[cell(p)][v] = p,v.radius
    for v in fleet:
        grid = sidewalks if v.kind=='pedestrian' else roads
        i,j = cell(v.at(v.distance))
        del grid[i,j][v]
        near = [item for a in range(i-1,i+2) for b in range(j-1,j+2)
                for item in grid.get((a,b),{}).values()]
        previous = v.distance
        v.advance(dt,near)
        v.waiting = v.waiting+dt if abs(v.distance-previous)<.01*dt else 0.
        # Walkers turn around. Recycle gridlocked vehicles at a clear portal.
        if v.waiting>1 and v.kind=="pedestrian":
            v.direction *= -1
            v.waiting = 0.
        elif v.waiting>30 and v.kind!="pedestrian" and not any(math.dist(v.at(v.distance)[:2],p)<40 for p in obstacles):
            # If the entrance itself queues, search downstream for a clear gap.
            for offset in range(0,int(v.s[-1])-25,20):
                entry = v.at(offset)[:2]
                if math.dist(entry,v.at(v.distance)[:2])<15:
                    continue
                a,b = cell(entry)
                nearby = [item for x in range(a-1,a+2) for y in range(b-1,b+2)
                          for item in roads.get((x,y),{}).values()]
                if all(math.dist(v.at(offset+d)[:2],q)>v.radius+r+2
                       for q,r in nearby for d in (0,6,12,18)):
                    v.distance = float(offset)
                    v.speed = v.waiting = 0.
                    break
        p = v.at(v.distance)[:2]
        grid[cell(p)][v] = p,v.radius


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds",type=float,default=0,help="Simulation seconds, zero runs until shutdown")
    parser.add_argument("--check",action="store_true")
    args = parser.parse_args()
    routes = json.loads((ROOT/"boxed_irbid"/"routes.json").read_text())
    fleet = populate(routes,json.loads((ROOT/"boxed_irbid"/"walks.json").read_text()))
    print(Counter(v.kind for v in fleet))
    if args.check:
        initial = [v.distance for v in fleet]
        for v in fleet:
            ET.fromstring(v.xml)
        for _ in range(200):
            step(fleet,.05)
        print("Moved",Counter(v.kind for i,v in enumerate(fleet) if v.distance!=initial[i]))
        return
    node = Node()
    clock = None
    def tick(msg):
        nonlocal clock
        clock = msg.sim.sec+msg.sim.nsec*1e-9
    node.subscribe(Clock,WORLD+"clock",tick)

    def send(service, request):
        ok, response = node.request(WORLD+service,request,type(request),Boolean,5000)
        if not ok or not response.data:
            raise RuntimeError(f"Gazebo service {service} failed")

    def remove(v):
        send("remove",Entity(name=v.name,type=Entity.MODEL))
        v.active = False

    deadline = time.monotonic()+45
    while clock is None:
        if time.monotonic()>deadline:
            raise TimeoutError("Start the boxed world server first")
        time.sleep(0.1)
    obstacles = []
    sampled = -1
    def staged(msg):
        nonlocal sampled,obstacles
        if clock-sampled<.16:
            return
        sampled = clock
        obstacles = [(p.position.x,p.position.y) for p in msg.pose
                     if p.name.startswith(("Z1_","Z2_","Z3_")) and p.name.endswith(("_blue","_green"))]
    node.subscribe(Pose_V,WORLD+"pose/info",staged)
    start = last = clock
    updates = spawned = 0
    try:
        for i in range(0,len(fleet),25):
            group = fleet[i:i+25]
            send("create_multiple",EntityFactory_V(data=[EntityFactory(sdf=v.xml,pose=v.pose()) for v in group]))
            for v in group:
                v.active = True
            spawned += len(group)
        print("Created",spawned)
        start = last = clock
        while not args.seconds or clock-start<args.seconds:
            time.sleep(.012)
            now = clock
            if now-last<.032:
                continue
            dt = min(0.15,now-last)
            last = now
            step(fleet,dt,obstacles)
            poses = Pose_V(pose=[v.pose() for v in fleet])
            if poses.pose:
                send("set_pose_vector",poses)
                updates += 1
    finally:
        print('Removing traffic')
        for v in fleet:
            if v.active:
                remove(v)
        print("spawned",spawned,"pose batches",updates,"max progress (m)",max(v.distance for v in fleet))


if __name__=="__main__":
    main()
