# burrow: design brief

burrow turns a small always-on Linux computer (target: Raspberry Pi 5, 4 GB,
on a network cable) into a home "exit": phones and TV boxes away from home
send their internet traffic through it, so sites see the home's address.
It must be usable, movable and recoverable by a non-technical person.

## Rules
1. Replaceable VPN. Only `burrow/vpn/` may name a VPN vendor. Everything else
   uses five verbs: join, status, set_exit, publish, leave. Providers:
   `fake` (tests), `tailscale`, `nordvpn` (Meshnet).
2. The node only dials out. No router port forwarding. Wired network, DHCP.
3. Plain words. Anything a person sees says "Home internet", never vendor or
   technical words, and every step ends "Worked" or "Didn't work: do this".
4. No secrets left behind. The setup key is deleted after first start. The
   remote browser keeps no profile between sessions.
5. Python 3 standard library only. Every path is under `BURROW_ROOT`
   (default `/`), so everything runs in a temp directory in tests.
6. External programs are called through one runner, so tests substitute
   fake command-line tools. Tests need no network, hardware or account.

## Parts
- config: `etc/burrow/config.json`. Required: `provider` (`fake`, `tailscale`
  or `nordvpn`), `node_name` (1-30 of a-z, 0-9, hyphen), `timezone` (not
  empty) and `checkin_url` (empty, or starts `https://`). `owner_devices` (list
  of text) defaults to empty. Loading and saving both check these, and a save
  replaces the file in one step.
- words: every sentence a person sees is in `burrow/words.py`; other modules
  write none of their own. Failure messages are named `FAILED_...` (functions:
  `failed_...`) and read "Didn't work: <what>. <what to do>." A test rejects
  technical and vendor words.
- vpn: the boundary and providers.
- first-start: reads `boot/firmware/burrow-setup.json`, saves the settings
  without the key, joins, turns the exit on, overwrites the setup file without
  the key and deletes it, then writes `var/lib/burrow/first-start.done`. With
  that marker present it does nothing. After a failure there is no marker, so
  it can be run again; the setup file is kept unless the node had already
  joined and the key was being removed. If the power goes between removing the
  key and writing the marker, the next run sees that the node has joined and
  finishes.
- health: `burrow/health.py` gives one of three states (starting, working,
  problem), a problem code (1-5) and words. The first rule that fits wins:
  - setup not finished, computer up under 10 minutes: starting;
  - setup still not finished after that: problem 1;
  - not signed in, or the connection cannot be asked: problem 2;
  - no connection: problem 3;
  - Home internet switched off: problem 4;
  - otherwise: working.

  Starting and working have code 0. These rules do not use code 5.
- light: `burrow/light.py` shows the health on the board's green light
  (`sys/class/leds/ACT`). One cycle: starting is 1 s on, 1 s off; working is
  2 s steady on; problem code n is n flashes of 0.2 s on, 0.2 s off, then 1.5 s
  off. Health is asked again before every cycle. A board without the light is
  ignored.
- status page: `burrow/statuspage.py` shows the health in plain words, "You
  appear to be at: Home" when working, when the version in use was installed,
  and the version. Buttons: "Start browser", "Go back", and "Update now" only
  while an update file is in `var/lib/burrow/incoming/` (files ending `.sig`
  do not count; the newest file is installed and stays there). Each press ends
  with "Worked" or "Didn't work: ...", shown once; for the browser that line
  holds its address and password, so they are gone after the page is loaded
  again. A press is accepted only with the hidden value from the page's own
  form or the header `X-Burrow: 1`. "Start browser" compares the address the
  press came from with `owner_devices`. `serve(host, port)` listens on that one
  address, IPv4 or IPv6. `burrow-status.service` serves it on port 80 of the
  private network's address only, and keeps trying until there is one.
- check-in: `burrow/checkin.py` requests `checkin_url` when the node is working
  and `checkin_url` + `/fail` otherwise (starting included), with a 10 second
  limit and no data about the node. An empty `checkin_url` sends nothing. A
  timer runs it hourly, so that the outside service emails the owner on silence.
- restart policy: restarts the node after 30 minutes without a break of
  "no connection" (problem 3), at most once per 24 hours. Any other health
  starts the 30 minutes again, as does time when the node was off or the clock
  going back. `var/lib/burrow/restart.json` keeps when the problem was first
  seen and the last restart. The restart is noted before it is asked for, so
  one that fails is not tried again for 24 hours. A damaged record counts as a
  restart just made; if the record cannot be saved, there is no restart.
  `python3 -m burrow watch` calls `restart.check(health, now)` every 5 minutes.
- updates: operating-system security patches install automatically (config
  generated by burrow): Debian security origins only, unused dependencies
  removed, and a restart at 04:00 local time when a patch needs one. Packages
  from other sources, including Raspberry Pi's own, are not updated
  automatically. The same step turns on the hardware watchdog (15 s) and keeps
  the system log in memory only, so it is lost at each restart.
- releases: burrow's own releases live in `opt/burrow/releases/<version>` with
  `current` and `previous` links. A release is a `.tar.gz` with `VERSION` and
  the `burrow/` package at its top level, and only plain files and folders.
  "Update now" checks its signature, unpacks it, switches the links, and runs
  the new release's own `health` command; unless that says working, everything
  is put back. So an update is also undone if the node had a problem before
  it. "Go back" swaps the links. At most 3 releases are kept, always including
  the two linked ones. Never automatic. After a successful "Update now" or "Go
  back", the light and the status page are started again 10 seconds later, if
  their units are in `/etc/systemd/system/`.
