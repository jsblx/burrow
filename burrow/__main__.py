import argparse
import sys
import time

from burrow import (__version__, browser, checkin, compare, config, firewall,
                    firststart, health, light, release, restart, setup_tool,
                    standin, statuspage, vpn, words)
from burrow.run import run

_STATUS_PORT = 80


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


class _Parser(argparse.ArgumentParser):
    """Leaves the wording of a wrong command line to words.USAGE."""

    def error(self, message):
        raise ValueError


def _setup(argv):
    parser = _Parser(add_help=False, allow_abbrev=False)
    for name in ("--dir", "--provider", "--key", "--node-name", "--timezone",
                 "--label"):
        parser.add_argument(name, required=True)
    parser.add_argument("--checkin-url", default="")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _usage()
    try:
        setup_tool.prepare(args.dir, args.provider, args.key, args.node_name,
                           args.timezone, args.checkin_url, args.label)
    except setup_tool.SetupError as error:
        print(error)
        return 1
    print(words.WORKED)
    return 0


def _standin(argv):
    parser = _Parser(add_help=False, allow_abbrev=False)
    parser.add_argument("--root", required=True)
    parser.add_argument("--provider", default="fake")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _usage()
    try:
        state = standin.set_up(args.root, args.provider)
    except standin.StandinError as error:
        print(error)
        return 1
    print(words.WORKED)
    print(state.words)
    return 0 if state.state == "working" else 1


def _number(text):
    """Return text as a whole number, or unchanged for record() to refuse."""
    try:
        return int(text)
    except ValueError:
        return text


def _compare_record(provider, check_id, answer, note, taps=None):
    compare.record(provider, _number(check_id), answer == "yes", note,
                   None if taps is None else _number(taps))


def _compare_pick():
    result = compare.pick()
    if result.choice == compare.UNDECIDED:
        print(words.undecided(result.reason))
    else:
        print(words.picked(result.choice))


def _compare(action, *args):
    try:
        action(*args)
    except compare.CompareError as error:
        print(error)
        return 1
    print(words.WORKED)
    return 0


def _firewall(args):
    options = dict(zip(args[::2], args[1::2]))
    if len(args) != 4 or set(options) != {"--lan", "--vpn"}:
        return _usage()
    try:
        text = firewall.ruleset(options["--lan"], options["--vpn"])
    except firewall.FirewallError as error:
        print(error, file=sys.stderr)
        return 2
    sys.stdout.write(text)
    return 0


def _usage():
    print(words.USAGE, file=sys.stderr)
    return 2


def _health():
    result = health.evaluate(time.time())
    print(result.words)
    return 0 if result.state == "working" else 1


def _checkin():
    try:
        cfg = config.load()
    except config.ConfigError as error:
        print(error)
        return 1
    url = checkin.build(cfg, health.evaluate(time.time()))
    if url is None:
        print(words.CHECKIN_NOT_SET_UP)
        return 0
    if not checkin.send(url):
        print(words.FAILED_CHECKIN)
        return 1
    print(words.WORKED)
    return 0


def _light(argv, sleep):
    parser = _Parser(add_help=False, allow_abbrev=False)
    parser.add_argument("--cycles", type=int, required=True)
    try:
        args = parser.parse_args(argv)
    except ValueError:
        return _usage()
    if args.cycles < 0:
        return _usage()
    light.play(args.cycles, sleep)
    return 0


def _release(outcome):
    print(outcome.message)
    if not outcome.ok:
        return 1
    release.restart_services()
    return 0


def _watch():
    """The two jobs a timer runs; one that fails does not stop the other."""
    now = time.time()
    code = 0
    # The browser first: a restart may follow at once.
    try:
        browser.reap(now)
    except browser.BrowserError as error:
        print(error)
        code = 1
    restart.check(health.evaluate(now), now)
    if code == 0:
        print(words.WORKED)
    return code


def _status_page():
    """Serve the status page on the private network's address until stopped."""
    try:
        address = vpn.get(config.load()["provider"]).status().address
    except (config.ConfigError, vpn.VpnError) as error:
        print(error)
        return 1
    if not address:
        # Never serve("") or every address: the home network must not see it.
        print(words.FAILED_NOT_SET_UP)
        return 1
    try:
        statuspage.serve(address, _STATUS_PORT)
    except OSError:
        print(words.FAILED_SHARE)
        return 1
    return 0


def _browser_check(part):
    try:
        browser.command(part)
    except browser.BrowserError as error:
        print(error)
        return 1
    print(words.WORKED)
    return 0


def _browser_run(part):
    """Run the configured command and stay until it ends."""
    try:
        argv = browser.command(part)
    except browser.BrowserError as error:
        print(error)
        return 1
    try:
        code = run(argv, timeout=None, capture=False).code
    except OSError:
        print(words.FAILED_BROWSER_START)
        return 1
    # Below zero means ended by a signal, which is not an exit code.
    return code if code >= 0 else 1


def _first_start():
    result = firststart.run_first_start()
    if result in (firststart.ALREADY, words.WORKED):
        print(words.WORKED)
        return 0
    print(result)
    return 1


def main(argv, sleep=time.sleep):
    if argv == ["version"]:
        print(__version__)
        return 0
    if argv == ["health"]:
        return _health()
    if argv == ["checkin"]:
        return _checkin()
    if argv == ["first-start"]:
        return _first_start()
    if argv == ["watch"]:
        return _watch()
    if argv == ["status-page"]:
        return _status_page()
    if len(argv) == 2 and argv[1] in browser.PARTS:
        if argv[0] == "browser-check":
            return _browser_check(argv[1])
        if argv[0] == "browser-run":
            return _browser_run(argv[1])
    if len(argv) == 2 and argv[0] == "vpn" and argv[1] in VPN_ACTIONS:
        return _vpn(VPN_ACTIONS[argv[1]])
    if argv[:1] == ["setup"]:
        return _setup(argv[1:])
    if argv[:1] == ["standin"]:
        return _standin(argv[1:])
    if argv[:1] == ["firewall"]:
        return _firewall(argv[1:])
    if argv[:1] == ["light"]:
        return _light(argv[1:], sleep)
    if argv == ["compare", "pick"]:
        return _compare(_compare_pick)
    if (argv[:2] == ["compare", "record"] and len(argv) in (6, 8)
            and argv[4] in ("yes", "no")
            and (len(argv) == 6 or argv[6] == "--taps")):
        # argv[6] is the word --taps itself; the count follows it.
        return _compare(_compare_record, *argv[2:6], *argv[7:])
    if len(argv) == 2 and argv[0] == "update":
        return _release(release.install(argv[1]))
    if argv == ["go-back"]:
        return _release(release.go_back())
    return _usage()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
