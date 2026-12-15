# RESQ AI | RoboCraft 2.0.0 – Phase Two

**Intelligent Emergency Detection and Response Agent**  
**Team:** GeomRavage | **Track:** Emergency & Crisis Management

RESQ AI uses ROS 2, Gazebo and computer vision to detect simulated emergencies, prioritize incidents and coordinate the appropriate response departments. A human dispatcher reviews, edits and approves the AI's plan before any test requests are sent. The system then coordinates staged responder arrivals, fire suppression, rescue, vehicle recovery and incident closure.

## 1. Installation and startup

Clone the Phase Two branch:

```bash
git clone --branch final-phase-two https://github.com/Mohammad2005jaradat/RESQ-AI.git
cd RESQ-AI
```

**Requirements:** ROS 2 Jazzy, Gazebo Harmonic, Python, OpenCV, NumPy, Git and a modern browser. Windows uses the original Pixi environment; Ubuntu 24.04 uses system Python 3.12. Docker Compose v2 is an alternative. See the [complete installation prerequisites and versions](REQUIREMENTS.md) and [Python dependencies](requirements.txt) before running.

### Windows 11 – original Irbid simulation (recommended)

Complete the original [Windows setup](RESQ_WINDOWS.md) and [Irbid setup](IRBID_WINDOWS.md) first. From the repository root, run in CMD:

```bat
powershell -NoProfile -File .\setup_final.ps1
run_final.bat
```

Optional: open a second CMD in the repository and run `run_resq.bat viewer` for the 3D city view. Do not run the original backend and the final backend simultaneously.

### Ubuntu 24.04 – compact Gazebo simulation

Install ROS 2 Jazzy and Gazebo integration as described in [REQUIREMENTS.md](REQUIREMENTS.md), then run:

```bash
bash setup_final.sh
bash run_final.sh
```

### Docker – compact Gazebo simulation

```bash
docker compose -f compose.resq.yaml up --build
```

Stop with `docker compose -f compose.resq.yaml down`. The Linux and Docker profiles use the compact three-zone world, not the full Irbid map. Compatible graphics/headless rendering is required.

### Open the system

