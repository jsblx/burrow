# burrow

A small home VPN node: devices away from home send their internet traffic
through it. See [docs/design.md](docs/design.md).

    python3 -m burrow version          # print the version
    python3 -m burrow health           # say how the node is doing; exit 0 if working
    python3 -m burrow light --cycles N # show the health on the board's light
    python3 -m burrow checkin          # send one check-in; does nothing if not set up
    python3 -m burrow vpn status       # show the connection
    python3 -m burrow vpn exit-on      # turn Home internet on
    python3 -m burrow vpn exit-off     # turn Home internet off
    python3 -m burrow vpn leave        # remove this node from the VPN
    python3 -m burrow setup --dir <mounted card> --provider fake \
        --key <setup key> --node-name home-1 --timezone UTC \
        [--checkin-url https://...] --label MAIN|SPARE
    sh tests/run.sh                    # run the tests (needs pytest)

The `vpn` commands use the provider named in `etc/burrow/config.json` and end
with `Worked` or `Didn't work: ...`. `fake`, `tailscale` and `nordvpn` work so
far; the last two need the program of the same name installed and have not yet
been tried against a real account.

With `nordvpn`, permissions are set for each linked device. After linking a new
phone or TV box, run `python3 -m burrow vpn exit-on` again: it lets the new
device use Home internet and blocks it from the rest of the home network.

`setup` puts the setup files into a folder that already exists. It does not
write a disk image, and it does not check that the folder is a card.

Paths are taken under `BURROW_ROOT` (default `/`); when it is set, `setup`
takes a folder outside it as a path under it.

Releases of burrow are signed with a key pair. Make the key pair outside this
project folder, so that the private key can never be published with the project.
