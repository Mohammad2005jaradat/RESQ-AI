"""Choreography contract tests. Calls recorded, no Gazebo execution."""
import sys,unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'simulation'))
from stages import perform,model_xml,COLORS

class Spy:
    def __init__(self):self.calls=[]
    def zone_x(self,z):return 35
    def move(self,*a):self.calls.append(('move',*a))
    def spawn(self,*a,**k):self.calls.append(('spawn',*a,k))
    def remove(self,*a,**k):self.calls.append(('remove',*a,k))
class Tests(unittest.TestCase):
    def test_geometry(self):
        for kind in ('truck','car','patient','barrier'):
            root=ET.fromstring(model_xml('Z2_response_test',kind,(.5,.5,.5),0,0,-15));self.assertEqual(root.find('model').attrib['name'],'Z2_response_test')
    @patch('stages.time.sleep')
    def test_arrival(self,_):
        s=Spy();perform(s,'Z2','arrive',['medical','fire'],['fire']);self.assertEqual({a[1] for a in s.calls if a[0]=='spawn'},{'Z2_response_medical','Z2_response_fire'});self.assertTrue(any(a[0]=='move' for a in s.calls))
    def test_suppress_guard(self):
        s=Spy();self.assertRaises(ValueError,perform,s,'Z2','suppress',['medical'],['fire']);self.assertFalse(s.calls)
    def test_suppress(self):
        s=Spy();perform(s,'Z2','suppress',['fire'],['fire']);self.assertEqual([a[1] for a in s.calls],['Z2_fire','Z2_smoke']);self.assertTrue(all(a[-1]<0 for a in s.calls))
    @patch('stages.time.sleep')
    def test_rescue(self,_):
        s=Spy();perform(s,'Z2','rescue',['medical'],['collision']);self.assertEqual(s.calls[-1][:2],('remove','Z2_response_patient'))
    @patch('stages.time.sleep')
    def test_tow(self,_):
        s=Spy();perform(s,'Z2','tow',['tow','traffic'],['collision']);self.assertEqual(s.calls[-2:], [('move','Z2_blue',35,0,-15),('move','Z2_green',35,0,-15)])
    def test_tow_guard(self):
        s=Spy();self.assertRaises(ValueError,perform,s,'Z2','tow',['tow'],['collision']);self.assertFalse(s.calls)
    @patch('stages.time.sleep')
    def test_depart(self,_):
        s=Spy();perform(s,'Z2','depart',['traffic','tow'],['collision']);self.assertEqual({a[1] for a in s.calls if a[0]=='remove'},{'Z2_response_'+s for s in COLORS}|{'Z2_response_barrier'})
if __name__=='__main__':unittest.main(verbosity=2)
