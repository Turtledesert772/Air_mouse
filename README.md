# Air souris

Une caméra au-dessus du bureau filme la main vue de dessus : la main posée sert de souris. Windows, Python, MediaPipe.

## Gestes
- Pincer pouce + index, bref : clic gauche.
- Pincement tenu sans bouger (0,6 s) : clic droit.
- Pincement tenu en déplaçant la main : glisser.
- Main soulevée : le curseur ne bouge plus, pour la repositionner.

## Installation
Il faut Python (ajouté au PATH) et une webcam.

1. Une fois : `installer_air_souris_v0.5.bat` (installe MediaPipe et teste le modèle).
2. Ensuite : `lancer_air_souris_v0.5.bat`.
3. Poser la main à plat sur le bureau et appuyer sur `B` (à refaire si la caméra bouge).

## Touches
`B` bureau, `J` sensibilité du clic, `+`/`-` vitesse, `L` lissage, `H` seuil de levée, `R` tourner, `M` miroir, `C` caméra, `P` ou `F8` pause, `Q` quitter.

## Limites
- Écran principal seulement.
- Ne clique pas dans les fenêtres lancées en administrateur.
- La main sur le clavier, sous la caméra, déplace aussi le curseur : `F8`.

## Composant tiers
`hand_landmarker.task` est le modèle Hand Landmarker de MediaPipe (Google, licence Apache 2.0).

Développé par TurtleDesert avec Claude Code.
