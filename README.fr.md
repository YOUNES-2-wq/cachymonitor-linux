# CachyMonitor

[English](README.md) | **Français**

Moniteur système léger : **CPU, GPU, RAM, VRAM, températures et FPS**, avec graphes temps réel, plus la **batterie de ta manette**. Une application Python pour **Linux**, une seule dépendance (PySide6).

> ℹ️ Projet communautaire indépendant, créé par un utilisateur de CachyOS. **Non affilié à l'équipe officielle de CachyOS** — le nom traduit simplement l'affection pour la distribution.

https://github.com/user-attachments/assets/3706ad33-f0b8-41da-932f-064105579321

*Scène 3D faite pour la vidéo : le jeu est inventé, la fenêtre de CachyMonitor est la vraie interface,
qui rejoue des valeurs proches de celles mesurées dans un vrai jeu.*

![CachyMonitor en thème sombre](docs/screenshot.png)

*Jauges CPU / GPU / RAM / VRAM avec températures et courbes de tendance, et en bas les statistiques de session : FPS, 1 % low, 0.1 % low, frametime et goulot d'étranglement CPU/GPU.*

![CachyMonitor en thème clair, panneau Options ouvert](docs/screenshot-clair.png)

*Thème clair, panneau Options ouvert : intervalle de rafraîchissement, cible FPS, thème (clair / sombre / système), langue et affichage au-dessus des autres fenêtres.*

**21 thèmes**, dont un thème « Claude » en verre dépoli avec choix de la couleur d'accent
(intensité du verre, fond animé et mode compact dans le panneau Options) :

![CachyMonitor, thème Claude pendant une partie](docs/cachymonitor-theme2.png)

![CachyMonitor, thème Solarized Light avec le panneau Options ouvert](docs/cachymonitor-theme1.png)

![CachyMonitor, thème Gruvbox](docs/cachymonitor-theme3.png)

![CachyMonitor sur un second écran pendant une partie](docs/double-ecran.jpg)

**L'application parfaite pour mon deuxième écran.**

> 🌍 **Langue** — l'interface suit par défaut la langue du système (`LANG`/`LC_ALL`) :
> **français** si le bureau l'est, **anglais** partout ailleurs. Elle se change aussi
> à la main, à chaud, dans le panneau **⚙ Options → Langue** (Système / English /
> Français) ; le choix est mémorisé. Ajouter une langue = ajouter une entrée au
> dictionnaire `TRANSLATIONS` en haut de `cachymonitor.py`, les contributions sont
> bienvenues.

## Pourquoi CachyMonitor ?

Je suis un gamer et j'aime jouer à plusieurs jeux sur CachyOS. Je cherchais une application capable de monitorer mon matériel et de me donner un maximum d'informations sur le comportement de mes composants pendant le jeu — mais je n'ai trouvé aucun moniteur système pensé spécialement pour les jeux. J'ai donc décidé de créer le mien.

Comme je n'ai aucune formation de développeur, j'ai sollicité l'aide de mon ami IA, Claude, qui m'a énormément aidé. Le résultat a été tellement bluffant que j'ai eu envie de partager cette application avec toute personne qui souhaite l'essayer.

## Une première du genre 🚀

CachyMonitor s'appuie sur **[MangoHud](https://github.com/flightlessmango/MangoHud)**,
l'outil de référence qui enregistre les performances en jeu sous Linux. Mais là où
MangoHud affiche un **overlay par-dessus le jeu**, CachyMonitor va plus loin : il
**transforme ces logs en véritables statistiques de session**, dans une fenêtre à part.

À ma connaissance, c'est **la première application de ce genre** — une fenêtre
compagnon, distincte du jeu, qui réunit dans une seule interface visuelle :

- les **statistiques de session calculées** — 1 % low, 0,1 % low, moyenne, pics de
  frametime (micro-saccades) et **goulot d'étranglement CPU vs GPU** ;
- les **jauges de composants en direct** — CPU, GPU, RAM, VRAM, fréquences,
  consommation et températures, avec courbes de tendance ;
- le tout **sans overlay** qui s'affiche par-dessus le jeu, dans une appli légère
  (un seul fichier Python, une seule dépendance) ;
- la **manette** : modèle, connexion câble ou Bluetooth et niveau de batterie,
  pour ne plus se faire surprendre en pleine partie ;
- des cartes en option, décochées par défaut (Options > Cartes) : **chaque disque**
  détecté (place utilisée, vitesse de lecture/écriture, température si le disque la
  donne), le débit **réseau** et la charge de **chaque cœur** du CPU ;
- **21 thèmes** (clair, sombre, noir OLED, Nord, Dracula, Catppuccin, Tokyo Night, Gruvbox… et un
  thème « Claude » en verre dépoli), au choix ou en suivant automatiquement le bureau ;
- un **mode compact** et le choix des cartes à afficher.

Les briques existaient déjà (MangoHud, Goverlay…), mais personne ne les avait
assemblées en un **tableau de bord compagnon pensé pour le jeu**. C'est toute
l'idée de CachyMonitor : ne pas réinventer la mesure, mais la rendre **lisible et
analysable**. 🙏 Merci à l'équipe de MangoHud, sans qui rien de tout ça ne serait possible.

