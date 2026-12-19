"""Host unittest hook integrating tools/smart_routing_lab tests into `python tools/project.py test`."""
from __future__ import annotations

from tools.smart_routing_lab.tests.test_protocol import AacpJavaParityTests, OpackCodecTests
from tools.smart_routing_lab.tests.test_replay import ReplayAndCaptureTests
from tools.smart_routing_lab.tests.test_simulator import SimulatorStateMachineTests

__all__ = [
    "OpackCodecTests",
    "AacpJavaParityTests",
    "ReplayAndCaptureTests",
    "SimulatorStateMachineTests",
]
