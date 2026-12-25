"""Every file path in burrow is built here, so tests can move the root."""
import os
from pathlib import Path


def root():
    return Path(os.environ.get("BURROW_ROOT", "/"))


def p(*parts):
    """Join parts under the root; a leading slash does not escape it."""
    return root().joinpath(*(str(part).lstrip("/") for part in parts))


def under_root(path):
    """A path already under the root is kept; any other is moved there."""
    path = Path(os.path.abspath(path))
    if path.is_relative_to(os.path.abspath(root())):
        return path
    return p(path)
