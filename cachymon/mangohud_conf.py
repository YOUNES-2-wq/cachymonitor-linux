"""CachyMonitor : lecture et réglage du fichier MangoHud.conf.

Les FPS viennent des logs de MangoHud, qu'il n'écrit pas par défaut.
"""

import os

from .config import LOG_INTERVAL_MS
from .i18n import tr


MANGOHUD_LOG_DIR = os.path.expanduser("~/.local/share/MangoHud/logs")
MANGOHUD_MIN_DURATION_S = 3600   # en dessous, le log s'arrête en pleine partie


def mangohud_conf_path():
    return (os.environ.get("MANGOHUD_CONFIGFILE")
            or os.path.expanduser("~/.config/MangoHud/MangoHud.conf"))


def _conf_values(lines):
    """Dernière valeur de chaque clé « clé=valeur » (MangoHud garde la dernière)."""
    values = {}
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, val = line.partition("=")
            values[key.strip()] = val.strip()
    return values


def mangohud_logging_enabled():
    """True si la config MangoHud démarre l'enregistrement toute seule."""
    try:
        with open(mangohud_conf_path(), encoding="utf-8") as f:
            val = _conf_values(f.read().splitlines()).get("autostart_log", "0")
        return val.isdigit() and int(val) > 0
    except OSError:
        return False


def _backup_once(path, lines):
    """Sauvegarde la config d'origine (.cachymonitor.bak), une seule fois : les
    modifications suivantes ne doivent pas écraser l'original."""
    bak = path + ".cachymonitor.bak"
    if not os.path.exists(bak):
        _write_lines(bak, lines)


def _write_lines(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _lines_to_edit(path):
    """Lignes de la config, sauvegardée au passage ; [] si elle n'existe pas encore."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return []
    _backup_once(path, lines)
    return lines


def _without_keys(lines, keys):
    """Les lignes, sauf celles qui règlent une des clés (les commentaires restent)."""
    return [line for line in lines
            if line.lstrip().startswith("#") or "=" not in line
            or line.split("=", 1)[0].strip() not in keys]


def enable_mangohud_logging():
    """Active le logging automatique dans la config MangoHud.

    Sauvegarde l'ancien fichier une fois (.cachymonitor.bak), ne touche qu'aux clés
    nécessaires et garde le reste tel quel. Lève OSError en cas d'échec.
    """
    path = mangohud_conf_path()
    lines = _lines_to_edit(path)
    current = _conf_values(lines)
    wanted = {"autostart_log": "1"}
    duration = current.get("log_duration", "")
    if not duration.isdigit() or int(duration) < MANGOHUD_MIN_DURATION_S:
        wanted["log_duration"] = "86400"
    if "log_interval" not in current:
        wanted["log_interval"] = str(LOG_INTERVAL_MS)
    if "output_folder" not in current:
        wanted["output_folder"] = MANGOHUD_LOG_DIR
        os.makedirs(MANGOHUD_LOG_DIR, exist_ok=True)

    _write_lines(path, _without_keys(lines, wanted) + [f"{k}={v}" for k, v in wanted.items()])


def mangohud_hud_hidden():
    """True si le HUD est rendu invisible (alpha=0) ; les logs continuent."""
    try:
        with open(mangohud_conf_path(), encoding="utf-8") as f:
            val = _conf_values(f.read().splitlines()).get("alpha", "1")
        return float(val) <= 0
    except (OSError, ValueError):
        return False


def set_mangohud_hud_hidden(hidden):
    """Cache/affiche le HUD via alpha, sans arrêter les mesures ni les logs
    (contrairement à no_display). MangoHud relit le fichier à chaud."""
    path = mangohud_conf_path()
    lines = _without_keys(_lines_to_edit(path), ("alpha",))
    if hidden:
        lines.append("alpha=0.0")
    _write_lines(path, lines)


def no_game_text():
    """Message « aucun jeu » affiché quand aucun log MangoHud récent n'est trouvé."""
    if not mangohud_logging_enabled():
        return tr("No log from MangoHud — logging is off. Enable it below, "
                  "or press Shift+F2 in game")
    return tr("No game detected — launch a game with MangoHud")
