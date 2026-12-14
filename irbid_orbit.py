"""Camera gestures for the focused Irbid Gazebo viewport, in client pixels."""
import ctypes as ct
from ctypes import wintypes as w
import math

import time
from gz.msgs10.cameratrack_pb2 import CameraTrack
from gz.msgs10.gui_camera_pb2 import GUICamera
from gz.msgs10.pose_pb2 import Pose

HOLD = .28
SLOP = 2


def angles(p):
    q = p.orientation
    return (math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z)),
            math.asin(max(-1,min(1,2*(q.w*q.y-q.z*q.x)))))


def gesture(p, dx, dy, mode):
    req = GUICamera()
    req.pose.CopyFrom(p)
    a,b = angles(p)
    v,q = req.pose.position,req.pose.orientation
    c,s = math.cos(a),math.sin(a)
    radius = min(2500,max(4,abs(v.z)/max(.16,math.sin(b))))
    if mode=="pan":
        scale = radius*.00125
        v.x += scale*(dy*c-dx*s)
        v.y += scale*(dy*s+dx*c)
    elif mode=="zoom":
        step = radius*(1-math.exp(max(-.7,min(.7,dy*.003))))
        v.x += step*c*math.cos(b)
        v.y += step*s*math.cos(b)
        v.z = max(min(2,v.z),v.z-step*math.sin(b))
    else:
        # Rotate around the projected centre. Do not clamp compass heading.
        yaw = a-dx*.005
        pitch = max(.04,min(1.55,b+dy*.0035))
        v.x += radius*(c*math.cos(b)-math.cos(yaw)*math.cos(pitch))
        v.y += radius*(s*math.cos(b)-math.sin(yaw)*math.cos(pitch))
        v.z += radius*(math.sin(pitch)-math.sin(b))
        q.x,q.y = -math.sin(yaw/2)*math.sin(pitch/2), math.cos(yaw/2)*math.sin(pitch/2)
        q.z,q.w = math.sin(yaw/2)*math.cos(pitch/2), math.cos(yaw/2)*math.cos(pitch/2)
    return req


class MouseDevice(ct.Structure):
    _fields_ = [('page',w.USHORT),('usage',w.USHORT),('flags',w.DWORD),('target',w.HWND)]


class Wheel:
    """Read wheel and timestamped button packets only while this GUI owns focus."""
    def __init__(self,u):
        self.u = u
        self.enabled = False
        u.CreateWindowExW.restype = w.HWND
        self.window = u.CreateWindowExW(0,'STATIC','Irbid wheel',0,0,0,0,0,w.HWND(-3),None,None,None)
        if not self.window:
            raise ct.WinError()
        u.GetRawInputData.argtypes = (w.HANDLE,w.UINT,ct.c_void_p,ct.POINTER(w.UINT),w.UINT)

    def read(self,active):
        if active!=self.enabled:
            device = MouseDevice(1,2,0x100 if active else 1,self.window if active else None)
            if not self.u.RegisterRawInputDevices(ct.byref(device),1,ct.sizeof(device)):
                raise ct.WinError()
            self.enabled = active
        msg = w.MSG()
        self.press = None
        ticks = 0
        header = 8+2*ct.sizeof(w.HANDLE)
        while self.u.PeekMessageW(ct.byref(msg),None,0,0,1):
            if active and msg.message==0xff:
                data = ct.create_string_buffer(128)
                size = w.UINT(128)
                n = self.u.GetRawInputData(msg.lParam,0x10000003,data,ct.byref(size),header)
                if n < header+8 or n > 128:
                    continue
                flags = w.USHORT.from_buffer(data,header+4).value
                for mask,key in ((1,1),(4,2),(16,4)):
                    if flags & mask:
                        self.press = (key, w.POINT(msg.pt.x,msg.pt.y))
                if flags & 0x400:
                    ticks += ct.c_short.from_buffer(data,header+6).value/120
            self.u.DispatchMessageW(ct.byref(msg))
        return ticks


def command(pose, look=False):
    """Terrain is an identity transform in the Irbid world. Never move the model."""
    msg = CameraTrack(track_pgain=1.0, follow_pgain=1.0)
    pos = pose.position
    if look:
        yaw, pitch = angles(pose)
        msg.track_mode = CameraTrack.TRACK
        msg.track_target.name = "terrain"
        reach = max(4, abs(pos.z) / max(.16, math.sin(pitch)))
        msg.track_offset.x = pos.x + reach*math.cos(yaw)*math.cos(pitch)
        msg.track_offset.y = pos.y + reach*math.sin(yaw)*math.cos(pitch)
        msg.track_offset.z = pos.z - reach*math.sin(pitch)
    else:
        msg.track_mode = CameraTrack.FOLLOW_FREE_LOOK
        msg.follow_target.name = "terrain"
        msg.follow_offset.CopyFrom(pos)
    return msg


