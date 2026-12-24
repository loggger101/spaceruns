"""Start drive.py with no console and outside any job object, then exit."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
exe = sys.executable.replace("pythonw.exe", "python.exe")
flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
out = open(os.path.join(HERE, "drive.out"), "a")
kw = dict(stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
          close_fds=True, cwd=HERE)
try:
    p = subprocess.Popen([exe, os.path.join(HERE, "drive.py")],
                         creationflags=flags | 0x01000000, **kw)  # BREAKAWAY
except OSError:
    p = subprocess.Popen([exe, os.path.join(HERE, "drive.py")],
                         creationflags=flags, **kw)
print(p.pid)
