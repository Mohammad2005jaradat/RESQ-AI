"""Separate localhost HTTP tool process; actual SQLite operations and graph search."""
import heapq, json
from .store import db, get, save, rows, log, NETWORK, init, verify_live

def route(start,end):
    adj={n:[] for n in NETWORK['nodes']}
    for a,b,w in NETWORK['edges']: adj[a].append((b,w));adj[b].append((a,w))
    q=[(0,start,[start])]; seen=set()
    while q:
        cost,n,p=heapq.heappop(q)
        if n in seen: continue
        if n==end: return {'eta':cost+1,'path':p}
        seen.add(n)
        for b,w in adj[n]: heapq.heappush(q,(cost+w,b,p+[b]))
    raise ValueError('No route')

def handle(action,p):
    with db() as c:
        if action=='inboxes': return {'messages':rows(c,'SELECT * FROM messages ORDER BY id DESC')}
        if action=='registry':
            z=NETWORK['zones'].get(p['zone'])
            if not z: raise ValueError('Unknown fictional zone')
            return z
        if action=='resources':
            return rows(c,"SELECT * FROM units WHERE state='available' OR (state='assigned' AND incident=?)",(p.get('incident',''),))
        if action=='routing':
            return route(p['start'],p['end'])
        if action=='dispatch':
            # Serialized transaction; validate server-stored approval, version and availability.
            c.execute('BEGIN IMMEDIATE'); i=get(c,p['id'])
            if i['revision']!=p['revision'] or i['status']!='approved': raise ValueError('Approval required for this exact revision')
            audit = c.execute("SELECT detail FROM audit WHERE incident=? AND event='human_approved' ORDER BY id DESC LIMIT 1", (i['id'],)).fetchone()
            approval = json.loads(audit['detail']) if audit else {}
            if approval.get('revision') != i['revision'] or approval.get('confirmed') is not True or approval.get('units') != i['plan']:
                raise ValueError('Matching human approval audit required')
            verify_live(c,i)
            if not i['plan'] or i.get('missing') or sorted(u['service'] for u in i['plan']) != sorted(i['services']): raise ValueError('Incomplete response plan')
            for u in i['plan']:
                row=c.execute('SELECT * FROM units WHERE id=?',(u['id'],)).fetchone()
                if not row: raise ValueError('Unknown unit')
                if row['state']!='available' and not (row['state']=='assigned' and row['incident']==i['id']): raise ValueError('Unit no longer available; replan required')
            # A newly approved revision supersedes earlier requests and releases
            # only units omitted from the new plan; preserve historical receipts.
            previous=c.execute('SELECT COUNT(*) FROM messages WHERE incident=? AND revision<>?',(i['id'],i['revision'])).fetchone()[0]
            if previous:
                c.execute("UPDATE messages SET state='superseded' WHERE incident=? AND revision<>? AND state<>'superseded'",(i['id'],i['revision']))
                keep={u['id'] for u in i['plan']}
                for u in rows(c,"SELECT id FROM units WHERE incident=? AND state='assigned'",(i['id'],)):
                    if u['id'] not in keep:c.execute("UPDATE units SET state='available',incident=NULL WHERE id=?",(u['id'],))
                log(c,i['id'],'prior_requests_superseded',{'revision':i['revision']})
            for u in i['plan']:
                body=f"TEST ONLY | {i['id']} rev {i['revision']} | {i['priority']} | {i['zone']} | {u['service']} | ETA {u['eta']} min (fictional)"
                c.execute('INSERT INTO messages(incident,revision,unit,service,body,state) VALUES(?,?,?,?,?,?)',(i['id'],i['revision'],u['id'],u['service'],body,'delivered'))
                c.execute("UPDATE units SET state='assigned',incident=? WHERE id=?",(i['id'],u['id']))
            c.execute("UPDATE incidents SET status='dispatched' WHERE id=?",(i['id'],)); log(c,i['id'],'test_delivery',i['plan'])
            return rows(c,'SELECT * FROM messages WHERE incident=? AND revision=?',(i['id'],i['revision']))
        raise ValueError('Unknown tool')

if __name__=='__main__':
    from .transport import serve
    import sys
    init();serve(int(sys.argv[1]),handle,tools=True)