- [Dispatcher website](http://127.0.0.1:8765/) – live cameras, scenario selection, AI proposals, approval and response tracking.
- [Department console](http://127.0.0.1:8765/departments) – received test requests and statuses.
- [System health](http://127.0.0.1:8765/health) – check that `edition` is `resq_final`.

Wait for the live camera feeds and simulator controller to connect before selecting a scenario. The links above work locally after startup; no public hosted instance is required.

## 2. Recommended judge test case

1. Select **Z1 → Two-car collision**, then click **Run in Gazebo**. The expected camera-based proposal is P2 (medical, traffic police and vehicle recovery). Verify the department inboxes are empty.
2. Add rescue using the department checkboxes, provide a reason and save the amendment. Uncheck **Start response automatically after approval** to hold the initial response for escalation. Click **Approve & send test requests**, confirm and check the department console.
3. Select **Add fire to approved collision** in Z1 and run it. Expect a P1 proposal under the same incident ID with firefighting and rescue included. The revised plan requires fresh approval.
4. Review the evidence, edit if needed, enable automatic response and approve. Observe the staged arrivals, scene control, fire suppression, synthetic patient transfer, vehicle clearance and responder departure.
5. When the operation reports `ready_to_close`, inspect the camera and click **Confirm closure** to release the simulated units.

The agent analyzes camera pixels, not the selected scenario label. Reject incorrect proposals; never approve a misclassification. Each plan revision requires explicit human approval. A failed tool or simulator acknowledgement stops response progression.

## 3. Available scenarios

| Scenario | Expected priority | Proposed response |
| --- | --- | --- |
| Two-car collision | P2 | Medical, traffic, recovery |
| Collision with fire | P1 | Medical, traffic, firefighting, rescue, recovery |
| Independent shop fire | P1 | Firefighting, rescue, medical |
| Overturned vehicle | P1 | Medical, rescue, traffic, recovery |
| Collision then escalation | P2 → P1 | Revised response and fresh approval |
| Simultaneous emergencies | P1 / P2 | Separate incidents and resource plans |
| Ambiguous steam | P3 | Human review |
| Normal traffic | None | No dispatch |

## 4. Architecture and repository files

**Gazebo cameras → ROS 2 → OpenCV → symbolic AI planner → human approval → local department HTTP service → simulated response → human closure.**

The agent uses a symbolic planning engine and priority rules rather than a paid LLM. Real local tool calls query the SQLite-backed resource/incident state, calculate routes and deliver approved test requests. No API key is required.

| Component | Files |
| --- | --- |
| AI and vision | [Agent](resq_final/agent_phase2/agent.py), [detector](resq_final/agent_phase2/vision.py), [ROS camera node](resq_final/agent_phase2/camera_node.py) |
| Human approval and lifecycle | [Workflow](resq_final/agent_phase2/workflow.py), [backend](resq_final/agent_phase2/final_app.py), [incident API](resq_final/agent_phase2/app.py), [storage](resq_final/agent_phase2/store.py) |
| External tools | [Tool service](resq_final/agent_phase2/tools_service.py), [transport](resq_final/agent_phase2/transport.py), [routing data](resq_final/agent_phase2/data/network.json) |
| Website | [Dispatcher](resq_final/agent_phase2/dashboard.html), [departments](resq_final/agent_phase2/departments.html), [backend launcher](resq_final/agent_phase2/run.py) |
| ROS 2 and Gazebo | [Simulation directory](resq_final/simulation/), [controller](resq_final/simulation/controller.py), [scenarios](resq_final/simulation/scenario.py), [response stages](resq_final/simulation/stages.py), [ROS bridge](resq_final/simulation/bridge.sh), [compact world](resq_final/simulation/worlds/resq_city.sdf) |
| Irbid integration | [Relay](resq_final/simulation/irbid_relay_final.py), [worker](resq_final/simulation/irbid_worker_final.py), [native wrapper](resq_final/simulation/irbid_native.bat), [original setup](setup.ps1), [ROS setup](setup_resq.bat), [viewer](run_resq.bat), [Pixi manifest](pixi.toml), [Pixi lock](pixi.lock) |
| Startup scripts | [Windows setup](setup_final.ps1), [Windows launcher](run_final.bat), [Linux setup](setup_final.sh), [Linux launcher](run_final.sh) |
| Dependencies and Docker | [Requirements](requirements.txt), [software guide](REQUIREMENTS.md), [Dockerfile](Dockerfile.resq), [Compose](compose.resq.yaml), [document dependencies](requirements-docs.txt) |
| Integration and privacy | [Merge helper](merge_final.py), [privacy checker](privacy_check.py), [extended README](README_FINAL.md) |

## 5. Testing and known limitations

After installing [Python requirements](requirements.txt) in a suitable Python environment, run from the repository root:

```bash
cd resq_final
python agent_phase2/tests/check.py
python agent_phase2/tests/check_camera.py
python agent_phase2/tests/check_approval.py
python tests/check_workflow.py
python tests/check_stages.py
```

See [agent tests](resq_final/agent_phase2/tests/), [workflow tests](resq_final/tests/) and [recorded test results](resq_final/docs/test_results.json). Development testing recorded 80 passing integration/approval/workflow checks and 30 controlled synthetic classification cases. Proxy images and test adapters were used; live Windows/Linux Gazebo, browser interactions and Docker execution require independent verification. The simulated response is staged choreography, not validated physical rescue, firefighting or real-world detection. Follow the [live acceptance checklist](resq_final/docs/ACCEPTANCE.md) before recording.

If ROS/Gazebo is unavailable, an offline evidence-only mode is described in [REQUIREMENTS.md](REQUIREMENTS.md). It demonstrates planning and approval, not live simulation.

## 6. Data and submission documents

Operational data is synthetic: three camera zones, ten fictional units, five departments, a fictional five-node/six-edge routing graph and 30 generated evaluation clips. Live frames and incidents are generated during simulation. The Irbid geographic background uses public map sources with attribution; see the [data source declaration](DATA_SOURCE.md). No real CCTV footage, identifiable patient records or actual emergency dispatches are used by the prototype. Original geographic assets require privacy and licensing review before submission.

- [Technical description (2-page PDF)](resq_final/docs/GeomRavage_Phase_Two_Technical_Description.pdf)
- [Data source statement (PDF)](resq_final/docs/GeomRavage_Phase_Two_Data_Source_Statement.pdf)
- [Demo and acceptance checklist](resq_final/docs/ACCEPTANCE.md)
- [Test results](resq_final/docs/test_results.json)
- **Demonstration video:** submitted separately through the competition portal after live verification (maximum 10 minutes; must show human approval).

All dispatches are local test messages. RESQ AI is a competition prototype, not an operational emergency service.
