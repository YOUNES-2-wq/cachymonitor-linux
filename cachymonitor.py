#!/usr/bin/env python3
"""
CachyMonitor — moniteur système gaming (CPU / GPU / RAM / températures / FPS).

Application Linux : /proc, /sys (hwmon, manettes), nvidia-smi / NVML et logs CSV
MangoHud. Ce fichier est le point d'entrée ; le code vit dans le dossier
cachymon/ (config, sensors, controllers, game, widgets...) et doit toujours être
installé à côté de lui.

Dépendance : PySide6. Aucune autre librairie : les graphes sont dessinés au QPainter.

--------------------------------------------------------------------------
MATÉRIEL — ce qui est réellement testé
--------------------------------------------------------------------------
Le code vise tous les matériels, mais il n'a été VÉRIFIÉ que sur :

    CPU AMD Ryzen 5 5600 (k10temp) + GPU NVIDIA RTX 3060 (nvidia-smi)
      · CachyOS / KDE Plasma / Wayland

Écrit d'après la documentation mais JAMAIS EXÉCUTÉ sur le matériel
correspondant :

  * température CPU Intel      -> capteur « coretemp »
  * GPU AMD (Radeon)           -> pilote amdgpu via /sys
  * GPU Intel (i915 / xe)      -> partiel, /sys

Si vous testez sur l'une de ces configurations, les retours sont les
bienvenus : ouvrez une « issue » avec la sortie de `scripts/hw-report.sh`
(ou simplement une capture de l'application).
https://github.com/YOUNES-2-wq/cachymonitor-linux/issues
--------------------------------------------------------------------------
"""


import os
import platform
import sys
import time
# Le dossier de ce fichier d'abord : le paquet cachymon/ y est installé à côté, y compris
# quand Python est lancé en mode isolé (-I) ou via un lien symbolique.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

# ruff: noqa: E402  (les imports suivants ont besoin du sys.path ci-dessus)
from PySide6 import __version__ as pyside_version
from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QMessageBox, QSlider, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from cachymon.config import (APP_ROOT, DEFAULT_FPS_TARGET, DEFAULT_INTERVAL_MS, _as_bool,
                             app_settings)
from cachymon.disks import list_disks
from cachymon.glass import GlassBackground
from cachymon.i18n import DEFAULT_LANG, LANG_LABELS, LANG_MODES, set_language, tr
from cachymon.sampler import Sampler
from cachymon.sensors import read_cpu_name, read_ram_name
from cachymon.style import build_palette, build_style
from cachymon.theme import (CLAUDE_ACCENTS, DEFAULT_ACCENT, DEFAULT_GLASS_LEVEL, DEFAULT_THEME,
                            THEME_LABELS, THEME_MODES, col, is_glass, resolve_theme,
                            set_claude_accent, set_glass_level, set_palette, temp_role)
from cachymon.update_bar import UpdateBar
from cachymon.widgets import (ControllerPanel, CoresPanel, DropDownComboBox, GamePanel, GaugeCard,
                              NetworkPanel)


APP_VERSION = "1.7.2"
APP_AUTHOR = "YOUNES-2-wq"
APP_URL = "https://github.com/YOUNES-2-wq/cachymonitor-linux"

# Cases « Cartes » : clé de réglage, libellé (traduit).
CARD_LABELS = (("cpu", "CPU"), ("gpu", "GPU"), ("ram", "RAM"), ("vram", "VRAM"),
               ("cores", "CPU cores"), ("network", "Network"),
               ("controllers", "Controllers"), ("game", "Game"))
# Cartes pleine largeur, dans l'ordre d'affichage, sous les jauges.
WIDE_CARDS = ("cores", "network", "controllers", "game")
# Ajoutées en 1.7 : décochées par défaut, la fenêtre d'un utilisateur ne change
# pas à la mise à jour ; il les active dans Options > Cartes.
OFF_BY_DEFAULT = ("cores", "network")


def disk_card_key(disk):
    """Clé de la carte d'un disque (et de son réglage « show_… »)."""
    return "disk_" + disk["key"]


def read_int(settings, key, default):
    """Réglage entier, ou la valeur par défaut s'il est illisible."""
    try:
        return int(settings.value(key, default))
    except (TypeError, ValueError):
        return default


