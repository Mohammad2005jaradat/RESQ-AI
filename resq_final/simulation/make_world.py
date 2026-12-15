"""Generate self-contained Gazebo Harmonic SDF, no online model downloads."""
from pathlib import Path
from xml.sax.saxutils import escape

ZONES={'Z1':0,'Z2':35,'Z3':70}
def pose(x,y,z,r=0,p=0,w=0): return f'{x} {y} {z} {r} {p} {w}'
def geom(shape,values):
    if shape=='box': return f'<box><size>{values}</size></box>'
    if shape=='sphere': return f'<sphere><radius>{values}</radius></sphere>'
    return f'<cylinder><radius>{values[0]}</radius><length>{values[1]}</length></cylinder>'
def visual(name,loc,shape,dim,color,collide=False):
    g=geom(shape,dim); c=' '.join(map(str,color))+' 1'; emiss=' '.join(str(round(v*.55,3)) for v in color)+' 1'
    return f'<visual name="{name}"><pose>{loc}</pose><geometry>{g}</geometry><material><ambient>{c}</ambient><diffuse>{c}</diffuse><emissive>{emiss}</emissive><specular>0 0 0 1</specular></material></visual>'+ (f'<collision name="{name}_collision"><pose>{loc}</pose><geometry>{g}</geometry></collision>' if collide else '')
def model(name,loc,parts,static=True):
    return f'<model name="{name}"><static>{str(static).lower()}</static><pose>{loc}</pose><link name="body">{parts}</link></model>'
def box(name,loc,size,color): return model(name,loc,visual('box','0 0 0 0 0 0','box',size,color,True))
def car(name,loc,color):
    parts=visual('body',pose(0,0,0),'box','1.55 3.25 0.65',color,True)
    parts+=visual('cabin',pose(0,.1,.43),'box','1.25 1.6 .42',tuple(v*.65 for v in color))
    for i,(x,y) in enumerate([(-.83,-1.05),(.83,-1.05),(-.83,1.05),(.83,1.05)]):
        parts+=visual(f'wheel{i}',pose(x,y,-.25,0,1.5708,0),'cylinder',(.31,.22),(.05,.05,.05))
    return model(name,loc,parts)
def hazard(name,loc,smoke=False):
    parts=''
    for i,(x,y,z,r) in enumerate([(-.2,-.4,.2,.65),(.15,.35,.55,.55),(-.45,.5,.95,.45),(.45,-.1,1.25,.35)]):
        c=(.49,.49,.49) if smoke else (1,.36+.1*(i%2),.015)
        parts+=visual(f'blob{i}',pose(x,y,z),'sphere',r,c)
    return model(name,loc,parts)
def camera(zone,x):
    return f'''<model name="camera_{zone}"><static>true</static><pose>{pose(x,0,18,0,1.570796,0)}</pose><link name="camera_link"><sensor name="camera" type="camera"><always_on>true</always_on><update_rate>10</update_rate><visualize>true</visualize><topic>/resq/{zone}/image</topic><camera><horizontal_fov>1.05</horizontal_fov><image><width>640</width><height>360</height><format>R8G8B8</format></image><clip><near>0.1</near><far>80</far></clip></camera></sensor></link></model>'''
def build():
    s=['''<?xml version="1.0"?><sdf version="1.9"><world name="resq_city"><physics name="default" type="ignored"><max_step_size>0.01</max_step_size><real_time_factor>1</real_time_factor></physics>
<plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/><plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/><plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/><plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors"><render_engine>ogre2</render_engine></plugin>
<scene><ambient>0.6 0.6 0.6 1</ambient><background>0.3 0.3 0.3 1</background><shadows>false</shadows></scene><light name="sun" type="directional"><cast_shadows>false</cast_shadows><diffuse>0.8 0.8 0.8 1</diffuse><specular>0 0 0 1</specular><direction>-0.2 0.2 -1</direction></light>''']
    s.append(box('ground',pose(35,0,-.12),'110 55 .2',(.17,.17,.17)))
    for zone,x in ZONES.items():
        s += [box(zone+'_road',pose(x,0,.02),'5.6 24 .06',(.20,.20,.20)),box(zone+'_shop',pose(x+4.3,0,1),'2.8 5 2',(.26,.25,.24))]
        for j,y in enumerate(range(-10,11,3)): s.append(box(f'{zone}_lane_{j}',pose(x,y,.07),'.08 1.3 .015',(.9,.9,.9)))
        for side in [-1,1]: s.append(box(f'{zone}_curb_{side}',pose(x+side*3.1,0,.08),'.22 24 .12',(.32,.32,.32)))
        s += [car(zone+'_blue',pose(x-1,-7,.65),(.02,.19,.98)),car(zone+'_green',pose(x+1,7,.65),(.02,.8,.06)),hazard(zone+'_fire',pose(x,0,-10)),hazard(zone+'_smoke',pose(x,0,-10),True),camera(zone,x)]
    return '\n'.join(s+['</world></sdf>'])
if __name__=='__main__':
    p=Path(__file__).parent/'worlds/resq_city.sdf';p.write_text(build());print(p)
