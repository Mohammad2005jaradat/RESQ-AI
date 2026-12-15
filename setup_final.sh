#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -f /opt/ros/jazzy/setup.bash ]] || { echo 'Install ROS 2 Jazzy for Ubuntu 24.04 first (see REQUIREMENTS.md)'; exit 1; }
sudo apt-get update
sudo apt-get install -y ros-jazzy-ros-gz python3-opencv python3-numpy curl xvfb libgl1-mesa-dri
