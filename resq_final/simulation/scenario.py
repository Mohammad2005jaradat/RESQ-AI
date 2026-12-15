"""Scripted, repeatable Gazebo scenes. The agent never receives scenario names.
Cars approach and touch; this is staged kinematics, not a crash dynamics model.
"""
import argparse, subprocess, time, math, re
from make_world import ZONES

def move(name,x,y,z=.65,roll=0,pitch=0,yaw=0):
    # quaternion for roll around X followed by yaw around Z
    cr,sr=math.cos(roll/2),math.sin(roll/2); cp,sp=math.cos(pitch/2),math.sin(pitch/2); cy,sy=math.cos(yaw/2),math.sin(yaw/2)
    request=f'name: "{name}" position: {{x: {x} y: {y} z: {z}}} orientation: {{x: {sr*cp*cy-cr*sp*sy} y: {cr*sp*cy+sr*cp*sy} z: {cr*cp*sy-sr*sp*cy} w: {cr*cp*cy+sr*sp*sy}}}'
    result=subprocess.run(['gz','service','-s','/world/resq_city/set_pose','--reqtype','gz.msgs.Pose','--reptype','gz.msgs.Boolean','--timeout','2000','--req',request],capture_output=True,text=True,timeout=5)
    if result.returncode or not re.search(r'data:\s*true',result.stdout,re.I): raise RuntimeError(f'Gazebo pose update failed for {name}: {result.stdout} {result.stderr}')
def reset(zone):
    x=ZONES[zone]; move(zone+'_blue',x-1,-7);move(zone+'_green',x+1,7);move(zone+'_fire',x,0,-10);move(zone+'_smoke',x,0,-10)
def crash(zone):
    x=ZONES[zone]; move(zone+'_blue',x,-7);move(zone+'_green',x,7)
    for j in range(1,13):
        d=7-(7-1.6)*j/12;move(zone+'_blue',x,-d);move(zone+'_green',x,d);time.sleep(.12)
    print('Cars in contact. Camera agent should assess collision evidence.',flush=True)
def flames(zone,shop=False):
    x=ZONES[zone]+(4.3 if shop else .85); y=0;z=2.3 if shop else .75
    move(zone+'_fire',x,y,z);move(zone+'_smoke',x+.15,y+.85,z+1.2)
def run(zone,kind):
    x=ZONES[zone]
    if kind=='add-fire': flames(zone);return
    reset(zone);time.sleep(2)
    if kind=='reset':return
    if kind in ('collision','collision-fire','escalation'):
        crash(zone)
        if kind=='collision-fire':flames(zone)
        elif kind=='escalation':
            input('Approve the P2 incident in the dashboard, then press Enter to add fire: ');flames(zone)
    elif kind=='fire':flames(zone,shop=True)
    elif kind=='steam':move(zone+'_smoke',x+4.3,0,2.3)
    elif kind=='overturned':move(zone+'_blue',x,-.5,1.0,pitch=math.pi/2,yaw=math.pi/2);move(zone+'_green',x+1,7)
    elif kind=='normal':
        for j in range(21):
            d=-7+j*.7;move(zone+'_blue',x-1.15,d);move(zone+'_green',x+1.15,-d);time.sleep(.12)
        reset(zone)
    print('Scene ready. Watch the live camera and dashboard.',flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('kind',choices=['collision','collision-fire','escalation','add-fire','fire','steam','overturned','normal','reset','simultaneous']);p.add_argument('--zone',choices=ZONES,default='Z1');a=p.parse_args()
    if a.kind=='simultaneous':run('Z1','collision');run('Z2','fire')
    else:run(a.zone,a.kind)
