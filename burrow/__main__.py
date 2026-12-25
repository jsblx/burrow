import sys

from burrow import __version__, config, vpn, words


def _yes(value):
    return words.YES if value else words.NO


def _show_status(provider):
    status = provider.status()
    print(words.status_line(words.SET_UP, _yes(status.joined)))
    print(words.status_line(words.CONNECTED, _yes(status.connected)))
    print(words.status_line(words.HOME_INTERNET,
                            words.ON if status.exit_on else words.OFF))
    for label, value in ((words.NAME, status.name),
                         (words.ADDRESS, status.address),
                         (words.NOTE, status.detail)):
        if value:
            print(words.status_line(label, value))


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
        # Both carry a whole sentence from words.
        print(error)
        return 1
    print(words.WORKED)
    return 0


def main(argv):
    if argv == ["version"]:
        print(__version__)
        return 0
    if len(argv) == 2 and argv[0] == "vpn" and argv[1] in VPN_ACTIONS:
        return _vpn(VPN_ACTIONS[argv[1]])
    print(words.USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
