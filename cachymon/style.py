"""CachyMonitor : palette Qt et feuille de style (QSS) du thème actif."""

from PySide6.QtGui import QColor, QPalette

from .theme import col, glass_level, is_glass


def build_palette():
    """Palette Qt du thème actif.

    Indispensable : les éléments dessinés par le style du bureau (flèches des
    compteurs, coche des cases, flèche du menu déroulant) ignorent la feuille de
    style et suivent la palette. Sans ça, un bureau en thème sombre les dessine
    en clair — donc invisibles — dès qu'on passe CachyMonitor en thème clair.
    """
    pal = QPalette()
    bg, card = QColor(col("bg")), QColor(col("card"))
    text, muted = QColor(col("text")), QColor(col("muted"))
    for role, c in (
        (QPalette.Window, bg),
        (QPalette.WindowText, text),
        (QPalette.Base, card),
        (QPalette.AlternateBase, bg),
        (QPalette.Text, text),
        (QPalette.Button, card),
        (QPalette.ButtonText, text),
        (QPalette.ToolTipBase, card),
        (QPalette.ToolTipText, text),
        (QPalette.PlaceholderText, muted),
        (QPalette.Highlight, QColor(col("cpu"))),
        (QPalette.HighlightedText, card),
    ):
        pal.setColor(role, c)
    pal.setColor(QPalette.Disabled, QPalette.Text, muted)
    pal.setColor(QPalette.Disabled, QPalette.WindowText, muted)
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, muted)
    return pal


def build_style():
    """Feuille de style du thème actif (regénérée à chaque changement)."""
    css = f"""
QWidget {{ background: {col('bg')}; color: {col('text')};
    font-family: 'Inter','Noto Sans',sans-serif; font-size: 13px; }}
/* Sans fond transparent, chaque libellé peint un rectangle de la couleur du
   fond général, visible comme une bande sur les cartes. */
QLabel, QCheckBox {{ background: transparent; }}
#appTitle {{ font-size: 20px; font-weight: 700; }}
#card {{ background: {col('card')}; border-radius: 14px; }}
#cardTitle {{ color: {col('muted')}; font-size: 12px; font-weight: 600;
    text-transform: uppercase; letter-spacing: 1px; }}
#cardHw {{ font-size: 11px; font-weight: 600; }}
#cardValue {{ font-size: 26px; font-weight: 700; }}
#cardSub {{ color: {col('muted')}; font-size: 12px; }}
#status {{ color: {col('muted')}; font-size: 11px; }}
#options {{ background: {col('card')}; border-radius: 12px; }}
#optButton {{ background: {col('card')}; color: {col('muted')};
    border: 1px solid {col('border')}; border-radius: 8px; padding: 5px 12px; font-weight: 600; }}
#optButton:hover {{ color: {col('text')}; }}
#optButton:checked {{ color: {col('cpu')}; border-color: {col('cpu')}; }}
#aboutButton {{ background: {col('bg')}; color: {col('muted')};
    border: 1px solid {col('border')}; border-radius: 6px; padding: 3px 10px; }}
#aboutButton:hover {{ color: {col('cpu')}; border-color: {col('cpu')}; }}
#updateBar {{ background: {col('card')}; border: 1px solid {col('cpu')}; border-radius: 10px; }}
#updateLabel {{ color: {col('text')}; font-weight: 600; }}
#updateButton {{ background: {col('cpu')}; color: {col('card')}; border: none;
    border-radius: 6px; padding: 4px 12px; font-weight: 700; }}
QProgressBar#updateProgress {{ background: {col('bg')}; border: none; border-radius: 4px; }}
QProgressBar#updateProgress::chunk {{ background: {col('cpu')}; border-radius: 4px; }}
QSpinBox, QComboBox {{ background: {col('card')}; color: {col('text')};
    border: 1px solid {col('border')}; border-radius: 6px; padding: 2px 6px; }}
/* combobox-popup: 0 => vraie liste déroulante sous le champ, au lieu du menu
   centré sur l'entrée courante que dessinent Breeze et Adwaita. */
QComboBox {{ combobox-popup: 0; }}
QComboBox QAbstractItemView {{ background-color: {col('card')}; color: {col('text')};
    border: 1px solid {col('border')}; outline: 0; selection-background-color: {col('cpu')};
    selection-color: {col('card')}; }}
/* Le conteneur du menu déroulant est translucide chez certains styles : on lui
   redonne un fond plein, sinon le bureau se voit à travers la liste. */
QComboBox QAbstractItemView::item {{ padding: 3px 6px; }}
QComboBox QListView {{ background-color: {col('card')}; }}
QCheckBox {{ color: {col('muted')}; spacing: 8px; }}
/* L'indicateur est dessiné ici plutôt que laissé au style natif, pour qu'il suive
   le thème de l'application. Le remplissage plein signale l'état coché. */
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {col('border')};
    border-radius: 4px; background: {col('bg')}; }}
QCheckBox::indicator:hover {{ border-color: {col('cpu')}; }}
QCheckBox::indicator:checked {{ background: {col('cpu')}; border-color: {col('cpu')}; }}
QSlider::groove:horizontal {{ height: 4px; background: {col('border')}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {col('cpu')}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {col('cpu')}; width: 14px; height: 14px;
    margin: -5px 0; border-radius: 7px; }}
QSlider:disabled::sub-page:horizontal, QSlider::sub-page:horizontal:disabled {{
    background: {col('muted')}; }}
"""
    return css + _glass_style() if is_glass() else css


# Thème Claude : surfaces en verre dépoli (blanc très léger, bord fin). Ajouté APRÈS
# la feuille normale pour la surcharger ; les listes déroulantes restent opaques.
_GLASS_STYLE = """
QWidget {{ background: transparent; }}
/* Les fenêtres qui ne sont pas la nôtre gardent un fond plein (la règle ci-dessus
   les viderait) ; placées après elle, ces règles de même poids l'emportent. */
QDialog, QMenu {{ background: {card}; }}
QToolTip {{ background: {card}; color: {text}; border: 1px solid {border}; }}
#card {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(255,255,255,{top}), stop:1 rgba(255,255,255,{bot}));
        border: 1px solid rgba(255,255,255,{edge}); border-radius: 18px; }}
#options {{ background: rgba(255,255,255,14); border: 1px solid rgba(255,255,255,26);
    border-radius: 14px; }}
#optButton {{ background: rgba(255,255,255,16); border: 1px solid rgba(255,255,255,40);
    border-radius: 10px; }}
#optButton:checked {{ background: rgba(255,138,92,40); }}
#aboutButton {{ background: rgba(255,255,255,12); border: 1px solid rgba(255,255,255,36); }}
#updateBar {{ background: rgba(255,255,255,16); }}
QSpinBox, QComboBox {{ background: rgba(255,255,255,18); border: 1px solid rgba(255,255,255,38); }}
QCheckBox::indicator {{ background: rgba(255,255,255,14); border: 1px solid rgba(255,255,255,50); }}
QSlider::groove:horizontal {{ background: rgba(255,255,255,40); }}
#appTitle {{ font-size: 22px; font-weight: 800; letter-spacing: 1px; color: {text}; }}
#cardTitle {{ letter-spacing: 2px; }}
"""


def _glass_style():
    level = glass_level()
    return _GLASS_STYLE.format(
        text=col("text"), card=col("card"), border=col("border"),
        top=int(12 + 40 * level), bot=int(5 + 16 * level), edge=int(14 + 40 * level),
    )
