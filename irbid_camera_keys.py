"""Launch the Harmonic GUI and translate WASD / arrow presses into camera moves."""

import math
import os
import re
from pathlib import Path
import subprocess
import sys
import threading
import time


PREFIX = Path(sys.executable).parent
GZ = [str(PREFIX / "bin" / "ruby.exe"), str(PREFIX / "Library" / "bin" / "gz")]


def report_frames(stream):
    """Measure Qt Quick GUI swaps, independent of simulation and sensor clocks."""
    start = None
    intervals = []
    for line in stream:
        if b"Frame rendered with" not in line:
            continue
        match = re.search(rb"frameDelta=(\d+)", line)
        if not match:
            continue
        now = time.perf_counter()
        if start is None:
            start = now
            continue
        intervals.append(int(match[1]))
        if now - start >= 10:
            n = len(intervals)
            p95 = sorted(intervals)[math.ceil(n * .95) - 1]
            print(f"Gazebo GUI: {n/(now-start):.1f} FPS, p95 {p95} ms, "
                  f"max {max(intervals)} ms, {n} frames in {now-start:.2f}s", flush=True)
            start = now
            intervals.clear()


def main():
    project = Path(__file__).resolve().parent
    profile = os.getenv("RESQ_GUI_PROFILE") == "1"
    env = os.environ.copy()
    args = [*GZ, "sim", "-g", "--gui-config", str(project/"boxed_irbid/orbit.config")]
    if profile:
        env["QT_LOGGING_RULES"] = "qt.scenegraph.time.renderloop=true"
        env["QT_FORCE_STDERR_LOGGING"] = "1"
        args.extend(["-v", "4"])
    gui = subprocess.Popen(args, env=env, stdout=subprocess.PIPE if profile else None)
    if profile:
        threading.Thread(target=report_frames, args=(gui.stdout,), daemon=True).start()
    Path(__file__).with_name('.irbid_gui').write_text(str(gui.pid))
    controller = subprocess.Popen(["pixi", "run", "--manifest-path", str(project/"pixi.toml"),
                                   "python", "-u", str(project/"irbid_orbit.py"), str(gui.pid)],
                                  cwd=project)
    try:
        while gui.poll() is None:
            if controller.poll() is not None:
                raise RuntimeError("Irbid input controller stopped")
            time.sleep(.25)
    finally:
        if gui.poll() is None:
            gui.terminate()
        if controller.poll() is None:
            controller.terminate()
    return gui.returncode


if __name__ == "__main__":
    sys.exit(main())
