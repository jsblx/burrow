import sys

from burrow import __version__, config, vpn

USAGE = ("usage: python3 -m burrow version | "
         "vpn status|exit-on|exit-off|leave")


def _yes(value):
    return "yes" if value else "no"


def _show_status(provider):
    status = provider.status()
    print(f"Set up: {_yes(status.joined)}")
    print(f"Connected: {_yes(status.connected)}")
    print(f"Home internet: {'on' if status.exit_on else 'off'}")
    for label, value in (("Name", status.name), ("Address", status.address),
                         ("Note", status.detail)):
        if value:
            print(f"{label}: {value}")


VPN_ACTIONS = {
    "status": _show_status,
    "exit-on": lambda provider: provider.set_exit(True),
    "exit-off": lambda provider: provider.set_exit(False),
    "leave": lambda provider: provider.leave(),
}


def _vpn(action):
    try:
        action(vpn.get(config.load()["provider"]))
    except (config.ConfigError, vpn.VpnError) as error:
        print(f"Didn't work: {error}")
        return 1
    print("Worked")
    return 0


def main(argv):
    if argv == ["version"]:
        print(__version__)
        return 0
    if len(argv) == 2 and argv[0] == "vpn" and argv[1] in VPN_ACTIONS:
        return _vpn(VPN_ACTIONS[argv[1]])
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
