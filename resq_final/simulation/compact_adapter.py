"""Portable Gazebo Harmonic adapter, backed by Gazebo Transport CLI services."""
import json,subprocess,re,time
import scenario
from make_world import ZONES
from stages import model_xml

def service(name,typ,req):
    p=subprocess.run(['gz','service','-s','/world/resq_city/'+name,'--reqtype','gz.msgs.'+typ,'--reptype','gz.msgs.Boolean','--timeout','3000','--req',req],capture_output=True,text=True,timeout=6)
    if p.returncode or not re.search(r'data:\s*true',p.stdout,re.I):raise RuntimeError(name+' failed: '+p.stdout[:250]+' '+p.stderr[:250])
class Compact:
    def zone_x(self,z):return ZONES[z]
    def move(self,*a):return scenario.move(*a)
    def spawn(self,name,zone,color,kind):
        xml=model_xml(name,kind,color,ZONES[zone],0,-15)
        service('create','EntityFactory','sdf: '+json.dumps(xml))
    def remove(self,name,missing_ok=False):
        try:service('remove','Entity','name: '+json.dumps(name)+' type: MODEL')
        except RuntimeError:
            if not missing_ok:raise
    def scene(self,zone,event):
        if event=='reset':
            scenario.reset(zone);return 'Scene reset'
        scenario.run(zone,event);return 'Gazebo scenario staged; camera agent will analyze independently'
