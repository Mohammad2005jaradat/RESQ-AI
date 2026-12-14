"""Local Irbid state and scenario API. Import from the project Pixi interpreter."""
import os
os.environ.setdefault("GZ_PARTITION","irbid_box")
os.environ.setdefault("GZ_IP","127.0.0.1")
import argparse
import time
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from RESQ_AI_ROS2.simulation import scenario as script
from resq_assets import car,hazard,ZONES,pose
from irbid_traffic import (Node,Boolean,EntityFactory,EntityFactory_V,Entity,
                           Pose,Pose_V,WORLD,ROOT,math,Clock)

EVENTS = script.EVENTS


from functools import lru_cache

@lru_cache(maxsize=1)
def frames():
    """Choose straight route samples near three distinct ENU targets."""
    routes = json.loads((ROOT/"boxed_irbid/routes.json").read_text())
    result = {}
    for zone,goal in zip(ZONES,[(0,0),(-1100,-300),(900,-450)]):
        cost = float("inf")
        for path in routes:
            for i in range(5,len(path)-5):
                x,y,z,_ = path[i]
                d = math.dist((x,y),goal)
                if d>=cost:
                    continue
                a,b = path[i-5],path[i+5]
                if math.dist(a[:2],b[:2])<23 or abs(math.dist(a[:2],(x,y))+math.dist((x,y),b[:2])-math.dist(a[:2],b[:2]))>.03:
                    continue
                cost = d
                result[zone] = (x,y,z,math.atan2(b[1]-a[1],b[0]-a[0])-math.pi/2,
                                (b[2]-a[2])/math.dist(a[:2],b[:2]))
    if len(result)!=3:
        raise ValueError("Cannot resolve scenario zones")
    return result


class Irbid:
    def __init__(self):
        self.node = Node()
        self.ready = threading.Event()
        self.poses = {}
        self.clock = 0.
        self.scenarios = {}
        self.frames = frames()
        self.node.subscribe(Pose_V,WORLD+"pose/info",self._poses)
        self.node.subscribe(Clock,WORLD+"clock",self._clock)

    def _poses(self,msg):
        self.poses = {p.name:[p.position.x,p.position.y,p.position.z]
                      for p in msg.pose if p.name.startswith(("irbid_","Z1_","Z2_","Z3_"))}
        self.ready.set()

    def _clock(self,m):
        self.clock = m.sim.sec+m.sim.nsec*1e-9

    def state(self):
        if not self.ready.wait(8):
            raise TimeoutError("Missing irbid_box pose stream")
        return dict(seconds=self.clock,xyz=self.poses,zones=self.frames,scenarios=self.scenarios.copy())

    def send(self,service,req):
        ok,r = self.node.request(WORLD+service,req,type(req),Boolean,3000)
        if not ok or not r.data:
            raise RuntimeError(service)

    def move(self,name,x,y,z=.65,roll=0,pitch=0,yaw=0):
        zone = name[:2]
        u,v,h,t,slope = self.frames[zone]
        x -= ZONES[zone]
        p = Pose(name=name)
        p.position.x = u+x*math.cos(t)-y*math.sin(t)
        p.position.y = v+x*math.sin(t)+y*math.cos(t)
        p.position.z = h+z+slope*y
        cr,sr = math.cos(roll/2),math.sin(roll/2)
        cp,sp = math.cos(pitch/2),math.sin(pitch/2)
        cy,sy = math.cos((t+yaw)/2),math.sin((t+yaw)/2)
        q = p.orientation
        q.x,q.y,q.z,q.w = sr*cp*cy-cr*sp*sy,cr*sp*cy+sr*cp*sy,cr*cp*sy-sr*sp*cy,cr*cp*cy+sr*sp*sy
        self.send("set_pose",p)

    def run(self,event,zone="Z1"):
        if event not in EVENTS or zone not in ZONES:
            raise ValueError((event,zone))
        if event=="add-fire" and self.scenarios.get(zone,{}).get("status")=="waiting_approval":
            from RESQ_AI_ROS2.resq.store import db
            with db() as c:
                approved = c.execute("""SELECT 1 FROM incidents i JOIN audit a ON i.id=a.incident
                    WHERE i.zone=? AND i.status='dispatched' AND a.event='human_approved'
                    AND json_extract(i.payload,'$.source')='gazebo'
                    AND json_extract(i.payload,'$.priority')='P2'
                    AND json_extract(a.detail,'$.revision')=i.revision
                    AND unixepoch(a.at)>=?""",(zone,self.scenarios[zone]["wall"])).fetchone()
            if not approved:
                raise ValueError("Approve this P2 incident in the local dashboard first")
        script.move = self.move
        jobs = [("Z1","collision"),("Z2","fire")] if event=="simultaneous" else [(zone,event)]
        existing = self.state()["xyz"]
        for key,kind in jobs:
            self.scenarios[key] = dict(event=kind,status="running",started=self.clock,wall=int(time.time()))
            loc = pose(*self.frames[key][:2],self.frames[key][2]-15)
            models = {key+"_blue":car(key+"_blue",loc,(.02,.19,.98)),
                      key+"_green":car(key+"_green",loc,(.02,.8,.06)),
                      key+"_fire":hazard(key+"_fire",loc),
                      key+"_smoke":hazard(key+"_smoke",loc,True)}
            if kind=="reset":
                for name in models:
                    if name in existing:
                        self.send("remove",Entity(name=name,type=Entity.MODEL))
                self.scenarios[key]["status"]="reset"
                return
            missing = [EntityFactory(sdf='<sdf version="1.8">'+xml+'</sdf>')
                       for name,xml in models.items() if name not in existing]
            if missing:
                self.send("create_multiple",EntityFactory_V(data=missing))
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(script.run,k,e) for k,e in jobs]
            for (key,kind),task in zip(jobs,tasks):
                self.scenarios[key]["status"]=task.result() or "active"


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("event",choices=("state","zones",*EVENTS))
    p.add_argument("--zone",choices=ZONES,default="Z1")
    args = p.parse_args()
    if args.event=="zones":
        print(json.dumps(frames()))
    elif args.event=="state":
        print(json.dumps(Irbid().state()))
    else:
        Irbid().run(args.event,args.zone)
