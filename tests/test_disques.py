"""Détection des disques sur un faux /sys/block."""
from cachymon import disks


def _disque(root, dev, sectors, model="", serial="", vendor=""):
    d = root / dev
    (d / "device").mkdir(parents=True)
    (d / "size").write_text(f"{sectors}\n")
    for name, val in (("model", model), ("serial", serial), ("vendor", vendor)):
        if val:
            (d / "device" / name).write_text(val + "\n")
    return d


def test_liste_ignore_virtuels_et_vides(tmp_path, monkeypatch):
    root = tmp_path / "block"
    _disque(root, "nvme0n1", 2_000_409_264, "Samsung SSD 980", "S1")
    _disque(root, "sda", 1_000_215_216, "CT500MX500SSD1", "X1", vendor="ATA")
    _disque(root, "sdc", 0, "Card Reader")                    # lecteur de cartes vide
    virt = tmp_path / "virtual" / "zram0"                     # périphérique virtuel
    virt.mkdir(parents=True)
    (virt / "size").write_text("100\n")
    (root / "zram0").symlink_to(virt)
    monkeypatch.setattr(disks, "SYS_BLOCK", str(root))
    found = disks.list_disks()
    assert [d["dev"] for d in found] == ["nvme0n1", "sda"]
    assert found[0]["name"] == "Samsung SSD 980" and found[0]["size"] == "1 TB"
    assert found[1]["name"] == "CT500MX500SSD1"               # « ATA » retiré
    assert found[1]["size"] == "512 GB"


def test_deux_disques_identiques_sans_numero_de_serie(tmp_path, monkeypatch):
    root = tmp_path / "block"
    _disque(root, "sda", 1000, "USB Disk")
    _disque(root, "sdb", 1000, "USB Disk")
    monkeypatch.setattr(disks, "SYS_BLOCK", str(root))
    keys = [d["key"] for d in disks.list_disks()]
    assert len(set(keys)) == 2


def test_debits_lecture_ecriture(tmp_path, monkeypatch):
    root = tmp_path / "block"
    d = _disque(root, "sda", 1000, "Disk")
    monkeypatch.setattr(disks, "SYS_BLOCK", str(root))
    r = disks.DiskReader(["sda"])
    d.joinpath("stat").write_text("0 0 1000 0 0 0 2000 0 0 0 0\n")
    assert r._rates("sda", 10.0) == (None, None)               # 1re mesure : pas d'écart
    d.joinpath("stat").write_text("0 0 3000 0 0 0 2000 0 0 0 0\n")
    assert r._rates("sda", 12.0) == (2000 * 512 / 2, 0)


def test_reseau_cartes_physiques_seulement(tmp_path, monkeypatch):
    from cachymon.sensors import NetReader
    for name, physique, rx in (("eth0", True, 1000), ("lo", False, 9999), ("docker0", False, 9999)):
        stats = tmp_path / name / "statistics"
        stats.mkdir(parents=True)
        (stats / "rx_bytes").write_text(f"{rx}\n")
        (stats / "tx_bytes").write_text("500\n")
        if physique:
            (tmp_path / name / "device").mkdir()
    monkeypatch.setattr(NetReader, "NET", str(tmp_path))
    r = NetReader()
    assert r.sample(now=1.0)["net_down"] is None
    (tmp_path / "eth0" / "statistics" / "rx_bytes").write_text("3000\n")
    out = r.sample(now=3.0)
    assert out == {"net_down": 1000.0, "net_up": 0.0, "net_ifaces": ["eth0"]}
