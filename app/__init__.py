"""Campus Room Status — real-time availability of campus rooms."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("campus-room-status")
except PackageNotFoundError:  # running from a source tree that was not installed
    __version__ = "0.0.0"
