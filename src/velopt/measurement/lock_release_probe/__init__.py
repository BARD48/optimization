"""Does a call let other threads run meanwhile, or does it keep the interpreter's lock?"""

from velopt.measurement.lock_release_probe.optimized import LockRelease, releases_lock

__all__ = ["LockRelease", "releases_lock"]
