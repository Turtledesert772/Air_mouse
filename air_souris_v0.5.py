"""Air souris : une caméra au-dessus du bureau, la main posée sert de souris.

Pincer pouce + index, bref = clic gauche ; tenu sans bouger = clic droit ;
tenu en déplaçant la main = glisser.
Main soulevée = le curseur ne bouge plus, comme une souris qu'on repositionne.

Windows. Développé par TurtleDesert avec Claude Code.
Lancer : lancer_air_souris_v0.5.bat   Essai sans caméra : python air_souris_v0.5.py --test
"""
import ctypes
import json
import math
import sys
import time
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
MODELE = DOSSIER / "hand_landmarker.task"
REGLAGES = DOSSIER / "reglages_air_souris.json"
TITRE = "Air souris"

# Pincement avec hysteresis : distance entre bouts de doigts / taille de la main.
PINCE_ON, PINCE_OFF = 0.30, 0.48
# Lissage (filtre One Euro), niveaux 1 a 5 : (coupure au repos, reactivite).
LISSAGES = [(1.4, 0.012), (0.9, 0.009), (0.6, 0.006), (0.35, 0.004), (0.2, 0.003)]
D_CUTOFF = 1.0
# Main levee = paume plus grosse dans l'image que posee sur le bureau (rapport, choix avec H).
SEUILS_LEVEE = [1.07, 1.10, 1.15]

# Sensibilite du pincement, niveaux 1 a 3 (touche J) : facteur sur l'ecart mesure.
SENS_PINCE = [1.0, 0.8, 0.65]
APPUI_LONG = 0.6     # s : pince tenu sans bouger = clic droit
IMAGES_CALIBRAGE = 20

DELAI_PRISE = 0.25   # s : main posee depuis ce temps avant de bouger le curseur
PERTE_MAX = 0.25     # s : au-dela, la main est partie (bouton relache)
RECUL = 0.2          # s : au clic ou a la levee, on annule les derniers mouvements
APRES_CLIC = 0.15    # s : curseur fige apres avoir relache
SEUIL_GLISSER = 50   # px : pince et deplace plus que ca = glisser


class UnEuro:
    """Lisse une coordonnee : fort quand la main est immobile, leger quand elle va vite."""

    def __init__(self, coupure, beta):
        self.coupure, self.beta = coupure, beta
        self.x, self.dx, self.t = None, 0.0, 0.0

    @staticmethod
    def _alpha(coupure, dt):
        return 1 / (1 + 1 / (2 * math.pi * coupure * dt))

    def __call__(self, v, t):
        if self.x is None:
            self.x, self.dx, self.t = v, 0.0, t
            return v
        dt = max(t - self.t, 1e-3)
        self.t = t
        self.dx += self._alpha(D_CUTOFF, dt) * ((v - self.x) / dt - self.dx)
        self.x += self._alpha(self.coupure + self.beta * abs(self.dx), dt) * (v - self.x)
        return self.x


def lever(rapport, leve, seuil):
    """Main levee ? Avec hysteresis pour ne pas clignoter au seuil."""
    return rapport > (1 + (seuil - 1) * 0.6 if leve else seuil)


