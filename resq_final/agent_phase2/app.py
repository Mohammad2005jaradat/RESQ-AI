import os, uuid, threading, time, shutil, re, json
from pathlib import Path
from .store import db, init, get, save, rows, log, NETWORK, RUNTIME, verify_live
from .vision import generate, KINDS, detect_gazebo
from .agent import run, assess
from .transport import call, serve
LOCK=threading.RLock()
PORT=int(os.environ.get('RESQ_TOOL_PORT','8766'))
GOAL='coordinate'

def payload(i): return {k:v for k,v in i.items() if k not in ('id','zone','status','revision','payload')}
def prepare(p,old=None):
    zone=p.get('zone',old['zone'] if old else 'Z1'); kind=p.get('kind',old.get('kind','live') if old else 'collision'); seed=int(p.get('seed',old['seed'] if old else 42))
    source=old.get('source','synthetic') if old else 'synthetic'
    if source=='gazebo' and 'kind' in p: raise ValueError('Use live camera observations for Gazebo incidents')
    if zone not in NETWORK['zones'] or (source=='synthetic' and kind not in KINDS): raise ValueError('Select a valid zone and synthetic scene')
    goal=str(p.get('goal',old['goal'] if old else GOAL)).strip()
    if goal not in ('coordinate','review'): raise ValueError('Choose coordinate or review goal')
    if old and zone!=old['zone']: raise ValueError('Reassess the same camera zone')
    i=old['id'] if old else 'R-'+uuid.uuid4().hex[:8].upper(); rev=old['revision']+1 if old else 1
    started=time.perf_counter(); name=f'{i}-{rev}.webm'
    if source=='gazebo':
        path=RUNTIME/'clips'/old['clip']; name=old['clip']; evidence=old['evidence']
    else:
        path=generate(RUNTIME/'clips'/name,kind,seed); evidence=None
    ctx=run(goal,zone,path,i,PORT,source,evidence); ctx.update(kind=kind,seed=seed,clip=name,source=source,elapsed_ms=round((time.perf_counter()-started)*1000))
    status='pending' if ctx['plan'] else 'review'
    if ctx['missing']: status='review'
    with db() as c:
        save(c,i,zone,status,rev,ctx);log(c,i,'plan_generated',{'revision':rev,'priority':ctx['priority'],'trace':ctx['trace'],'tools':ctx['tools']})
        return get(c,i)

def observe(p):
    zone=p.get('zone'); name=p.get('clip',''); goal=p.get('goal','coordinate')
    if zone not in NETWORK['zones'] or not isinstance(name,str) or not re.fullmatch(r'[a-f0-9]{32}\.webm',name) or goal not in ('coordinate','review'):
        raise ValueError('Invalid camera observation')
    captured=p.get('captured_at')
    if captured is not None and (not isinstance(captured,(int,float)) or not 0 <= time.time()-captured <= 12): raise ValueError('Delayed camera window discarded')
    path=RUNTIME/'incoming'/name
    if not path.is_file() or path.is_symlink() or path.stat().st_size>20_000_000:raise ValueError('Missing/invalid camera recording')
    started=time.perf_counter(); evidence=detect_gazebo(path); flags=set(evidence['flags']); priority=assess(evidence)[0]
    with db() as c:
        oldrow=c.execute("SELECT id FROM incidents WHERE zone=? AND json_extract(payload,'$.source')='gazebo' AND status!='closed' ORDER BY rowid DESC LIMIT 1",(zone,)).fetchone()
        old=get(c,oldrow['id']) if oldrow else None
        previous=c.execute('SELECT flags FROM cameras WHERE zone=?',(zone,)).fetchone()
        prev=set(json.loads(previous['flags'])) if previous else set()
        c.execute('INSERT INTO cameras(zone,flags,priority,seen) VALUES(?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(zone) DO UPDATE SET flags=excluded.flags,priority=excluded.priority,seen=excluded.seen',(zone,json.dumps(sorted(flags)),priority))
    # A normal image does not prove an incident resolved. Only human closure does.
    if not flags or (not old and flags<=prev):
        return {'status':'observed','priority':priority,'flags':sorted(flags),'incident':None}
    if old and (flags<=set(old['evidence']['flags']) or (old['priority'] in ('P1','P2') and not ((flags & {'collision','overturned','fire'})-set(old['evidence']['flags'])))):
        return {'status':'unchanged','priority':priority,'flags':sorted(flags),'incident':old['id']}
    i=old['id'] if old else 'R-'+uuid.uuid4().hex[:8].upper(); rev=old['revision']+1 if old else 1
    if old:
        evidence['current_flags']=sorted(flags)
        evidence['flags']=sorted(flags|set(old['evidence']['flags']))
        evidence['uncertainty']+=' Earlier hazard cues retained until dispatcher closure.'
    clip=f'{i}-{rev}.webm'; dst=RUNTIME/'clips'/clip; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(path,dst)
    try:ctx=run(old['goal'] if old else goal,zone,dst,i,PORT,'gazebo',evidence)
    except Exception:
        # Invalidate stale approval when new evidence cannot be planned safely.
        if old:
            with db() as c:
                c.execute("UPDATE incidents SET status='review',revision=revision+1 WHERE id=?",(i,));log(c,i,'camera_replan_failed',{'flags':sorted(flags)})
        # Restore the previous camera signature so a fresh window can retry.
        with db() as c:c.execute('UPDATE cameras SET flags=? WHERE zone=?',(json.dumps(sorted(prev)),zone))
        raise
    ctx.update(kind='live',seed=0,source='gazebo',clip=clip,elapsed_ms=round((time.perf_counter()-started)*1000))
    status='pending' if ctx['plan'] and not ctx['missing'] else 'review'
    with db() as c:
        save(c,i,zone,status,rev,ctx);log(c,i,'camera_observation_plan',{'revision':rev,'priority':ctx['priority'],'flags':evidence['flags'],'tools':ctx['tools']});return get(c,i)

