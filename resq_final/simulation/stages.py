"""Simulation-only choreography. No operational emergency instructions.
Adapter methods perform actual Gazebo create/set_pose/remove service calls.
"""
import time
COLORS={'medical':(.95,.95,.95),'traffic':(.10,.12,.20),'fire':(.65,.02,.04),'rescue':(.65,.15,.60),'tow':(.65,.55,.15)}
SERVICE_ORDER=tuple(COLORS)

def perform(adapter,zone,stage,services,flags):
    if zone not in ('Z1','Z2','Z3') or stage not in ('arrive','secure','suppress','rescue','tow','depart'):raise ValueError('Invalid stage')
    chosen=set(services); hazards=set(flags)
    if not chosen<=set(SERVICE_ORDER):raise ValueError('Invalid department')
    x=adapter.zone_x(zone)
    def name(s):return zone+'_response_'+s
    if stage=='arrive':
        # Remove old response models (e.g. a revised plan), not incident actors.
        for s in SERVICE_ORDER:adapter.remove(name(s),missing_ok=True)
        selected=[s for s in SERVICE_ORDER if s in chosen]
        for j,s in enumerate(selected):
            adapter.spawn(name(s),zone,COLORS[s],kind='truck' if s in ('fire','tow') else 'car')
            # Travel along a staged approach lane, parking on alternating sides.
            side=-1 if j%2==0 else 1; end=-5.5-(j//2)*3.5
            adapter.move(name(s),x+side*2.4,-14-(j//2)*3,.65)
        for k in range(1,13):
            for j,s in enumerate(selected):
                side=-1 if j%2==0 else 1; start=-14-(j//2)*3; end=-5.5-(j//2)*3.5
                adapter.move(name(s),x+side*2.4,start+(end-start)*k/12,.65)
            time.sleep(.12)
        return 'Approved response models arrived at the staged incident'
    if stage=='secure':
        if 'traffic' not in chosen:raise ValueError('Traffic department not approved')
        adapter.spawn(name('barrier'),zone,(.9,.9,.9),kind='barrier');adapter.move(name('barrier'),x,-3.7,.35)
        return 'Traffic control marker placed'
    if stage=='suppress':
        if 'fire' not in chosen:raise ValueError('Fire department not approved')
        adapter.move(zone+'_fire',x,0,-15);adapter.move(zone+'_smoke',x,0,-15)
        return 'Staged flame and smoke geometry removed from camera view'
    if stage=='rescue':
        if not chosen & {'medical','rescue'}:raise ValueError('Medical or rescue department not approved')
        # Synthetic patient marker transferred to medical vehicle; no health claims.
        adapter.spawn(name('patient'),zone,(.85,.85,.85),kind='patient');adapter.move(name('patient'),x+.8,-1,.25)
        for k in range(1,11):
            adapter.move(name('patient'),x+.8-3.2*k/10,-1-4.5*k/10,.25);time.sleep(.10)
        adapter.remove(name('patient'),missing_ok=False)
        return 'Synthetic patient marker moved to medical staging area'
    if stage=='tow':
        if 'tow' not in chosen or 'traffic' not in chosen:raise ValueError('Towing and traffic departments must be approved')
        if not hazards & {'collision','overturned'}:raise ValueError('No observed vehicle hazard')
        # Move both staged vehicles away after fire / rescue stages completed.
        for k in range(1,13):
            adapter.move(zone+'_blue',x-1.2,-1.6-14*k/12,.65)
            adapter.move(zone+'_green',x+1.2,1.6-14*k/12,.65)
            time.sleep(.12)
        adapter.move(zone+'_blue',x,0,-15);adapter.move(zone+'_green',x,0,-15)
        return 'Staged collision vehicles cleared from the road'
    for s in SERVICE_ORDER:
        if s in chosen:
            for k in range(1,6):adapter.move(name(s),x+2.4,-8-1.8*k,.65);time.sleep(.08)
        adapter.remove(name(s),missing_ok=True)
    adapter.remove(name('barrier'),missing_ok=True)
    return 'Response actors departed; human must verify and close'

# All geometry is generated here rather than downloaded.
def model_xml(name,kind,color,x,y,z):
    size={'truck':'1.9 4.8 1.35','car':'1.65 3.6 .8','barrier':'3.8 .22 .55','patient':'.42 1.4 .28'}[kind]
    c=' '.join(map(str,color))+' 1'
    parts=f'<visual name="body"><geometry><box><size>{size}</size></box></geometry><material><ambient>{c}</ambient><diffuse>{c}</diffuse></material></visual>'
    if kind in ('car','truck'):
        parts+='<visual name="cab"><pose>0 .8 .65 0 0 0</pose><geometry><box><size>1.35 1.1 .65</size></box></geometry><material><ambient>.20 .22 .25 1</ambient><diffuse>.20 .22 .25 1</diffuse></material></visual>'
        parts+='<visual name="lightbar"><pose>0 .55 1.1 0 0 0</pose><geometry><box><size>1.1 .22 .16</size></box></geometry><material><ambient>.95 .95 .95 1</ambient><diffuse>.95 .95 .95 1</diffuse><emissive>.6 .6 .6 1</emissive></material></visual>'
        for j,(a,b) in enumerate([(-.8,-1.15),(.8,-1.15),(-.8,1.15),(.8,1.15)]):
            parts+=f'<visual name="wheel{j}"><pose>{a} {b} -.3 0 1.5708 0</pose><geometry><cylinder><radius>.36</radius><length>.22</length></cylinder></geometry><material><ambient>.04 .04 .04 1</ambient><diffuse>.04 .04 .04 1</diffuse></material></visual>'
    return f'<sdf version="1.8"><model name="{name}"><static>true</static><pose>{x} {y} {z} 0 0 0</pose><link name="body">{parts}</link></model></sdf>'
