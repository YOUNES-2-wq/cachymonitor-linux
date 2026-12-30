"""CachyMonitor : éléments visuels (jauges, courbes, cartes), dessinés au QPainter."""

import math
from collections import deque

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import (QComboBox, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QListView, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout,
                               QWidget)

from .config import DEFAULT_FPS_TARGET, GAME_WINDOW_S, HISTORY
from .game import bottleneck
from .i18n import tr
from .mangohud_conf import (enable_mangohud_logging, mangohud_conf_path, mangohud_hud_hidden,
                            mangohud_logging_enabled, no_game_text, set_mangohud_hud_hidden)
from .theme import col, glass_level, is_glass


def tabular_digits(font, on=True):
    """Chiffres de largeur fixe (caractéristique « tnum » de la police) : une valeur
    qui change ne fait plus danser ce qui l'entoure. Sans effet si la police ne
    l'offre pas ou si Qt est trop ancien."""
    try:
        if on:
            font.setFeature(QFont.Tag("tnum"), 1)
        else:
            font.unsetFeature(QFont.Tag("tnum"))
    except Exception:
        pass
    return font


def _with_alpha(color, alpha):
    """Copie de la couleur avec une autre opacité (0 à 255)."""
    c = QColor(color)
    c.setAlpha(alpha)
    return c


def _fill_under(p, path, x0, x1, h, color, top_alpha, bottom_alpha):
    """Remplit la surface sous une courbe, en dégradé vertical."""
    fill = QPainterPath(path)
    fill.lineTo(x1, h)
    fill.lineTo(x0, h)
    fill.closeSubpath()
    grad = QLinearGradient(0, 0, 0, h)
    grad.setColorAt(0, _with_alpha(color, top_alpha))
    grad.setColorAt(1, _with_alpha(color, bottom_alpha))
    p.fillPath(fill, QBrush(grad))


