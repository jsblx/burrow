# burrow tasks

21 steps in all. Each is recorded here when its brief arrives.

| Step | Task | Status |
|------|------|--------|
| 1 | Skeleton and test runner | Done |
| 2 | Configuration: load and save `etc/burrow/config.json` | Done |
| 3 | Command runner and fake-tool helper | Done |
| 4 | VPN boundary and fake provider (needs 2, 3) | Done |
| 5 | Tailscale provider (needs 4) | Done |
| 6 | NordVPN Meshnet provider (needs 4); real output not captured yet | Done |
| 7 | Health model: `burrow/health.py` (needs 4) | Done |
| 8 | Light signals: `burrow/light.py` (needs 7) | Done; see note below |
| 9 | Check-in: `burrow/checkin.py` (needs 7) | Done; see note below |
| 10 | Plain-words catalogue (needs step 1) | Done; see note below |
| 11 | First start: `burrow/firststart.py` (needs 4, 7, 10) | Done; see note below |
| 12 | Firewall rules, IPv4 and IPv6: `burrow/firewall.py` and the `firewall` command (needs step 2) | Done |
| 13 | Restart policy: `burrow/restart.py` (needs 7) | Done; see note below |
| 14 | Releases, Update now and Go back: `burrow/release.py` (needs 3, 7, 10) | Done; see note below |
| 15 | Operating-system update settings (`burrow/osupdates.py`) | Done |
| 16 | Status page: `burrow/statuspage.py` (needs 7, 10, 14) | Done; see note below |
| 17 | Remote browser sessions: `burrow/browser.py` (needs 3, 4, 10) | Done; see note below |
| 18 | Service files: systemd units in `system/` and the `watch` command (needs 8, 9, 11, 13, 16, 17) | Done; see note below |
| 19 | Laptop setup tool, core logic: `burrow/setup_tool.py` (needs 2, 10) | Done |
| 20 | Stand-in harness: `burrow/standin.py` and the `standin` command (needs 11, 13, 14, 16, 17) | Done; see note below |
| 21 | Comparison record (`burrow/compare.py`; needs 1, 10) | Done; see note below |

Step 10 note: its brief also asks to move the "T7 words" into `burrow/words.py`.
T7 is step 7, the health model; its words are now in `burrow/words.py`.

Step 11 note: `system/burrow-first-start.service` (step 18) runs it at
power-on.

Step 17 note: step 18 added the two units and a timer that calls
`browser.reap`. Still open: the viewer, chosen on real hardware, must check
passwords against the hash in `session.json` and call `browser.touch()` while
in use. No command offers either to an outside program yet.

Step 9 note: `system/burrow-checkin.timer` (step 18) sends a check-in hourly.

Step 8 note: `system/burrow-light.service` (step 18) starts the light at
power-on and starts it again whenever it ends.

Step 13 note: `system/burrow-watch.timer` (step 18) calls the restart policy
every 5 minutes.

Step 18 note: still open, in no step received so far:
- nothing copies the units and `browser.env` to the card, enables them, or
  makes the first `opt/burrow/current` link that they start from;
- the browser and viewer commands are chosen on real hardware. Their units run
  as root, as no other user is set up; decide the user when choosing them;
- the units have not been loaded by a real systemd.

Step 21 note: the brief names the twelve checks but gives no pass rules. The
rules in `burrow/words.py` (`CHECK_..._RULE`) are a draft for the owner to
confirm before any results are recorded.

Step 14 note: the brief left open how `update` proves an archive genuine. It
uses `openssl` with a public key at `etc/burrow/release-key.pem` and a signature
file `<archive>.sig`; without them every update is refused. The owner still has
to make the key pair, and no step so far puts the public key on the card.
The services (step 18) start from `opt/burrow/current`, and `update` and
`go-back` start the running ones again.

Step 16 note: `system/burrow-status.service` (step 18) serves the page on the
private network address. "Start browser" gives `browser.start()` the address
the request came from, so `owner_devices` must hold the owner's device
addresses for now (or a later step must turn addresses into names). Behind a local forwarder every
request seems to come from the node itself, and the browser is then refused.
"Update now" installs the newest file in `var/lib/burrow/incoming/` and leaves
it there; no step so far puts files there.

Step 20 note: the text for `docs/standin.md` is in `docs/changes/JV-258.md`,
to be folded into the pages later. The run inside a Linux machine on a Mac with
a real VPN has not been tried; it needs the owner's Mac, accounts and keys.
`tests/test_standin_page.py` checks which folder the commands on that page use.
