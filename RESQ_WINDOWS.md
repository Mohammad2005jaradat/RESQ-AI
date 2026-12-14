# RESQ on native Windows

The original Irbid launcher remains on ROS domain 42 and Gazebo partition irbid_box. RESQ uses domain 43, partition resq_live and the project relay. Keep the domains separate. Run commands from the repository root in Command Prompt. The installed ROS environment lives in %USERPROFILE%\r2j and the Gazebo manifest in %USERPROFILE%\gz-ws. These are local test services. Never connect them to emergency services.

## Operator workflow

1. Start once with `run_resq.bat`. Wait for the map to load. This starts headless Gazebo, traffic, the bridge, the camera process and the dashboard. Use `run_resq.bat viewer` in another clean prompt for optional 3D viewing. Use Ctrl+C in component consoles to stop foreground processes. Do not launch two stacks on the same domain.
2. Visit [operator](http://127.0.0.1:8765/) and [sandbox departments](http://127.0.0.1:8766/departments). Only a human should approve current proposals. Reject or close test proposals after review. Reset removes staged actors, preserving the human incident record. A normal frame never closes it automatically.
3. In a separate prompt run `call setup_resq.bat`, then use these commands.

```cmd
ros2 topic list -t
ros2 topic hz /resq/Z2/image
ros2 service call /irbid/get_state std_srvs/srv/Trigger {}
python RESQ_AI_ROS2/simulation/scenario.py simultaneous --ros
python RESQ_AI_ROS2/simulation/scenario.py reset --zone Z1 --ros
python RESQ_AI_ROS2/simulation/scenario.py reset --zone Z2 --ros
python RESQ_AI_ROS2/simulation/scenario.py normal --zone Z3 --ros
```

Stop hz with Ctrl+C. In PowerShell use `cmd /k "call setup_resq.bat"`. VS Code Run Task provides RESQ Launch, RESQ Viewer, RESQ Trigger and RESQ Verify. Run `run_resq.bat test` only after sensors start. The ROS checks need a live server. The other checks use disposable databases or mocked movement.

## Source and behavior

The uploaded ZIP contains the executable scenario definitions in simulation/scenario.py. No separate external timeline file was present. Its ten commands are normal, steam, overturned, collision, collision-fire, fire, escalation, add-fire, simultaneous and reset. The default zone is Z1. Simultaneous starts Z1 collision and Z2 shop fire concurrently. Escalation stages contact and waits for a human P2 approval before a separate add-fire command. Commands execute sequentially on /irbid/command as JSON in std_msgs/String, e.g. {"zone":"Z1","event":"collision"}. Inspect /irbid/state for scenario status, zone frames, XYZ positions and simulation seconds. Original scripted delays are wall-clock sleeps. Contact uses 12 steps of 120 ms after a two-second reset. Normal uses 21 steps. This is staged kinematics, with independent background traffic. The compact resq_city.sdf is still available for the standalone Gazebo demonstration. The Windows launcher uses boxed_irbid/irbid_multi.sdf and remaps the three stage frames to straight Irbid route segments. The zone names, response graph and ETA remain fictional.

Camera observations are independent of scenario labels. The camera node uses sampled image windows for inference and writes JPEG previews and VP8 evidence clips locally. The dashboard shows sampled previews, not every ROS frame. Scores are the fraction of frames containing the cue. Congestion uses a separate heuristic score based on at least four vehicles below 1.2 m/s within 35 metres for three simulated seconds. Coordinates identify camera zones, not precise incident points. These simulation-specific heuristics can misclassify vehicles, shadows, buildings and gray surfaces. Review footage before any decision. Local SQLite inboxes require approval for the exact revision. No automatic approval or external delivery is implemented. Live runtime is under %LOCALAPPDATA%\RESQ_Irbid\live.

## Performance

In a fresh cmd set RESQ_WIDTH to 320, 480, 640, 960 or 1280, RESQ_FPS to 1–60 and RESQ_ANALYSIS_HZ to 1–60 before running. Defaults are 640 × 360, 30 per simulated second and an analysis cap of 8. RESQ_FAST=1 disables shadows and uses 8.33 ms physics steps in the separate sensor world. Set it to 0 for original lighting and steps. The worker drops superseded frames and sends binary RGB payloads after JSON headers. The bridge publishes rgb8 and matching pinhole camera metadata for Z1–Z3. It preserves /clock, /irbid/state, /irbid/get_state and /irbid/command. This is a project relay, not a general ros_gz installation.

Earlier measurements at 640 � 360 and 30 Hz on this Windows machine while the original 550-actor world also ran. Before fast mode the three-camera trial gave 2.79 Hz on Z1. With fast mode, concurrent ros2 topic hz probes returned 12.818, 12.400 and 13.597 Hz for Z1, Z2 and Z3. A later dashboard sample was around 9–10 FPS. These are wall rates from short samples. They do not establish sustained 30–60 FPS. The service returned 550 baseline entities and the RGB message contained 691200 bytes. Tests included live simultaneous collision and fire, rollover, steam, normal and reset. The new congestion test is deterministic synthetic state. The approval tests use isolated inboxes.

## Mouse and traffic

Start one stack only. Left drag pans immediately. Hold left for 280 ms with less than two pixels of motion to orbit, then move vertically to tilt or horizontally to rotate. Middle drag or Shift + left drag orbits directly. Scroll or right drag zooms. WASD and the arrow keys pan. The viewer publishes offsets relative to the static terrain origin on /gui/track. Traffic follows scripted paths with speed variation, corner slowing and stopping distances. Walkers have procedural stride motion and endpoint pauses. Crashes include braking, rebound and staged rollover, not a rigid-body accident solver.


## Viewer performance

With the server running and the previous viewer closed, run these commands in a fresh Command Prompt.

    set RESQ_GUI_PROFILE=1
    run_resq.bat viewer

Ignore initial loading. Each subsequent sample counts Qt Quick render-loop completions over roughly ten seconds of wall time. The p95 and maximum are Qt frame intervals. These measurements cover GUI rendering, independent of ROS image rates and monitor refresh. Close the profiling viewer and start a normal viewer from a fresh prompt to disable detailed Qt logs.
