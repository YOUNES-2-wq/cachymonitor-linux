"""Fenêtre principale hors écran : le fond reste plein quand on quitte la transparence."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def fenetre():
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication
    # Mode test de Qt : les réglages vont dans un dossier à part, jamais dans les vrais.
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    import cachymonitor as cm
    win = cm.MainWindow()
    win.sampler.stop()
    win.sampler.sampled.disconnect()
    win.update_bar.check = lambda *a, **k: None
    win.show()
    yield cm, win
    win.sampler.stop()
    win.hide()
    del app


def _pixel_du_coin(win):
    return win.grab().toImage().pixelColor(2, 2)


def test_fond_plein_apres_transparence(fenetre):
    # Défaut corrigé en 1.6.0 : activer puis retirer la transparence laissait la
    # fenêtre sans fond, y compris avec un thème normal (le bureau se voyait derrière).
    cm, win = fenetre
    win.theme.setCurrentIndex(cm.THEME_MODES.index("claude"))
    win.transparent.setChecked(True)
    win.transparent.setChecked(False)
    win.theme.setCurrentIndex(cm.THEME_MODES.index("gruvbox"))
    assert _pixel_du_coin(win).alpha() == 255


def test_fond_plein_pour_chaque_theme(fenetre):
    cm, win = fenetre
    for mode in cm.THEME_MODES[1:]:
        win.theme.setCurrentIndex(cm.THEME_MODES.index(mode))
        assert _pixel_du_coin(win).alpha() == 255, mode


def test_dialogues_opaques_avec_le_theme_claude(fenetre):
    # Le fond transparent du thème Claude ne doit pas vider les boîtes de dialogue.
    cm, win = fenetre
    from PySide6.QtWidgets import QMessageBox
    win.theme.setCurrentIndex(cm.THEME_MODES.index("claude"))
    box = QMessageBox(win)
    box.setText("test")
    box.show()
    assert box.grab().toImage().pixelColor(6, 6).alpha() == 255
    box.close()


def test_ancien_mode_compact_ignore(fenetre):
    # Mode compact retiré : un réglage resté coché ne doit plus rien cacher.
    cm, win = fenetre
    s = cm.app_settings()
    s.setValue("compact", True)
    try:
        win._load_settings()
    finally:
        s.remove("compact")
    for w in (win.controllers, win.game, win.game.ft_graph, win.game.hud_btn, win.cpu.trend, win.cpu.hw):
        assert not w.isHidden()


def test_cocher_une_carte_la_montre(fenetre):
    _cm, win = fenetre
    for key, panel in (("controllers", win.controllers), ("network", win.network), ("cpu", win.cpu)):
        for on in (False, True):
            win.card_boxes[key].setChecked(on)
            assert panel.isHidden() is not on, key


def test_curseur_d_intensite_redessine_toutes_les_cartes(fenetre, monkeypatch):
    # Défaut corrigé en 1.7.2 : les cartes Disques, Réseau et Cœurs CPU étaient oubliées.
    _cm, win = fenetre
    assert set(win.cards) == set(win.card_boxes)
    redessinees = []
    for key, card in win.cards.items():
        monkeypatch.setattr(card, "update", lambda key=key: redessinees.append(key))
    win._on_intensity(50)
    win._restyle_timer.stop()
    assert set(redessinees) == set(win.cards)
