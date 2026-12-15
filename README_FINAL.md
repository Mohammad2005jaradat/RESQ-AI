# RESQ AI | Phase Two final integration
**GeomRavage · Emergency & Crisis Management · RoboCraft 2.0.0**

RESQ AI is a local simulation of human-supervised emergency response. The operator selects a scenario in the browser, watches actual ROS camera previews, and reviews an AI plan created from pixel evidence. The dispatcher may add or remove departments, enter a reason, and approve or reject a specific revision. Approved requests are delivered to a separate local HTTP department inbox backed by SQLite. The simulator controller advances each response stage only after an acknowledgement. No real dispatch, diagnosis, physical rescue, emergency phone call, real person tracking or real CCTV access is implemented.

## Start here

**Merge into the existing `Mohammad2005jaradat/RESQ-AI` checkout**. The ZIP is an additive update, not a copy of the inaccessible original GitHub tree. Extract at repository root, retain all original files, then run `python merge_final.py` (or `py -3 merge_final.py` on Windows) to add this quick-start link to the original README and check original assets/scripts. If you use only the standalone compact profile you may extract into a new folder; the same script generates a root README. Review `git status`/`git diff` before committing. Do not delete the existing .ps1, .bat, Pixi, map, traffic or world files. The original source tree was not cloned in development; it is required for the native Irbid profile.

| Platform | Command from repository root |
|---|---|
| Windows 11 / original Irbid | `powershell -NoProfile -File .\setup_final.ps1` once; `run_final.bat` in CMD |
| Ubuntu 24.04 / compact Gazebo | `bash setup_final.sh` once; `bash run_final.sh` |
| Docker / compact Gazebo | `docker compose -f compose.resq.yaml up --build` |

See [REQUIREMENTS.md](REQUIREMENTS.md) for installation, versions, fallback and constraints. On the original Windows profile, optional separate 3D viewer: `run_resq.bat viewer` in a fresh CMD. Do not run the old server launcher alongside the final one. In the browser open **http://127.0.0.1:8765/**. Department console: **http://127.0.0.1:8765/departments** (same website, separate backend tool service). Wait for the camera tiles to say LIVE and the controller to connect. `/health` must report `edition: resq_final`; no Internet is required after installation and assets are prepared.

## Recommended judge case

1. In the website select Z1 and **Two-car collision** (or Collision then escalation). Click Run in Gazebo. Inspect actual camera previews and evidence video. The scene selection is sent only to the simulator controller. Expected P2 plan: medical, traffic/police and vehicle recovery. No requests yet.
2. Add rescue as a human amendment, enter a reason and save. The plan revision changes, tool queries calculate updated routes, and the previous revision cannot be approved. Uncheck **Start response automatically after approval** if demonstrating the escalation case. Approve and confirm. Open department console; show approved messages, then check the approved incident ID.
3. For escalation choose **Add fire to approved collision**, same zone, before starting response stages. New fire evidence should generate P1 under the same ID, with a fresh revision adding firefighting and rescue. Inspect the camera; do not approve incorrectly classified evidence. Keep auto-start checked and approve. The new approval supersedes previous requests.
4. The controller should bring response models into the scene, show a traffic marker, hide staged fire/smoke, transfer a synthetic patient marker, move the crashed vehicle models out of the road, and remove responders. Every stage requires an actual successful simulator command acknowledgement; a failed command stops progression. The displayed arrivals and cleanup are scripted kinematics, not physical vehicle navigation, emergency procedure or treatment.
5. After the operation shows `ready_to_close`, inspect the live camera and confirm closure. This releases simulated units. The original Irbid background traffic runs independently; the compact world can then run a normal-traffic case. Do not reset an active scene in the UI. To clear a rejected/no-dispatch case, confirm closure and select Reset closed scene.

If the agent omits a department, change the checkboxes and save a reason. The exact new plan requires approval. If a required department is removed, the test messages may be delivered but simulated response is held until a complete plan is amended and approved. Adding fire support permits a suppression stage, but towing requires observed vehicle evidence. All actions are for the test simulator. No real service endpoint exists.

## Other scene inputs

| Selection | Expected camera-based response (validate with actual rendered frames) |
|---|---|
| Two-car collision | P2: medical, traffic, tow |
| Collision with fire | P1: medical, traffic, fire, rescue, tow |
| Independent shop fire | P1: fire, rescue, medical |
| Overturned vehicle | P1: medical, rescue, traffic, tow |
| Ambiguous steam | P3 review, no automatic recommendation to dispatch |
| Normal traffic | No emergency |
| Simultaneous | Z1 collision and Z2 fire; distinct incident IDs, P1 sorted first |
| Escalation / Add fire | P2 collision, human-approved hold, then new evidence and P1 revision |

If detection is wrong, mark it for review or reject; never fabricate the outcome. A new camera observation is necessary for an emergency proposal. Human edit is a local simulation control, not credentialed real-world dispatch. Camera-based thresholds are heuristic and may require tuning on live Irbid and compact scenes. No automatic closure; stale camera evidence blocks approval.

## Architecture and files

`resq_final/agent_phase2`: symbolic goal planner, image detector, persistent store, external localhost HTTP routing/resource/notification tools, final HTTP app and website. `resq_final/simulation`: compact SDF, ROS bridge, controller, original Irbid relay/worker wrapper, staged responder models. Native original Irbid project files are retained at repository root. `resq_final/tests`: lifecycle and choreography contract tests; prior tests under `agent_phase2/tests`. `resq_final/docs`: technical PDF, data source declaration, test report and acceptance checklist. Root setup scripts, Dockerfile, Compose and requirements are added; no original scripts are removed. No credentials or runtime data should be committed.

## Automated tests (no ROS required)

After installing `requirements.txt`, from `resq_final`:

```sh
python -m compileall -q agent_phase2 simulation
python agent_phase2/tests/check.py
python agent_phase2/tests/check_camera.py
python agent_phase2/tests/check_approval.py
python tests/check_workflow.py
python tests/check_stages.py
```

The tests use real local HTTP and SQLite plus generated videos; workflow tests use a test controller acknowledgement, choreography tests use a spy adapter. They do not establish working live Gazebo rendering, correct Irbid calibration, Docker build or Windows startup. See [acceptance checklist](resq_final/docs/ACCEPTANCE.md). The browser navigation in the development environment was blocked, so verify UI interactions on your own machine. Do not film before live acceptance.

## Submission

Use the existing repository URL; give judges access if private. Upload the two-page technical PDF under `resq_final/docs/`. The direct run link is optional and must be left blank if the project is local only (localhost is not accessible to judges). Copy the data text from `DATA_SOURCE.md` into the portal. Record the real video (max 10 min) only after live validation; upload it as unlisted YouTube or a viewable Drive link. The competition's guide requires an actual system and does not allow simulated tool results posing as real; the test-only notifications here are real localhost HTTP transactions, but the simulator physics are staged and explicitly disclosed. Keep the original Phase One proposal and team contributions in the repo. Before submission, update the technical PDF with actual acceptance results and ensure the competition permits AI-assisted development.