## Installation sur Linux

> **CachyMonitor fonctionne sur n'importe quelle distribution Linux** (Arch,
> CachyOS, Fedora, Ubuntu, Debian, openSUSE, Pop!\_OS…). Il ne lit que des sources
> standard du noyau (`/proc`, `/sys`, `hwmon`), `nvidia-smi` et les logs MangoHud :
> rien n'est spécifique à une distribution. La seule différence entre distros, c'est
> la manière d'installer la dépendance (**PySide6**).
>
> - **Distros basées sur Arch** (CachyOS, Manjaro, EndeavourOS…) → installation en une
>   commande via l'**AUR** (ci-dessous).
> - **Toutes les autres distros** → installation manuelle depuis Git (section plus bas).
>
> **X11 comme Wayland** — aucune donnée ne transite par le serveur d'affichage, et
> Qt6 gère les deux. Testé sur les deux backends. Seule différence à connaître :
> l'option « au-dessus des autres fenêtres » est toujours respectée sous X11, alors
> que beaucoup de compositeurs Wayland ignorent cette demande venant d'une
> application — ce n'est pas un bug de CachyMonitor.

### Depuis l'AUR (recommandé, distros Arch)

[![AUR version](https://img.shields.io/aur/version/cachymonitor?label=AUR&color=1793d1&cacheSeconds=600)](https://aur.archlinux.org/packages/cachymonitor)

Sur CachyOS / Arch, avec un assistant AUR — par exemple `paru` :

```sh
paru -S cachymonitor
```

ou `yay` :

```sh
yay -S cachymonitor
```

Puis lance **CachyMonitor** depuis ton menu d'applications, ou la commande `cachymonitor`.

**Mises à jour.** L'appli cherche une nouvelle version peu après son démarrage, puis toutes les 6 h (AUR pour le paquet, releases GitHub sinon) : une seule requête vers `aur.archlinux.org` ou `api.github.com`, sans rien sur toi. Une barre prévient quand une version existe ; rien ne s'installe sans ton clic. Pour le paquet AUR, le bouton lance `yay`/`paru` (avec `pkexec` pour le mot de passe).

### Manuellement, sur n'importe quelle distribution

Fonctionne partout : il suffit de **Python 3** (déjà présent sur toute distro) et de
**PySide6**.

**1. Installe PySide6** avec le gestionnaire de paquets de ta distro :

```sh
# Arch / CachyOS / Manjaro
sudo pacman -S pyside6

# Fedora
sudo dnf install python3-pyside6

# Ubuntu / Debian / Pop!_OS / Mint
# Debian découpe PySide6 en un paquet par module Qt : il n'existe pas de paquet
# « python3-pyside6 » global. CachyMonitor n'a besoin que de ces trois-là.
sudo apt install python3-pyside6.qtcore python3-pyside6.qtgui python3-pyside6.qtwidgets

# openSUSE
sudo zypper install python3-PySide6
```

> Si PySide6 n'est pas packagé sur ta distro, tu peux toujours l'installer avec pip
> (idéalement dans un environnement virtuel) : `pip install PySide6`.

**2. Clone le dépôt :**

```sh
git clone https://github.com/YOUNES-2-wq/cachymonitor-linux.git
```

**3. Lance l'application :**

```sh
python3 cachymonitor-linux/cachymonitor.py
```

**4. (Optionnel) Ajoute CachyMonitor au menu des applications**, depuis le dossier
où tu as cloné le dépôt. Le lanceur fourni vise une installation système (AUR) :
cette commande en fait une copie qui pointe vers ton clone.

```sh
mkdir -p ~/.local/share/applications && sed -e "s|^Exec=.*|Exec=python3 $PWD/cachymonitor-linux/cachymonitor.py|" -e "s|^Icon=.*|Icon=$PWD/cachymonitor-linux/cachymonitor.svg|" cachymonitor-linux/cachymonitor.desktop > ~/.local/share/applications/cachymonitor.desktop
```

> Optionnel selon ton matériel : `mangohud` (statistiques en jeu), `nvidia-utils`
> (GPU NVIDIA), `pciutils` (nom du GPU), `dmidecode` (type/vitesse RAM). Chacun de ces
> paquets s'installe de la même façon selon ta distro (`dnf`, `apt`, `zypper`…).

## Sources des données

| Métrique       | Source                                   |
|----------------|------------------------------------------|
| CPU usage/cœur | `/proc/stat`                             |
| CPU fréquence  | `scaling_cur_freq`                       |
| CPU temp       | hwmon `k10temp` / `coretemp`             |
| RAM            | `/proc/meminfo` + `dmidecode`            |
| GPU / VRAM     | `nvidia-smi` (ou NVML), `amdgpu`, `i915` |
| FPS / session  | logs CSV de **MangoHud**                 |
| Manettes       | `/sys/class/input` + `power_supply`      |
| Disques        | `/sys/block` + `/proc/mounts`            |
| Réseau         | `/sys/class/net`                         |

## Activer le FPS (MangoHud)

Le FPS provient des **logs CSV** de MangoHud, pas de l'overlay à l'écran : avoir le HUD
MangoHud qui s'affiche dans le jeu **ne suffit pas**, il faut aussi que MangoHud
*enregistre* un log (ce qu'il ne fait pas par défaut).

**Le plus simple** : si CachyMonitor ne voit aucun log, il affiche un message et un bouton
**« Activer le logging MangoHud »**. Un clic (après confirmation) ajoute les bonnes lignes
dans ta config, avec une sauvegarde (`MangoHud.conf.cachymonitor.bak`). Relance ensuite le jeu.

**À la main** : ajoute à `~/.config/MangoHud/MangoHud.conf` :

```ini
output_folder=~/.local/share/MangoHud/logs
autostart_log=1
log_interval=100
log_duration=86400
```

> `log_duration` : sans lui, l'enregistrement s'arrête après 30 s et les FPS disparaissent.
> Tu peux aussi lancer l'enregistrement à la volée avec la touche `toggle_logging`
> (Maj gauche + F2 par défaut avec Goverlay).

Puis lance un jeu avec MangoHud :

- **Steam** → propriétés du jeu → options de lancement : `mangohud %command%`
- **En direct** : `mangohud <jeu>`

Dès qu'un jeu tourne et écrit un log, CachyMonitor affiche le FPS automatiquement
(et repasse à « — » quelques secondes après la fermeture du jeu).

> Les dossiers cherchés sont configurables en haut du script (`FPS_LOG_DIRS`).

## Compatibilité matérielle

CachyMonitor vise **tout matériel**, mais tout n'est pas vérifié.

| | CPU | GPU |
|---|---|---|
| **AMD** | ✅ testé (`k10temp`) | ⚠️ écrit, non testé (`amdgpu` via `/sys`) |
| **Intel** | ⚠️ écrit, non testé (`coretemp`) | ⚠️ partiel, non testé (`i915`/`xe`) |
| **NVIDIA** | — | ✅ testé (`nvidia-smi`) |

**Manettes** : ✅ testé avec une **DualSense (PS5) en Bluetooth**. Les
manettes Xbox (pilotes `xpad` / `xpadneo`), Switch Pro et DualShock 4 passent par
les mêmes fichiers du noyau et devraient fonctionner, mais n'ont pas été essayées.
Une manette dont le pilote ne publie pas sa batterie s'affiche quand même, avec
`—` à la place du pourcentage.

**Configuration réellement vérifiée** : AMD Ryzen 5 5600 + NVIDIA RTX 3060, sous
CachyOS / KDE Plasma / Wayland.

Le reste est écrit d'après la documentation du noyau, sans matériel sous la main
pour l'exécuter. L'application ne plantera pas si un capteur manque : la valeur
concernée affiche simplement `—`.

À noter pour les GPU Intel : le taux d'occupation n'est pas exposé dans `/sys`
et demande `intel_gpu_top` avec les droits root. Seuls le nom, la température et
la fréquence sont donc lus. La VRAM est de la mémoire partagée, sans compteur
dédié.

### J'ai besoin de vous 🙏

J'ai créé CachyMonitor seul, et je n'ai **qu'une seule machine** pour le tester
(AMD Ryzen 5 5600 + NVIDIA RTX 3060). Autrement dit : **je n'ai aucune idée de la
façon dont l'application se comporte sur un autre matériel que le mien.**

Un Radeon, un CPU Intel, un GPU intégré… chaque configuration est différente, et
sans vous, ces cas resteront des angles morts. C'est vraiment là que j'ai besoin
de la communauté : **votre commentaire est le seul moyen de savoir comment l'app
réagit sur votre matériel**, et donc de l'améliorer pour tout le monde.

Pas besoin d'être développeur, ni de lancer quoi que ce soit. Un simple mot —
« chez moi tout marche » ou « la température GPU affiche `—` » — m'aide déjà
énormément. Racontez-moi votre config et ce que vous voyez, ça compte pour moi 🙂

**➡️ [Laisser un commentaire (Discussions)](https://github.com/YOUNES-2-wq/cachymonitor-linux/discussions)**

<details>
<summary>💡 Optionnel : joindre un rapport matériel détaillé</summary>

Si vous voulez m'aider davantage, un petit script génère un rapport de vos
capteurs. Il est **en lecture seule**, ne demande **jamais** les droits root et
n'affiche **aucune** donnée personnelle — vous pouvez l'ouvrir et le lire avant
de le lancer :

```bash
cat scripts/hw-report.sh   # pour l'inspecter d'abord, en toute confiance
./scripts/hw-report.sh     # puis le lancer si vous le souhaitez
```

Collez sa sortie dans un commentaire ou une
[issue](https://github.com/YOUNES-2-wq/cachymonitor-linux/issues).
</details>

## Licence

[MIT](LICENSE) — tu peux utiliser, modifier et redistribuer ce code
librement, à condition de conserver la mention de copyright.
