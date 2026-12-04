"""Textes d'une slide : morceaux mis en forme, typographie française, mesure avec la police Marianne.

Les longueurs sont en pixels d'une scène de 1920 × 1080, celle des styles de la version HTML ;
construire_pptx.py les convertit (1 px = 6 350 EMU = 0,5 pt). La mesure coupe les lignes comme
PowerPoint : aux espaces ordinaires et après un trait d'union, jamais à une espace insécable.
"""
import os
import re
from dataclasses import dataclass, field

from PIL import ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
POLICES = os.path.join(os.path.dirname(ICI), "assets", "polices")
FICHIERS = {False: "Marianne-Regular.ttf", True: "Marianne-Bold.ttf"}
TAILLE_MESURE = 400   # la mesure se fait en grand, puis se ramène à la taille voulue : moins d'arrondis
MARGE_LARGEUR = 0.97  # une ligne est mesurée contre 97 % de sa zone, pour couvrir l'écart entre moteurs de rendu


@dataclass
class Morceau:
    texte: str
    em: bool = False
    gras: bool = False
    sup: bool = False
    sub: bool = False


@dataclass
class Style:
    taille: float                 # taille du texte, en px
    lh: float = 1.3               # interligne, en multiple de la taille
    gras: bool = False
    couleur: str = "3a3a3a"
    approche: float = 0.0         # espacement des lettres, en em
    capitales: bool = False
    align: str = "g"              # g, c, d
    sombre: bool = False          # fond sombre : le mot à retenir passe en blanc souligné
    puce: str = ""                # couleur d'une puce carrée, si le paragraphe en porte une
    retrait: float = 0.0          # retrait de la puce, en px

    def ligne(self):
        return self.taille * self.lh


@dataclass
class Paragraphe:
    morceaux: list
    style: Style
    avant: float = 0.0            # espace avant le paragraphe, en px

    def texte(self):
        return "".join(m.texte for m in self.morceaux)


@dataclass
class Mesure:
    lignes: int = 0
    hauteur: float = 0.0
    largeur: float = 0.0          # la ligne la plus longue
    mot_trop_long: bool = False
    detail: list = field(default_factory=list)


_POLICES = {}


def police(gras):
    if gras not in _POLICES:
        _POLICES[gras] = ImageFont.truetype(os.path.join(POLICES, FICHIERS[gras]), TAILLE_MESURE)
    return _POLICES[gras]


def largeur(texte, taille, gras=False, approche=0.0):
    """Largeur d'un texte d'un seul tenant, en px, sans crénage (PowerPoint n'en applique pas par défaut)."""
    if not texte:
        return 0.0
    base = police(gras).getlength(texte, features=["-kern"]) * taille / TAILLE_MESURE
    return base + approche * taille * len(texte)


# ---------- Typographie ----------

ESPACES = re.compile(r"[ \t\r\n\f]+")


def insecables(t):
    """Typographie française : pas de retour à la ligne avant : ; ! ? » % €, après «, ni au milieu d'un nombre."""
    t = re.sub(r" ([:;!?»%€])", "\u00a0\\1", t)
    t = t.replace("« ", "«\u00a0")
    return re.sub(r"(\d) (?=\d{3}(?!\d))", "\\1\u00a0", t)


def morceaux(noeud, em=False, gras=False, sup=False, sub=False):
    """Les morceaux de texte d'un emplacement, espaces réduits comme en HTML."""
    bruts = []

    def visite(n, em, gras, sup, sub):
        for e in n.enfants:
            if isinstance(e, str):
                bruts.append(Morceau(ESPACES.sub(" ", e), em, gras, sup, sub))
            elif e.tag == "br":
                bruts.append(Morceau("\n", em, gras, sup, sub))
            else:
                visite(e, em or e.tag == "em", gras or e.tag == "strong", sup or e.tag == "sup", sub or e.tag == "sub")

    visite(noeud, em, gras, sup, sub)
    sortie, avant = [], "\n"   # « avant » : le dernier caractère écrit ; un début de texte compte comme un retour
    for m in bruts:
        t = m.texte
        if t != "\n" and avant in (" ", "\n"):
            t = t.lstrip(" ")
        if t == "\n" and sortie and sortie[-1].texte.endswith(" "):
            sortie[-1].texte = sortie[-1].texte.rstrip(" ")
        if t:
            sortie.append(Morceau(t, m.em, m.gras, m.sup, m.sub))
            avant = t[-1]
    if sortie:
        sortie[-1].texte = sortie[-1].texte.rstrip(" ")
    for m in sortie:
        if m.texte != "\n":
            m.texte = insecables(m.texte)
    return [m for m in sortie if m.texte]


def simple(texte, **options):
    """Un morceau unique, pour un texte qui ne vient pas d'un emplacement (pied, rubrique, numéro)."""
    return [Morceau(insecables(texte), **options)]


# ---------- Coupure des lignes ----------

def _mots(paragraphe):
    """Découpe en unités insécables : [(segments [(texte, gras)], espace qui suit, retour forcé)]."""
    st = paragraphe.style
    unites, courant = [], []

    def fermer(espace, retour=False):
        unites.append((courant[:], espace, retour))
        courant.clear()

    for m in paragraphe.morceaux:
        gras = st.gras or m.gras
        texte = m.texte.upper() if st.capitales else m.texte
        if texte == "\n":
            fermer("", True)
            continue
        for k, bout in enumerate(re.split(r"( )", texte)):
            if bout == " ":
                fermer(" ")
            elif bout:
                # Coupure permise après un trait d'union suivi d'une lettre.
                pieces = re.split(r"(?<=[A-Za-zÀ-ÿ]-)(?=[A-Za-zÀ-ÿ])", bout)
                for j, p in enumerate(pieces):
                    courant.append((p, gras))
                    if j < len(pieces) - 1:
                        fermer("")
    if courant:
        fermer("")
    return unites


def mesurer(paragraphes, zone):
    """Mesure des paragraphes dans une zone de `zone` px de large : lignes, hauteur, mot trop long."""
    res = Mesure()
    for k, p in enumerate(paragraphes):
        st = p.style
        dispo = (zone - st.retrait) * MARGE_LARGEUR
        lignes, ligne, plus_large = 1, 0.0, 0.0
        espace_en_attente = 0.0
        for segments, espace, retour in _mots(p):
            l_mot = sum(largeur(t, st.taille, g, st.approche) for t, g in segments)
            if l_mot > dispo:
                res.mot_trop_long = True
            if ligne > 0 and ligne + espace_en_attente + l_mot > dispo:
                lignes += 1
                plus_large = max(plus_large, ligne)
                ligne = l_mot
            else:
                ligne += espace_en_attente + l_mot
            espace_en_attente = largeur(" ", st.taille, st.gras, st.approche) if espace else 0.0
            if retour:
                plus_large = max(plus_large, ligne)
                lignes += 1
                ligne, espace_en_attente = 0.0, 0.0
        plus_large = max(plus_large, ligne)
        res.lignes += lignes
        res.hauteur += lignes * st.ligne() + (p.avant if k else 0)
        res.largeur = max(res.largeur, plus_large + st.retrait)
        res.detail.append(lignes)
    return res


def largeur_naturelle(paragraphes):
    """La largeur d'un texte écrit sur une ligne, sans coupure."""
    total = 0.0
    for p in paragraphes:
        st = p.style
        total = max(total, sum(largeur(m.texte.upper() if st.capitales else m.texte, st.taille, st.gras or m.gras, st.approche)
                               for m in p.morceaux if m.texte != "\n") + st.retrait)
    return total
