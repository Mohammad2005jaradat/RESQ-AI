"""Real local HTTP/SQLite; proxy image files; mock acknowledgements, NOT a live Gazebo test."""
import os,sys,tempfile,subprocess,time,json,sqlite3
from pathlib import Path
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'agent_phase2/tests'))
from agent_phase2.transport import call
from check_camera import clip

def main():
    checks=[]
    def ok(name,condition):assert condition,name;checks.append(name);print('PASS',name,flush=True)
    def fails(fn):
        try:fn();return False
        except ValueError:return True
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'incoming';folder.mkdir();env={**os.environ,'RESQ_MODE':'compact','RESQ_RUNTIME':tmp,'RESQ_PORT':'19065','RESQ_TOOL_PORT':'19066','RESQ_IRBID_VISION':'0'};children=[]
        try:
            for mod,port,args in [('agent_phase2.tools_service',19066,['19066']),('agent_phase2.final_app',19065,[])]:
                children.append(subprocess.Popen([sys.executable,'-m',mod,*args],cwd=ROOT,env=env))
                for _ in range(100):
                    try:urlopen(f'http://127.0.0.1:{port}/health',timeout=.3).close();break
                    except OSError:time.sleep(.1)
                else:raise RuntimeError('Server did not start')
            a=lambda action,p={}:call(19065,action,p);t=lambda action,p={}:call(19066,action,p)
            def observe(kind,z='Z1'):return a('observe',{'zone':z,'clip':clip(folder,kind).name,'captured_at':time.time()})
            def ref(i):return {'id':i['id'],'revision':i['revision'],'confirm':True}
            def next_job():
                for _ in range(35):
                    j=a('sim_poll',{'profile':'test'})['job']
                    if j:return j
                    time.sleep(.15)
                raise AssertionError('No job ready')
            def ack(j,yes=True):a('sim_ack',{'id':j['id'],'ok':yes,'detail':'test controller only'})
            def operation(i):return next((o for o in a('state')['simulation']['operations'] if o['incident']==i['id']),None)
            ok('Live mode rejects synthetic label injection',fails(lambda:a('new',{'zone':'Z1','kind':'fire'})))
            ok('Scenario blocked when controller disconnected',fails(lambda:a('scene',{'zone':'Z1','event':'collision'})))
            a('sim_poll',{'profile':'test'});ok('Scene selection requires a fresh camera',fails(lambda:a('scene',{'zone':'Z1','event':'collision'})));observe('normal');a('scene',{'zone':'Z1','event':'escalation'});j=next_job();ok('Website enqueues scene only; no agent incident generated',j['payload']['event']=='collision' and not a('state')['incidents']);ack(j)
            i=observe('collision');ok('Pixel evidence creates P2 + medical/traffic/tow',i['priority']=='P2' and set(i['services'])=={'medical','traffic','tow'})
            ok('No response before approval',fails(lambda:a('begin_response',ref(i))) and not t('inboxes')['messages'])
            old=i;i=a('edit_services',{**ref(i),'services':['medical','traffic','tow','rescue'],'reason':'Human added rescue support'});ok('Human adds department and real route candidate; new revision',i['revision']==old['revision']+1 and set(i['services'])=={'medical','traffic','tow','rescue'} and any(u['service']=='rescue' for u in i['plan']))
            ok('Old approval fails after human edit',fails(lambda:a('approve',ref(old))))
            i=a('approve',ref(i));ok('Edited department plan delivered after approval',i['status']=='dispatched' and len(t('inboxes')['messages'])==4)
            ok('No automatic response when hold selected',a('sim_poll',{'profile':'test'})['job'] is None)
            a('scene',{'zone':'Z1','event':'add-fire'});ack(next_job());old=i;i=observe('collision-fire');ok('Fire evidence escalates same ID and requires fresh approval',i['id']==old['id'] and i['priority']=='P1' and i['status']=='pending' and 'fire' in i['services'])
            ok('Stale P2 approval cannot authorize new fire response',fails(lambda:a('approve',ref(old))) and fails(lambda:a('begin_response',ref(i))))
            i=a('edit_services',{**ref(i),'services':['medical','traffic','tow','fire'],'reason':'Remove rescue for test of missing department'});i=a('approve',ref(i));ok('Human removal accepted but incomplete hazard response blocked',fails(lambda:a('begin_response',ref(i))))
            i=a('edit_services',{**ref(i),'services':['medical','traffic','tow','fire','rescue'],'reason':'Restore rescue before simulation'});i=a('approve',{**ref(i),'start_response':True});ok('Approval starts response lifecycle',i['status']=='dispatched' and operation(i)['state']=='running')
            ok('Cannot close incident before simulated work completes',fails(lambda:a('close',ref(i))))
            ordered=[]
            for stage in ['arrive','secure','suppress','rescue','tow','depart']:
                observe('collision-fire' if stage in ('arrive','secure','suppress') else 'collision' if stage in ('rescue','tow') else 'normal')
                j=next_job();ok('Expected stage '+stage,j['action']==stage and j['revision']==i['revision']);ordered.append(j['action']);ack(j)
            for _ in range(20):
                if operation(i)['state']=='ready_to_close':break
                time.sleep(.15)
            ok('Stage acknowledgements advance to ready-to-close, not auto-close',operation(i)['state']=='ready_to_close' and a('state')['incidents'][0]['status']=='dispatched')
            ok('Completed department status persisted',all(m['state']=='completed' for m in t('inboxes')['messages'] if m['revision']==i['revision']))
            i=a('close',ref(i));ok('Human closure releases units',i['status']=='closed' and not any(u['incident']==i['id'] for u in a('state')['units']))
            ok('Actual website and department page served',b'Human decision' in urlopen('http://127.0.0.1:19065/').read() and b'Department receiving console' in urlopen('http://127.0.0.1:19065/departments').read())
            # Failure handling; use second zone, new fire
            z=observe('fire','Z2');a('sim_poll',{'profile':'test'});z=a('approve',{**ref(z),'start_response':True});j=next_job();ack(j,False)
            for _ in range(20):
                if operation(z)['state']=='failed':break
                time.sleep(.15)
            ok('Failed simulator acknowledgement halts response and blocks closure',operation(z)['state']=='failed' and fails(lambda:a('close',ref(z))) and a('sim_poll',{'profile':'test'})['job'] is None)
        finally:
            for child in reversed(children):
                if child.poll() is None:child.terminate();child.wait(timeout=5)
    return {'passed':len(checks),'checks':checks,'scope':'Local HTTP/SQLite and generated proxy frames; test controller acknowledgements, not Gazebo'}
if __name__=='__main__':print(json.dumps(main(),indent=2))
