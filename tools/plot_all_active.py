#!/usr/bin/env python3
"""Build the figures included by both current manuscripts."""
from pathlib import Path
import subprocess
import sys

TOOLS = Path(__file__).resolve().parent


def main() -> None:
    for script in (
        "plot_runtime_arch.py",
        "plot_input_response_timeline.py",
        "plot_vehicle_backbones.py",
        "plot_vehicle_frame_traces.py",
        "plot_load_setup.py",
        "plot_runtime_load.py",
        "plot_ring_submission_frame.py",
        "plot_frer_reliable_interaction.py",
    ):
        subprocess.run([sys.executable, str(TOOLS / script)], check=True)


if __name__ == "__main__":
    main()
