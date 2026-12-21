import os
import sys
from pathlib import Path


def register_nvidia_dlls():
    if sys.platform != "win32":
        return
    root = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    dirs = [str(p) for p in root.glob("*/bin") if p.is_dir()]
    for d in dirs:
        os.add_dll_directory(d)
    # Some libraries load these DLLs by name, which only searches PATH.
    os.environ["PATH"] = os.pathsep.join(dirs + [os.environ.get("PATH", "")])
