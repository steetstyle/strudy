"""Serialize large local voice jobs on this computer. Locks are released on process exit."""
from contextlib import contextmanager
from pathlib import Path
import os
import sys
import time


@contextmanager
def gpu_slot():
    home=Path(os.environ.get("STRUDY_HOME", Path.home()/".strudy"))
    folder=home/"cache"/"jobs"
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/"gpu.lock").open("a+b") as lock:
        if lock.tell()==0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if sys.platform=="win32":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
                    break
                except PermissionError:
                    time.sleep(3)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX)
        yield
