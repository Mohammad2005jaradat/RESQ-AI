"""Preserve original Irbid RGB / state protocol; launch final worker wrapper."""
import json,os,subprocess,threading,sys,math
from pathlib import Path
from array import array
import rclpy
from sensor_msgs.msg import Image,CameraInfo
from std_msgs.msg import String
from rosgraph_msgs.msg import Clock
from std_srvs.srv import Trigger
from rclpy.qos import qos_profile_sensor_data

def main():
    rclpy.init();node=rclpy.create_node('irbid_final_relay');zones=('Z1','Z2','Z3')
    images={z:node.create_publisher(Image,f'/resq/{z}/image',qos_profile_sensor_data) for z in zones}
    info={z:node.create_publisher(CameraInfo,f'/resq/{z}/camera_info',qos_profile_sensor_data) for z in zones}
    states=node.create_publisher(String,'/irbid/state',10);clock=node.create_publisher(Clock,'/clock',10);current=None
    root=Path(__file__).resolve().parents[2];env=os.environ.copy()
    for k in ('PYTHONPATH','PYTHONHOME','AMENT_PREFIX_PATH','CMAKE_PREFIX_PATH'):env.pop(k,None)
    proc=subprocess.Popen(['pixi','run','python','-u',str(Path(__file__).with_name('irbid_worker_final.py'))],cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def exact(n):
        result=bytearray()
        while len(result)<n:
            data=proc.stdout.read(n-len(result))
            if not data:raise EOFError('Truncated RGB frame')
            result.extend(data)
        return result
    def read():
        nonlocal current
        try:
            for line in proc.stdout:
                if not line.startswith(b'{'):continue
                d=json.loads(line)
                if 'clock' in d:
                    m=Clock();m.clock.sec,m.clock.nanosec=divmod(round(d['clock']*1e9),10**9);clock.publish(m)
                elif 'nbytes' in d:
                    n=d['nbytes'];w=d['width'];h=d['height'];z=d['zone']
                    if n!=w*h*3 or not 0<n<=8000000:raise ValueError('Invalid RGB packet')
                    raw=exact(n)
                    if z not in images:continue
                    m=Image();m.header.frame_id=z+'_optical';m.header.stamp.sec=d['sec'];m.header.stamp.nanosec=d['nsec'];m.width=w;m.height=h;m.encoding='rgb8';m.step=w*3;m.data=array('B',raw);images[z].publish(m)
                    f=.5*w/math.tan(1.05/2);ci=CameraInfo(header=m.header,width=w,height=h);ci.k=[f,0.,w/2.,0.,f,h/2.,0.,0.,1.];ci.r=[1.,0.,0.,0.,1.,0.,0.,0.,1.];ci.p=[f,0.,w/2.,0.,0.,f,h/2.,0.,0.,0.,1.,0.];ci.distortion_model='plumb_bob';ci.d=[0.]*5;info[z].publish(ci)
                elif 'xyz' in d:current=line.decode().strip();states.publish(String(data=current))
        except Exception as e:node.get_logger().error(str(e))
        finally:rclpy.try_shutdown()
    def command(m):
        try:
            d=json.loads(m.data)
            if not isinstance(d,dict) or not isinstance(d.get('event'),str):raise ValueError('Invalid command')
            proc.stdin.write((json.dumps(d)+'\n').encode());proc.stdin.flush()
        except Exception as e:node.get_logger().error(str(e))
    def snapshot(req,res):res.success=current is not None;res.message=current or 'Waiting for Gazebo';return res
    sub=node.create_subscription(String,'/irbid/command',command,10);srv=node.create_service(Trigger,'/irbid/get_state',snapshot)
    thread=threading.Thread(target=read,daemon=True);thread.start()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        thread.join(3);node.destroy_node();rclpy.try_shutdown()
if __name__=='__main__':main()
