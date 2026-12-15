"""ROS 2 control bridge. No labels are passed to camera inference.
Irbid uses a dedicated command acknowledgement carried on /irbid/state;
compact runs actual Gazebo services and returns their result.
"""
import argparse,json,os,sys,time,threading,queue
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from agent_phase2.transport import call
from stages import perform

def main():
    p=argparse.ArgumentParser();p.add_argument('profile',choices=['irbid','compact']);a=p.parse_args()
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import String
    rclpy.init();node=Node('resq_final_controller');stop=threading.Event();acks={};lock=threading.Lock();port=int(os.environ.get('RESQ_PORT','8765'))
    publisher=node.create_publisher(String,'/irbid/command',10)
    def receive(m):
        try:
            state=json.loads(m.data);result=state.get('final_ack')
            if isinstance(result,dict) and 'id' in result:
                with lock:
                    if len(acks)>50:acks.clear()
                    acks[result['id']]=result
        except (ValueError,TypeError):pass
    sub=node.create_subscription(String,'/irbid/state',receive,10)
    def execute(job):
        if a.profile=='compact':
            from compact_adapter import Compact
            adapter=Compact()
            if job['action']=='scene':return adapter.scene(job['zone'],job['payload']['event'])
            return perform(adapter,job['zone'],job['action'],job['payload']['services'],job['payload']['flags'])
        if publisher.get_subscription_count()<1:raise RuntimeError('Irbid relay not connected')
        publisher.publish(String(data=json.dumps({'zone':job['zone'],'event':'resq-final:'+json.dumps(job,separators=(',',':'))})))
        deadline=time.monotonic()+70
        while time.monotonic()<deadline and not stop.is_set():
            with lock:result=acks.pop(job['id'],None)
            if result:
                if not result.get('ok'):raise RuntimeError(result.get('detail','Gazebo rejected operation'))
                return result['detail']
            time.sleep(.2)
        raise RuntimeError('Irbid did not acknowledge command; inspect Gazebo before retry')
    def work():
        while not stop.is_set():
            try:
                job=call(port,'sim_poll',{'profile':a.profile})['job']
                if not job:stop.wait(.5);continue
                try:detail=execute(job);ok=True
                except Exception as e:detail=str(e);ok=False
                call(port,'sim_ack',{'id':job['id'],'ok':ok,'detail':detail})
            except Exception as e:node.get_logger().warning(str(e));stop.wait(1)
    def heartbeat():
        while not stop.wait(1):
            try:call(port,'sim_heartbeat',{'profile':a.profile})
            except Exception as e:node.get_logger().warning('Heartbeat: '+str(e))
    thread=threading.Thread(target=work,daemon=True);thread.start();beat=threading.Thread(target=heartbeat,daemon=True);beat.start()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:stop.set();thread.join(2);beat.join(2);node.destroy_node();rclpy.try_shutdown()
if __name__=='__main__':main()
