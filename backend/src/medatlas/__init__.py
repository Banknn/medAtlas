"""MedAtlas backend: a modular monolith (see docs/ARCHITECTURE.md)."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("medatlas")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0"
