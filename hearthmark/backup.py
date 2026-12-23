"""Nightly backups of your work: a dated .tar.gz of ~/Fdesigner (or ~/Hearthmark).

Kept in ~/Fdesigner Backups, or on a USB stick if you choose one; the newest 14 are kept. Downloaded
material packs are left out (they can be downloaded again), so backups stay small. A systemd user
timer runs it every night at 02:30; no password is needed and nothing outside your home is touched.
"""
import datetime
import glob
import os
import subprocess
import tarfile

from . import paths

KEEP = 14
SKIP_DIRS = {"Materials"}            # re-downloadable; your own materials in projects are kept
UNIT = "fdesigner-backup"


def default_target():
    return os.path.join(os.path.expanduser("~"), "Fdesigner Backups")


def run(target=None, now=None, keep=KEEP):
    """Make one backup. Returns its path."""
    src = paths.home()
    if not os.path.isdir(src):
        raise FileNotFoundError("Nothing to back up yet: %s does not exist." % src)
    target = target or default_target()
    os.makedirs(target, mode=0o700, exist_ok=True)
    stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d_%H%M%S")
    out = os.path.join(target, "fdesigner-%s.tar.gz" % stamp)
    tmp = out + ".part"

    def skip(ti):
        parts = ti.name.split("/")
        return None if len(parts) > 1 and parts[1] in SKIP_DIRS else ti
    with tarfile.open(tmp, "w:gz") as tar:
        tar.add(src, arcname=os.path.basename(src), filter=skip)
    os.chmod(tmp, 0o600)                   # backups hold measurements and records: yours only
    os.replace(tmp, out)
    for old in sorted(glob.glob(os.path.join(target, "fdesigner-*.tar.gz")))[:-keep]:
        os.remove(old)                     # only our own dated backups are ever removed
    return out


def list_backups(target=None):
    return sorted(glob.glob(os.path.join(target or default_target(), "fdesigner-*.tar.gz")), reverse=True)


def restore(archive, dest=None):
    """Unpack a backup into a new folder beside your work (never over it). Returns the folder."""
    dest = dest or os.path.join(os.path.expanduser("~"), "Fdesigner restored " +
                                os.path.basename(archive)[len("fdesigner-"):-len(".tar.gz")])
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(archive) as tar:
        try:
            tar.extractall(dest, filter="data")          # refuses paths outside dest
        except TypeError:                                # Python before 3.11.4
            for m in tar.getmembers():
                if m.name.startswith(("/", "..")) or "/../" in m.name or m.issym() or m.islnk():
                    raise ValueError("This backup holds an unsafe path: %s" % m.name)
            tar.extractall(dest)
    return dest


def timer_units(target=None, exe="fdesigner"):
    tgt = target or default_target()
    service = ("[Unit]\nDescription=Fdesigner Studio nightly backup\n\n[Service]\nType=oneshot\n"
               "ExecStart=%s backup --to \"%s\"\n" % (exe, tgt))
    timer = ("[Unit]\nDescription=Fdesigner Studio nightly backup\n\n[Timer]\nOnCalendar=*-*-* 02:30:00\n"
             "Persistent=true\n\n[Install]\nWantedBy=timers.target\n")
    return service, timer


def install_timer(target=None, run_cmd=subprocess.call, exe="fdesigner"):
    """Turn nightly backups on (systemd user timer). Returns 0 when it is on."""
    d = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"),
                     "systemd", "user")
    os.makedirs(d, exist_ok=True)
    service, timer = timer_units(target, exe)
    with open(os.path.join(d, UNIT + ".service"), "w") as f:
        f.write(service)
    with open(os.path.join(d, UNIT + ".timer"), "w") as f:
        f.write(timer)
    run_cmd(["systemctl", "--user", "daemon-reload"])
    return run_cmd(["systemctl", "--user", "enable", "--now", UNIT + ".timer"])


def remove_timer(run_cmd=subprocess.call):
    return run_cmd(["systemctl", "--user", "disable", "--now", UNIT + ".timer"])
