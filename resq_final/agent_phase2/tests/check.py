"""Integration checks with isolated real HTTP servers and SQLite. No live dispatch."""
import os, sys, subprocess, tempfile, time, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from agent_phase2.transport import call
from agent_phase2.vision import generate,detect
from agent_phase2.agent import assess
from urllib.request import urlopen

def main():
    results=[]
    def check(name,condition):
        if not condition: raise AssertionError(name)
        results.append(name);print('PASS',name,flush=True)
    def fail(fn):
        try: fn()
        except ValueError: return True
        return False
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,'RESQ_RUNTIME':tmp,'RESQ_PORT':'18765','RESQ_TOOL_PORT':'18766'}
        p=subprocess.Popen([sys.executable,'-m','agent_phase2.tools_service','18766'],env=env);q=None
        try:
            for _ in range(100):
                try: urlopen('http://127.0.0.1:18766',timeout=.3).close();break
                except OSError:time.sleep(.1)
            q=subprocess.Popen([sys.executable,'-m','agent_phase2.app'],env=env)
            for _ in range(100):
                try: urlopen('http://127.0.0.1:18765/health',timeout=.3).close();break
                except OSError:time.sleep(.1)
            a=lambda x,y={}:call(18765,x,y)
            t=lambda x,y:call(18766,x,y)
            i=a('new',{'kind':'collision','zone':'Z1','seed':42}); ref=lambda i:{'id':i['id'],'revision':i['revision'],'confirm':True}
            check('Collision P2, medical + traffic + towing',i['priority']=='P2' and set(i['services'])=={'medical','traffic','tow'})
            check('No delivery before human approval',len(a('state')['messages'])==0)
            check('Direct tool bypass rejected',fail(lambda:t('dispatch',ref(i))))
            old=i; i=a('edit',{**ref(i),'units':[u['id'] for u in i['plan']]})
            check('Edit creates new revision; stale approval rejected',i['revision']==2 and fail(lambda:a('approve',ref(old))))
            i=a('approve',ref(i));check('Approved requests persisted',i['status']=='dispatched' and len(a('state')['messages'])==3)
            check('Duplicate dispatch prevented',fail(lambda:a('approve',ref(i))))
            m=a('state')['messages'][0];a('ack',{'message':m['id']});check('Acknowledgement persisted',any(x['state']=='acknowledged' for x in a('state')['messages']))
            i=a('reassess',{'id':i['id'],'kind':'escalation'});check('P1 escalation with same incident and fresh approval',i['priority']=='P1' and i['status']=='pending' and len(i['plan'])==5 and len(a('state')['messages'])==3)
            i=a('approve',ref(i));check('Escalation sends five linked requests',len(a('state')['messages'])==8)
            u=next(x for x in i['plan'] if x['service']=='fire');a('unit',{'unit':u['id'],'state':'unavailable'}); i=next(x for x in a('state')['incidents'] if x['id']==i['id']);check('Unavailable unit triggers replacement and approval',i['status']=='pending' and all(x['id']!=u['id'] for x in i['plan']) and len(a('state')['messages'])==8)
            a('reject',ref(i));check('Reject prevents sending',len(a('state')['messages'])==8)
            a('close',ref(i));check('Human closure releases assigned units',not any(x['incident']==i['id'] for x in a('state')['units']))
            for k,pri in [('normal','NONE'),('steam','P3')]:
                z=a('new',{'kind':k,'zone':'Z3','seed':789});check(k+' is review only',z['priority']==pri and z['status']=='review' and fail(lambda:a('approve',ref(z))))
            z=a('new',{'kind':'fire','zone':'Z2','seed':999,'goal':'review'});check('Review goal changes action plan',z['priority']=='P1' and not z['plan'] and z['status']=='review')
            check('Invalid zone rejected',fail(lambda:a('new',{'zone':'BAD'})))
            check('Invalid goal rejected',fail(lambda:a('new',{'goal':'dispatch real services'})))
            z=a('new',{'kind':'fire','zone':'Z2','seed':505});check('Novel fire input yields computed routes',z['priority']=='P1' and all(x['eta']>=1 for x in z['plan']))
            p.terminate();p.wait();check('Tool outage fails closed',fail(lambda:a('approve',ref(z))) and len(a('state')['messages'])==8)
        finally:
            for child in (q,p):
                if child and child.poll() is None: child.terminate();child.wait()
        expected={'collision':('P2',{'medical','traffic','tow'}),'escalation':('P1',{'medical','traffic','fire','rescue','tow'}),'fire':('P1',{'medical','fire','rescue'}),'overturned':('P1',{'medical','rescue','traffic','tow'}),'normal':('NONE',set()),'steam':('P3',set())}
        correct=emergency=detected=false=service=0; elapsed=[]
        for j in range(30):
            k=list(expected)[j%6]; path=generate(Path(tmp)/f'held-{j}.webm',k,10000+j); start=time.perf_counter(); e=detect(path); elapsed.append(time.perf_counter()-start); pri,svc,_=assess(e); target,ts=expected[k];correct+=pri==target
            if ts: emergency+=1;detected+=pri in ('P1','P2');service+=set(svc)==ts
            else:false+=pri in ('P1','P2')
        print(f'Synthetic evaluation: priority {correct}/30; emergency detection {detected}/{emergency}; false emergency flags {false}/{30-emergency}; service agreement {service}/{emergency}. Same generator family; not real-world validation.')
        report={'integration_passed':len(results),'checks':results,'synthetic_priority_correct':correct,'emergencies_detected':detected,'emergency_cases':emergency,'false_emergency_flags':false,'nonemergency_cases':30-emergency,'service_agreement':service,'median_detection_seconds':round(sorted(elapsed)[15],3)}
        print(json.dumps(report,indent=2));return report
if __name__=='__main__':
    report=main()
    if '--report' in sys.argv: Path('docs/test_results.json').write_text(json.dumps(report,indent=2)+'\n')
