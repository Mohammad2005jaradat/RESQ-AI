"""Exercise approval invariants against disposable localhost servers and database."""
import os,sys,subprocess,tempfile,time,sqlite3,json
from pathlib import Path
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from agent_phase2.transport import call
from check_camera import clip

def main():
    checks=[]
    def ok(name,condition):
        assert condition,name
        checks.append(name);print('PASS',name,flush=True)
    def fail(fn):
        try:fn();return False
        except ValueError:return True
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)/'incoming';folder.mkdir()
        env={**os.environ,'RESQ_RUNTIME':tmp,'RESQ_PORT':'18965','RESQ_TOOL_PORT':'18966','RESQ_IRBID_VISION':'0'}
        children=[]
        try:
            for mod,port,args in [('agent_phase2.tools_service',18966,['18966']),('agent_phase2.app',18965,[])]:
                children.append(subprocess.Popen([sys.executable,'-m',mod,*args],env=env))
                for _ in range(100):
                    try:urlopen(f'http://127.0.0.1:{port}/health',timeout=.3).close();break
                    except OSError:time.sleep(.1)
                else:raise RuntimeError('Server did not start')
            a=lambda action,p={}:call(18965,action,p)
            t=lambda action,p={}:call(18966,action,p)
            def observe(kind,**extra):return a('observe',{'zone':'Z1','clip':clip(folder,kind).name,**extra})
            i=observe('collision'); ref={'id':i['id'],'revision':i['revision']}
            ok('Explicit confirmation required',fail(lambda:a('approve',ref)))
            ok('No messages before confirmation',not t('inboxes')['messages'])
            with sqlite3.connect(Path(tmp)/'resq.sqlite') as c:c.execute("UPDATE incidents SET status='approved' WHERE id=?",(i['id'],))
            ok('Approved status alone cannot authorize dispatch',fail(lambda:t('dispatch',ref)))
            with sqlite3.connect(Path(tmp)/'resq.sqlite') as c:c.execute("UPDATE incidents SET status='pending' WHERE id=?",(i['id'],));c.execute("UPDATE cameras SET seen='2000-01-01 00:00:00' WHERE zone='Z1'")
            ok('Stale camera blocks approval',fail(lambda:a('approve',{**ref,'confirm':True})))
            observe('normal')
            ok('Fresh but normal evidence blocks outdated plan',fail(lambda:a('approve',{**ref,'confirm':True})))
            ok('Delayed capture discarded',fail(lambda:observe('collision',captured_at=time.time()-60)))
            observe('collision')
            approved=a('approve',{**ref,'confirm':True});ok('Fresh confirmed proposal dispatches',approved['status']=='dispatched' and len(t('inboxes')['messages'])==3)
            ok('Replay cannot dispatch twice',fail(lambda:t('dispatch',ref)) and len(t('inboxes')['messages'])==3)
            i=observe('collision-fire');ok('Escalation creates new pending revision',i['id']==ref['id'] and i['revision']>ref['revision'] and i['status']=='pending')
            ok('Old confirmation cannot approve escalation',fail(lambda:a('approve',{**ref,'confirm':True})) and len(t('inboxes')['messages'])==3)
        finally:
            for child in reversed(children):
                if child.poll() is None:child.terminate();child.wait(timeout=5)
    print(json.dumps({'passed':len(checks),'checks':checks,'scope':'Proxy image test, local HTTP and SQLite only'},indent=2))
if __name__=='__main__':main()
