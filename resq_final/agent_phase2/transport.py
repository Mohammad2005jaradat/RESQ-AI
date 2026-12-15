import json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request,urlopen
from urllib.error import HTTPError

def call(port,action,p):
    req=Request(f'http://127.0.0.1:{port}/{action}',json.dumps(p).encode(),{'Content-Type':'application/json','X-RESQ-Bridge':os.environ.get('RESQ_BRIDGE_TOKEN','')})
    try:
        with urlopen(req,timeout=15) as r: return json.load(r)
    except HTTPError as e: raise ValueError(json.load(e).get('error','Tool failure')) from e
    except OSError as e: raise ValueError('Local tool unavailable; no dispatch performed') from e

def serve(port,handler,tools=False):
    class H(BaseHTTPRequestHandler):
        def respond(self,code,data,mime='application/json'):
            if mime=='application/json': data=json.dumps(data).encode()
            self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
        def do_GET(self):
            try:
                if tools:
                    from .store import ROOT
                    if self.path=='/departments': return self.respond(200,(ROOT/'agent_phase2/departments.html').read_bytes(),'text/html; charset=utf-8')
                    if self.path=='/inboxes': return self.respond(200,handler('inboxes',{}))
                    return self.respond(200,{'service':'RESQ local tools'})
                from .store import ROOT,RUNTIME
                if self.path=='/departments': return self.respond(200,(ROOT/'agent_phase2/departments.html').read_bytes(),'text/html; charset=utf-8')
                if self.path=='/inboxes': return self.respond(200,call(int(os.environ.get('RESQ_TOOL_PORT','8766')),'inboxes',{}))
                if self.path=='/': return self.respond(200,(ROOT/'agent_phase2/dashboard.html').read_bytes(),'text/html; charset=utf-8')
                if self.path.split('?',1)[0] in ('/preview/Z1.jpg','/preview/Z2.jpg','/preview/Z3.jpg'):
                    return self.respond(200,(RUNTIME/'preview'/self.path.split('?',1)[0].split('/')[-1]).read_bytes(),'image/jpeg')
                if self.path.startswith('/clip/'):
                    name=self.path.split('/')[-1]
                    if not name.endswith('.webm') or not name.replace('.','').replace('-','').isalnum(): raise ValueError('Invalid clip')
                    return self.respond(200,(RUNTIME/'clips'/name).read_bytes(),'video/webm')
                if self.path not in ('/health','/state'): return self.respond(405,{'error':'Read-only GET; use POST for actions'})
                self.respond(200,handler(self.path.strip('/'),{}))
            except (ValueError,KeyError,OSError) as e: self.respond(400,{'error':str(e)})
        def do_POST(self):
            try:
                origin=self.headers.get('Origin')
                if origin and origin not in (f'http://127.0.0.1:{port}',f'http://localhost:{port}'): raise ValueError('Only local dashboard origin allowed')
                if not self.headers.get('Content-Type','').startswith('application/json'): raise ValueError('JSON required')
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=30000: raise ValueError('Invalid request size')
                p=json.loads(self.rfile.read(size));
                if self.path in ('/sim_poll','/sim_ack','/sim_heartbeat','/observe') and os.environ.get('RESQ_BRIDGE_TOKEN') and self.headers.get('X-RESQ-Bridge')!=os.environ['RESQ_BRIDGE_TOKEN']: raise ValueError('Internal bridge token required')
                if not isinstance(p,dict): raise ValueError('Object required')
                self.respond(200,handler(self.path.strip('/'),p))
            except (ValueError,KeyError,TypeError,OSError) as e: self.respond(400,{'error':str(e)})
            except Exception as e:
                self.respond(500,{'error':'Internal error; operation stopped. Check console.'}); print(repr(e),flush=True)
        def log_message(self,*args): pass
    print(f'Listening on http://127.0.0.1:{port}',flush=True)
    ThreadingHTTPServer((os.environ.get('RESQ_BIND','127.0.0.1') if not tools else os.environ.get('RESQ_TOOL_BIND','127.0.0.1'),port),H).serve_forever()
