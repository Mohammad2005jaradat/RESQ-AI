"""Goal-directed symbolic planner. Actions declare conditions and effects;
search finds a path to a goal, executes one action, then searches again.
The policy determines goals from observed evidence, not scene labels.
"""
from collections import deque
from .vision import detect, detect_gazebo
from .transport import call

def search(facts, goal, operators):
    queue=deque([(frozenset(facts),[])])
    visited=set()
    while queue:
        state,path=queue.popleft()
        if goal<=state: return path
        if state in visited: continue
        visited.add(state)
        for name,requires,effects in operators:
            if requires<=state and not effects<=state:
                queue.append((state|effects,path+[name]))
    raise ValueError('No safe plan for goal')

OPS=[('inspect camera',{'input'},{'evidence'}),('locate camera',{'input'},{'location'}),('assess hazards',{'evidence'},{'assessment'}),('query resources',{'assessment','location'},{'resources'}),('calculate candidate routes',{'resources'},{'routes'}),('select coordinated units',{'routes'},{'proposal'}),('prepare review only',{'assessment','location'},{'review'})]
OPS=[(n,set(r),set(e)) for n,r,e in OPS]

def assess(e):
    f=set(e['flags']); services=set()
    if 'collision' in f: services.update(['medical','traffic','tow'])
    if 'overturned' in f: services.update(['medical','rescue','traffic','tow'])
    if 'fire' in f: services.update(['fire','rescue','medical'])
    priority='P1' if {'fire','overturned'}&f else 'P2' if 'collision' in f else 'P3' if {'smoke','queue','congestion'}&f else 'NONE'
    reason={'P1':'Visible fire or rollover cues; immediate human review.','P2':'Likely collision; possible injuries and blocked lane.','P3':'Ambiguous smoke-like or congestion cue; request human verification.','NONE':'No supported hazard cue detected; no dispatch.'}[priority]
    return priority,sorted(services),reason

def run(goal, zone, path, incident, port, source="synthetic", observed=None):
    facts={'input'}; target={'assessment','location'}; trace=[]; ctx={}; calls=[]
    def tool(name,p):
        result=call(port,name,p); calls.append({'tool':name,'input':p,'result':result});return result
    while not target<=facts:
        plan=search(facts,target,OPS); action=plan[0]
        trace.append({'action':action,'remaining_plan':plan,'goal':sorted(target)})
        if action=='inspect camera': ctx['evidence']=observed if observed is not None else (detect_gazebo(path) if source=='gazebo' else detect(path))
        elif action=='locate camera': ctx['location']=tool('registry',{'zone':zone})
        elif action=='assess hazards':
            ctx['priority'],ctx['services'],ctx['reason']=assess(ctx['evidence'])
            target={'proposal'} if ctx['services'] and goal=='coordinate' else {'review'}
        elif action=='query resources': ctx['resources']=tool('resources',{'incident':incident})
        elif action=='calculate candidate routes':
            ctx['candidates']=[]
            for unit in ctx['resources']:
                if unit['service'] in ctx['services']:
                    route=tool('routing',{'start':unit['node'],'end':ctx['location']['node']})
                    ctx['candidates'].append({**unit,**route})
        elif action=='select coordinated units':
            ctx['plan']=[]; ctx['missing']=[]
            for service in ctx['services']:
                candidates=sorted([u for u in ctx['candidates'] if u['service']==service],key=lambda u:(u['state']!='assigned',u['eta'],u['id']))
                if candidates: ctx['plan'].append(candidates[0])
                else: ctx['missing'].append(service)
        elif action=='prepare review only': ctx['plan']=[];ctx['missing']=[]
        facts.update(next(e for n,r,e in OPS if n==action))
    return {**ctx,'goal':goal,'trace':trace,'tools':calls}