def watch(node):
    u = ct.WinDLL("user32")
    u.GetForegroundWindow.restype = w.HWND
    u.GetWindowThreadProcessId.argtypes = [w.HWND,ct.POINTER(w.DWORD)]
    u.ScreenToClient.argtypes = [w.HWND,ct.POINTER(w.POINT)]
    u.GetClientRect.argtypes = [w.HWND,ct.POINTER(w.RECT)]
    wheel = Wheel(u)
    import sys
    target = int(sys.argv[1])
    kernel = ct.WinDLL("kernel32")
    kernel.OpenProcess.restype = w.HANDLE
    handle = kernel.OpenProcess(0x100000,False,target)
    if not handle:
        raise ct.WinError()
    latest = None
    def update(p):
        nonlocal latest
        latest = p
    node.subscribe(Pose,"/gui/camera/pose",update)
    pid = w.DWORD()
    publisher = node.advertise("/gui/track", CameraTrack)
    refresh = due = settle = previous = 0
    start = desired = None
    dirty = orbit = look = False
    while True:
        time.sleep(.006 if wheel.enabled or settle else .04)
        now = time.monotonic()
        dt = min(.04, now-previous)
        previous = now
        if now > refresh:
            refresh = now+.4
            if kernel.WaitForSingleObject(w.HANDLE(handle),0)==0:
                return
        hwnd = u.GetForegroundWindow()
        u.GetWindowThreadProcessId(hwnd,ct.byref(pid))
        active = latest is not None and target==pid.value
        ticks = wheel.read(active)
        if active:
            pos,rect = w.POINT(),w.RECT()
            u.GetCursorPos(ct.byref(pos))
            u.ScreenToClient(hwnd,ct.byref(pos))
            u.GetClientRect(hwnd,ct.byref(rect))
            inside = 0<=pos.x<rect.right and 55<pos.y<rect.bottom
            def down(key):
                return bool(u.GetAsyncKeyState(key)&0x8000)
            button = next((k for k in (1,2,4) if down(k)),0)
            base = desired if desired is not None else latest
            # Preserve the original press point even if a complete short drag
            # occurs between two polls of the current cursor position.
            key, origin = button, pos
            if wheel.press:
                key, origin = wheel.press
                u.ScreenToClient(hwnd,ct.byref(origin))
            if key and not start and 0<=origin.x<rect.right and 55<origin.y<rect.bottom:
                start = (origin.x,origin.y,now,base,key)
                drag = {1:"orbit" if down(16) else None,2:"zoom",4:"orbit"}[key]
                prev = (0,0)
            if start:
                x,y,t,p,key = start
                dx,dy = pos.x-x,pos.y-y
                if drag is None:
                    if now-t>=HOLD:
                        drag = "orbit"
                    elif math.hypot(dx,dy)>=SLOP:
                        drag = "pan"
                if drag and (dx,dy)!=prev:
                    desired = gesture(p,dx,dy,drag).pose
                    prev = (dx,dy)
                    orbit = drag=="orbit"
                    dirty = True
                if button!=key:
                    start = None
            elif ticks and inside:
                desired = gesture(base,0,-48*ticks,"zoom").pose
                dirty,orbit = True,False
            elif not button:
                f = int(down(87) or down(38))-int(down(83) or down(40))
                r = int(down(68) or down(39))-int(down(65) or down(37))
                if f or r:
                    step = 300*dt/math.hypot(f,r)
                    desired = gesture(base,-r*step,f*step,"pan").pose
                    dirty,orbit = True,False
        else:
            start = None
        # Harmonic separates orientation from free-look translation. Alternate
        # during orbit, then finish both phases even on a very short drag.
        if dirty:
            settle = 4 if orbit else 1
            dirty = False
        if settle and now>=due:
            if not orbit or settle==2:
                look = False
            publisher.publish(command(desired,look))
            look = orbit and not look
            settle -= 1
            due = now + (.032 if orbit and settle<3 else .016)


if __name__=="__main__":
    from gz.transport13 import Node
    watch(Node())