def mediane(valeurs):
    v = sorted(valeurs)
    return v[len(v) // 2]


class Pilote:
    """Souris relative : maj() rend une liste d'actions :
    ('bouger', dx, dy), ('appuyer',), ('relacher',), ('droit',)."""

    def __init__(self):
        self.appuye = False
        self.lissage = 3
        self._oublier()

    def _oublier(self):
        niveau = LISSAGES[self.lissage - 1]
        self.fx, self.fy = UnEuro(*niveau), UnEuro(*niveau)
        self.vue_depuis = self.vue_a = self.avant = None
        self.pince = self.arme = self.glisse = self.fait = self.en_cours = False
        self.histo, self.ecarts = [], []
        self.reste = [0.0, 0.0]
        self.tenu = [0.0, 0.0]
        self.appuye_a = self.libre_a = 0.0

    def lacher(self):
        """Pause, main levee ou partie, fermeture : ne jamais laisser le bouton enfonce."""
        actions = [("relacher",)] if self.appuye else []
        self.appuye = False
        self._oublier()
        return actions

    def _bouger(self, actions, t, dx, dy):
        x, y = self.reste[0] + dx, self.reste[1] + dy
        ix, iy = round(x), round(y)
        self.reste = [x - ix, y - iy]
        if ix or iy:
            actions.append(("bouger", ix, iy))
            self.histo.append((t, ix, iy))

    def _reculer(self, actions, t):
        """Annule le mouvement parasite fait pendant que la main commencait son geste."""
        dx = sum(h[1] for h in self.histo if t - h[0] <= RECUL)
        dy = sum(h[2] for h in self.histo if t - h[0] <= RECUL)
        if dx or dy:
            actions.append(("bouger", -dx, -dy))
        self.histo = []

    def maj(self, t, point=None, index=None, leve=False):
        """point = paume en pixels ecran virtuels (deja multiplies par la vitesse) ;
        index = ecart pouce-index / taille de main. point=None : pas de main."""
        if point is None:
            if self.vue_a is not None and t - self.vue_a > PERTE_MAX:
                return self.lacher()
            return []
        if leve:
            if self.vue_depuis is None:
                return []
            actions = []
            if not self.appuye:
                self._reculer(actions, t)
            return actions + self.lacher()
        if self.vue_depuis is None:
            self.vue_depuis = t
        self.vue_a = t
        x, y = self.fx(point[0], t), self.fy(point[1], t)
        avant, self.avant = self.avant, (x, y)
        etait_pince = self.pince
        self.pince = index < (PINCE_OFF if self.pince else PINCE_ON)
        # Doigts en train de se fermer : on fige avant meme que le clic soit detecte.
        ecart = index
        self.ecarts = [e for e in self.ecarts if t - e[0] <= 0.12] + [(t, ecart)]
        ferme = ecart < 0.7 and self.ecarts[0][1] - ecart > 0.12
        if t - self.vue_depuis < DELAI_PRISE or avant is None:
            return []
        dx, dy = x - avant[0], y - avant[1]
        # Une main qui arrive deja pincee ne clique pas : il faut l'ouvrir d'abord.
        arme = self.arme
        self.arme = not self.pince
        actions = []
        if self.pince and arme and not etait_pince:
            # Debut de pincement : on ne sait pas encore si c'est gauche, droit ou glisser.
            self._reculer(actions, t)
            self.glisse = self.fait = False
            self.appuye_a, self.tenu = t, [0.0, 0.0]
            self.en_cours = True
        elif self.en_cours and not self.pince:
            if self.appuye:
                actions.append(("relacher",))
                self.appuye = False
            elif not self.fait:
                actions += [("appuyer",), ("relacher",)]
            self.en_cours = self.glisse = False
            self.libre_a = t + APRES_CLIC
        elif self.en_cours:
            # Curseur fige pendant le pincement, sauf vrai deplacement.
            if self.glisse:
                self._bouger(actions, t, dx, dy)
            elif not self.fait:
                self.tenu = [self.tenu[0] + dx, self.tenu[1] + dy]
                if math.hypot(*self.tenu) > SEUIL_GLISSER and t - self.appuye_a > 0.15:
                    actions.append(("appuyer",))
                    self.appuye = self.glisse = True
                elif t - self.appuye_a >= APPUI_LONG:
                    actions.append(("droit",))
                    self.fait = True
        elif not (ferme or t < self.libre_a):
            self._bouger(actions, t, dx, dy)
        self.histo = [h for h in self.histo if t - h[0] <= RECUL]
        return actions


# ---------------------------------------------------------------- Windows

class Souris:
    def __init__(self):
        self.u = ctypes.windll.user32
        self.u.SetProcessDPIAware()
        self.largeur, self.hauteur = self.u.GetSystemMetrics(0), self.u.GetSystemMetrics(1)

    def faire(self, actions):
        for a in actions:
            if a[0] == "bouger":
                # Position reelle + deplacement : la vraie souris reste utilisable.
                p = (ctypes.c_long * 2)()
                self.u.GetCursorPos(p)
                self.u.SetCursorPos(p[0] + a[1], p[1] + a[2])
            elif a[0] == "droit":
                self.u.mouse_event(0x0008, 0, 0, 0, 0)
                self.u.mouse_event(0x0010, 0, 0, 0, 0)
            else:
                self.u.mouse_event(0x0002 if a[0] == "appuyer" else 0x0004, 0, 0, 0, 0)

    def f8_appuyee(self):
        """Vrai une fois par appui sur F8, meme fenetre cachee."""
        return bool(self.u.GetAsyncKeyState(0x77) & 1)


def lire_reglages():
    r = {"camera": 0, "rotation": 0, "miroir": False, "vitesse": 1.0, "lissage": 3,
         "levee": 1, "bureau": None,
         "sens": 2}
    try:
        r.update(json.loads(REGLAGES.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return r


def creer_detecteur():
    import mediapipe as mp
    from mediapipe.tasks import python as taches
    from mediapipe.tasks.python import vision
    options = vision.HandLandmarkerOptions(
        # Lu en memoire : MediaPipe echoue sur les chemins Windows avec accents.
        base_options=taches.BaseOptions(model_asset_buffer=MODELE.read_bytes()),
        running_mode=vision.RunningMode.VIDEO, num_hands=1,
        min_hand_detection_confidence=0.6, min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.5)
    return mp, vision.HandLandmarker.create_from_options(options)


def ouvrir_camera(cv2, numero):
    cam = cv2.VideoCapture(numero, cv2.CAP_DSHOW)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    return cam


def main():
    import cv2
    import numpy as np

    mp, detecteur = creer_detecteur()
    if "--test" in sys.argv:
        noir = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((720, 1280, 3), np.uint8))
        detecteur.detect_for_video(noir, 1)
        print("OK : MediaPipe et le modele de main fonctionnent.")
        return

    souris, pilote, reglages = Souris(), Pilote(), lire_reglages()
    cam = ouvrir_camera(cv2, reglages["camera"])
    rotations = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
    cv2.namedWindow(TITRE, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(TITRE, 640, 360)
    pilote.lissage = reglages["lissage"]
    leve, rapport = False, 1.0
    calibrage = None
    pause, signature, debut, dernier_ts, rates = False, 0.0, time.monotonic(), 0, 0
    souris.f8_appuyee()

    try:
        while True:
            ok, image = cam.read()
            t = time.monotonic()
            if ok:
                rates = 0
                if reglages["rotation"] in rotations:
                    image = cv2.rotate(image, rotations[reglages["rotation"]])
                if reglages["miroir"]:
                    image = cv2.flip(image, 1)
            else:
                rates += 1
                image = np.zeros((360, 640, 3), np.uint8)
                time.sleep(0.05)
            h, w = image.shape[:2]

            points = None
            if ok and not pause:
                dernier_ts = max(dernier_ts + 1, int((t - debut) * 1000))
                rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
                res = detecteur.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), dernier_ts)
                points = res.hand_landmarks[0] if res.hand_landmarks else None

            index = paume = None
            if points:
                # En 3D : vu de dessus, le pouce peut passer sous un doigt sans le toucher.
                def dist(a, b):
                    p, q = points[a], points[b]
                    return math.hypot((p.x - q.x) * w, (p.y - q.y) * h, (p.z - q.z) * w)
                taille = dist(0, 9) or 1
                facteur = SENS_PINCE[reglages["sens"] - 1]
                index = facteur * dist(4, 8) / taille
                # Quatre mesures de la paume : le pincement ne les change pas.
                paume = [dist(0, 5) / w, dist(0, 9) / w, dist(0, 17) / w, dist(5, 17) / w]
                if calibrage is not None:  # touche B : mediane sur quelques images
                    calibrage.append(paume)
                    if len(calibrage) >= IMAGES_CALIBRAGE:
                        reglages["bureau"] = [mediane(c[i] for c in calibrage) for i in range(4)]
                        calibrage, rapport, leve = None, 1.0, False
                        REGLAGES.write_text(json.dumps(reglages), encoding="utf-8")
                        souris.faire(pilote.lacher())
                if reglages["bureau"]:
                    ratios = sorted(a / (b or 1) for a, b in zip(paume, reglages["bureau"]))
                    rapport += 0.4 * ((ratios[1] + ratios[2]) / 2 - rapport)
                    leve = lever(rapport, leve, SEUILS_LEVEE[reglages["levee"]])
                # Centre de la paume : bouge bien moins qu'un doigt quand on pince.
                px = sum(points[i].x for i in (0, 5, 9, 13, 17)) / 5
                py = sum(points[i].y for i in (0, 5, 9, 13, 17)) / 5
                # La vitesse 1.0 : 60 % de la largeur de l'image traverse l'ecran.
                gain = reglages["vitesse"] * souris.largeur / 0.6
                point = (px * gain, py * h / w * gain)
                souris.faire(pilote.maj(t, point, index, leve))
            elif not pause:
                souris.faire(pilote.maj(t))

            # ---- apercu
            if points:
                for i, p in enumerate(points):
                    rayon = 10 if i in (4, 8, 12) else 4
                    couleur = (0, 165, 255) if leve else (0, 255, 0)
                    cv2.circle(image, (int(p.x * w), int(p.y * h)), rayon, couleur, -1)
            if not ok and rates > 10:
                etat = "Camera muette : C pour en essayer une autre"
            elif pause:
                etat = "PAUSE (F8)"
            elif index is None:
                etat = "pas de main"
            elif leve:
                etat = f"MAIN LEVEE (hauteur {rapport:.2f})"
            elif pilote.glisse:
                etat = "GLISSE"
            elif pilote.en_cours:
                etat = "CLIC DROIT" if pilote.fait else "PINCE : lacher = gauche, tenir = droit"
            else:
                etat = f"pince {index:.2f} (clic sous {PINCE_ON})  hauteur {rapport:.2f}"
            if calibrage is not None:
                etat = "CALIBRAGE : ne bouge pas la main"
            elif not reglages["bureau"]:
                etat += "  - main a plat sur le bureau puis B"
            lignes = [etat, f"cam {reglages['camera']}  rot {reglages['rotation']}  vitesse {reglages['vitesse']:.1f}"
                            f"  lissage {reglages['lissage']}  levee {SEUILS_LEVEE[reglages['levee']]}",
                      f"clic {reglages['sens']}   J sensibilite du clic",
                      "F8 pause  B bureau  +/- vitesse  L lissage  H levee",
                      "R tourner  M miroir  C camera  Q quitter"]
            if t - signature < 4:
                lignes.append("Developpe par TurtleDesert avec Claude Code")
            for i, texte in enumerate(lignes):
                pos = (10, 30 + i * 28)
                cv2.putText(image, texte, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
                cv2.putText(image, texte, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 1)
            cv2.imshow(TITRE, image)

            # ---- commandes
            touche = cv2.waitKey(1) & 0xFF
            avant = dict(reglages)
            if souris.f8_appuyee() or touche == ord("p"):
                pause = not pause
                souris.faire(pilote.lacher())
            if touche in (ord("q"), 27) or cv2.getWindowProperty(TITRE, cv2.WND_PROP_VISIBLE) < 1:
                break
            if touche == ord("r"):
                reglages["rotation"] = (reglages["rotation"] + 90) % 360
                reglages["bureau"] = None
                leve, rapport = False, 1.0
            elif touche == ord("m"):
                reglages["miroir"] = not reglages["miroir"]
            elif touche in (ord("+"), ord("=")):
                reglages["vitesse"] = min(round(reglages["vitesse"] + 0.2, 1), 4.0)
            elif touche == ord("-"):
                reglages["vitesse"] = max(round(reglages["vitesse"] - 0.2, 1), 0.4)
            elif touche == ord("l"):
                reglages["lissage"] = pilote.lissage = reglages["lissage"] % len(LISSAGES) + 1
            elif touche == ord("h"):
                reglages["levee"] = (reglages["levee"] + 1) % len(SEUILS_LEVEE)
            elif touche == ord("b"):
                calibrage = []
            elif touche == ord("j"):
                reglages["sens"] = reglages["sens"] % 3 + 1
            elif touche == ord("c"):
                reglages["camera"] = (reglages["camera"] + 1) % 4
                reglages["bureau"] = None
                leve, rapport = False, 1.0
                cam.release()
                cam = ouvrir_camera(cv2, reglages["camera"])
                rates = 0
            elif touche == ord("t"):
                signature = t
            if reglages != avant:
                souris.faire(pilote.lacher())
                REGLAGES.write_text(json.dumps(reglages), encoding="utf-8")
    finally:
        souris.faire(pilote.lacher())
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
