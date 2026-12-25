# Automatic settings backup to a NAS

The NAS (here a Synology DS923+, any Linux with `ssh` and `openssl` works) fetches the i29's
settings on a schedule and keeps them encrypted. Turned on and off in `/pro/` > Admin & Security >
Backup & Hardware > "Automatic Backup to the NAS".

**Status (2026-12-24):** tested off the router, with the real parts of both sides in a container
(OpenWrt 25.12's dropbear, the `/pro/` stack of the 6.12 image, OpenSSH, `openssl`), restore included.
On the i29 the export alone was read, on 2026-12-22: `i29-cfgexport check` answers `ok`, and the archive has the network and Wi-Fi settings.
Nothing is installed on the real NAS and no fetch from the i29 has been tried.
See [What is proven where](#what-is-proven-where).

## How it works

```
 DS923+ Task Scheduler                          i29 (i29 Pro)
 i29-nas-pull.sh ── ssh, pinned host key ──▶  dropbear: key restricted to
                                              command="/usr/libexec/i29-cfgexport",restrict
              ◀──── tar.gz on stdout ──────  same files as the "Download Backup" button
 check (gzip, tar, network + wireless present)
 skip if unchanged (SHA-256 of the clear tar)
 openssl smime -encrypt (AES-256) for a certificate
 i29-config-YYYYmmdd-HHMMSS.tar.gz.p7m, keep the 30 newest
```

- **The NAS pulls, the router never pushes.** No NAS password or key is stored on the router.
- **The NAS key can only fetch the archive.** Its line in `/etc/dropbear/authorized_keys` forces
  `i29-cfgexport` and sets `restrict` (no shell, no terminal, no port or agent forwarding). Whatever
  command the NAS asks for is ignored, except `check`.
- **The NAS cannot read the copies.** They are encrypted for a certificate whose private key stays
  on your Mac/PC (and in your password manager). A stolen NAS disk or a leaked share exposes nothing.
- **Nothing is written to the router's flash by a backup.** The archive is streamed; only the time
  of the last export goes to `/tmp/i29_nasbackup.last` (RAM, shown in `/pro/`).

### Cost on the router

| | Flash (`/overlay`) | RAM |
|---|---|---|
| `i29-cfgexport` (shell script) | ~2 KiB, installed with the Pro update | 0 at rest; one `tar` + `gzip` for about a second per fetch |
| Key line + `/etc/i29pro_nasbackup.pub` | ~0.3 KiB, written when turned on | 0 |
| New package | none: `dropbear`, `tar`, `gzip` are already there | |

### Options that were set aside

| Option | Why not |
|---|---|
| Router pushes with `cron` + `scp` | a private key with write access to the NAS would sit on the router, and the stock system has no `openssl`/`gpg` CLI to encrypt (several hundred KiB to add) |
| Router uploads over HTTPS/WebDAV | same missing encryption, plus a DSM password stored on the router |
| Symmetric passphrase on the NAS | the NAS could read the Wi-Fi keys; the certificate keeps it blind |

## Set-up

Paths below use `/volume1/homes/admin/i29-backup/` for the NAS files and `/volume1/backup/i29/` for
the copies: adjust them. Run the NAS commands in an SSH session on the DS923+ (Control Panel >
Terminal & SNMP > Enable SSH), as the admin user.

### 1. On the Mac/PC: the encryption certificate (once)

```sh
openssl req -x509 -newkey rsa:3072 -nodes -days 3650 -subj "/CN=i29 backup" \
  -keyout i29-backup-key.pem -out i29-backup-cert.pem
```

Keep `i29-backup-key.pem` **off the NAS**: on the Mac, plus a copy in your password manager. Without
it no copy can be read. Copy only `i29-backup-cert.pem` to the NAS.

### 2. On the NAS: the SSH key and the router's host key

```sh
mkdir -p /volume1/homes/admin/i29-backup && cd /volume1/homes/admin/i29-backup
ssh-keygen -t ed25519 -N '' -C i29-nas-backup -f i29_nas_ed25519
cat i29_nas_ed25519.pub                       # paste this line in /pro/ (step 3)
ssh-keyscan -t ed25519 192.168.1.7 > known_hosts
ssh-keygen -lf known_hosts                    # note the SHA256:... fingerprint
```

**On an image older than the 13th, such as `6cdeea5`, only RSA keys work** (found on a virtual machine, 2026-12-23; corrected by `04a930c`): put `-t rsa -b 3072` in `ssh-keygen`, `-t rsa` in
`ssh-keyscan`, and `dropbear_rsa_host_key` below. Later images know Ed25519, ECDSA and RSA.

Check that fingerprint against the router's own. In your usual SSH session on the i29:
`dropbearkey -y -f /etc/dropbear/dropbear_ed25519_host_key` prints a `Fingerprint: SHA256:...` line. They must be
equal: this is what stops a machine pretending to be the router.

### 3. In `/pro/`: turn it on

Admin & Security > Backup & Hardware > "Automatic Backup to the NAS": paste the `.pub` line, press
**Turn On**. The status line shows the key's end and "Last fetch". **Turn Off** removes the key line;
the public key is kept in `/etc/i29pro_nasbackup.pub`, so **Turn On** with an empty field enables it
again. The action is in the audit log and, like every write in `/pro/`, needs the TOTP code when 2FA
is on. The NAS key also appears in the SSH key list as "(NAS backup only)".

### 4. On the NAS: the script and its schedule

Copy `tools/nas/i29-nas-pull.sh` and `tools/nas/i29-nas-pull.conf.example` (renamed
`i29-nas-pull.conf`) next to each other, fill in the configuration, then:

```sh
sh i29-nas-pull.sh check     # i29-nas-pull: OK: router 192.168.1.7 answers (i29-cfgexport 1 ok), ...
sh i29-nas-pull.sh           # i29-nas-pull: saved i29-config-20261219-101500.tar.gz.p7m (...)
```

DSM: Control Panel > Task Scheduler > Create > Scheduled Task > User-defined script, user `root`
(or the admin user that owns the files), daily, command
`sh /volume1/homes/admin/i29-backup/i29-nas-pull.sh`. Tick "Send run details by email" and "only
when the script terminates abnormally" to be told when a fetch fails.

A copy is only made when the settings changed, so `KEEP=30` is 30 changes, not 30 days. Put
`/volume1/backup/i29` in your NAS's own backup (Hyper Backup) if you want it off-site.

Exit codes: 0 saved or unchanged, 1 configuration, 2 fetch failed (router off, key off in `/pro/`,
host key changed), 3 archive refused (damaged, or without `network`/`wireless`), 4 encryption or write
failed. A refused archive is never kept.

A run that was killed (power cut on the NAS) leaves the folder `.i29-nas-pull.lock` next to the copies. The
next run takes it over when the process that made it is gone, or after an hour if the lock holds no process
number. Scripts copied to a NAS before 2026-12-22 do not: they refuse every later run until that folder is
removed by hand. Copy the script again.

## Restore

On the Mac/PC, with the private key:

```sh
sh tools/nas/i29-nas-pull.sh decrypt i29-config-20261219-101500.tar.gz.p7m i29-backup-key.pem > i29-settings.tar.gz
```

`i29-settings.tar.gz` is the same archive as the "Download Backup" button: restore it with
`/pro/` > "Restore Backup" (Config Guard armed, 60 s to confirm). It holds every secret (Wi-Fi keys,
TOTP, tokens): delete it once restored.

Once `/pro/` answers, **confirm within 60 s, then restart the i29**: the restore only reloads the network, the
firewall, the web server and the Home Assistant link, the other settings are read at start-up. Without the confirmation, **every file** that the
restore has changed goes back to what it was, and those that it has added go away (T179; until image 14, only the main settings do: network, Wi-Fi,
firewall...). The same after a power cut in these 60 s.

**What is not taken from the backup** (T179): a channel or a width that `/pro/` does not offer (52 and above, 160 MHz, "auto") and another country than the
one in use, because the Wi-Fi could stop. What the i29 uses now stays, the rest is restored, and the page says which values were left out. Until image 14 such a
backup is restored as it is: put the channel back to 36, 40, 44 or 48 before you make it.

### What is saved

One list, in `i29-cfgexport`, for the NAS and for "Download Backup":

- all of `/etc/config`: network, Wi-Fi and its keys, firewall, roaming, VLAN... and the whole Home Assistant page (broker,
  user, password, name, trackers, events, allowed commands, health alerts);
- every `/etc/i29pro_*` file: 2FA, webhook, known and paused devices, QoS, uplink watch, client balancing, transmit power,
  processor profile... A setting added later is taken without a change;
- the scheduled tasks, the extra Wi-Fi keys, the ACME account, the HTTPS certificate, `firewall.user`, `rc.local`;
- the SSH keys, the router's own included: after a reinstallation and a restart the NAS still recognises it.

Not saved:

- **the administrator's password**: `/pro/` refuses to restore `/etc/shadow` on purpose. Choose it on the new system before
  you restore;
- the audit log, which is a journal;
- packages you added and files you changed by hand elsewhere over SSH.

A copy made since 2026-12-22 holds the HTTPS certificate, which an older i29 Pro refuses to restore: update it first.
Copies made before lack the QoS, uplink watch and client balancing settings, the certificate and the router's SSH key.

## The logs on the NAS

The i29 keeps its log in memory. A restart erases it, and what led to the restart with it. Sent to the NAS line by line, it stays.

1. On the NAS: the package **Log Center** (the one of the Package Center: the part that comes with DSM does not receive logs), then Log Receiving > Create. Format BSD (RFC 3164), protocol UDP, port 514 ([Synology's page](https://kb.synology.com/en-my/DSM/help/LogCenter/logcenter_server?version=7)).
   If the firewall of the NAS is on, it must let the i29 in on this port.
2. In `/pro/` > System: "Remote Syslog IP" is the address of the NAS, port 514, UDP. Save. An empty address stops it.
3. Try it: a phone that joins the Wi-Fi gives a line of `hostapd` in Log Center.

- **UDP, not TCP:** the i29 never waits for the NAS. A line is lost when the NAS is off, and the lines of a moment when the network of the i29 is stopped never arrive.
- The lines go in clear on the local network. They hold the MAC addresses and the names of the devices.
- Set the time zone first (`/pro/` > System), or the hours of the i29 and of the NAS differ.

## What is proven where

| Claim | Where |
|---|---|
| The restricted key fetches the archive, a shell command is ignored, a terminal and port forwarding are refused | dropbear **2022.83** (Ubuntu) in a container, real OpenSSH client, 2026-12-19 |
| dropbear 2026.95 of the Pro stack (Tenda's 4.9 system) knows `command=`, `restrict`, `no-pty`, `no-port-forwarding` | read: strings of its package, on the branch `legacy` |
| On OpenWrt 25.12 (dropbear 2025.89, BusyBox `tar`): refused before **Turn On** and after **Turn Off**, another command ignored, no terminal, no forwarding either way, the administrator's key untouched, a changed host key refused | `tests/integration/nas_backup_it.sh`, container, 2026-12-22 |
| Connection cut in the middle, damaged archive, full disk, run killed, two runs at once: no damaged copy kept, the next run works; 30 copies kept | same test |
| Restore: the decrypted archive goes through `restoreBackup` on a fresh `/etc`, every saved file comes back identical (SHA-256) and the NAS can fetch again | same test; the 60 s confirmation and the restart of the services are not part of it |
| Fetch, checks, encryption, unchanged skip, rotation, refusals, decryption | `tests/test_nas_backup.py` (real `openssl`, `tar`, `gzip`; ssh stubbed) |
| "Download Backup" gives the same files as the NAS; every `/etc` file that `/pro/` writes is in the list | `nas_backup_it.sh` (container) and `tests/test_nas_backup.py` (reads the code) |
| `setNasBackup` writes/removes only its line and keeps other keys | `tests/test_rpcd.lua` (in-memory files) |
| On the i29 running 6.12, with the real DSM (its shell, `ssh`, `openssl` and Task Scheduler) | **not yet** |