- services: the systemd units in `system/` belong in `/etc/systemd/system/` and
  run burrow from `/opt/burrow/current`. First start runs when the network is
  up; the light and the status page are always started again; timers run
  check-in and `watch` (browser clean-up, then restart policy). The remote
  browser's two units are templates: their commands come from
  `etc/burrow/browser.env` (example: `system/browser.env`). Enable the three
  services with an `[Install]` section and the two timers; burrow starts the
  browser units itself.
- firewall: `burrow/firewall.py` builds the nftables rules, for IPv4 and
  IPv6. From the home network only SSH (TCP port 22) is let in, over IPv6 only
  from local addresses (`fe80::/10`, `fc00::/7`), plus the neighbour discovery
  and multicast listener query messages IPv6 needs. VPN devices may reach the
  node itself. Traffic from the VPN goes out to the internet with the
  home's address, over IPv6 too when the home has it, and never to private,
  link-local or IPv6 multicast addresses. Home devices with public IPv6
  addresses are blocked by next hop: only traffic handed to the router (next
  hop in `fe80::/10`) passes, so a changed home prefix needs no reload. Loading
  the rules replaces only burrow's own table (`inet burrow`). Key-only SSH is a
  setting of the SSH service, not of these rules.
  - Outside these rules, the node must have IPv6 forwarding on and still accept
    router announcements (`net.ipv6.conf.<lan>.accept_ra=2` when the kernel
    handles them), and the VPN must send both IPv4 and IPv6 to the node even
    when the home has no IPv6. Otherwise a device's IPv6 could go around it.
  - Not covered: a separate network behind the home router (such as a guest
    network) with public IPv6 addresses is reached through the router, so the
    router decides. The same holds in the rare home whose router announces its
    prefix as not directly reachable. A home that gives addresses only by
    DHCPv6 leaves the node on IPv4, because DHCPv6 replies are not let in.
- remote browser: started on demand, owner devices only, password, stops after
  30 idle minutes, profile wiped. Every start is a new session: starting again
  while one is running closes it and gives the same address, a new password and
  an empty profile. `var/lib/burrow/browser/session.json` keeps the start time,
  last-seen time, port (6080) and only a salted hash of the password
  (`pbkdf2_sha256$<rounds>$<salt, hex>$<hash, hex>`). The viewer must check
  passwords against that hash and call `browser.touch()` while in use. `watch`
  calls `browser.reap`; the viewer is not chosen yet.
- setup tool (laptop): checks the shape of the pasted key and prepares one card
  at a time. A device is refused if it is not removable, is over 256 GB
  (256,000,000,000 bytes), is a system disk, or if any of these is not known.
  Each card gets `burrow-setup.json` (`provider`, `node_name`, `timezone`,
  `checkin_url`, `key`) and a marker, `BURROW-MAIN.txt` or `BURROW-SPARE.txt`.
  The spare's name is the node name plus `-spare`, so a node name of more than
  24 characters cannot have a spare.
- stand-in harness: `python3 -m burrow standin --root <dir> [--provider ...]`
  makes the folders, writes the setup file with the setup tool, runs first
  start and prints the health. Once set up, it only prints the health. It
  refuses `/`, and a folder set up with another choice. `fake` needs no key;
  the others ask for it, so that it is not typed on the command line. The
  twelve comparison checks used to pick a provider are recorded with
  `compare record`. See [standin.md](standin.md).

## Recovery ladder
1. The node restarts itself; a failed start-up kernel falls back (OS feature).
2. "Go back" on the status page.
3. A person at the home swaps in the SPARE card.

## Not testable here (needs the owner)
Real accounts and keys, real command-line output of both VPN tools, phones,
TV box, a stand-in computer, the Pi itself (power cuts, card wear, watchdog,
speed, browser smoothness).
Also loading the firewall rules into the real nftables, and on the real home
connection: IPv6 out to the internet, home devices blocked by their public IPv6
address before and after a prefix change, and no IPv6 around the node when the
home has none.

## Still open
- Installing: nothing yet copies the units in `system/` and `browser.env` to
  the card, enables the units, or makes the first `opt/burrow/current` link
  that they start from. The units have not been loaded by a real systemd.
- Remote browser: the browser and viewer commands are to be chosen on real
  hardware. Their units run as root, as no other user is set up; decide the
  user when choosing the commands. No command offers the password check or
  `browser.touch()` to an outside program yet.
- Update signatures: "Update now" uses `openssl` with the public key
  `etc/burrow/release-key.pem` and the signature file `<archive>.sig`, and
  refuses every update without them. The key pair has not been made, and
  nothing puts the public key on the card.
- Update files: "Update now" on the status page installs the newest file in
  `var/lib/burrow/incoming/`; nothing puts files there yet.
- Owner devices: "Start browser" compares the address a request came from with
  `owner_devices`, so that list must hold device addresses until something
  turns addresses into names. Behind a local forwarder every request seems to
  come from the node itself, and the browser is then refused.
- Comparison: the pass rules of the twelve checks (`CHECK_..._RULE` in
  `burrow/words.py`) are a draft, to be confirmed before results are recorded.
- NordVPN: the command lines and output are assumed from documentation; the
  samples in `tests/fixtures/nordvpn/` are not real captures.
- Stand-in: a run inside a Linux machine with a real VPN has not been tried.
