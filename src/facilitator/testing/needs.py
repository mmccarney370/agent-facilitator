"""Tells tests what this machine has."""

import shutil
import subprocess

from facilitator.workspace.sandbox import IMAGE


def image_exists() -> bool:
    if shutil.which("docker") is None:
        return False
    argv = ["docker", "image", "inspect", IMAGE]
    return subprocess.run(argv, capture_output=True, check=False).returncode == 0