def _halo_pen(color, strength):
    """Trait large et translucide, dessiné sous une courbe pour la faire rayonner."""
    halo = _with_alpha(color, int(strength * glass_level()))
    return QPen(halo, 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


class DropDownComboBox(QComboBox):
    """Liste déroulante qui s'ouvre TOUJOURS sous le champ, sur un fond opaque.

    Laissés au style du bureau, Breeze et Adwaita affichent la liste comme un
    menu centré sur l'entrée courante : choisie la dernière entrée, la liste
    s'ouvre vers le haut — déroutant — et son fond translucide laisse voir le
    bureau à travers. La règle QSS « combobox-popup: 0 » impose la liste
    déroulante classique ; les deux réglages ci-dessous rendent son conteneur
    opaque. Ils sont reposés à chaque ouverture car le style du bureau les
    réapplique après coup (et seule une fenêtre encore invisible peut changer
    de transparence).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setView(QListView())

    def showPopup(self):
        popup = self.view().window()
        popup.setAttribute(Qt.WA_TranslucentBackground, False)
        popup.setAutoFillBackground(True)
        super().showPopup()


class HudFrame(QFrame):
    """Carte de base. Avec le thème Claude (verre), ajoute un reflet en haut, une
    bordure en dégradé et des repères d'angle façon viseur ; sinon, un QFrame."""

    accent_role = "cpu"

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if not is_glass():
            return
        lvl = glass_level()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        accent = QColor(col(self.accent_role))
        # bordure en dégradé : lumineuse en haut à gauche, teintée en bas à droite
        edge = QLinearGradient(0, 0, w, h)
        edge.setColorAt(0.0, QColor(255, 255, 255, int(35 + 110 * lvl)))
        edge.setColorAt(0.5, QColor(255, 255, 255, 10))
        edge.setColorAt(1.0, _with_alpha(accent, int(30 + 110 * lvl)))
        border = QPainterPath()
        border.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 18, 18)
        p.setPen(QPen(QBrush(edge), 1.2))
        p.drawPath(border)
        # reflet de bord haut : un filet de lumière qui s'efface sur les côtés
        sheen = QLinearGradient(0, 0, w, 0)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.5, QColor(255, 255, 255, int(25 + 100 * lvl)))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(sheen), 1))
        p.drawLine(18, 1, w - 18, 1)
        # repères d'angle (haut-gauche et bas-droit) à la couleur de la carte
        accent.setAlpha(int(80 + 170 * lvl))
        pen = QPen(accent, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        m, n = 9, 14
        p.drawLine(m, m + n, m, m)
        p.drawLine(m, m, m + n, m)
        p.drawLine(w - m, h - m - n, w - m, h - m)
        p.drawLine(w - m, h - m, w - m - n, h - m)


class Sparkline(QWidget):
    """Courbe d'historique remplie. max_value=None => échelle auto."""

    def __init__(self, role, max_value=100.0, min_scale=0.0):
        super().__init__()
        self.role = role
        self.max_value = max_value
        self.min_scale = min_scale   # échelle auto : plafond minimal (le bruit reste plat)
        self.data = deque(maxlen=HISTORY)
        self.setMinimumHeight(54)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def push(self, value):
        self.data.append(value)
        self.update()

    def _scale_max(self, valid):
        """Valeur correspondant au haut du graphe."""
        if self.max_value is not None:
            return self.max_value
        return max(max(valid) * 1.15, self.min_scale) or 1.0

    def _segments(self):
        """Morceaux de courbe continus, [(index, valeur), …] : coupés aux mesures absentes."""
        segment = []
        for i, value in enumerate(self.data):
            if value is not None:
                segment.append((i, value))
            elif segment:
                yield segment
                segment = []
        if segment:
            yield segment

    def paintEvent(self, _):
        valid = [v for v in self.data if v is not None]
        if not valid:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        color = QColor(col(self.role))
        line = QPen(color, 2)
        line.setJoinStyle(Qt.RoundJoin)
        vmax = self._scale_max(valid)
        step = w / max(1, len(self.data) - 1)

        for segment in self._segments():
            points = [QPointF(i * step, h - (min(v, vmax) / vmax) * (h - 4) - 2)
                      for i, v in segment]
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            _fill_under(p, path, points[0].x(), points[-1].x(), h, color, 90, 0)
            if is_glass():
                p.strokePath(path, _halo_pen(color, 90))
            p.strokePath(path, line)


class FrametimeGraph(QWidget):
    """Graphe des frametimes (ms). Les pics = micro-saccades ressenties en jeu.

    Une ligne de repère est tracée à la cible (ex. 6,06 ms pour 165 fps) :
    tout ce qui dépasse nettement se voit immédiatement.
    """

    def __init__(self, role="ft"):
        super().__init__()
        self.role = role
        self.data = []
        self.target_ms = 1000.0 / DEFAULT_FPS_TARGET
        self.setMinimumHeight(70)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(self, values, target_ms=None):
        # On n'affiche que la fin de la session (le graphe défile).
        self.data = list(values)[-HISTORY:]
        if target_ms:
            self.target_ms = target_ms
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if len(self.data) < 2:
            p.setPen(QColor(col("muted")))
            p.drawText(self.rect(), Qt.AlignCenter, tr("waiting for data…"))
            return
        self._paint_bands(p)
        self._paint_target(p)
        self._paint_curve(p)

    def _y(self, ms):
        """Position verticale d'un frametime. Échelle : au moins 2x la cible, sinon le
        pic le plus haut (avec marge). Haut du graphe = image lente = mauvais."""
        top = max(self.target_ms * 2.0, max(self.data) * 1.15)
        return self.height() - (min(ms, top) / top) * self.height()

    def _paint_bands(self, p):
        """Fond : vert = à la cible, orange = un peu au-dessus, rouge = saccade."""
        y_ok, y_warn = self._y(self.target_ms * 1.25), self._y(self.target_ms * 2.0)
        for y0, y1, role in ((y_ok, self.height(), "ok"), (y_warn, y_ok, "warn"),
                             (0, y_warn, "bad")):
            p.fillRect(QRectF(0, y0, self.width(), max(0.0, y1 - y0)),
                       _with_alpha(col(role), 26))

    def _paint_target(self, p):
        """Ligne de repère pointillée à la cible, avec sa valeur."""
        muted = QColor(col("muted"))
        y = int(self._y(self.target_ms))
        p.setPen(QPen(muted, 1, Qt.DashLine))
        p.drawLine(0, y, self.width(), y)
        p.setPen(muted)
        font = p.font()
        font.setPointSize(8)
        p.setFont(font)
        p.drawText(4, max(10, y - 3), f"{self.target_ms:.1f} ms")

    def _paint_curve(self, p):
        """Courbe remplie, avec un point rouge sur chaque pic (> 2x la cible)."""
        w, h = self.width(), self.height()
        color = QColor(col(self.role))
        step = w / (len(self.data) - 1)
        points = [QPointF(i * step, self._y(ms)) for i, ms in enumerate(self.data)]
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)

        _fill_under(p, path, 0, w, h, color, 110, 10)
        if is_glass():
            p.strokePath(path, _halo_pen(color, 100))
        p.strokePath(path, QPen(color, 1.6))

        bad = QColor(col("bad"))
        p.setPen(QPen(bad, 1))
        p.setBrush(QBrush(bad))
        for ms, point in zip(self.data, points):
            if ms >= self.target_ms * 2.0:
                p.drawEllipse(point, 2.2, 2.2)


