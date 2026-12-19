import os
import time
from pathlib import Path

import msvcrt

_LOCK_RETRY_SECONDS = 0.05
_LOCK_WAIT_SECONDS = 30.0


def windows_lock(home: Path):
    home.mkdir(parents=True, exist_ok=True)
    lock_path = home / "a0lite.lock"
    return _Locked(lock_path)


class _Locked:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._handle = None
        self._locked = False

    def __enter__(self):
        deadline = time.monotonic() + _LOCK_WAIT_SECONDS
        handle = self._path.open("a+b")
        try:
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        # Final attempt on the existing handle
                        handle.seek(0)
                        try:
                            msvcrt.locking(
                                handle.fileno(), msvcrt.LK_NBLCK, 1
                            )
                        except OSError as exc:
                            handle.close()
                            raise TimeoutError(
                                f"timed out acquiring lock {self._path}"
                            ) from exc
                        break
                    time.sleep(_LOCK_RETRY_SECONDS)

            handle.seek(0)
            handle.truncate(0)
            handle.write(str(os.getpid()).encode("ascii"))
            handle.flush()
        except BaseException:
            handle.close()
            raise

        self._handle = handle
        self._locked = True
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._handle is not None:
            try:
                self._handle.seek(0)
                if self._locked:
                    msvcrt.locking(
                        self._handle.fileno(), msvcrt.LK_UNLCK, 1
                    )
            except OSError:
                pass
            finally:
                self._handle.close()
                self._handle = None
                self._locked = False
        return False