def read_choice(settings, key, choices, default):
    """Réglage à choisir dans une liste, ou la valeur par défaut s'il n'y est plus."""
    value = settings.value(key, default)
    return value if value in choices else default


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CachyMonitor")
        self.resize(560, 720)
        self.theme_mode = DEFAULT_THEME
        self.lang_mode = DEFAULT_LANG
        self.started = False               # passe à True à la première mesure
        self._translucent = False          # fenêtre réellement transparente (thème Claude)
        self._background = GlassBackground()
        self._bg_timer = QTimer(self)      # fait dériver les halos du fond (thème Claude)
        self._bg_timer.setInterval(100)    # 10 images/s : la dérive est très lente
        self._bg_timer.timeout.connect(self.update)
        # Les changements de style (curseur d'intensité) sont regroupés : reconstruire
        # la feuille de style à chaque cran serait lourd.
        self._restyle_timer = QTimer(self)
        self._restyle_timer.setSingleShot(True)
        self._restyle_timer.setInterval(150)
        self._restyle_timer.timeout.connect(self.apply_theme)
        # shortcut: disques détectés au démarrage seulement ; un disque branché
        # ensuite apparaît au prochain lancement (à rendre dynamique si demandé).
        self.disk_list = list_disks()

        self._build_window()
        # Les textes traduits sont tous posés par retext(), une fois la langue connue.
        self._load_settings()
        self.retext()
        self.apply_theme()

        # Suivi du thème du bureau quand le mode « Système » est choisi.
        QApplication.instance().styleHints().colorSchemeChanged.connect(
            self._on_system_theme_changed
        )

        self.sampler = Sampler([d["dev"] for d in self.disk_list])
        self.sampler.interval_ms = self.interval.value()
        self.sampler.sampled.connect(self.on_sample)
        self.sampler.start()
        self._start_update_checks()

    # -- construction --------------------------------------------------------- #
    def _build_window(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)

        root.addLayout(self._build_header())
        self._build_options()
        root.addWidget(self.options)
        self.opt_button.toggled.connect(self.options.setVisible)

        # Barre de mise à jour : cachée tant qu'il n'y a rien de neuf.
        self.update_bar = UpdateBar(APP_VERSION)
        root.addWidget(self.update_bar)

        # Les cartes sont placées dans la grille par _apply_layout.
        self._build_cards()
        self.cards_grid = QGridLayout()
        self.cards_grid.setSpacing(14)
        root.addLayout(self.cards_grid, 1)

        self.status = QLabel()
        self.status.setObjectName("status")
        root.addWidget(self.status)

    def _build_header(self):
        """Titre + bouton qui déplie les réglages."""
        header = QHBoxLayout()
        title = QLabel("CachyMonitor")
        title.setObjectName("appTitle")
        header.addWidget(title)
        header.addStretch()

        self.opt_button = QToolButton()
        self.opt_button.setObjectName("optButton")
        self.opt_button.setText("⚙  Options")
        self.opt_button.setCheckable(True)
        self.opt_button.setCursor(Qt.PointingHandCursor)
        header.addWidget(self.opt_button)
        return header

    def _build_cards(self):
        self.cpu = GaugeCard("CPU", "cpu")
        self.gpu = GaugeCard("GPU", "gpu")
        self.ram = GaugeCard("RAM", "ram")
        self.vram = GaugeCard("VRAM", "vram")
        self.game = GamePanel()
        self.controllers = ControllerPanel()
        self.cores = CoresPanel()
        self.network = NetworkPanel()
        self.cpu.hw.setText(read_cpu_name())

        self.disk_cards = {}
        for disk in self.disk_list:
            card = GaugeCard(tr("Disk"), "fps", fill_alert=True)
            card.hw.setText(f"{disk['name']} · {disk['size']}")
            self.disk_cards[disk_card_key(disk)] = card

        # Toutes les cartes, par clé de réglage (les mêmes clés que card_boxes).
        self.cards = {"cpu": self.cpu, "gpu": self.gpu, "ram": self.ram, "vram": self.vram,
                      **self.disk_cards, "cores": self.cores, "network": self.network,
                      "controllers": self.controllers, "game": self.game}

    # -- panneau Options ------------------------------------------------------ #
    def _build_options(self):
        """Zone de réglages dépliable. Repliée par défaut : l'écran reste dédié
        aux mesures, qui sont la raison d'être de l'application."""
        self.options = QFrame()
        self.options.setObjectName("options")
        self.options.setVisible(False)

        grid = QGridLayout(self.options)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(4, 1)
        self._build_general_options(grid)
        self._build_glass_options(grid)
        self._build_card_options(grid)

    def _build_general_options(self, grid):
        """Lignes 0 à 2 : mesures, thème, langue, fenêtre."""
        self.interval = QSpinBox()
        self.interval.setRange(200, 5000)
        self.interval.setSingleStep(100)
        self.interval.setSuffix(" ms")
        self.interval.valueChanged.connect(self._set_interval)

        self.fps_target = QSpinBox()
        self.fps_target.setRange(30, 500)
        self.fps_target.setSingleStep(5)

        self.theme = self._combo(THEME_MODES, self._set_theme)
        self.lang = self._combo(LANG_MODES, self._set_language)

        self.ontop = QCheckBox()
        self.ontop.toggled.connect(self._toggle_ontop)

        self.about_button = QToolButton()
        self.about_button.setObjectName("aboutButton")
        self.about_button.setCursor(Qt.PointingHandCursor)
        self.about_button.clicked.connect(self._show_about)

        self.l_interval, self.l_fps = QLabel(), QLabel()
        self.l_theme, self.l_lang = QLabel(), QLabel()
        grid.addWidget(self.l_interval, 0, 0)
        grid.addWidget(self.interval, 0, 1)
        grid.addWidget(self.l_fps, 0, 2)
        grid.addWidget(self.fps_target, 0, 3)
        grid.addWidget(self.l_theme, 1, 0)
        grid.addWidget(self.theme, 1, 1)
        grid.addWidget(self.l_lang, 1, 2)
        grid.addWidget(self.lang, 1, 3)
        grid.addWidget(self.ontop, 2, 0, 1, 3)
        grid.addWidget(self.about_button, 2, 3)

    def _build_glass_options(self, grid):
        """Lignes 3 à 7 : réglages du thème Claude, grisés avec les autres thèmes."""
        self.transparent = QCheckBox()
        self.bg_anim = QCheckBox()
        self.calm = QCheckBox()
        for box in (self.transparent, self.bg_anim, self.calm):
            box.toggled.connect(self._on_glass_option)

        self.l_intensity = QLabel()
        self.intensity = QSlider(Qt.Horizontal)
        self.intensity.setRange(0, 100)
        self.intensity.valueChanged.connect(self._on_intensity)

        self.l_accent = QLabel()
        self.accent = self._combo(CLAUDE_ACCENTS, self._on_accent)

        grid.addWidget(self.transparent, 3, 0, 1, 4)
        grid.addWidget(self.bg_anim, 4, 0, 1, 4)
        grid.addWidget(self.calm, 5, 0, 1, 4)
        grid.addWidget(self.l_intensity, 6, 0)
        grid.addWidget(self.intensity, 6, 1, 1, 3)
        grid.addWidget(self.l_accent, 7, 0)
        grid.addWidget(self.accent, 7, 1)

    def _build_card_options(self, grid):
        """Lignes 8 et 9 : cartes et disques à afficher."""
        self.card_boxes = {}

        self.l_cards = QLabel()
        cards_row = QHBoxLayout()
        for key, _label in CARD_LABELS:
            cards_row.addWidget(self._card_box(key))
        cards_row.addStretch()
        grid.addWidget(self.l_cards, 8, 0)
        grid.addLayout(cards_row, 8, 1, 1, 3)

        self.l_disks = QLabel()
        if not self.disk_list:
            return
        disks_grid = QGridLayout()
        for i, disk in enumerate(self.disk_list):
            box = self._card_box(disk_card_key(disk))
            box.setText(f"{disk['name']} ({disk['size']})")
            disks_grid.addWidget(box, i // 2, i % 2)
        grid.addWidget(self.l_disks, 9, 0, Qt.AlignTop)
        grid.addLayout(disks_grid, 9, 1, 1, 3)

    @staticmethod
    def _combo(modes, on_change):
        """Liste déroulante des `modes` ; leurs libellés sont posés par retext()."""
        combo = DropDownComboBox()
        for mode in modes:
            combo.addItem("", mode)
        combo.currentIndexChanged.connect(on_change)
        return combo

    def _card_box(self, key):
        """Case qui affiche ou cache la carte `key`."""
        box = QCheckBox()
        box.toggled.connect(self._apply_layout)
        self.card_boxes[key] = box
        return box

    def _show_about(self):
        """Fenêtre « À propos » : version, description, lien du projet, et de quoi
        identifier l'installation quand quelqu'un signale un bug."""
        system = f"{platform.system()} {platform.release()}"
        description = tr("Lightweight gaming system monitor for Linux: "
                         "CPU, GPU, RAM, VRAM, temperatures, FPS and controller battery.")
        credits = tr("Made by {author}, free and open source (MIT license).").format(
            author=APP_AUTHOR)
        project = tr("Source code, updates and bug reports:")
        html = (
            "<h3>CachyMonitor</h3>"
            f"<p><b>{tr('Version {version}').format(version=APP_VERSION)}</b></p>"
            f"<p>{description}</p>"
            f"<p>{credits}</p>"
            f'<p>{project}<br><a href="{APP_URL}">{APP_URL}</a></p>'
            f"<p style='color:{col('muted')}; font-size:11px;'>"
            f"{tr('System: {value}').format(value=system)}<br>"
            f"Python {platform.python_version()} · Qt {pyside_version}</p>"
        )

        box = QMessageBox(self)
        box.setWindowTitle(tr("About CachyMonitor"))
        box.setTextFormat(Qt.RichText)
        box.setText(html)
        box.setTextInteractionFlags(Qt.TextBrowserInteraction)
        icon = self.windowIcon()
        if not icon.isNull():
            box.setIconPixmap(icon.pixmap(64, 64))
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    # -- disposition des cartes ----------------------------------------------- #
    def _apply_layout(self, _checked=False):
        """Place les cartes cochées : jauges sur deux colonnes, puis les cartes
        pleine largeur. La dernière ligne prend la place restante."""
        grid = self.cards_grid
        for card in self.cards.values():
            grid.removeWidget(card)
            card.hide()
        for row in range(grid.rowCount()):
            grid.setRowStretch(row, 0)

        shown = [key for key in self.cards if self.card_boxes[key].isChecked()]
        gauges = [self.cards[key] for key in shown if key not in WIDE_CARDS]
        wide = [self.cards[key] for key in shown if key in WIDE_CARDS]

        for i, card in enumerate(gauges):
            alone = i == len(gauges) - 1 and i % 2 == 0   # seule sur sa ligne : on l'élargit
            grid.addWidget(card, i // 2, i % 2, 1, 2 if alone else 1)
            card.show()
        gauge_rows = (len(gauges) + 1) // 2
        for row, card in enumerate(wide, start=gauge_rows):
            grid.addWidget(card, row, 0, 1, 2)
            card.show()
        if gauges or "game" in shown:
            grid.setRowStretch(gauge_rows + len(wide) - 1, 1)

    # -- langue --------------------------------------------------------------- #
    def _set_language(self, _index):
        self.lang_mode = self.lang.currentData()
        set_language(self.lang_mode)
        self.retext()

    def retext(self):
        """Pose tous les textes fixes de l'interface dans la langue active.

        Les textes qui dépendent des mesures (statut, goulot, unités des jauges)
        ne sont pas touchés ici : ils sont réécrits au prochain échantillon, donc
        au plus tard après un intervalle de rafraîchissement.
        """
        for widget, text in (
            (self.l_interval, "Interval"),
            (self.l_fps, "FPS target"),
            (self.l_theme, "Theme"),
            (self.l_lang, "Language"),
            (self.ontop, "Always on top"),
            (self.about_button, "About"),
            (self.transparent, "Transparent window (Claude theme)"),
            (self.bg_anim, "Animated background (Claude theme)"),
            (self.calm, "Calm background while gaming"),
            (self.l_intensity, "Glass intensity"),
            (self.l_accent, "Accent colour"),
            (self.l_cards, "Cards"),
            (self.l_disks, "Disks"),
        ):
            widget.setText(tr(text))
        for key, label in CARD_LABELS:
            self.card_boxes[key].setText(tr(label))

        self.interval.setToolTip(tr("Measurement refresh rate"))
        self.fps_target.setToolTip(tr("Scales the FPS colours and marks the frametime graph"))
        self.theme.setToolTip(tr("« System » follows the desktop light/dark setting"))
        self.lang.setToolTip(tr("« System » follows the desktop language"))

        # Les entrées des listes : on réécrit le libellé sans toucher au choix.
        accent_labels = {key: accent[0] for key, accent in CLAUDE_ACCENTS.items()}
        for combo, labels in ((self.theme, THEME_LABELS), (self.lang, LANG_LABELS),
                              (self.accent, accent_labels)):
            for i in range(combo.count()):
                combo.setItemText(i, tr(labels[combo.itemData(i)]))

        for card in self.disk_cards.values():
            card.title.setText(tr("Disk"))
        for part in (self.cores, self.network, self.game, self.controllers, self.update_bar):
            part.retext()
        self.ram.hw.setText(read_ram_name())     # son unité est traduite
        if not self.started:
            self.status.setText(tr("Starting…"))

    # -- thème ---------------------------------------------------------------- #
    def _set_theme(self, _index):
        self.theme_mode = self.theme.currentData()
        self.apply_theme()

    def _on_system_theme_changed(self, _scheme):
        """Le bureau est passé du clair au sombre (ou l'inverse)."""
        if self.theme_mode == "systeme":
            self.apply_theme()

    def apply_theme(self):
        """Bascule la palette et redessine tout, sans redémarrer l'application :
        l'historique des courbes et la session de jeu en cours sont conservés."""
        set_palette(resolve_theme(self.theme_mode))
        app = QApplication.instance()
        app.setPalette(build_palette())
        app.setStyleSheet(build_style())
        # Thème Claude : le fond de la fenêtre est peint par paintEvent, donc le « fond »
        # de la palette est rendu transparent POUR CETTE FENÊTRE SEULEMENT. Posé sur
        # l'appli entière, il viderait aussi le fond des boîtes de dialogue.
        window_palette = QPalette(app.palette())
        if is_glass():
            window_palette.setColor(QPalette.Window, QColor(0, 0, 0, 0))
        self.setPalette(window_palette)
        self._apply_glass_window()
        # Le QSS ne couvre pas les couleurs posées en ligne ni le QPainter.
        for card in self.cards.values():
            card.retheme()
        self.update()

    def paintEvent(self, event):
        if is_glass():
            self._background.paint(self, self._translucent)
            return
        # Autres thèmes : fond plein, peint explicitement (ne dépend d'aucun attribut de fenêtre).
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().window())
        p.end()
        super().paintEvent(event)

    # -- thème Claude : fenêtre en verre -------------------------------------- #
    def _on_glass_option(self, _checked=False):
        self._apply_glass_window()
        self.update()

    def _on_intensity(self, value):
        """Curseur d'intensité : le dessin suit tout de suite ; la feuille de style
        (fond des cartes) est reconstruite une fois le curseur posé."""
        set_glass_level(value / 100.0)
        self.update()
        for card in self.cards.values():
            card.update()
        self._restyle_timer.start()

    def _on_accent(self, _index):
        set_claude_accent(self.accent.currentData())
        self.apply_theme()

    def _apply_glass_window(self):
        """Transparence réelle de la fenêtre et animation du fond, seulement avec le
        thème Claude. Le bureau (KWin « Better Blur », par exemple) peut alors flouter
        ce qui se trouve derrière. Changer la transparence recrée la fenêtre : on le
        fait seulement quand l'état change, et sans toucher au contenu."""
        glass = is_glass()
        for w in (self.transparent, self.bg_anim, self.calm, self.l_intensity,
                  self.intensity, self.l_accent, self.accent):
            w.setEnabled(glass)
        want = glass and self.transparent.isChecked()
        if want != self._translucent:
            self._translucent = want
            self.setAttribute(Qt.WA_TranslucentBackground, want)
            if not want:
                # Qt pose aussi WA_NoSystemBackground avec la transparence et ne le retire
                # pas en la retirant : la fenêtre resterait sans fond (on verrait le bureau
                # derrière, même avec un thème normal).
                self.setAttribute(Qt.WA_NoSystemBackground, False)
            if self.isVisible():
                # Recréer la fenêtre native : on garde sa place et on la ré-active.
                geometry = self.geometry()
                self.hide()
                self.show()
                self.setGeometry(geometry)
                self.activateWindow()
        self._sync_bg_timer()

    def _sync_bg_timer(self):
        """Lance ou arrête l'animation du fond selon le thème, les options et le jeu."""
        self._background.animated = self.bg_anim.isChecked()
        self._background.calm_in_game = self.calm.isChecked()
        if not is_glass() or self._background.is_still():
            self._bg_timer.stop()
        elif not self._bg_timer.isActive():
            self._background.restart_clock()
            self._bg_timer.start()

    def _react_background(self, data, in_game):
        """Transmet la mesure au fond. Figé (jeu en mode calme), il ne coûte plus de
        processeur : il n'est alors redessiné qu'ici, à chaque mesure."""
        temps = [t for t in (data["cpu_temp"], data["gpu_temp"]) if t is not None]
        game_changed = in_game != self._background.in_game
        self._background.update_machine(temps, data["gpu_pct"], in_game)
        if game_changed:
            self._sync_bg_timer()
        if is_glass() and self._background.is_still():
            self.update()

    # -- fenêtre et mises à jour ---------------------------------------------- #
    def _start_update_checks(self):
        """Une vérification peu après le démarrage, puis une toutes les 6 h.
        Elle ne fait que prévenir : rien ne s'installe sans clic."""
        QTimer.singleShot(5000, self.update_bar.check)
        self._update_timer = QTimer(self)
        self._update_timer.timeout.connect(self.update_bar.check)
        self._update_timer.start(6 * 3600 * 1000)

    def _set_interval(self, ms):
        self.sampler.interval_ms = ms

    def _toggle_ontop(self, on):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()      # changer ce drapeau cache la fenêtre

    # -- affichage des mesures ------------------------------------------------ #
    def on_sample(self, data):
        """Affiche une mesure complète envoyée par le Sampler."""
        self._show_cpu(data)
        self._show_gpu(data)
        self._show_memory(data)
        self.cores.update_cores(data["cpu_cores"])
        self.network.update_net(data.get("net_down"), data.get("net_up"),
                                data.get("net_ifaces", []))
        for disk in self.disk_list:
            self._show_disk(self.disk_cards[disk_card_key(disk)], data["disks"].get(disk["dev"]))
        self.controllers.update_controllers(data["controllers"])

        game = data["game"]
        if game is None:
            self.game.clear()
        else:
            self.game.update_game(game, self.fps_target.value())
        self._react_background(data, in_game=bool(game and game["live"]))

        self.started = True
        self.status.setText(
            tr("Updated every {ms} ms").format(ms=self.sampler.interval_ms)
            + f" · {time.strftime('%H:%M:%S')}"
        )

    def _show_cpu(self, data):
        freq = f"{data['cpu_freq'] / 1000:.2f} GHz" if data["cpu_freq"] else "—"
        temp = data["cpu_temp"]
        self.cpu.update_value(data["cpu_pct"], f"{data['cpu_pct']:.0f}%",
                              f"{freq}\n{self._temp_text(temp)}", temp_role(temp))

    def _show_gpu(self, data):
        name = data["gpu_name"].replace("NVIDIA ", "")
        self.gpu.hw.setText(name)
        self.vram.hw.setText(name)
        power = f"{data['gpu_power']:.0f} W" if data["gpu_power"] else "—"
        temp = data["gpu_temp"]
        self.gpu.update_value(data["gpu_pct"], f"{data['gpu_pct']:.0f}%",
                              f"{power}\n{self._temp_text(temp)}", temp_role(temp))

    def _show_memory(self, data):
        self.ram.update_value(data["ram_pct"], f"{data['ram_pct']:.0f}%",
                              f"{data['ram_used']:.1f} / {data['ram_total']:.1f} {tr('GiB')}")
        used, total = data["vram_used"], data["vram_total"]      # MiB
        pct = (used / total * 100) if total else 0
        self.vram.update_value(pct, f"{pct:.0f}%",
                               f"{used / 1024:.1f} / {total / 1024:.1f} {tr('GiB')}")

    @staticmethod
    def _temp_text(temp):
        return f"{temp:.0f}°C" if temp is not None else "—"

    @staticmethod
    def _show_disk(card, m):
        """Jauge = place utilisée ; dessous : place, débits, température."""
        if not m or not m.get("present"):
            card.update_value(0, "—", tr("Not mounted"))
            return
        temp = m.get("temp")
        if m["total"]:
            pct = m["used"] / m["total"] * 100
            big = f"{pct:.0f}%"
            line = f"{m['used'] / 2**30:.0f} / {m['total'] / 2**30:.0f} {tr('GiB')}"
        else:
            pct, big, line = 0, "—", tr("Not mounted")
        if temp is not None:
            line += f" · {temp:.0f}°C"
        rate = tr("R {r} · W {w} MB/s").format(
            r=f"{(m['read'] or 0) / 1e6:.1f}", w=f"{(m['write'] or 0) / 1e6:.1f}")
        role = temp_role(temp) if temp is not None else None
        card.update_value(pct, big, f"{line}\n{rate}", role)

    # -- persistance des réglages --------------------------------------------- #
    def _load_settings(self):
        """Restaure les réglages, signaux coupés : le sampler n'existe pas encore, et
        le thème et les textes sont appliqués juste après (apply_theme, retext)."""
        s = app_settings()

        for spin, key, default in ((self.interval, "interval_ms", DEFAULT_INTERVAL_MS),
                                   (self.fps_target, "fps_target", DEFAULT_FPS_TARGET)):
            with QSignalBlocker(spin):
                spin.setValue(read_int(s, key, default))

        self.theme_mode = read_choice(s, "theme", THEME_MODES, DEFAULT_THEME)
        self.lang_mode = read_choice(s, "language", LANG_MODES, DEFAULT_LANG)
        accent = read_choice(s, "claude_accent", CLAUDE_ACCENTS, DEFAULT_ACCENT)
        for combo, mode in ((self.theme, self.theme_mode), (self.lang, self.lang_mode),
                            (self.accent, accent)):
            with QSignalBlocker(combo):
                combo.setCurrentIndex(combo.findData(mode))
        set_language(self.lang_mode)
        set_claude_accent(accent)

        with QSignalBlocker(self.intensity):
            # Le curseur ramène lui-même une valeur hors limites entre 0 et 100.
            self.intensity.setValue(read_int(s, "glass_level", int(DEFAULT_GLASS_LEVEL * 100)))
        set_glass_level(self.intensity.value() / 100.0)

        for box, key, default in ((self.ontop, "ontop", False),
                                  (self.transparent, "transparent_window", False),
                                  (self.bg_anim, "bg_anim", True),
                                  (self.calm, "calm_game", True)):
            with QSignalBlocker(box):
                box.setChecked(_as_bool(s.value(key, default)))
        if self.ontop.isChecked():
            # Drapeau posé sans show() : la fenêtre n'est pas encore affichée.
            self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        for key, box in self.card_boxes.items():
            default = key not in OFF_BY_DEFAULT and key not in self.disk_cards
            with QSignalBlocker(box):
                box.setChecked(_as_bool(s.value("show_" + key, default)))
        self._apply_layout()

        # Signal voulu ici : il déplie le panneau.
        self.opt_button.setChecked(_as_bool(s.value("options_open", False)))
        geometry = s.value("geometry")
        if geometry is not None:
            self.restoreGeometry(geometry)

    def _save_settings(self):
        s = app_settings()
        s.setValue("interval_ms", self.interval.value())
        s.setValue("fps_target", self.fps_target.value())
        s.setValue("theme", self.theme_mode)
        s.setValue("language", self.lang_mode)
        s.setValue("options_open", self.opt_button.isChecked())
        s.setValue("ontop", self.ontop.isChecked())
        s.setValue("transparent_window", self.transparent.isChecked())
        s.setValue("bg_anim", self.bg_anim.isChecked())
        s.setValue("calm_game", self.calm.isChecked())
        s.setValue("glass_level", self.intensity.value())
        s.setValue("claude_accent", self.accent.currentData())
        for key, box in self.card_boxes.items():
            s.setValue("show_" + key, box.isChecked())
        s.setValue("geometry", self.saveGeometry())

    def closeEvent(self, e):
        self.update_bar.updater.cancel()     # pas d'installation orpheline
        self._save_settings()
        self.sampler.stop()
        super().closeEvent(e)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("CachyMonitor")
    # Sans cela, Wayland/KDE voit un programme « python » : l'épingle du
    # panneau n'a plus d'icône et ne relance rien.
    app.setDesktopFileName("cachymonitor")
    icon_path = os.path.join(APP_ROOT, "cachymonitor.svg")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    else:
        app.setWindowIcon(QIcon.fromTheme("utilities-system-monitor"))
    # La palette de départ est posée par MainWindow (apply_theme), qui connaît
    # le mode mémorisé.
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
