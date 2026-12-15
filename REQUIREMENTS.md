# RESQ AI | Software requirements

The project has three execution profiles. Do not mix their Python interpreters or run two stacks on the same ports/domain.

| Profile | OS / versions | Simulator | Agent environment |
|---|---|---|---|
| Irbid (preferred for the existing team demo) | Windows 11 x64; ROS 2 Jazzy Windows binaries; Gazebo Harmonic / gz-sim 8; Pixi | Original boxed Irbid world, original traffic and Gazebo Python worker | Original ROS Python interpreter; NumPy from its environment; OpenCV headless 4.11.0.86 in project `.winlibs` |
| Compact live | Ubuntu 24.04 LTS x86-64; ROS 2 Jazzy; Gazebo Harmonic / gz-sim 8 | Included three-zone SDF and `ros_gz_bridge` | Ubuntu system Python 3.12, `python3-opencv`, `python3-numpy` |
| Container | Linux Docker Engine / Windows Docker Desktop with WSL2 Linux containers; Compose v2 | Compact world, ROS Jazzy, Gazebo Harmonic | Ubuntu system Python in ROS image |
| Offline evidence only | Windows/Linux, Python 3.10–3.13 | None | `requirements.txt` (NumPy and OpenCV) |

The core Python application uses the standard library (`http.server`, `sqlite3`, `urllib`, `threading`, `heapq`, etc.), NumPy, OpenCV and a modern Chromium/Firefox browser. ROS runtime imports `rclpy`, `sensor_msgs`, `std_msgs`, `std_srvs`, `rosgraph_msgs`. These are ROS distribution packages, not pip packages. SQLite must support JSON functions. No paid LLM, GPU inference, API key or external emergency credentials. Gazebo rendering requires a compatible graphics driver / EGL (or a desktop session); CPU-only headless rendering may not work on all systems.

## Native Windows / original Irbid

1. Install Git, Pixi, and the existing repository's ROS Jazzy and Gazebo Harmonic environments. Preserve `setup.bat`, `setup.ps1`, `setup_resq.bat`, `run_resq.bat`, the root `pixi.toml` and `pixi.lock`, `environments/r2j`, `environments/gz-ws`, `boxed_irbid/`, `RESQ_AI_ROS2/` and original map files. Follow `IRBID_WINDOWS.md` and `RESQ_WINDOWS.md` from the original checkout; the existing scripts expect `%USERPROFILE%\r2j\ros2-windows\local_setup.bat` and `%USERPROFILE%\gz-ws\pixi.toml`.
2. The original Pixi project specifies Python >=3.11,<3.14, Shapely >=2.1,<3, rasterio >=1.4, Pillow >=10, NetworkX >=3, and Windows gz-transport13-python >=13.7.1,<14 / gz-msgs10-python >=10.4.0,<11. Keep the original lockfiles, not arbitrary pip replacements for these dependencies. The original ROS distribution controls the ROS interpreter ABI.
3. In PowerShell, run `powershell -NoProfile -File .\setup_final.ps1`. If execution policy requires, use an approved local policy or run `pixi install` and `call setup_resq.bat` in CMD instead; do not disable machine security settings. In CMD run `run_final.bat` (and optionally `run_resq.bat viewer` in a second CMD). The new launcher checks original inputs and uses a separate runtime.

## Ubuntu / compact world

Install ROS 2 Jazzy using https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html and Gazebo integration per https://gazebosim.org/docs/harmonic/ros_installation/. Then from repository root:

```sh
bash setup_final.sh
bash run_final.sh
```

If running headless, `RESQ_HEADLESS=1 bash run_final.sh`. The compact model is not the geographic Irbid model; the same agent and website operate on its three cameras. For other distributions, use Ubuntu 24.04 or Docker rather than mixing ROS binary versions. A normal desktop run is the recommended fallback if EGL fails.

## Docker (compact ROS/Gazebo profile)

```sh
docker compose -f compose.resq.yaml up --build
# after use:
docker compose -f compose.resq.yaml down
```

Visit http://127.0.0.1:8765. The HTTP port is bound to loopback on the host; the tools process is internal. The named volume stores only test runtime data. Docker Desktop requires Linux containers/WSL2. If headless Gazebo cannot initialize EGL, use the native desktop profile; do not claim a live demo passed if the cameras are missing. `docker compose ... down -v` removes the test runtime volume; do that only if you intend to discard all local test history. No Docker engine, Windows host or Gazebo runtime was available in the development environment, so build and live acceptance are pending. Exact installed apt package revisions depend on the ROS apt repository; record `dpkg-query -W` on the final machine.

## Offline evidence fallback (not a ROS demo)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
RESQ_PYTHON="$PWD/.venv/bin/python" bash run_final.sh offline
```

Windows CMD: `py -3 -m pip install -r requirements.txt` then `run_final.bat offline`. No simulator movement is performed in this mode. Use it only to show agent review, editing and test delivery when ROS fails, clearly labeled offline.

Development checks ran with Python 3.13, OpenCV 4.13.0 and NumPy 2.3.5 (preinstalled in the execution environment). The documented Windows pin and Ubuntu apt version were not installed or exercised here. Verify the VP8 WebM encoder on the target platform before judging.

For optional PDF regeneration, install `python -m pip install -r requirements-docs.txt`. The existing PDFs do not require this dependency to run the project.