def handle(action,p):
    with LOCK:
        if action=='health': return {'ok':True,'edition':'agent_phase2'}
        if action=='state':
            with db() as c:
                ids=rows(c,"SELECT id FROM incidents ORDER BY CASE json_extract(payload,'$.priority') WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END, rowid DESC")
                return {'incidents':[get(c,x['id']) for x in ids],'units':rows(c,'SELECT * FROM units ORDER BY id'),'messages':rows(c,'SELECT * FROM messages ORDER BY id DESC'),'audit':rows(c,'SELECT * FROM audit ORDER BY id DESC LIMIT 100'),'network':NETWORK,'cameras':rows(c,'SELECT * FROM cameras ORDER BY zone')}
        if action=='observe': return observe(p)
        if action=='new': return prepare(p)
        if action=='reassess':
            with db() as c: old=get(c,p['id'])
            if old['status']=='closed': raise ValueError('Closed incident cannot be changed')
            try: return prepare(p,old)
            except Exception as e:
                with db() as c:
                    c.execute("UPDATE incidents SET status='review' WHERE id=?",(old['id'],));log(c,old['id'],'reassessment_failed',str(e))
                raise
        if action in ('approve','reject','edit','close'):
            with db() as c:
                i=get(c,p['id']); rev=int(p['revision'])
                if rev!=i['revision']: raise ValueError('Stale revision; refresh')
                if action=='close':
                    if i['status']=='closed': raise ValueError('Already closed')
                    c.execute("UPDATE incidents SET status='closed' WHERE id=?",(i['id'],));c.execute("UPDATE units SET state='available',incident=NULL WHERE incident=? AND state='assigned'",(i['id'],));log(c,i['id'],'human_closed',{});return get(c,i['id'])
                if i['status']!='pending': raise ValueError('No pending dispatch plan')
                if action=='edit':
                    ctx=payload(i); selected=p.get('units',[])
                    if not isinstance(selected,list) or len(selected)!=len(set(selected)): raise ValueError('Choose unique units')
                    chosen=[u for u in ctx['candidates'] if u['id'] in selected]
                    if len(chosen)!=len(selected) or sorted(u['service'] for u in chosen)!=sorted(ctx['services']): raise ValueError('Choose exactly one candidate per required service')
                    ctx['plan']=chosen;save(c,i['id'],i['zone'],'pending',rev+1,ctx);log(c,i['id'],'human_edited',selected);return get(c,i['id'])
                if action=='reject':
                    c.execute("UPDATE incidents SET status='rejected' WHERE id=?",(i['id'],));log(c,i['id'],'human_rejected',{'revision':rev});return get(c,i['id'])
                if p.get('confirm') is not True: raise ValueError('Explicit human confirmation required')
                verify_live(c,i)
                c.execute("UPDATE incidents SET status='approved' WHERE id=?",(i['id'],));log(c,i['id'],'human_approved',{'revision':rev,'units':i['plan'],'operator':'local-demo-dispatcher','confirmed':True})
            try: call(PORT,'dispatch',{'id':i['id'],'revision':rev})
            except ValueError as e:
                with db() as c:
                    current=get(c,i['id'])
                    if current['status']=='approved': c.execute("UPDATE incidents SET status='review' WHERE id=?",(i['id'],))
                    log(c,i['id'],'dispatch_warning',str(e))
                raise
            with db() as c: return get(c,i['id'])
        if action=='ack':
            with db() as c:
                m=c.execute('SELECT * FROM messages WHERE id=?',(int(p['message']),)).fetchone()
                if not m or m['state']!='delivered': raise ValueError('No pending receipt')
                c.execute("UPDATE messages SET state='acknowledged' WHERE id=?",(m['id'],));log(c,m['incident'],'test_unit_acknowledged',m['unit']);return {'ok':True}
        if action=='unit':
            with db() as c:
                u=c.execute('SELECT * FROM units WHERE id=?',(p['unit'],)).fetchone()
                if not u: raise ValueError('Unknown unit')
                state=p['state']
                if state not in ('unavailable','available'): raise ValueError('Invalid state')
                if state=='available' and u['state']=='assigned': raise ValueError('Close incident before releasing an assigned unit')
                c.execute('UPDATE units SET state=?,incident=NULL WHERE id=?',(state,u['id']));log(c,u['incident'] or '-', 'unit_status',{'unit':u['id'],'state':state})
                affected=[get(c,x['id']) for x in rows(c,"SELECT id FROM incidents WHERE status IN ('pending','dispatched','review')") if any(y['id']==u['id'] for y in get(c,x['id'])['plan']) or get(c,x['id'])['missing']]
            warnings=[]
            for i in affected:
                try: prepare({},i)
                except ValueError as e:
                    with db() as c:
                        c.execute("UPDATE incidents SET status='review' WHERE id=?",(i['id'],));log(c,i['id'],'replan_failed',str(e))
                    warnings.append(str(e))
            return {'ok':True,'replanned':len(affected),'warnings':warnings}
        raise ValueError('Unknown action')
if __name__=='__main__':
    init();serve(int(os.environ.get('RESQ_PORT','8765')),handle)
