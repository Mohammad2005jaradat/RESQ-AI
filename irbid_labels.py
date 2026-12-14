"""OSM-ID anchored, optional overhead signs for the north-facing overview."""
import json
from PIL import Image, ImageDraw, ImageFont
import shapely as sh
from build_irbid_world import element, material, tags

PLACES = {
    "3255400345": ("M","Sameh Mall"),
    "7327173386": ("H","Irbid Specialty Hospital"),
    "9647821344": ("H","Ibn Al-Nafees Hospital"),
    "13574046361": ("S","Al-Hassan Sport City"),
    "706369062": ("P","King Abdullah II Park"),
    "1219278545": ("U","Yarmouk University - South Campus"),
}


def add_labels(world,osm,terrain,points,meshes,out):
    model = element(world,"model",name="landmarks")
    element(model,"static","true")
    link = element(model,"link",name="markers")
    records = []
    roofs = [v for k,m in meshes.items() if k.startswith("roof_") for v in m.vertices]
    for obj in osm:
        key = obj.get("id")
        if key not in PLACES or not tags(obj).get("name"):
            continue
        if obj.tag=="node":
            point = sh.Point(points[key])
        elif obj.tag=="way":
            area = sh.Polygon([points[n.get("ref")] for n in obj.findall("nd")]).intersection(terrain.clip)
            if area.is_empty:
                continue
            point = area.representative_point()
        else:
            continue
        x,y = point.coords[0]
        if not terrain.clip.contains(point.buffer(37)):
            continue
        z = max([terrain.z(x,y)+20]+[h for a,b,h in roofs if abs(a-x)<50 and abs(b-y)<50])+10
        badge,title = PLACES[key]
        records.append(dict(osm=key,source=tags(obj)["name"],title=title,x=x,y=y,z=z))
        color = {"H":"#cd2745","P":"#13845b"}.get(badge,"#1761b7")
        img = Image.new("RGB",(1024,160),color)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((6,6,1017,153),26,"white")
        draw.ellipse((22,20,142,140),color)
        def font(size):
            try:
                return ImageFont.truetype("arialbd.ttf",size)
            except OSError:
                return ImageFont.load_default(size)
        draw.text((82,78),badge,"white",font(80),anchor="mm")
        size = 68
        while draw.textlength(title,font(size))>835:
            size -= 2
        draw.text((161,78),title,"#152b47",font(size),anchor="lm")
        img.save(out/(key+".png"))
        path = "irbid_meshes/sign_"+key+".obj"
        (out/path).write_text("""v -32 -3 -4
v 32 -3 -4
v 32 3 4
v -32 3 4
vt 0 0
vt 1 0
vt 1 1
vt 0 1
vn 0 -0.8 0.6
f 1/1/1 2/2/1 3/3/1
f 1/1/1 3/3/1 4/4/1
""")
        visual = element(link,"visual",name="place_"+key)
        element(visual,"pose",f"{x} {y} {z} 0 0 0")
        element(visual,"cast_shadows","false")
        element(element(element(visual,"geometry"),"mesh"),"uri",path)
        material(visual,"1 1 1 1")
        element(visual.find("material/pbr/metal"),"albedo_map",key+".png")
    (out/"landmarks.json").write_text(json.dumps(records,indent=2))
