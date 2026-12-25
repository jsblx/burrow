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
| 18 | Brief not received yet | Not started |
| 19 | Laptop setup tool, core logic: `burrow/setup_tool.py` (needs 2, 10) | Done |
| 20 | Brief not received yet | Not started |
| 21 | Comparison record (`burrow/compare.py`; needs 1, 10) | Done; see note below |

Step 10 note: its brief also asks to move the "T7 words" into `burrow/words.py`.
T7 is step 7, the health model; its words are now in `burrow/words.py`.

Step 11 note: nothing runs `python3 -m burrow first-start` at power-on yet; no
step so far creates that unit. It is safe to run at every start.

Step 17 note: `burrow/browser.py` starts and stops `burrow-browser.service` and
`burrow-viewer.service`, but no step so far creates those two units. Whoever
does must make the viewer check passwords against the hash in `session.json`
and call `browser.touch()` while in use, and must have a timer call
`browser.reap(time.time())`.

Step 9 note: `python3 -m burrow checkin` sends one check-in. No step so far
runs it every hour; whoever creates the system units must add that timer.

Step 8 note: `python3 -m burrow light --cycles N` plays N cycles and stops. No
step so far starts it when the node starts or keeps it running.

Step 13 note: nothing calls the restart policy yet. Whoever adds the node's
timers must call `restart.check(health.evaluate(now), now)` regularly, for
example every minute.

Step 21 note: the brief names the twelve checks but gives no pass rules. The
rules in `burrow/words.py` (`CHECK_..._RULE`) are a draft for the owner to
confirm before any results are recorded.

Step 14 note: the brief left open how `update` proves an archive genuine. It
uses `openssl` with a public key at `etc/burrow/release-key.pem` and a signature
file `<archive>.sig`; without them every update is refused. The owner still has
to make the key pair, and no step so far puts the public key on the card.
`update` and `go-back` only change the links: whichever step creates burrow's
services must start them from `opt/burrow/current` and restart them afterwards.

Step 16 note: nothing starts the status page yet. Whoever creates the system
units must call `statuspage.serve(host, port)` with the node's private network
address. "Start browser" gives `browser.start()` the address the request came
from, so `owner_devices` must hold the owner's device addresses for now (or a
later step must turn addresses into names). Behind a local forwarder every
request seems to come from the node itself, and the browser is then refused.
"Update now" installs the newest file in `var/lib/burrow/incoming/` and leaves
it there; no step so far puts files there.
