"""Camera ingestion integration test with independent 2D proxy frames.
This exercises the Gazebo-profile detector and real HTTP/SQLite; not Gazebo itself.
"""
import os,sys,subprocess,tempfile,time,uuid,json
from pathlib import Path
import cv2,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from agent_phase2.transport import call
from urllib.request import urlopen

def clip(folder,kind):
    path=folder/(uuid.uuid4().hex+'.webm');out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'VP80'),8,(640,360))
    assert out.isOpened()
    for t in range(16):
        f=np.full((360,640,3),45,np.uint8)
        if kind=='overturned':cv2.rectangle(f,(200,120),(224,208),(240,55,15),-1)
        else:cv2.rectangle(f,(215,140),(298,176),(240,55,15),-1)
        x,y=(302,140) if kind in ('collision','collision-fire') else (375,210)
        cv2.rectangle(f,(x,y),(x+83,y+36),(15,190,15),-1)
        if kind in ('fire','collision-fire'):cv2.circle(f,(300,158) if kind=='collision-fire' else (310,250),15,(10,120,245),-1)
        if kind=='steam':cv2.circle(f,(310,250),20,(160,160,160),-1)
        out.write(f)
    out.release();return path

def main():
    checks=[]
    def ok(name,x):assert x,name;checks.append(name);print('PASS',name)
    def fails(fn):
        try:fn();return False
        except ValueError:return True
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'incoming';f.mkdir();env={**os.environ,'RESQ_RUNTIME':t,'RESQ_PORT':'18865','RESQ_TOOL_PORT':'18866'}
        ps=[]
        try:
            for mod,port,args in [('agent_phase2.tools_service',18866,['18866']),('agent_phase2.app',18865,[])]:
                ps.append(subprocess.Popen([sys.executable,'-m',mod,*args],env=env))
                for _ in range(100):
                    try:urlopen(f'http://127.0.0.1:{port}/health',timeout=.3).close();break
                    except OSError:time.sleep(.1)
                else:raise RuntimeError('Server failed to start')
            a=lambda action,p={}:call(18865,action,p);tool=lambda action,p={}:call(18866,action,p)
            def observe(kind,zone='Z1'):
                path=clip(f,kind);return a('observe',{'zone':zone,'clip':path.name})
            ref=lambda i:{'id':i['id'],'revision':i['revision'],'confirm':True}
            ok('Normal observation does not create incident',observe('normal')['priority']=='NONE' and not a('state')['incidents'])
            i=observe('collision');ok('Camera collision creates P2',i['priority']=='P2' and set(i['services'])=={'medical','traffic','tow'} and i['source']=='gazebo')
            ok('Repeat evidence does not create new revision',observe('collision')['status']=='unchanged')
            ok('No department messages before human approval',not tool('inboxes')['messages'] and fails(lambda:tool('dispatch',ref(i))))
            i=a('approve',ref(i));ok('Approved camera plan reaches independent inbox',len(tool('inboxes')['messages'])==3)
            before=i;i=observe('collision-fire');ok('New fire triggers P1 on same incident',i['id']==before['id'] and i['revision']==before['revision']+1 and i['priority']=='P1' and set(i['services'])=={'medical','traffic','fire','rescue','tow'})
            ok('Fresh approval necessary; stale approval rejected',len(tool('inboxes')['messages'])==3 and fails(lambda:a('approve',ref(before))))
            i=a('approve',ref(i));ok('Approved escalation reaches five departments',len(tool('inboxes')['messages'])==8)
            unit=next(u for u in i['plan'] if u['service']=='fire');a('unit',{'unit':unit['id'],'state':'unavailable'});i=next(x for x in a('state')['incidents'] if x['id']==i['id']);ok('Camera resource replan retains source and clip',i['source']=='gazebo' and i['status']=='pending' and unit['id'] not in [x['id'] for x in i['plan']]);a('reject',ref(i))
            ok('Rejection does not dispatch',len(tool('inboxes')['messages'])==8)
            a('close',ref(i));ok('Persistent hazard after closure does not reopen',observe('collision-fire')['status']=='observed');observe('normal')
            f2=observe('fire','Z2');ok('Independent shop fire requests fire, rescue, medical',f2['priority']=='P1' and set(f2['services'])=={'fire','rescue','medical'})
            steam=observe('steam','Z3');ok('Steam requires review without dispatch',steam['priority']=='P3' and steam['status']=='review' and fails(lambda:a('approve',ref(steam))))
            a('close',ref(steam));observe('normal','Z3');r=observe('overturned','Z3');ok('Rollover cue produces P1 rescue plan',r['priority']=='P1' and set(r['services'])=={'medical','traffic','rescue','tow'})
            ok('Multiple zones prioritized P1',a('state')['incidents'][0]['priority']=='P1')
            ok('Department web console served',b'Department receiving console' in urlopen('http://127.0.0.1:18866/departments').read())
            ok('Invalid camera file path rejected',fails(lambda:a('observe',{'zone':'Z1','clip':'../x.webm'})))
        finally:
            for p in reversed(ps):p.terminate();p.wait(timeout=5)
    return {'passed':len(checks),'checks':checks,'scope':'2D proxy images through Gazebo-profile detector; ROS 2/Gazebo not run'}
if __name__=='__main__':
    report=main();print(json.dumps(report,indent=2));
    if '--report' in sys.argv:Path('docs/camera_test_results.json').write_text(json.dumps(report,indent=2)+'\n')
