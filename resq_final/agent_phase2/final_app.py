"""Final dashboard service, separate from the archived agent API."""
import os,threading,time
from . import app,workflow
from .store import init
from .transport import serve

def handle(action,p):
    with app.LOCK:
        if action=='health':return {'ok':True,'edition':'resq_final','mode':workflow.MODE}
        if action=='state':return {**app.handle('state',p),'simulation':workflow.state()}
        if action=='scene':return workflow.scene(p)
        if action=='edit_services':return workflow.edit_services(p)
        if action=='begin_response':return workflow.begin_operation(p)
        if action=='sim_heartbeat':return workflow.heartbeat(p)
        if action=='sim_poll':return workflow.poll(p)
        if action=='sim_ack':return workflow.ack(p)
        if action=='close':workflow.close_guard(p)
        if action in ('new','reassess') and workflow.MODE!='offline':
            if action=='new' or 'kind' in p:raise ValueError('Use actual live camera input in Gazebo mode')
        result=app.handle(action,p)
        if action=='approve' and p.get('start_response') is True and result.get('source')=='gazebo':
            try:workflow.begin_operation({'id':result['id'],'revision':result['revision'],'confirm':True})
            except ValueError as e:result['response_warning']=str(e)
        return result

def loop():
    while True:
        try:
            with app.LOCK:workflow.tick()
        except Exception as e:print('Workflow paused:',repr(e),flush=True)
        time.sleep(.5)

def main():
    init();workflow.init_workflow();threading.Thread(target=loop,daemon=True).start();serve(int(os.environ.get('RESQ_PORT','8765')),handle)
if __name__=='__main__':main()