class CircularGauge(QWidget):
    """Jauge circulaire : anneau de progression + valeur au centre.

    L'anneau glisse d'une valeur à l'autre (animation courte) et change de
    couleur quand la valeur devient préoccupante (arc_role : orange, rouge).
    """

    ANIM_MS = 350

    def __init__(self, role):
        super().__init__()
        self.role = role
        self.arc_role = role
        self.percent = 0.0      # valeur réelle
        self.shown = 0.0        # valeur dessinée (rattrape percent)
        self.big = "—"
        self.sub = ""
        self.sub_role = "muted"
        self.setMinimumSize(150, 150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(self.ANIM_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value):
        if value is None:       # Qt prévient aussi quand seul le départ est posé
            return
        self.shown = float(value)
        self.update()

    def set(self, percent, big, sub, sub_role=None, arc_role=None):
        # float : Qt n'interpole pas un int vers un float
        new = float(max(0.0, min(100.0, percent)))
        self.big = big
        self.sub = sub
        self.sub_role = sub_role or "muted"
        self.arc_role = arc_role or self.role
        if abs(new - self.percent) > 0.05:
            self._anim.stop()
            if self.isVisible():
                self._anim.setStartValue(self.shown)
                self._anim.setEndValue(new)
                self._anim.start()
            else:
                self.shown = new
        self.percent = new
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        side = min(w, h)
        thick = max(8, side * 0.11)
        margin = thick / 2 + 4
        ring = QRectF((w - side) / 2 + margin, (h - side) / 2 + margin,
                      side - 2 * margin, side - 2 * margin)
        self._paint_ring(p, ring, thick)
        self._paint_texts(p, ring, side)

    def _paint_ring(self, p, ring, thick):
        """Anneau de fond, puis arc de progression (départ en haut, sens horaire)."""
        glass = is_glass()
        color = QColor(col(self.arc_role))
        start = 90 * 16                                 # Qt compte en 1/16 de degré
        span = int(-self.shown / 100.0 * 360 * 16)

        # en verre : un voile blanc, pas un aplat sombre
        track = QColor(255, 255, 255, 22) if glass else QColor(col("ring"))
        p.setPen(QPen(track, thick, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, 0, 360 * 16)

        if glass:
            self._paint_ticks(p, ring, thick, color)
        if span:     # léger halo sous l'arc
            alpha = int(120 * glass_level()) if glass else 45
            width = 1.3 + glass_level() if glass else 1.6
            p.setPen(QPen(_with_alpha(color, alpha), thick * width, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, start, span)
        p.setPen(QPen(self._arc_brush(ring, color), thick, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, start, span)

    def _arc_brush(self, ring, color):
        """Couleur unie, ou en verre un dégradé : queue de l'arc sombre, tête claire."""
        frac = self.shown / 100.0
        if not is_glass() or frac <= 0.02:
            return QBrush(color)
        grad = QConicalGradient(ring.center(), 90)
        tail = _with_alpha(color, 150)
        grad.setColorAt(1.0, tail)
        grad.setColorAt(0.0, tail)      # le bout arrondi du départ déborde de ce côté
        grad.setColorAt(max(0.001, 1.0 - frac), color.lighter(100 + int(60 * glass_level())))
        return QBrush(grad)

    def _paint_texts(self, p, ring, side):
        """Valeur au centre, puis sous-texte (une ou plusieurs lignes)."""
        font = QFont()
        font.setPointSizeF(max(14, side * 0.16))
        font.setBold(True)
        p.setFont(tabular_digits(font, is_glass()))
        p.setPen(QColor(col("text")))
        big_rect = QRectF(ring.x(), ring.y(), ring.width(), ring.height() * 0.70)
        p.drawText(big_rect, Qt.AlignCenter, self.big)

        font = QFont()
        font.setPointSizeF(max(8, side * 0.058))
        p.setFont(font)
        p.setPen(QColor(col(self.sub_role)))
        sub_rect = QRectF(ring.x(), ring.y() + ring.height() * 0.54,
                          ring.width(), ring.height() * 0.34)
        p.drawText(sub_rect, Qt.AlignHCenter | Qt.AlignTop, self.sub)

    def _paint_ticks(self, p, rect, thick, arc_color):
        """Graduations autour de l'anneau (mode verre) : allumées jusqu'à la valeur."""
        lvl = glass_level()
        cx, cy = rect.center().x(), rect.center().y()
        r_out = rect.width() / 2 + thick / 2 + 5
        r_in = r_out - 4
        count = 60
        lit = int(round(self.shown / 100.0 * count))
        for i in range(count):
            a = math.radians(90 - i * 360.0 / count)        # haut, puis sens horaire
            c = QColor(arc_color) if i < lit else QColor(255, 255, 255)
            c.setAlpha(int(80 + 250 * lvl) if i < lit else int(14 + 60 * lvl))
            long_tick = (i % 5 == 0)
            ri = r_in - (2 if long_tick else 0)
            p.setPen(QPen(c, 1.4 if long_tick else 1.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx + ri * math.cos(a), cy - ri * math.sin(a)),
                       QPointF(cx + r_out * math.cos(a), cy - r_out * math.sin(a)))


class GaugeCard(HudFrame):
    """Carte contenant un titre et une jauge circulaire."""

    def __init__(self, title, role, fill_alert=None):
        super().__init__()
        self.setObjectName("card")
        self.role = role
        # Anneau orange/rouge quand c'est presque plein (mémoire, disque).
        self.fill_alert = role in ("ram", "vram") if fill_alert is None else fill_alert
        self.accent_role = role
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(4)

        top = QHBoxLayout()
        self.dot = QLabel("●")
        self.title = QLabel(title)
        self.title.setObjectName("cardTitle")
        top.addWidget(self.dot)
        top.addWidget(self.title)
        top.addStretch()
        lay.addLayout(top)

        # Nom du matériel détecté (CPU/GPU/RAM…) sous le titre
        self.hw = QLabel("")
        self.hw.setObjectName("cardHw")
        lay.addWidget(self.hw)

        self.gauge = CircularGauge(role)
        lay.addWidget(self.gauge, 1)

        # Courbe de tendance : montre les pics des dernières minutes,
        # que la jauge instantanée ne peut pas révéler.
        self.trend = Sparkline(role, max_value=100.0)
        self.trend.setMinimumHeight(28)
        self.trend.setMaximumHeight(34)
        lay.addWidget(self.trend)

        self.retheme()

    def _arc_role(self, percent, sub_role):
        """Couleur de l'anneau : celle de la carte, sauf alerte. Une température
        orange/rouge (sub_role) ou une mémoire presque pleine (RAM, VRAM) la change."""
        if sub_role in ("warn", "bad"):
            return sub_role
        if self.fill_alert:
            if percent >= 95:
                return "bad"
            if percent >= 85:
                return "warn"
        return self.role

    def update_value(self, percent, big, sub, sub_role=None):
        """Met à jour la jauge ET la courbe de tendance d'un coup."""
        self.gauge.set(percent, big, sub, sub_role, self._arc_role(percent, sub_role))
        self.trend.push(percent)

    def retheme(self):
        """Réapplique les couleurs posées en ligne (le QSS global ne les couvre pas)."""
        self.dot.setStyleSheet(f"color:{col(self.role)}; font-size:12px;")
        self.hw.setStyleSheet(f"color:{col(self.role)};")
        self.gauge.update()
        self.trend.update()


class StatBox(QVBoxLayout):
    """Petite statistique : grande valeur + libellé dessous."""

    def __init__(self, label, role="text", font_px=20, glow=False):
        super().__init__()
        self.setSpacing(0)
        self._font_px = font_px
        self.role = role
        self._glow = glow
        self.value = QLabel("—")
        self.retheme()
        self.value.setAlignment(Qt.AlignCenter)
        self.cap = QLabel(label)
        self.cap.setObjectName("cardSub")
        self.cap.setAlignment(Qt.AlignCenter)
        self.addWidget(self.value)
        self.addWidget(self.cap)

    def set(self, text, role=None):
        self.value.setText(text)
        if role and role != self.role:
            self.role = role
            self.retheme()

    def retheme(self):
        self.value.setStyleSheet(
            f"color:{col(self.role)}; font-size:{self._font_px}px; font-weight:700;"
        )
        self.value.setFont(tabular_digits(self.value.font(), is_glass()))
        if self._glow:
            # Le chiffre rayonne dans sa couleur (mode verre) ; sinon pas d'effet.
            if is_glass():
                fx = QGraphicsDropShadowEffect(self.value)
                fx.setBlurRadius(8 + 40 * glass_level())
                fx.setOffset(0, 0)
                fx.setColor(_with_alpha(col(self.role), int(50 + 250 * glass_level())))
                self.value.setGraphicsEffect(fx)
            else:
                self.value.setGraphicsEffect(None)


class GamePanel(HudFrame):
    """Panneau gaming : FPS, 1% low, 0.1% low, frametime et goulot d'étranglement.

    Le 1% low est ce qui se ressent vraiment en jeu : une moyenne de 120 fps
    avec un 1% low à 40 donne une expérience saccadée.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.accent_role = "fps"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)

        # En-tête : titre + nom du jeu détecté
        top = QHBoxLayout()
        self.dot = QLabel("●")
        self.title = QLabel(tr("IN GAME"))
        self.title.setObjectName("cardTitle")
        top.addWidget(self.dot)
        top.addWidget(self.title)
        top.addStretch()
        self.game = QLabel("")
        self.game.setObjectName("cardHw")
        top.addWidget(self.game)
        lay.addLayout(top)

        # Ligne de statistiques
        stats = QHBoxLayout()
        stats.setSpacing(6)
        # Le chiffre qu'on lit d'un coup d'œil.
        self.s_fps = StatBox("FPS", "fps", font_px=56, glow=True)
        self.s_low1 = StatBox(tr("1% LOW ({win:.0f} s)").format(win=GAME_WINDOW_S), "text")
        self.s_low01 = StatBox(tr("0.1% LOW ({win:.0f} s)").format(win=GAME_WINDOW_S), "text")
        self.s_avg = StatBox(tr("AVERAGE ({win:.0f} s)").format(win=GAME_WINDOW_S), "muted")
        self.s_ft = StatBox("FRAMETIME", "ft")
        self.stats = (self.s_fps, self.s_low1, self.s_low01, self.s_avg, self.s_ft)
        for s in self.stats:
            stats.addLayout(s)
        lay.addLayout(stats)

        # Goulot d'étranglement
        self.bottle = QLabel("")
        self.bottle.setObjectName("cardSub")
        self.bottle.setAlignment(Qt.AlignCenter)
        self.bottle_role = "muted"
        lay.addWidget(self.bottle)

        # Graphe de frametime
        self.ft_graph = FrametimeGraph()
        lay.addWidget(self.ft_graph, 1)

        self.status = QLabel(no_game_text())
        self.status.setObjectName("cardSub")
        self.status.setAlignment(Qt.AlignCenter)
        self.idle = True     # aucun jeu détecté : le statut est un texte fixe
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        # Propose d'activer le logging MangoHud quand il est coupé
        self.enable_btn = QPushButton(tr("Enable MangoHud logging"))
        self.enable_btn.setObjectName("optButton")
        self.enable_btn.setCursor(Qt.PointingHandCursor)
        self.enable_btn.clicked.connect(self._enable_logging)
        lay.addWidget(self.enable_btn, 0, Qt.AlignCenter)

        # Afficher/cacher le HUD MangoHud (les logs continuent)
        self.hud_btn = QPushButton()
        self.hud_btn.setObjectName("optButton")
        self.hud_btn.setCursor(Qt.PointingHandCursor)
        self.hud_btn.clicked.connect(self._toggle_hud)
        lay.addWidget(self.hud_btn, 0, Qt.AlignCenter)
        self._refresh_hud_btn()
        self._refresh_idle()

        self.retheme()

    def retext(self):
        """Repose les libellés fixes après un changement de langue. Le reste
        (statut, goulot, valeurs) est réécrit au prochain échantillon."""
        self.title.setText(tr("IN GAME"))
        for box, key in (
            (self.s_low1, "1% LOW ({win:.0f} s)"),
            (self.s_low01, "0.1% LOW ({win:.0f} s)"),
            (self.s_avg, "AVERAGE ({win:.0f} s)"),
        ):
            box.cap.setText(tr(key).format(win=GAME_WINDOW_S))
        self.enable_btn.setText(tr("Enable MangoHud logging"))
        self._refresh_hud_btn()
        if self.idle:
            self._refresh_idle()

    def _refresh_idle(self):
        """Texte « aucun jeu » + bouton d'aide (seulement si le logging est coupé)."""
        self.status.setText(no_game_text())
        self.enable_btn.setVisible(
            self.idle and not mangohud_logging_enabled())

    def _refresh_hud_btn(self):
        self.hud_btn.setText(tr("Show MangoHud overlay") if mangohud_hud_hidden()
                             else tr("Hide MangoHud overlay"))

    def _toggle_hud(self):
        try:
            set_mangohud_hud_hidden(not mangohud_hud_hidden())
        except OSError as e:
            QMessageBox.warning(self, tr("Could not edit the MangoHud config"), str(e))
        self._refresh_hud_btn()

    def _enable_logging(self):
        path = mangohud_conf_path()
        ask = QMessageBox.question(
            self, tr("Enable MangoHud logging?"),
            tr("CachyMonitor reads FPS from MangoHud log files, which MangoHud "
               "does not write by default.\n\nThis adds autostart_log=1 to {path} "
               "(a backup is made first). Restart your game afterwards."
               ).format(path=path))
        if ask != QMessageBox.Yes:
            return
        try:
            enable_mangohud_logging()
        except OSError as e:
            QMessageBox.warning(self, tr("Could not edit the MangoHud config"), str(e))
            return
        QMessageBox.information(
            self, tr("Logging enabled"),
            tr("Done. Restart your game for MangoHud to pick it up."))
        self._refresh_idle()

    def retheme(self):
        self.dot.setStyleSheet(f"color:{col('fps')}; font-size:12px;")
        self.game.setStyleSheet(f"color:{col('fps')};")
        for s in self.stats:
            s.retheme()
        self._apply_bottle()
        self.ft_graph.update()

    def _apply_bottle(self):
        self.bottle.setStyleSheet(
            f"color:{col(self.bottle_role)}; font-size:12px; font-weight:600;"
        )

    def _fps_role(self, v, target):
        if v is None:
            return "muted"
        if v >= target * 0.85:
            return "ok"
        if v >= target * 0.5:
            return "warn"
        return "bad"

    def clear(self):
        for s in self.stats:
            s.value.setText("—")
        self.game.setText("")
        self.bottle.setText("")
        self.ft_graph.set_data([])
        # Appelé à chaque mesure tant qu'aucun jeu ne tourne : on ne relit la config
        # MangoHud que lorsqu'on passe de « jeu » à « aucun jeu ».
        was_idle = self.idle
        self.idle = True
        if not was_idle:
            self._refresh_idle()

    def update_game(self, g, target):
        self.idle = False
        self.enable_btn.hide()
        self.game.setText(g["name"])

        if g["live"] and g["fps"] is not None:
            self.s_fps.set(f"{g['fps']:.0f}", self._fps_role(g["fps"], target))
        else:
            self.s_fps.set("—", "muted")

        self.s_low1.set(f"{g['low1']:.0f}", self._fps_role(g["low1"], target))
        self.s_low01.set(f"{g['low01']:.0f}", self._fps_role(g["low01"], target))
        self.s_avg.set(f"{g['avg']:.0f}")

        ft = g["frametime"]
        self.s_ft.set(f"{ft:.1f} ms" if ft else "—")

        txt, role = bottleneck(g["cpu_load"], g["gpu_load"])
        self.bottle.setText(txt or "")
        if txt:
            self.bottle_role = role
            self._apply_bottle()

        self.ft_graph.set_data(g["ft_history"], target_ms=1000.0 / target)

        state = tr("Session running") if g["live"] else tr("Last session (ended)")
        self.status.setText(
            tr("{state} · {mins:.1f} min played · lows over the last {win:.0f} s "
               "· session range {low:.0f}–{high:.0f} fps").format(
                state=state, mins=g["duration_s"] / 60, win=g["window_s"],
                low=g["min"], high=g["max"],
            )
        )


def battery_role(pct):
    """Couleur du niveau de batterie : vert, orange sous 50 %, rouge sous 20 %."""
    if pct is None:
        return "muted"
    if pct > 50:
        return "ok"
    if pct > 20:
        return "warn"
    return "bad"


class BatteryBar(QWidget):
    """Petite pile horizontale remplie au niveau de charge."""

    def __init__(self):
        super().__init__()
        self.pct = None
        self.setFixedSize(34, 15)

    def set(self, pct):
        self.pct = pct
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = QRectF(0.5, 0.5, self.width() - 4.5, self.height() - 1)
        p.setPen(QPen(QColor(col("muted")), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body, 3, 3)
        # le téton de la pile
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col("muted")))
        p.drawRoundedRect(QRectF(body.right() + 0.5, body.height() * 0.3,
                                 3, body.height() * 0.45), 1, 1)
        if self.pct is not None:
            inner = body.adjusted(2, 2, -2, -2)
            inner.setWidth(inner.width() * max(0, min(self.pct, 100)) / 100)
            p.setBrush(QColor(col(battery_role(self.pct))))
            p.drawRoundedRect(inner, 1.5, 1.5)


class ControllerRow(QHBoxLayout):
    """Une manette : nom, type de connexion, pile et pourcentage."""

    def __init__(self):
        super().__init__()
        self.setSpacing(8)
        self.name = QLabel("")
        self.name.setObjectName("cardHw")
        self.link = QLabel("")
        self.link.setObjectName("cardSub")
        self.bar = BatteryBar()
        self.pct = QLabel("")
        self.pct.setMinimumWidth(44)
        self.pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.addWidget(self.name)
        self.addWidget(self.link)
        self.addStretch()
        self.addWidget(self.bar)
        self.addWidget(self.pct)
        self.role = "muted"
        self.retheme()

    def widgets(self):
        return (self.name, self.link, self.bar, self.pct)

    def set(self, c):
        self.name.setText(c["name"])
        self.link.setText(
            {"usb": tr("Wired (USB)"), "bluetooth": "Bluetooth"}.get(c["bus"], "")
        )

        pct = c["battery"]
        self.bar.set(pct)
        if pct is not None:
            # L'éclair signale la charge en cours (manette branchée en USB).
            self.pct.setText(f"{'⚡' if c['status'] == 'charging' else ''}{pct}%")
        else:
            # Manette filaire sans batterie, ou pilote qui ne la publie pas.
            self.pct.setText("—")
        # Les couleurs ne sont reposées que si le niveau change de catégorie.
        role = battery_role(pct)
        if role != self.role:
            self.role = role
            self.retheme()

    def retheme(self):
        self.name.setStyleSheet(f"color:{col('text')};")
        self.pct.setStyleSheet(
            f"color:{col(self.role)}; font-size:15px; font-weight:700;"
        )
        self.bar.update()


class ControllerPanel(HudFrame):
    """Manettes connectées : modèle, câble ou Bluetooth, niveau de batterie."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.dot = QLabel("●")
        self.title = QLabel(tr("CONTROLLER"))
        self.title.setObjectName("cardTitle")
        top.addWidget(self.dot)
        top.addWidget(self.title)
        top.addStretch()
        lay.addLayout(top)

        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(6)
        lay.addLayout(self.rows_box)
        self.rows = []

        self.empty = QLabel(tr("No controller detected"))
        self.empty.setObjectName("cardSub")
        lay.addWidget(self.empty)

        self.retheme()

    def update_controllers(self, controllers):
        # Une ligne par manette. Les lignes en trop (manette déconnectée) sont
        # masquées plutôt que détruites, et resserviront à la prochaine.
        while len(self.rows) < len(controllers):
            row = ControllerRow()
            self.rows_box.addLayout(row)
            self.rows.append(row)
        for i, row in enumerate(self.rows):
            shown = i < len(controllers)
            for w in row.widgets():
                w.setVisible(shown)
            if shown:
                row.set(controllers[i])
        self.empty.setVisible(not controllers)

    def retext(self):
        self.title.setText(tr("CONTROLLER"))
        self.empty.setText(tr("No controller detected"))

    def retheme(self):
        self.dot.setStyleSheet(f"color:{col('cpu')}; font-size:12px;")
        for row in self.rows:
            row.retheme()


def rate_text(bps):
    """Débit lisible : Ko/s sous 1 Mo/s, Mo/s au-dessus (base 1000, comme les navigateurs)."""
    if bps is None:
        return "—"
    if bps < 1e6:
        return f"{bps / 1e3:.0f} {tr('KB/s')}"
    return f"{bps / 1e6:.1f} {tr('MB/s')}"


class _TitledPanel(HudFrame):
    """Carte pleine largeur : point de couleur + titre, contenu en dessous."""

    def __init__(self, title_key, role):
        super().__init__()
        self.setObjectName("card")
        self.role = role
        self._title_key = title_key
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 12, 16, 12)
        self.lay.setSpacing(8)
        top = QHBoxLayout()
        self.dot = QLabel("●")
        self.title = QLabel(tr(title_key))
        self.title.setObjectName("cardTitle")
        self.hw = QLabel("")
        self.hw.setObjectName("cardSub")
        top.addWidget(self.dot)
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.hw)
        self.lay.addLayout(top)

    def retext(self):
        self.title.setText(tr(self._title_key))

    def retheme(self):
        self.dot.setStyleSheet(f"color:{col(self.role)}; font-size:12px;")


class NetworkPanel(_TitledPanel):
    """Débit réseau : réception, envoi et courbe de réception (échelle auto)."""

    def __init__(self):
        super().__init__("NETWORK", "gpu")
        row = QHBoxLayout()
        self.down = StatBox(tr("Download"), role="gpu")
        self.up = StatBox(tr("Upload"), role="cpu")
        row.addLayout(self.down)
        row.addLayout(self.up)
        self.lay.addLayout(row)
        self.trend = Sparkline("gpu", max_value=None, min_scale=1e6)
        self.trend.setMinimumHeight(28)
        self.trend.setMaximumHeight(40)
        self.lay.addWidget(self.trend)
        self.retheme()

    def update_net(self, down, up, ifaces):
        self.down.set(rate_text(down))
        self.up.set(rate_text(up))
        self.hw.setText(", ".join(ifaces))
        self.trend.push(down or 0.0)

    def retext(self):
        super().retext()
        self.down.cap.setText(tr("Download"))
        self.up.cap.setText(tr("Upload"))

    def retheme(self):
        super().retheme()
        self.down.retheme()
        self.up.retheme()
        self.trend.update()


class CoreBars(QWidget):
    """Une barre verticale par cœur logique, numéro et pourcentage dessous."""

    def __init__(self):
        super().__init__()
        self.values = []
        self.setMinimumHeight(90)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set(self, values):
        self.values = list(values)
        self.update()

    def paintEvent(self, _):
        n = len(self.values)
        if not n:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        slot = w / n
        bar_w = max(3.0, min(22.0, slot * 0.6))
        label_h = 15 if slot >= 22 else 0   # trop de cœurs : pas de chiffres, juste les barres
        top, bottom = 2, h - 2 - 2 * label_h
        font = p.font()
        font.setPixelSize(10)
        p.setFont(font)
        for i, v in enumerate(self.values):
            v = max(0.0, min(100.0, v or 0.0))
            x = i * slot + (slot - bar_w) / 2
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col("ring")))
            p.drawRoundedRect(QRectF(x, top, bar_w, bottom - top), 3, 3)
            fill_h = (bottom - top) * v / 100
            role = "bad" if v >= 95 else "warn" if v >= 85 else "cpu"
            p.setBrush(QColor(col(role)))
            p.drawRoundedRect(QRectF(x, bottom - fill_h, bar_w, fill_h), 3, 3)
            if label_h:
                p.setPen(QColor(col("text")))
                p.drawText(QRectF(i * slot, bottom, slot, label_h), Qt.AlignCenter, f"{v:.0f}")
                p.setPen(QColor(col("muted")))
                p.drawText(QRectF(i * slot, bottom + label_h, slot, label_h), Qt.AlignCenter,
                           str(i))


class CoresPanel(_TitledPanel):
    """Charge de chaque cœur : montre un jeu qui sature un seul cœur, ce que la
    moyenne CPU cache."""

    def __init__(self):
        super().__init__("CPU CORES", "cpu")
        self.bars = CoreBars()
        self.lay.addWidget(self.bars)
        self.retheme()

    def update_cores(self, values):
        self.bars.set(values)
        self.hw.setText(tr("{n} threads").format(n=len(values)))

    def retheme(self):
        super().retheme()
        self.bars.update()
