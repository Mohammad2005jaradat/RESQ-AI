"""Bounded ROS CLI checks. Run under setup.bat or setup.ps1."""
import os
from pathlib import Path
import subprocess
import sys
import time
import json

def check():
    cli = [sys.executable,"-u",str(Path(os.environ["IRBID_ROS_ROOT"])/"ros2-windows/Scripts/ros2-script.py")]
    subprocess.run(cli+["topic","list","-t"],check=True,timeout=15)
    topics = ["/resq/Z1/image","/resq/Z1/camera_info","/clock","/irbid/state"]
    if "--multi" in sys.argv:
        topics += ["/resq/Z2/image","/resq/Z3/image"]
    checks = {}
    try:
        for name in topics:
            checks[name] = subprocess.Popen(cli+["topic","hz",name],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        time.sleep(13)
    finally:
        for p in checks.values():
            p.terminate()
    for topic,p in checks.items():
        output = p.communicate(timeout=4)[0]
        rates = [line for line in output.splitlines() if "average rate" in line]
        print(topic,rates[-1] if rates else output[-300:])
        if not rates:
            raise RuntimeError("No frames on "+topic)
    import rclpy
    from std_srvs.srv import Trigger
    from sensor_msgs.msg import Image
    rclpy.init()
    node = rclpy.create_node("irbid_check")
    images = []
    node.create_subscription(Image,topics[0],images.append,1)
    client = node.create_client(Trigger,"/irbid/get_state")
    assert client.wait_for_service(timeout_sec=10)
    future = client.call_async(Trigger.Request())
    rclpy.spin_until_future_complete(node,future,timeout_sec=8)
    result = future.result()
    assert result.success
    print("Service entities",len(json.loads(result.message)["xyz"]))
    deadline=time.monotonic()+8
    while not images and time.monotonic()<deadline:
        rclpy.spin_once(node,timeout_sec=.2)
    m = images[-1]
    assert len(m.data)==m.step*m.height and len(set(m.data[::31]))>5
    print(m.width,m.height,m.encoding,len(m.data))
    node.destroy_node()
    rclpy.shutdown()

if __name__=="__main__":
    check()
