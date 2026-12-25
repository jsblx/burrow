"""Tell an outside service how the node is doing; it speaks up on silence.

The request carries nothing about the node: only the address from the settings
says which node it is. That address is private, so it is never printed.
"""
import urllib.request

_TIMEOUT = 10
# Set so that the library does not send its own name and version.
_HEADERS = {"User-Agent": "check-in"}


def build(cfg, health):
    """Return the address to request, or None if check-in is not set up."""
    url = cfg["checkin_url"]
    if not url:
        return None
    return url if health.state == "working" else url + "/fail"


def send(url, opener=urllib.request.urlopen):
    """Request url; return True if that worked, False if not. Never raises."""
    try:
        request = urllib.request.Request(url, headers=_HEADERS)
        with opener(request, timeout=_TIMEOUT):
            return True
    except Exception:
        # Offline, refused, a bad address: the next check-in tries again.
        return False
