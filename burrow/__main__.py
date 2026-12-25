import sys

from burrow import __version__

USAGE = "usage: python3 -m burrow version"


def main(argv):
    if argv == ["version"]:
        print(__version__)
        return 0
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
