"""Wrapper for your teammate's original Gazebo worker. Does not modify its files.
Uses original Irbid.move/send/frame mapping and original scenario choreography.
"""
import json,sys,os
from pathlib import Path
REPO=Path(__file__).resolve().parents[2];sys.path.insert(0,str(REPO))
from stages import perform,model_xml
import irbid_agent,irbid_worker
from resq_assets import ZONES
from irbid_traffic import Entity,EntityFactory

class IrbidAdapter:
    def __init__(self,app):self.app=app
    def zone_x(self,z):return ZONES[z]
    def move(self,*a):return self.app.move(*a)
    def spawn(self,name,zone,color,kind):
        u,v,h,*_=self.app.frames[zone]
        self.app.send('create',EntityFactory(sdf=model_xml(name,kind,color,u,v,h-15)))
    def remove(self,name,missing_ok=False):
        if missing_ok and name not in self.app.state()['xyz']:return
        self.app.send('remove',Entity(name=name,type=Entity.MODEL))

old_run=irbid_agent.Irbid.run;old_state=irbid_agent.Irbid.state

def run(self,event,zone='Z1'):
    if not event.startswith('resq-final:'):return old_run(self,event,zone)
    job=json.loads(event[len('resq-final:'):]);result={'id':job['id'],'ok':False,'detail':''}
    try:
        if zone!=job['zone']:raise ValueError('Zone mismatch')
        if job['action']=='scene':
            old_run(self,job['payload']['event'],zone);detail='Original Irbid scenario staged; camera agent will analyze independently'
        else:detail=perform(IrbidAdapter(self),zone,job['action'],job['payload']['services'],job['payload']['flags'])
        result.update(ok=True,detail=detail)
    except Exception as e:result['detail']=str(e)
    self._resq_final_ack=result

def state(self):
    value=old_state(self);value['final_ack']=getattr(self,'_resq_final_ack',None);return value

irbid_agent.Irbid.run=run;irbid_agent.Irbid.state=state
if __name__=='__main__':irbid_worker.main()
