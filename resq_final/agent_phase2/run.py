"""Launch both localhost processes. Ctrl+C stops both."""
import os, subprocess, sys, time, signal
from urllib.request import urlopen
from pathlib import Path

def main():
    def stop(signum,frame): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop)
    os.chdir(Path(__file__).resolve().parents[1])
    tool=os.environ.get('RESQ_TOOL_PORT','8766'); app=os.environ.get('RESQ_PORT','8765')
    p=subprocess.Popen([sys.executable,'-m','agent_phase2.tools_service',tool]); q=None
    try:
        for _ in range(50):
            if p.poll() is not None: raise RuntimeError('Tool process failed')
            try:
                with urlopen('http://127.0.0.1:'+tool,timeout=.3): break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('Tool did not start')
        q=subprocess.Popen([sys.executable,'-m','agent_phase2.final_app']); print('Open http://127.0.0.1:'+app,flush=True);q.wait()
    except KeyboardInterrupt: pass
    finally:
        for child in (q,p):
            if child and child.poll() is None: child.terminate();child.wait(timeout=5)
if __name__=='__main__':main()
