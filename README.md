# Irbid RESQ | Gazebo Harmonic and ROS 2 Jazzy

A Windows simulation of urban traffic, pedestrians and emergency scenarios in Irbid, Jordan. The operator dashboard and simulated departments are local test services. Keep actions inside the sandbox and require human approval.

## Windows 11 quick start

1. Install Pixi. The included environments/gz-ws and environments/r2j folders contain the Windows manifests and lockfiles from the development setup. On a new machine copy each folder to the matching location under %USERPROFILE% and run `pixi install` inside each. Preserve any existing working environments.
2. Install the ROS 2 Jazzy Windows binaries separately. The launcher expects `%USERPROFILE%\r2j\ros2-windows\local_setup.bat`. See [Windows setup](IRBID_WINDOWS.md) and the [Arabic guide](RESQ_ROS2_Gazebo_AR.pdf).
3. Open Command Prompt at the repository root and run `pixi install`, then `run_resq.bat`. Wait for the server to load. In a second prompt run `run_resq.bat viewer`. Start only one server.
4. Open the [dashboard](http://127.0.0.1:8765/) and [sandbox](http://127.0.0.1:8766/departments). Run `run_resq.bat test` from a fresh prompt after startup.

## Project files

- [RESQ operator guide, mouse controls and FPS measurement](RESQ_WINDOWS.md)
- [Scenarios, agent, detection, dashboard and tests](RESQ_AI_ROS2/README.md)
- [Map registration, sources and attribution](BOXED_IRBID.md)
- `boxed_irbid/` contains the prepared worlds, terrain, textures, meshes and routes. Keep the directory structure intact. The separate root world uses the root irbid_meshes folder.

The prepared scene works without the large raw raster and building caches. To rebuild, extract the optional Irbid-Source-Data.zip into the root or let `pixi run python boxed_world.py` download its default inputs. The additional irbid_rgb.tif is an optional local file. Keep the raw archive outside Git.

Map data includes OpenStreetMap contributors (ODbL), Microsoft building footprints and modified Copernicus Sentinel and elevation data. See [source notes](BOXED_IRBID.md) before redistributing data.
