# The stand-in: trying burrow without a Pi

The stand-in is a whole node kept in one folder.

## With the pretend VPN

This needs no account, key or network, and runs on a Mac or Linux with
Python 3.11 or newer:

    python3 -m burrow standin --root "$HOME/burrow-standin"

It ends with `Worked` and `Working`. Running it again only says how the node is
doing. `sh tests/run.sh` plays a longer story: lost connection and restart,
updates, going back and the remote browser.

## With a real VPN, in a Linux machine on a Mac

None of this has been tried yet. The command lines of both VPN programs, and
what they print, are still taken from their documentation.

A real choice is not pretend: the Linux machine really joins your private
network and offers to be the Home internet exit. `--root` only moves burrow's
own files. Never run it on a computer that already uses that VPN program for
something else.

Steps marked **Owner** need the owner's accounts, devices or decisions.

1. **Owner**: on a Mac at home, make a Linux machine (Debian 12 or Ubuntu
   24.04, or newer) with a virtual machine program such as UTM or Multipass.
   Choose "bridged" networking if offered, so that the machine is a device of
   its own on the home network. Keep the Mac awake while testing.
2. In the Linux machine, check that `python3 --version` says 3.11 or newer,
   and copy this project into it. Run the commands below in the project folder.
3. In the Linux machine, let it pass traffic on:

       printf 'net.ipv4.ip_forward=1\nnet.ipv6.conf.all.forwarding=1\n' \
           | sudo tee /etc/sysctl.d/99-burrow.conf
       sudo sysctl --system

   For IPv6 also see the "firewall" part of [design.md](design.md).
4. In the Linux machine, install the VPN program, `tailscale` or `nordvpn`, as
   its maker describes. Do not sign in; the stand-in does that.
5. **Owner**: make the account and the setup key.
   - `tailscale`: in the access rules, define the tag `tag:homenode` and who
     owns it; then make an auth key with that tag (it starts `tskey-auth-`).
   - `nordvpn`: make an access token (64 characters).
6. **Owner**: run the stand-in and paste the key when asked. The key is not
   shown while you paste it.

       sudo python3 -m burrow standin --root "$HOME/burrow-real" --provider tailscale

   If the first run in a folder says `Didn't work`, the key may still be in
   `boot/firmware/burrow-setup.json` inside that folder. Run the command again,
   or delete that folder if no check results are in it yet.

   Try the other choice only when the checks of this one are recorded
   (step 10). Then leave this one, but keep the folder: it holds the check
   results.

       sudo env BURROW_ROOT="$HOME/burrow-real" python3 -m burrow vpn leave

   Do steps 4 and 5 for `nordvpn`, and set it up in a folder of its own:

       sudo python3 -m burrow standin --root "$HOME/burrow-real-nordvpn" --provider nordvpn

   Then go on from step 8. burrow takes the VPN from the folder named in a
   command, so `vpn` commands for `nordvpn` need `burrow-real-nordvpn`.
   A folder whose VPN was left does not sign in again. To go back to that VPN,
   run the stand-in with a new folder name.
7. **Owner** (`tailscale`): in the admin console, allow the new machine
   `burrow-standin` to be an exit node. Until then the stand-in is expected to
   say that Home internet is switched off. Then run the command of step 6 again;
   it does not ask for the key a second time.
8. **Owner**: join the phones and the TV box to the same private network, and
   choose `burrow-standin` as their exit. With `nordvpn`, after linking each
   new device run:

       sudo env BURROW_ROOT="$HOME/burrow-real-nordvpn" \
           python3 -m burrow vpn exit-on

9. In the Linux machine, before check 11, load the firewall rules (this needs
   the `nftables` package). They are gone after a restart. `ip -brief
   link` shows the two connection names; the VPN's is expected to be
   `tailscale0` or `nordlynx`. The rules refuse everything new from the home
   network except SSH, so work in the machine's own window.

       python3 -m burrow firewall --lan <home name> --vpn <VPN name> \
           | sudo nft -f -

10. **Owner**: confirm the pass rules of the twelve checks in
    `burrow/words.py` (`CHECK_..._RULE`), which are still a draft. Then try
    each check and record it, under the name of the VPN it was done with:

        sudo env BURROW_ROOT="$HOME/burrow-real" \
            python3 -m burrow compare record tailscale 2 yes "seen from a cafe"
        sudo env BURROW_ROOT="$HOME/burrow-real" \
            python3 -m burrow compare record nordvpn 2 yes "seen from a cafe"

    Record the checks of both choices in `burrow-real`, as shown, whichever VPN
    is in use. When both are recorded, let burrow choose:

        sudo env BURROW_ROOT="$HOME/burrow-real" python3 -m burrow compare pick

    It says `Undecided` until a choice has passed check 10, which the stand-in
    cannot do yet (see below).

Not possible in the stand-in yet: the remote browser (check 10), because its
viewer and browser are not chosen, and anything that runs by itself (first
start at power-on, check-in, restart, light, status page). The service files
for these are in `system/`, but the stand-in does not install or start them.
The Linux machine is not a Pi, so speed, power cuts, card wear and the
watchdog are not tested by it.

To finish, take the machine out of the private network of the VPN now in use.
For `tailscale`, unless you already left it in step 6:

    sudo env BURROW_ROOT="$HOME/burrow-real" python3 -m burrow vpn leave

For `nordvpn`:

    sudo env BURROW_ROOT="$HOME/burrow-real-nordvpn" python3 -m burrow vpn leave

Delete the folders only after the checks of both choices are recorded and
`compare pick` has named one. Until then keep `burrow-real`: the results are in
its `var/lib/burrow/compare.json` and nowhere else.
