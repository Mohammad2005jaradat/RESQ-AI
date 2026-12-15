#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/resq_final"
if [[ "${1:-}" == offline ]]; then
 export RESQ_MODE=offline RESQ_IRBID_VISION=0 RESQ_RUNTIME="${RESQ_RUNTIME:-$PWD/runtime/offline}"
 exec "${RESQ_PYTHON:-python3}" -m agent_phase2.run
fi
source /opt/ros/jazzy/setup.bash
export RESQ_MODE=compact RESQ_IRBID_VISION=0 ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-43}" GZ_PARTITION="${GZ_PARTITION:-resq_final}"
export RESQ_RUNTIME="${RESQ_RUNTIME:-$PWD/runtime/compact}" RESQ_PORT="${RESQ_PORT:-8765}" RESQ_TOOL_PORT="${RESQ_TOOL_PORT:-8766}"
export RESQ_BRIDGE_TOKEN="$(/usr/bin/python3 -c 'import secrets; print(secrets.token_hex(32))')"
/usr/bin/python3 -c 'import rclpy,cv2,numpy'
mkdir -p "$RESQ_RUNTIME/logs"
pids=()
cleanup(){ trap - EXIT INT TERM; for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done; wait || true; }
trap cleanup EXIT
trap 'exit 130' INT TERM
/usr/bin/python3 -u -m agent_phase2.run >"$RESQ_RUNTIME/logs/backend.log" 2>&1 & pids+=("$!")
for ((i=0;i<80;i++)); do if curl -fsS "http://127.0.0.1:$RESQ_PORT/health" >/dev/null 2>&1; then break; fi; sleep .25; done
curl -fsS "http://127.0.0.1:$RESQ_PORT/health" >/dev/null || { echo 'Backend failed. Inspect logs.'; exit 1; }
if [[ "${RESQ_HEADLESS:-0}" == 1 ]]; then
 gz sim -s -r --headless-rendering simulation/worlds/resq_city.sdf >"$RESQ_RUNTIME/logs/gazebo.log" 2>&1 & pids+=("$!")
else
 gz sim -r simulation/worlds/resq_city.sdf >"$RESQ_RUNTIME/logs/gazebo.log" 2>&1 & pids+=("$!")
fi
bash simulation/bridge.sh >"$RESQ_RUNTIME/logs/ros_bridge.log" 2>&1 & pids+=("$!")
/usr/bin/python3 -u -m agent_phase2.camera_node >"$RESQ_RUNTIME/logs/cameras.log" 2>&1 & pids+=("$!")
/usr/bin/python3 -u simulation/controller.py compact >"$RESQ_RUNTIME/logs/controller.log" 2>&1 & pids+=("$!")
echo "RESQ AI: http://127.0.0.1:$RESQ_PORT — wait for live camera tiles. Logs: $RESQ_RUNTIME/logs"
while true; do for pid in "${pids[@]}"; do kill -0 "$pid" 2>/dev/null || { echo 'A process stopped. Inspect logs.'; exit 1; }; done; sleep 2; done
