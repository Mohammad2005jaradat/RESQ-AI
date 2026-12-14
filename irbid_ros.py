"""ROS 2 Jazzy side. Keep ROS Python and Gazebo Python in separate processes."""
import json

import os
from array import array
from sensor_msgs.msg import Image, CameraInfo
from std_srvs.srv import Trigger
import math
from pathlib import Path
import subprocess
import threading
import rclpy
from std_msgs.msg import String
from rosgraph_msgs.msg import Clock

def main():
    rclpy.init()
    node = rclpy.create_node("irbid_relay")
    state = node.create_publisher(String,"/irbid/state",1)
    clock = node.create_publisher(Clock,"/clock",1)
    zones = ("Z1","Z2","Z3") if os.getenv("GZ_PARTITION")=="resq_live" else ("Z1",)
    images = {z:node.create_publisher(Image,f"/resq/{z}/image",2) for z in zones}
    info = {z:node.create_publisher(CameraInfo,f"/resq/{z}/camera_info",2) for z in zones}
    current = None
    def snapshot(request,response):
        response.success = current is not None
        response.message = current or "Waiting for Gazebo"
        return response
    node.create_service(Trigger,"/irbid/get_state",snapshot)
    # Prevent ROS Python packages from shadowing the project interpreter.
    env = os.environ.copy()
    for key in ("PYTHONPATH","PYTHONHOME","AMENT_PREFIX_PATH","CMAKE_PREFIX_PATH"):
        env.pop(key,None)
    proc = subprocess.Popen(["pixi","run","python","-u","irbid_worker.py"],
                            cwd=Path(__file__).resolve().parent,
                            env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=1048576)
    def receive():
        nonlocal current
        for line in proc.stdout:
            if not line.startswith(b"{"):
                continue
            data = json.loads(line)
            if "clock" in data:
                msg = Clock()
                msg.clock.sec,msg.clock.nanosec = divmod(round(data["clock"]*1e9),10**9)
                clock.publish(msg)
            elif "nbytes" in data:
                zone = data["zone"]
                count = data["nbytes"]
                if count != data["width"]*data["height"]*3 or count>8000000:
                    raise ValueError("Invalid camera packet")
                msg = Image()
                msg.header.frame_id = zone+"_optical"
                msg.header.stamp.sec = data["sec"]
                msg.header.stamp.nanosec = data["nsec"]
                msg.width,msg.height = data["width"],data["height"]
                msg.encoding,msg.step = "rgb8",3*msg.width
                msg.data = array("B",proc.stdout.read(count))
                if zone not in images:
                    continue
                images[zone].publish(msg)
                # Pinhole intrinsics from the camera profile HFOV.
                ci = CameraInfo(header=msg.header,width=msg.width,height=msg.height)
                f = .5*msg.width/math.tan(1.05/2)
                x,y = msg.width/2.,msg.height/2.
                ci.k = [f,0.,x,0.,f,y,0.,0.,1.]
                ci.r = [1.,0.,0.,0.,1.,0.,0.,0.,1.]
                ci.p = [f,0.,x,0.,0.,f,y,0.,0.,0.,1.,0.]
                ci.distortion_model = "plumb_bob"
                ci.d = [0.]*5
                info[zone].publish(ci)
            elif "xyz" in data:
                current = line.decode().strip()
                state.publish(String(data=current))
        if rclpy.ok():
            node.get_logger().error("Gazebo worker exited")
            rclpy.try_shutdown()
    def command(msg):
        try:
            data = json.loads(msg.data)
            if not isinstance(data,dict) or not isinstance(data.get("event"),str):
                raise ValueError("Expected event")
            proc.stdin.write((json.dumps(data)+"\n").encode())
            proc.stdin.flush()
        except (ValueError,OSError) as exc:
            node.get_logger().error(str(exc))
    node.create_subscription(String,"/irbid/command",command,5)
    thread = threading.Thread(target=receive,daemon=True)
    thread.start()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        proc.stdin.close()
        thread.join(8)
        node.destroy_node()
        rclpy.try_shutdown()

if __name__=="__main__":
    main()
