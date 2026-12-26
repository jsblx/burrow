# burrow

A small home VPN node: devices away from home send their internet traffic
through it. See [docs/design.md](docs/design.md).

    python3 -m burrow version          # print the version
    python3 -m burrow update <archive> # install a burrow release
    python3 -m burrow go-back          # return to the release before it
    python3 -m burrow firewall --lan eth0 --vpn <name>   # print the firewall rules
    python3 -m burrow health           # say how the node is doing; exit 0 if working
    python3 -m burrow first-start      # set the node up from the card, once
    python3 -m burrow light --cycles N # show the health on the board's light
    python3 -m burrow checkin          # send one check-in; does nothing if not set up
    python3 -m burrow watch            # restart policy and browser clean-up, once
    python3 -m burrow status-page      # serve the status page until stopped
    python3 -m burrow browser-run browser|viewer    # used by the services
    python3 -m burrow browser-check browser|viewer  # is its command set?
    python3 -m burrow vpn status       # show the connection
    python3 -m burrow vpn exit-on      # turn Home internet on
    python3 -m burrow vpn exit-off     # turn Home internet off
    python3 -m burrow vpn leave        # remove this node from the VPN
    python3 -m burrow compare record CHOICE NUMBER yes|no NOTE [--taps COUNT]
    python3 -m burrow compare pick
    python3 -m burrow setup --dir <mounted card> --provider fake \
        --key <setup key> --node-name home-1 --timezone UTC \
        [--checkin-url https://...] --label MAIN|SPARE
    python3 -m burrow standin --root <dir> [--provider CHOICE]   # a node in one folder
    sh tests/run.sh                    # run the tests (needs pytest)

Paths are taken under `BURROW_ROOT` (default `/`); when it is set, `setup` and
`update` take a folder or archive outside it as a path under it.

## VPN

The `vpn` commands use the provider named in `etc/burrow/config.json` and end
with `Worked` or `Didn't work: ...`. `fake`, `tailscale` and `nordvpn` work so
far; the last two need the program of the same name installed and have not yet
been tried against a real account.

With `nordvpn`, permissions are set for each linked device. After linking a new
phone or TV box, run `python3 -m burrow vpn exit-on` again: it lets the new
device use Home internet and blocks it from the rest of the home network.

`compare record` saves the result of one of the twelve checks (NUMBER 1 to 12)
for a VPN choice, in `var/lib/burrow/compare.json`. Put a NOTE of several words
in quotes; `""` is allowed. Doing a check again replaces its earlier result in
the count. `compare pick` names the choice that passed all of checks 2, 6, 7, 8
and 10. If both did, the one with more passes wins, then the one with fewer
taps. Otherwise it says `Undecided` and why. It is also undecided if the tie
comes down to taps and they were not counted on the same checks for both.
It does not wait for all twelve checks, so record them all for both choices
before relying on the answer.

## Setting up

`setup` puts the setup files into a folder that already exists. It does not
write a disk image, and it does not check that the folder is a card.

`standin` sets up a whole node inside `<dir>` and says how it is; `CHOICE` is
`fake` unless given. See [docs/standin.md](docs/standin.md).

## Releases

Releases of burrow are signed. `update` needs `<archive>.sig` next to the
archive and the public key in `etc/burrow/release-key.pem`; otherwise it
refuses. To make the key pair once, and to sign a release, run these in a
folder outside this project, so that the private key can never be published
with the project (keep the private key off the node):

    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out private.pem
    openssl pkey -in private.pem -pubout -out release-key.pem
    openssl dgst -sha256 -sign private.pem -out <archive>.sig <archive>
