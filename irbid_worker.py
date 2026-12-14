"""Gazebo Transport 13 side. Keep only the latest RGB frame under load."""
import contextlib
import json
import sys
import threading
import time
from gz.msgs10.image_pb2 import Image
from irbid_agent import Irbid

def main():
    app = Irbid()
    latest = {}
    def capture(zone,m):
        nonlocal latest
        if m.pixel_format_type == 3 and m.step == m.width*3 and len(m.data)==m.height*m.step:
            latest[zone] = m
    for zone in app.frames:
        app.node.subscribe(Image,f"/resq/{zone}/image",lambda m,z=zone:capture(z,m))
    output = sys.stdout.buffer
    def emit(header,blob=b""):
        output.write(json.dumps(header,separators=(",",":")).encode()+b"\n")
        if blob:
            output.write(blob)
        output.flush()
    def publish():
        previous = {}
        last_clock = last_state = -1.
        while True:
            time.sleep(.004)
            now = app.clock
            if now-last_clock>=.025 or now<last_clock:
                emit({"clock":now})
                last_clock = now
            if app.ready.is_set() and now-last_state>=.25:
                emit(app.state())
                last_state = now
            for zone,frame in latest.copy().items():
                if previous.get(zone) is frame:
                    continue
                previous[zone] = frame
                stamp = frame.header.stamp
                emit(dict(zone=zone,nbytes=len(frame.data),width=frame.width,
                          height=frame.height,sec=stamp.sec,nsec=stamp.nsec),frame.data)
    threading.Thread(target=publish,daemon=True).start()
    with contextlib.redirect_stdout(sys.stderr):
        for line in sys.stdin:
            try:
                req = json.loads(line)
                app.run(req["event"],req.get("zone","Z1"))
            except Exception as exc:
                print("Rejected or failed event",exc,flush=True)

if __name__=="__main__":
    main()
