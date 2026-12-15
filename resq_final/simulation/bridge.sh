#!/usr/bin/env bash
set -euo pipefail
exec ros2 run ros_gz_bridge parameter_bridge \
 '/resq/Z1/image@sensor_msgs/msg/Image[gz.msgs.Image' \
 '/resq/Z2/image@sensor_msgs/msg/Image[gz.msgs.Image' \
 '/resq/Z3/image@sensor_msgs/msg/Image[gz.msgs.Image'
