import json, sqlite3, os
from pathlib import Path
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parents[1]
RUNTIME=Path(os.environ.get('RESQ_RUNTIME', ROOT/'runtime')).resolve()
NETWORK=json.loads((Path(__file__).resolve().parent/'data/network.json').read_text())
@contextmanager
def db():
    RUNTIME.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(RUNTIME/'resq.sqlite',timeout=10); c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally: c.close()
def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS incidents(id TEXT PRIMARY KEY,zone TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS units(id TEXT PRIMARY KEY,service TEXT,node TEXT,state TEXT,incident TEXT);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,incident TEXT,revision INTEGER,unit TEXT,service TEXT,body TEXT,state TEXT, UNIQUE(incident,revision,unit));
        CREATE TABLE IF NOT EXISTS cameras(zone TEXT PRIMARY KEY,flags TEXT NOT NULL,priority TEXT NOT NULL,seen TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,incident TEXT,event TEXT,detail TEXT,at TEXT DEFAULT CURRENT_TIMESTAMP);
        ''')
        c.executemany('INSERT OR IGNORE INTO units VALUES (?,?,?,\'available\',NULL)',NETWORK['units'])
def log(c,i,event,detail): c.execute('INSERT INTO audit(incident,event,detail) VALUES (?,?,?)',(i,event,json.dumps(detail)))
def get(c,i):
    r=c.execute('SELECT * FROM incidents WHERE id=?',(i,)).fetchone()
    if not r: raise ValueError('Incident not found')
    return {**dict(r),**json.loads(r['payload'])}
def save(c,i,zone,status,revision,payload):
    c.execute('INSERT INTO incidents VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET zone=excluded.zone,status=excluded.status,revision=excluded.revision,payload=excluded.payload',(i,zone,status,revision,json.dumps(payload)))
def rows(c,sql,args=()): return [dict(r) for r in c.execute(sql,args)]


def verify_live(c, i):
    """Current sensor observations must still support the pending priority."""
    if i.get('source') != 'gazebo':
        return
    camera = c.execute("SELECT flags,priority FROM cameras WHERE zone=? AND (julianday('now')-julianday(seen))*86400 BETWEEN 0 AND 15", (i['zone'],)).fetchone()
    if not camera:
        raise ValueError('Camera feed stale; verify fresh evidence before approval')
    current = set(json.loads(camera['flags']))
    if camera['priority'] != i['priority'] or not current or not (current & {'collision','overturned','fire'}) <= set(i['evidence']['flags']):
        raise ValueError('Current camera evidence differs from proposal; reassess before approval')
