"""No test may reach the owner's desktop. One of them once told the owner that a task had waited."""

import os
import tempfile
from pathlib import Path

NOTICES = Path(tempfile.mkdtemp(prefix="notices-"))
_stand_in = NOTICES / "notify-send"
_stand_in.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{NOTICES}/sent.txt"\n')
_stand_in.chmod(0o755)
# For every program that a test starts as well. Without the bus, no other way leads there either.
os.environ["PATH"] = f"{NOTICES}{os.pathsep}{os.environ['PATH']}"
os.environ["DBUS_SESSION_BUS_ADDRESS"] = "disabled:"
