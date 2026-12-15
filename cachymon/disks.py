"""CachyMonitor : module disks (voir cachymonitor.py).

Disques physiques lus dans /sys/block et /proc/mounts : marche sur toute distro,
pour toute marque et tout type (NVMe, SATA, USB, carte SD, eMMC), sans root.
"""

import glob
import os
import re
import time

from .config import _num, _read_first
from .debug import debug_exc

SYS_BLOCK = "/sys/block"


def _model(dev):
    """Nom lisible du disque : modèle (NVMe/SATA/USB), sinon nom de carte SD/eMMC."""
    base = os.path.join(SYS_BLOCK, dev, "device")
    model = (_read_first(os.path.join(base, "model")) or "").strip()
    vendor = (_read_first(os.path.join(base, "vendor")) or "").strip()
    if not model:
        model = (_read_first(os.path.join(base, "name")) or "").strip()   # mmcblk
    # Le vendeur SCSI vaut souvent « ATA » : il n'apprend rien.
    if vendor and vendor.upper() != "ATA" and not model.lower().startswith(vendor.lower()):
        model = f"{vendor} {model}".strip()
    return re.sub(r"\s+", " ", model) or dev


def _size_text(size_bytes):
    """Taille marketing (base 1000), comme sur la boîte du disque : « 1 TB », « 512 GB »."""
    gb = size_bytes / 1e9
    if gb >= 1000:
        return f"{gb / 1000:.1f}".rstrip("0").rstrip(".") + " TB"
    return f"{gb:.0f} GB"


def list_disks():
    """Disques physiques présents au démarrage : [{dev, key, name, size}].

    Écarte les périphériques virtuels (loop, zram, LVM/LUKS, RAID logiciel) et
    ceux de taille nulle (lecteur de cartes vide, lecteur optique sans disque).
    `key` reste le même d'un démarrage à l'autre (l'ordre nvme0/nvme1 peut changer).
    """
    disks = []
    for path in sorted(glob.glob(os.path.join(SYS_BLOCK, "*"))):
        dev = os.path.basename(path)
        if "/virtual/" in os.path.realpath(path):
            continue
        sectors = _num(_read_first(os.path.join(path, "size"))) or 0
        if sectors <= 0:
            continue
        name = _model(dev)
        serial = (_read_first(os.path.join(path, "device", "serial")) or "").strip()
        key = re.sub(r"[^A-Za-z0-9]+", "_", f"{name}_{serial}").strip("_") or dev
        disks.append({"dev": dev, "key": key, "name": name,
                      "size": _size_text(sectors * 512)})
    # Deux disques identiques sans numéro de série : on les distingue quand même.
    seen = {}
    for d in disks:
        n = seen.get(d["key"], 0)
        seen[d["key"]] = n + 1
        if n:
            d["key"] += f"_{n + 1}"
    return disks


def _disks_of(blockdev):
    """Disque(s) physique(s) sous un périphérique bloc /dev/… (partition, LUKS, LVM…)."""
    try:
        rdev = os.stat(blockdev).st_rdev
    except OSError:
        return []
    sys_path = os.path.realpath(f"/sys/dev/block/{os.major(rdev)}:{os.minor(rdev)}")
    if not os.path.isdir(sys_path):
        return []
    return _disks_of_sys(sys_path)


def _disks_of_sys(sys_path):
    if os.path.exists(os.path.join(sys_path, "partition")):
        return [os.path.basename(os.path.dirname(sys_path))]
    slaves = glob.glob(os.path.join(sys_path, "slaves", "*"))
    if slaves:   # LUKS / LVM / RAID : on remonte jusqu'aux disques
        out = []
        for s in sorted(slaves):
            out += _disks_of_sys(os.path.realpath(s))
        return out
    return [os.path.basename(sys_path)]


def _space_by_disk(mounts_file="/proc/mounts"):
    """{disque: (utilisé, total, [points de montage])} en octets, partitions montées
    seulement. Un même système de fichiers (sous-volumes btrfs, montages liés) n'est
    compté qu'une fois."""
    space = {}
    seen = set()
    try:
        with open(mounts_file) as f:
            lines = f.readlines()
    except OSError:
        return space
    for line in lines:
        parts = line.split()
        if len(parts) < 2 or not parts[0].startswith("/dev/"):
            continue
        source = parts[0]
        target = parts[1].replace("\\040", " ")
        if source in seen:
            continue
        disks = _disks_of(source)
        if not disks:
            continue
        try:
            st = os.statvfs(target)
        except OSError:
            continue
        seen.add(source)
        total = st.f_blocks * st.f_frsize
        used = (st.f_blocks - st.f_bfree) * st.f_frsize
        # shortcut: un volume LVM/RAID sur plusieurs disques est compté sur le premier,
        # à répartir si un utilisateur le demande.
        u, t, m = space.get(disks[0], (0, 0, []))
        space[disks[0]] = (u + used, t + total, m + [target])
    return space


def _temp(dev):
    """Température du disque : NVMe toujours, SATA si le module drivetemp est chargé."""
    base = os.path.join(SYS_BLOCK, dev, "device")
    for f in sorted(glob.glob(os.path.join(base, "hwmon*", "temp1_input"))
                    + glob.glob(os.path.join(base, "hwmon", "hwmon*", "temp1_input"))):
        v = _num(_read_first(f))
        if v is not None:
            return v / 1000
    return None


class DiskReader:
    """Espace, débits lecture/écriture et température de chaque disque."""

    def __init__(self, devs):
        self.devs = list(devs)
        self._prev = {}   # dev -> (instant, secteurs lus, secteurs écrits)

    def _rates(self, dev, now):
        # /sys/block/X/stat compte toujours en secteurs de 512 octets, quel que
        # soit le disque (doc noyau : Documentation/block/stat.rst).
        fields = (_read_first(os.path.join(SYS_BLOCK, dev, "stat")) or "").split()
        if len(fields) < 7:
            return None, None
        rd, wr = int(fields[2]), int(fields[6])
        prev = self._prev.get(dev)
        self._prev[dev] = (now, rd, wr)
        if prev is None or now <= prev[0]:
            return None, None
        dt = now - prev[0]
        return max(0, rd - prev[1]) * 512 / dt, max(0, wr - prev[2]) * 512 / dt

    def sample(self):
        space = _space_by_disk()
        now = time.monotonic()
        out = {}
        for dev in self.devs:
            try:
                read, write = self._rates(dev, now)
                used, total, mounts = space.get(dev, (0, 0, []))
                out[dev] = {"read": read, "write": write, "temp": _temp(dev),
                            "used": used, "total": total, "mounts": mounts,
                            "present": os.path.exists(os.path.join(SYS_BLOCK, dev))}
            except Exception:
                debug_exc(f"disque {dev}")   # un disque débranché ne doit rien bloquer
                out[dev] = {"present": False}
        return out
