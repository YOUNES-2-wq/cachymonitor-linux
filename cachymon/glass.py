"""CachyMonitor : fond animé du thème Claude (dégradé, halos, grain et quadrillage)."""

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap,
                           QRadialGradient)

from .theme import claude_orb, glass_level

TILE = 96                  # côté de la tuile de grain, en pixels
GRID_STEP = 32             # pas du quadrillage
HOT_COLOR = (255, 80, 60)  # les halos virent à cette couleur quand ça chauffe


def _clamp01(value):
    return max(0.0, min(1.0, value))


def _mix(color, target, amount):
    """Mélange deux couleurs RGB : amount = 0 donne color, 1 donne target."""
    return tuple(int(c * (1 - amount) + t * amount) for c, t in zip(color, target))


class GlassBackground:
    """Peint le fond et le fait réagir à la machine : il rougit quand ça chauffe, ses
    halos se renforcent avec la charge GPU et se calment pendant un jeu."""

    def __init__(self):
        self.animated = True       # option « Fond animé »
        self.calm_in_game = True   # option « Fond calme pendant un jeu »
        self.in_game = False
        self._heat = 0.0           # 0 à 70 °C, 1 à 90 °C
        self._gpu_load = 0.0       # 0..1
        self._phase = 0.0          # position de la dérive des halos
        self._last_paint = None    # instant du dernier dessin, None si le fond est figé
        self._grain = None         # texture de grain, créée à la demande
        self._overlay = None       # tuile grain + quadrillage déjà dessinée
        self._overlay_key = None

    def is_still(self):
        """Fond figé : animation coupée, ou jeu en cours avec le mode calme."""
        return not self.animated or self._is_calm()

    def _is_calm(self):
        return self.in_game and self.calm_in_game

    def restart_clock(self):
        """À appeler quand l'animation reprend : le temps d'arrêt ne compte pas."""
        self._last_paint = None

    def update_machine(self, temps, gpu_pct, in_game):
        """Prend en compte la dernière mesure (températures connues, charge GPU)."""
        hottest = max(temps, default=0.0)
        self._heat = _clamp01((hottest - 70.0) / 20.0)
        self._gpu_load = _clamp01(gpu_pct / 100.0)
        self.in_game = in_game

    # -- dessin --------------------------------------------------------------- #
    def paint(self, widget, translucent):
        """Peint le fond de `widget`, un peu transparent si la fenêtre l'est, pour
        laisser voir (et flouter) le bureau.

        Le dégradé et les halos sont flous par nature : on les calcule en petit (un
        quart de la taille) puis on agrandit, ce qui coûte bien moins cher."""
        self._advance()
        small = self._sky_and_halos(max(1, widget.width() // 4), max(1, widget.height() // 4),
                                    alpha=200 if translucent else 255)
        p = QPainter(widget)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode_Source)    # remplace, ne mélange pas
        p.drawImage(widget.rect(), small)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.drawTiledPixmap(widget.rect(), self._overlay_tile(widget.devicePixelRatioF()))
        p.end()

    def _advance(self):
        """Fait dériver les halos au rythme de l'horloge, plus vite pendant un jeu."""
        if self.is_still():
            self._last_paint = None
            return
        now = time.monotonic()
        if self._last_paint is not None:
            speed = 1.6 if self.in_game else 1.0
            self._phase += min(0.3, now - self._last_paint) * speed * 0.7
        self._last_paint = now

    def _sky_and_halos(self, w, h, alpha):
        heat = self._heat
        img = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        sky = QLinearGradient(0, 0, 0, h)
        sky.setColorAt(0.0, QColor(24 + int(30 * heat), 17, 14, alpha))
        sky.setColorAt(1.0, QColor(13 + int(18 * heat), 10, 12, alpha))
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(img.rect(), sky)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        strength = self._halo_strength()
        for x, y, radius, rgb, halo_alpha in self._halos():
            glow = QRadialGradient(QPointF(x * w, y * h), radius * max(w, h))
            glow.setColorAt(0.0, QColor(*rgb, min(255, int(halo_alpha * strength))))
            glow.setColorAt(1.0, QColor(*rgb, 0))
            p.fillRect(img.rect(), QBrush(glow))
        p.end()
        return img

    def _halo_strength(self):
        """Curseur d'intensité, charge GPU, et calme pendant un jeu."""
        strength = 0.2 + 1.4 * glass_level()
        strength *= 0.85 + 0.35 * self._gpu_load
        if self._is_calm():
            strength *= 0.65
        return strength

    def _halos(self):
        """Les trois halos : (x, y, rayon) en fraction de la fenêtre, couleur, opacité.
        Chacun suit sa propre courbe lente, pour que le mouvement ne se répète pas."""
        t, heat = self._phase, self._heat
        accent = _mix(claude_orb(), HOT_COLOR, heat * 0.85)
        violet = _mix((140, 100, 255), HOT_COLOR, heat * 0.6)
        teal = _mix((60, 220, 190), HOT_COLOR, heat * 0.6)
        return (
            (0.18 + 0.16 * math.sin(t * 0.23),
             0.12 + 0.10 * math.cos(t * 0.19), 0.70, accent, 120),
            (0.86 + 0.10 * math.cos(t * 0.17),
             0.50 + 0.14 * math.sin(t * 0.21), 0.75, violet, 72),
            (0.30 + 0.18 * math.sin(t * 0.15 + 2),
             0.96 + 0.05 * math.cos(t * 0.27), 0.70, teal, 58),
        )

    def _grain_brush(self):
        """Grain très fin, calculé une fois : donne de la matière au fond."""
        if self._grain is None:
            rng = random.Random(7)
            img = QImage(TILE, TILE, QImage.Format_ARGB32)
            for y in range(TILE):
                for x in range(TILE):
                    v = rng.randint(0, 255)
                    img.setPixelColor(x, y, QColor(v, v, v, rng.randint(0, 14)))
            self._grain = QBrush(img)
        return self._grain

    def _overlay_tile(self, dpr):
        """Tuile (grain + quadrillage) répétée sur la fenêtre : minuscule à refaire quand
        l'intensité change, et à la résolution de l'écran (dpr, écrans HiDPI) pour que
        les traits restent nets."""
        level = glass_level()
        key = (int(level * 100), dpr)
        if self._overlay_key != key:
            pix = QPixmap(int(TILE * dpr), int(TILE * dpr))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.fillRect(QRectF(0, 0, TILE, TILE), self._grain_brush())
            p.setPen(QPen(QColor(255, 255, 255, int(2 + 14 * level)), 1))
            for k in range(0, TILE, GRID_STEP):
                p.drawLine(k, 0, k, TILE)
                p.drawLine(0, k, TILE, k)
            p.end()
            self._overlay, self._overlay_key = pix, key
        return self._overlay
