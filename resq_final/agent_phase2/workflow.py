"""Persistent, approval-gated orchestration for SIMULATED response operations.
Scenario names are used only by the simulator controller, never by the planner.
"""
import os,json,time,uuid
from .store import db, get, save, rows, log, NETWORK
from .agent import assess
from .transport import call
PORT=int(os.environ.get('RESQ_TOOL_PORT','8766'))
MODE=os.environ.get('RESQ_MODE','offline')
SERVICES=('medical','traffic','fire','rescue','tow')
EVENTS=('normal','collision','collision-fire','fire','overturned','steam','simultaneous','escalation','add-fire','reset')

def init_workflow():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS sim_jobs(id TEXT PRIMARY KEY,zone TEXT NOT NULL,incident TEXT,revision INTEGER,action TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL,created REAL NOT NULL,claimed REAL,result TEXT);
        CREATE TABLE IF NOT EXISTS sim_link(id INTEGER PRIMARY KEY CHECK(id=1),seen REAL NOT NULL,profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS operations(incident TEXT PRIMARY KEY,revision INTEGER NOT NULL,steps TEXT NOT NULL,position INTEGER NOT NULL,state TEXT NOT NULL);
        ''')
        # Never automatically resume an in-flight physical command after process restart.
        c.execute("UPDATE sim_jobs SET status='failed',result='Interrupted by server restart; inspect scene before retry' WHERE status='running'")

def steps_for(i):
    f=set(i['evidence']['flags']); chosen=set(i['services']); stages=['arrive']
    if 'traffic' in chosen: stages+=['secure']
    if 'fire' in chosen: stages+=['suppress']
    if chosen & {'medical','rescue'}: stages+=['rescue']
    if f & {'collision','overturned'}: stages+=['tow']
    return stages+['depart']

def required(i):
    return set(assess(i['evidence'])[1])

def enqueue(c,zone,action,payload,incident=None,revision=None):
    if c.execute("SELECT 1 FROM sim_jobs WHERE zone=? AND status IN ('queued','running')",(zone,)).fetchone():raise ValueError('A scene command is already in progress in this zone')
    jid=uuid.uuid4().hex
    c.execute("INSERT INTO sim_jobs VALUES(?,?,?,?,?,?,'queued',?,NULL,NULL)",(jid,zone,incident,revision,action,json.dumps(payload),time.time()))
    if incident:log(c,incident,'sim_command_queued',{'action':action,'job':jid,'revision':revision})
    return jid

def current_link(c):
    r=c.execute('SELECT * FROM sim_link WHERE id=1').fetchone()
    return dict(r) if r else None

def link_ready(c):
    r=current_link(c);return r and time.time()-r['seen']<5

def scene(p):
    if MODE=='offline':raise ValueError('Start a ROS/Gazebo profile for live scene selection')
    event=p.get('event');zone=p.get('zone')
    if event not in EVENTS or zone not in NETWORK['zones']:raise ValueError('Unknown scenario or zone')
    zones=['Z1','Z2'] if event=='simultaneous' else [zone]
    with db() as c:
        if not link_ready(c):raise ValueError('Simulator controller disconnected')
        for z in zones:
            if not c.execute("SELECT 1 FROM cameras WHERE zone=? AND (julianday('now')-julianday(seen))*86400 BETWEEN 0 AND 15",(z,)).fetchone():raise ValueError('Wait for a fresh live camera in '+z)
            if c.execute("SELECT 1 FROM sim_jobs WHERE zone=? AND status IN ('queued','running')",(z,)).fetchone():raise ValueError('Wait for current scene command')
            active=c.execute("SELECT id FROM incidents WHERE zone=? AND status!='closed' AND json_extract(payload,'$.source')='gazebo'",(z,)).fetchone()
            if event=='add-fire':
                if not active:raise ValueError('Start and approve a collision first')
                i=get(c,active['id']);op=c.execute('SELECT * FROM operations WHERE incident=?',(i['id'],)).fetchone()
                if i['status']!='dispatched' or i['priority']!='P2' or (op and op['position']>0):raise ValueError('Add fire after P2 approval and before starting response stages')
            elif active:raise ValueError('Close or resolve the existing incident before changing this zone')
        # Escalation starts collision only. User may add fire following approved P2.
        jobs=[]
        if event=='simultaneous':
            for z,e in [('Z1','collision'),('Z2','fire')]:jobs.append(enqueue(c,z,'scene',{'event':e}))
        else:jobs.append(enqueue(c,zone,'scene',{'event':'collision' if event=='escalation' else event}))
        return {'jobs':jobs,'status':'queued'}

def edit_services(p):
    selected=p.get('services');reason=p.get('reason','')
    if not isinstance(selected,list) or not selected or any(s not in SERVICES for s in selected) or len(set(selected))!=len(selected):raise ValueError('Select at least one unique known department')
    if not isinstance(reason,str) or len(reason.strip())<3 or len(reason)>300:raise ValueError('Enter a reason for the human amendment')
    with db() as c:
        i=get(c,p['id'])
        if i['revision']!=p.get('revision') or i['status'] not in ('pending','review','dispatched','rejected'):raise ValueError('Refresh the incident before editing')
        if i['priority']=='NONE':raise ValueError('No hazard; no dispatch plan')
        if c.execute("SELECT 1 FROM sim_jobs WHERE incident=? AND status IN ('queued','running')",(i['id'],)).fetchone():raise ValueError('Wait for in-flight simulation step')
    resources=call(PORT,'resources',{'incident':i['id']}); candidates=[];tools=[]
    for u in resources:
        if u['service'] in selected:
            route=call(PORT,'routing',{'start':u['node'],'end':i['location']['node']});candidates.append({**u,**route});tools.append({'tool':'routing','input':{'start':u['node'],'end':i['location']['node']},'result':route})
    chosen=[];missing=[]
    for svc in sorted(selected):
        possible=sorted((u for u in candidates if u['service']==svc),key=lambda u:(u['state']!='assigned',u['eta'],u['id']))
        if possible:chosen.append(possible[0])
        else:missing.append(svc)
    ctx={k:v for k,v in i.items() if k not in ('id','zone','status','revision','payload')}
    ctx.update(services=sorted(selected),recommended_services=sorted(required(i)),resources=resources,candidates=candidates,plan=chosen,missing=missing,human_reason=reason.strip(),tools=i.get('tools',[])+[{'tool':'resources','input':{'incident':i['id']},'result':resources}]+tools)
    with db() as c:
        save(c,i['id'],i['zone'],'review' if missing else 'pending',i['revision']+1,ctx);log(c,i['id'],'human_departments_edited',{'services':selected,'reason':reason,'revision':i['revision']+1});return get(c,i['id'])

def begin_operation(p):
    with db() as c:
        i=get(c,p['id'])
        if i['status']!='dispatched' or i['revision']!=p.get('revision'):raise ValueError('Only the dispatched current revision may begin simulation response')
        if i['source']!='gazebo':raise ValueError('Response motion requires live Gazebo; offline inputs are evidence demonstrations only')
        if p.get('confirm') is not True:raise ValueError('Confirm simulation response start')
        if not link_ready(c):raise ValueError('Simulator controller disconnected')
        if not required(i)<=set(i['services']):raise ValueError('Human edit omitted a safety-critical department; amend and approve a complete plan before physical simulation')
        old=c.execute('SELECT * FROM operations WHERE incident=?',(i['id'],)).fetchone()
        if old and old['revision']==i['revision']:raise ValueError('Response already started; after failure amend the plan for a new approval')
        if c.execute("SELECT 1 FROM sim_jobs WHERE zone=? AND status IN ('queued','running')",(i['zone'],)).fetchone():raise ValueError('Wait for current scene command')
        c.execute('INSERT OR REPLACE INTO operations VALUES(?,?,?,?,?)',(i['id'],i['revision'],json.dumps(steps_for(i)),0,'running'))
        log(c,i['id'],'human_started_simulation',{'revision':i['revision']})
        return {'ok':True}

def tick():
    with db() as c:
        now=time.time()
        c.execute("UPDATE sim_jobs SET status='failed',result='Controller acknowledgement timeout; inspect scene' WHERE status='running' AND claimed<?",(now-90,))
        for op in rows(c,"SELECT * FROM operations WHERE state='running'"):
            i=get(c,op['incident']); rev=op['revision']; stages=json.loads(op['steps']);pos=op['position']
            if i['status']!='dispatched' or i['revision']!=rev or not required(i)<=set(i['services']):
                c.execute("UPDATE operations SET state='paused' WHERE incident=?",(i['id'],));continue
            if not link_ready(c):continue
            j=c.execute('SELECT * FROM sim_jobs WHERE incident=? AND revision=? AND action=? ORDER BY created DESC LIMIT 1',(i['id'],rev,stages[pos])).fetchone() if pos<len(stages) else None
            if j and j['status']=='failed':c.execute("UPDATE operations SET state='failed' WHERE incident=?",(i['id'],));continue
            if j and j['status']=='done':
                pos+=1;c.execute('UPDATE operations SET position=?,state=? WHERE incident=?',(pos,'ready_to_close' if pos==len(stages) else 'running',i['id']));continue
            if j:continue
            if pos>=len(stages):continue
            # Current camera link must still be alive. Do not require the old hazard
            # after suppression/removal, because successful work changes the image.
            fresh=c.execute("SELECT 1 FROM cameras WHERE zone=? AND (julianday('now')-julianday(seen))*86400 BETWEEN 0 AND 15",(i['zone'],)).fetchone()
            if not fresh:continue
            if c.execute("SELECT 1 FROM sim_jobs WHERE zone=? AND status IN ('queued','running')",(i['zone'],)).fetchone():continue
            enqueue(c,i['zone'],stages[pos],{'services':i['services'],'flags':i['evidence']['flags']},i['id'],rev)

def heartbeat(p):
    profile=p.get('profile')
    if profile not in ('irbid','compact','test'):raise ValueError('Unknown simulation profile')
    with db() as c:c.execute('INSERT OR REPLACE INTO sim_link VALUES(1,?,?)',(time.time(),profile))
    return {'ok':True}

def poll(p):
    profile=p.get('profile');
    if profile not in ('irbid','compact','test'):raise ValueError('Unknown simulation profile')
    with db() as c:
        c.execute('INSERT OR REPLACE INTO sim_link VALUES(1,?,?)',(time.time(),profile))
        if c.execute("SELECT 1 FROM sim_jobs WHERE status='running'").fetchone():return {'job':None}
        for j in rows(c,"SELECT * FROM sim_jobs WHERE status='queued' ORDER BY created"):
            if j['incident']:
                i=get(c,j['incident'])
                if i['status']!='dispatched' or i['revision']!=j['revision'] or not required(i)<=set(i['services']):
                    c.execute("UPDATE sim_jobs SET status='failed',result='Approval changed before execution' WHERE id=?",(j['id'],));continue
                fresh=c.execute("SELECT 1 FROM cameras WHERE zone=? AND (julianday('now')-julianday(seen))*86400 BETWEEN 0 AND 15",(i['zone'],)).fetchone()
                if not fresh:continue
            c.execute("UPDATE sim_jobs SET status='running',claimed=? WHERE id=?",(time.time(),j['id']))
            return {'job':{**j,'payload':json.loads(j['payload'])}}
        return {'job':None}

def ack(p):
    with db() as c:
        j=c.execute('SELECT * FROM sim_jobs WHERE id=?',(p.get('id'),)).fetchone()
        if not j or j['status']!='running':raise ValueError('Unknown or expired job acknowledgement')
        if not isinstance(p.get('ok'),bool):raise ValueError('Explicit acknowledgement required')
        detail=str(p.get('detail',''))[:500];c.execute('UPDATE sim_jobs SET status=?,result=? WHERE id=?',('done' if p['ok'] else 'failed',detail,j['id']))
        if j['incident']:
            log(c,j['incident'],'sim_command_ack',{'action':j['action'],'ok':p['ok'],'detail':detail,'revision':j['revision']})
            if p['ok'] and j['action'] in ('arrive','depart'):
                c.execute("UPDATE messages SET state=? WHERE incident=? AND revision=? AND state!='superseded'",('arrived' if j['action']=='arrive' else 'completed',j['incident'],j['revision']))
    return {'ok':True}

def close_guard(p):
    with db() as c:
        i=get(c,p['id'])
        if p.get('confirm') is not True:raise ValueError('Confirm closure after inspecting camera')
        if c.execute("SELECT 1 FROM sim_jobs WHERE zone=? AND status IN ('queued','running')",(i['zone'],)).fetchone():raise ValueError('Wait for scene command before closure')
        if i['source']=='gazebo' and c.execute('SELECT 1 FROM messages WHERE incident=?',(i['id'],)).fetchone():
            op=c.execute('SELECT * FROM operations WHERE incident=?',(i['id'],)).fetchone()
            if not op or op['state']!='ready_to_close' or op['revision']!=i['revision']:raise ValueError('Complete the approved response before closure')
            if not link_ready(c) or not c.execute("SELECT 1 FROM cameras WHERE zone=? AND (julianday('now')-julianday(seen))*86400 BETWEEN 0 AND 15",(i['zone'],)).fetchone():raise ValueError('Inspect a fresh live camera before closure')

def state():
    with db() as c:
        return {'mode':MODE,'link':current_link(c),'connected':bool(link_ready(c)),'jobs':rows(c,'SELECT * FROM sim_jobs ORDER BY created DESC LIMIT 30'),'operations':rows(c,'SELECT * FROM operations')}
