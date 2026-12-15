"""ROS 2 Image -> multi-frame video -> local agent. No scenario labels or pose data.
Run using system Python (ROS Jazzy / apt python3-opencv) with project root on sys.path.
"""
import os, sys, time, uuid, threading, argparse, queue
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cv2, numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from agent_phase2.transport import call
from agent_phase2.store import RUNTIME

class CameraNode(Node):
    def __init__(self,zones,goal):
        super().__init__('resq_camera_agent');self.goal=goal;self.port=int(os.environ.get('RESQ_PORT','8765'))
        self.buffers={z:[] for z in zones}; self.last={z:0.0 for z in zones};self.jobs=queue.Queue(maxsize=6);self.stop=threading.Event()
        self.subs=[self.create_subscription(Image,f'/resq/{z}/image',lambda m,z=z:self.receive(z,m),qos_profile_sensor_data) for z in zones]
        self.worker=threading.Thread(target=self.process,daemon=True);self.worker.start();self.get_logger().info('Monitoring '+', '.join(zones)+'; actual sensor images only.')
    def receive(self,z,m):
        now=time.monotonic()
        if now-self.last[z]<.12:return
        self.last[z]=now
        try:
            if m.encoding.lower() not in ('rgb8','bgr8','rgba8','bgra8'):raise ValueError('Unsupported camera encoding '+m.encoding)
            channels=4 if 'a8' in m.encoding.lower() else 3
            arr=np.frombuffer(m.data,dtype=np.uint8).reshape(m.height,m.step)[:,:m.width*channels].reshape(m.height,m.width,channels)
            if m.encoding.lower()=='rgb8':arr=cv2.cvtColor(arr,cv2.COLOR_RGB2BGR)
            elif m.encoding.lower()=='rgba8':arr=cv2.cvtColor(arr,cv2.COLOR_RGBA2BGR)
            elif m.encoding.lower()=='bgra8':arr=cv2.cvtColor(arr,cv2.COLOR_BGRA2BGR)
            self.buffers[z].append(cv2.resize(arr,(640,360)))
            if len(self.buffers[z])>=16:
                frames=self.buffers[z];self.buffers[z]=[]
                try:self.jobs.put_nowait((z,frames,time.time()))
                except queue.Full:self.get_logger().warning('Agent busy; dropping old window for '+z)
        except (ValueError,cv2.error) as e:self.get_logger().error(str(e))
    def process(self):
        while not self.stop.is_set():
            try:z,frames,captured=self.jobs.get(timeout=.25)
            except queue.Empty:continue
            folder=RUNTIME/'incoming';folder.mkdir(parents=True,exist_ok=True);path=folder/(uuid.uuid4().hex+'.webm')
            try:
                preview=RUNTIME/'preview';preview.mkdir(parents=True,exist_ok=True)
                temp=preview/(z+'.tmp.jpg')
                if cv2.imwrite(str(temp),frames[-1]):temp.replace(preview/(z+'.jpg'))
                out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'VP80'),8,(640,360))
                if not out.isOpened():raise ValueError('VP8 encoder unavailable; install Ubuntu OpenCV with FFmpeg')
                try:
                    for f in frames:out.write(f)
                finally:out.release()
                result=call(self.port,'observe',{'zone':z,'clip':path.name,'goal':self.goal,'captured_at':captured})
                if 'id' in result:self.get_logger().info(f"{z}: {result['id']} {result['priority']} {result['status']} — review dashboard")
            except Exception as e:self.get_logger().warning(f'{z}: {e}')
            finally:path.unlink(missing_ok=True);self.jobs.task_done()
    def finish(self):self.stop.set();self.worker.join(timeout=16)

def main():
    p=argparse.ArgumentParser();p.add_argument('--zones',nargs='+',choices=['Z1','Z2','Z3'],default=['Z1','Z2','Z3']);p.add_argument('--goal',choices=['coordinate','review'],default='coordinate');a=p.parse_args()
    rclpy.init();node=CameraNode(a.zones,a.goal)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:
        node.finish();node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
if __name__=='__main__':main()
