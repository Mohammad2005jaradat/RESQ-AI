# Irbid on Windows

Run run_boxed_irbid.bat once from this folder. Wait for the initial geometry upload to finish. The GUI owns its mouse helper. Drag left immediately to pan, or hold still for 0.28 seconds before dragging left to orbit and tilt. Middle drag also orbits. Scroll to zoom or drag vertically with the right button. WASD moves horizontally. Gazebo interpolates poses over half a second. Direct gz sim with the SDF retains standard Gazebo controls.

## Local Python agent

Use the project Pixi environment and one scenario writer. From this folder run `pixi run python irbid_agent.py zones` to see the three road frames in metres, radians and grade. Use `pixi run python irbid_agent.py steam --zone Z1` then `pixi run python irbid_agent.py reset --zone Z1`. VS Code Run Task exposes the scenarios. With a running world use the following interface.

```python
from irbid_agent import Irbid
city = Irbid()
print(city.state())  # last observed simulation seconds and model XYZ in metres
city.run("normal", "Z2")
city.run("reset", "Z2")
```

resq_events.py and resq_assets.py adapt the local GeomRavage RESQ_AI scenario.py and make_world.py. They use staged actors independent of the background traffic. Z1 to Z3 are projected onto selected straight portions of the generated routes. These are simulation sites, with no claim that shops or incidents exist there. Escalation waits for a separate add-fire command. Reset clears a single zone. Simultaneous uses Z1 and Z2. No dashboard, perception feed or physical collision solver is included. The controller may recycle a stalled vehicle into a clear gap after six simulated seconds. Pedestrians move as rigid models on sidewalk paths.

## Installed Windows ROS 2 Jazzy

The isolated environment under %USERPROFILE%\r2j contains the official January 2026 Jazzy amd64 release, Pixi Python 3.12.3 and CMake 3.28.3. Gazebo Sim 8.16 remains under %USERPROFILE%\gz-ws. The project interpreter runs Gazebo Transport 13 and the scenario controller. The ROS interpreter runs rclpy with Fast DDS on local domain 42. Global Python and PATH are unchanged.

### Running

* For a cold start from a clean terminal, run `run_irbid_ros.bat start` once. It derives boxed_irbid/irbid_ros.sdf, starts Gazebo, GUI and traffic and attaches the relay. Wait for world loading before checking rates. Avoid a second server on irbid_box.
* With a camera server, traffic and relay already running, run `view_irbid.bat` to attach only the viewer. With only the relay missing, run `run_irbid_ros.bat`. The ordinary run_boxed_irbid.bat profile has no camera sensor.
* VS Code Terminal > Run Task offers Irbid Start ROS and Gazebo, Irbid Attach viewer and Irbid Verify ROS. Run the start task in its own terminal.
* In a separate PowerShell use `. .\setup.ps1` or in cmd use `call setup.bat`. Then run `ros2 topic list -t`, `ros2 topic hz /resq/Z1/image`, `ros2 topic hz /clock` or `python check_irbid_ros.py`. Stop each continuous CLI monitor with Ctrl+C. Keep launch and ROS CLI shells separate.

### Scope

This is a project-specific Windows bridge. The installed Windows distribution lacks ros_gz_bridge. Generic parameter_bridge operation would require a separate compatible build. The relay maps the registered world clock and pose stream plus a 640 x 360 RGB camera at the Z1 route frame, 18 m above the road, aimed down. The camera targets five frames per simulation second. Wall rates depend on rendering load. Calibration is derived from the configured 1.05 rad horizontal field of view. There is no TF tree.

* /resq/Z1/image and /resq/Z1/camera_info carry sensor_msgs Image and CameraInfo. /clock carries rosgraph_msgs Clock.
* /irbid/state is std_msgs String JSON with seconds and xyz. /irbid/get_state uses std_srvs Trigger for the most recent snapshot.
* /irbid/command accepts std_msgs String JSON such as `{"event":"steam","zone":"Z1"}` and `{"event":"reset","zone":"Z1"}`. Commands run sequentially. Use one scenario writer.
* To regenerate the sensor world manually run `pixi run python irbid_sensor_world.py` after the base build. Preserve boxed_irbid and all its resources together.

The ROS install uses [official Windows instructions](https://docs.ros.org/en/jazzy/Installation/Windows-Install-Binary.html) and the [Jazzy release](https://github.com/ros2/ros2/releases/tag/release-jazzy-20260128). On reinstall in a custom location, adjust the C:\pixi_ws Python shebang in the extracted Scripts/*-script.py files to the actual interpreter. The optional RTI Connext warning does not affect Fast DDS.
