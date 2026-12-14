"""Derive an optional RGB camera world from the current boxed scene."""
import os
import xml.etree.ElementTree as ET
from irbid_agent import ROOT, frames

def build():
    folder = ROOT/"boxed_irbid"
    tree = ET.parse(folder/"irbid_city.sdf")
    world = tree.find("world")
    multi = os.getenv("RESQ_SDF")=="irbid_multi.sdf"
    fps = int(os.getenv("RESQ_FPS","30" if multi else "5"))
    width = int(os.getenv("RESQ_WIDTH","640"))
    if width not in (320,480,640,960,1280) or not 1<=fps<=60:
        raise ValueError("Camera profile out of range")
    height = width*9//16
    if os.getenv("RESQ_FAST")=="1":
        world.find("physics/max_step_size").text = "0.008333333333333333"
        world.find("scene/shadows").text = "false"
        for shadow in world.findall("light/cast_shadows"):
            shadow.text = "false"
    plugin = ET.SubElement(world,"plugin",name="gz::sim::systems::Sensors",
                           filename="gz-sim-sensors-system")
    ET.SubElement(plugin,"render_engine").text = "ogre2"
    for zone,(x,y,z,yaw,_) in frames().items():
        if not multi and zone!="Z1":
            continue
        if not multi:
            yaw = 0
        world.append(ET.fromstring(f"""
    <model name="camera_{zone}">
      <static>true</static><pose>{x} {y} {z+18} 0 1.57079632679 {yaw}</pose>
      <link name="camera_link">
        <sensor name="rgb" type="camera">
          <always_on>true</always_on><update_rate>{fps}</update_rate>
          <topic>/resq/{zone}/image</topic>
          <camera><horizontal_fov>1.05</horizontal_fov>
            <image><width>{width}</width><height>{height}</height><format>R8G8B8</format></image>
            <clip><near>0.1</near><far>42</far></clip>
          </camera>
        </sensor>
      </link>
    </model>"""))
    for item in tree.findall(".//uri")+tree.findall(".//albedo_map"):
        if not (folder/item.text).is_file():
            raise FileNotFoundError(item.text)
    ET.indent(tree)
    tree.write(folder/os.getenv("RESQ_SDF","irbid_ros.sdf"),encoding="utf-8",xml_declaration=True)

if __name__=="__main__":
    build()
