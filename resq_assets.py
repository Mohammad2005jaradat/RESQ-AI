"""RESQ_AI model primitives from simulation/make_world.py."""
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
