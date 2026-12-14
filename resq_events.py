"""Compatibility alias for the imported scenario implementation."""
import sys
from RESQ_AI_ROS2.simulation import scenario
sys.modules[__name__] = scenario
