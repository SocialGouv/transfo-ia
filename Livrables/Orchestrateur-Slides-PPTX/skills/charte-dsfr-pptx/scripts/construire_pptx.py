#!/usr/bin/env python3
"""Construit le PowerPoint d'un deck à partir de sa source, et vérifie que chaque texte tient dans sa zone.

La source est deck/slides.html, écrite avec les compositions qu'affiche reference.py. Le script
la contrôle d'abord (controle_deck.py) : s'il y trouve une erreur, il n'écrit rien. Sinon il
construit le PowerPoint : textes modifiables, graphiques natifs, tableaux natifs, notes d'orateur,
titre de chaque slide dans son champ titre. Il mesure chaque texte avec la police Marianne et
signale en erreur celui qui déborde de sa zone ; le fichier est alors écrit quand même, pour
qu'on puisse regarder la planche.

Usage : python3 construire_pptx.py chemin/slides.html [sortie.pptx]
Sortie par défaut : deck.pptx, à côté de slides.html.
Code de sortie : 0 aucune erreur · 1 au moins une erreur · 2 fichier illisible, usage incorrect ou python-pptx absent.
"""
import datetime
import io
import os
import re
import sys
from dataclasses import dataclass

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)

try:
    from lxml import etree
    from PIL import Image
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_MARKER_STYLE, XL_TICK_MARK
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml.ns import qn
    from pptx.util import Emu, Pt
except ImportError as e:  # pragma: no cover - dépend du poste
    print(f"Module Python manquant ({e.name}) : installer python-pptx, qui apporte aussi Pillow et lxml "
          "(pip install python-pptx).", file=sys.stderr)
    sys.exit(2)

from compositions import COMPOSITIONS  # noqa: E402
from controle_deck import analyser, controler  # noqa: E402
from mesure import Paragraphe, Style, largeur, largeur_naturelle, mesurer, morceaux, simple  # noqa: E402

IMAGES = os.path.join(os.path.dirname(ICI), "assets", "images")

# Couleurs du DSFR. Une couleur garde le même sens partout : bleu France = notre action ou le point à
# retenir, vert = acquis, orange = risque, gris = contexte ou point de départ.
BF, BF975, BF950, BF925, BF850 = "000091", "f5f5fe", "ececfe", "e3e3fd", "cacafb"
INK, INK2, INK3, LIGNE, ALT, BLANC = "161616", "3a3a3a", "666666", "dddddd", "f6f6f6", "ffffff"
VERT, VERT975, ORANGE, ORANGE975, ORANGE645, RETRAIT = "18753c", "dffee6", "b34000", "fef4f2", "e4794a", "cecece"

LARGEUR, HAUTEUR, PAD = 1920, 1080, 120
CONTENU = LARGEUR - 2 * PAD                 # 1680 px de large pour le contenu
EMU_PX = 6350                               # 1 px de la scène = 6 350 EMU = 0,5 pt
POLICE = "Marianne"


def E(px):
    return Emu(int(round(px * EMU_PX)))


def rgb(c):
    return RGBColor.from_string(c.upper())


# ---------- Le deck lu dans sa source ----------

@dataclass
class Element:
    attrs: dict
    slots: dict


@dataclass
class SlideSource:
    comp: str
    attrs: dict
    slots: dict
    items: dict
    notes: list

    def un(self, nom):
        liste = self.slots.get(nom) or []
        return liste[0] if liste else None


@dataclass
class DeckSource:
    titre: str
    marque: list
    pied: str
    temps: list
    slides: list


def lire_deck(html):
    racine, _ = analyser(html)
    tous = list(racine.descendants())
    titre = next((n.texte() for n in tous if n.tag == "title"), "")
    metas = {n.attrs.get("name"): n.attrs.get("content", "") for n in tous if n.tag == "meta" and n.attrs.get("name")}
    marque = [ligne.strip() for ligne in (metas.get("deck-marque") or "République / Française").split("/") if ligne.strip()]
    temps = [t.strip() for t in metas.get("deck-fil", "").split("|") if t.strip()]
    slides = []
    for s in (n for n in tous if n.tag == "section"):
        dedans = list(s.descendants())
        slots, items = {}, {}
        for n in dedans:
            if "data-slot" in n.attrs and n.ancetre("data-item", s) is None:
                slots.setdefault(n.attrs["data-slot"], []).append(n)
        for e in dedans:
            if "data-item" in e.attrs:
                internes = {}
                for n in e.descendants():
                    if "data-slot" in n.attrs:
                        internes.setdefault(n.attrs["data-slot"], []).append(n)
                items.setdefault(e.attrs["data-item"], []).append(Element(e.attrs, internes))
        notes = [n for n in dedans if "data-note" in n.attrs]
        slides.append(SlideSource(s.attrs.get("data-composition", ""), s.attrs, slots, items, notes))
    return DeckSource(titre, marque, metas.get("deck-pied", ""), temps, slides)


def txt(noeud):
    return morceaux(noeud) if noeud is not None else []


def nombre(brut):
    try:
        return max(0.0, float("".join((brut or "").split()).replace(" ", "").replace(",", ".")))
    except ValueError:
        return 0.0


# ---------- Écriture du texte dans PowerPoint ----------

ALIGN = {"g": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "d": PP_ALIGN.RIGHT}
ANCRE = {"h": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}


def equilibrer(paragraphes, l):
    """La largeur la plus étroite qui garde le même nombre de lignes : des lignes de longueur voisine,
    comme text-wrap: balance dans la version HTML. Pour les titres seulement.

    La zone rendue suit la ligne la plus longue à 1,5 % près : assez pour l'écart mesuré entre cette
    mesure et le rendu (moins de 1 %), trop peu pour qu'un mot de plus remonte sur la première ligne."""
    n = mesurer(paragraphes, l).lignes
    if n <= 1:
        return l
    bas, haut = l / 2, l
    while haut - bas > 2:
        milieu = (bas + haut) / 2
        if mesurer(paragraphes, milieu).lignes <= n:
            haut = milieu
        else:
            bas = milieu
    return min(l, mesurer(paragraphes, haut).largeur * 1.015 + 6)


def preparer_cadre_texte(tf, ancre="h"):
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = ANCRE[ancre]


def ecrire(tf, paragraphes):
    """Écrit des paragraphes dans un cadre de texte vide."""
    for k, para in enumerate(paragraphes):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        st = para.style
        p.alignment = ALIGN[st.align]
        p.line_spacing = Pt(st.ligne() * 0.5)
        if k and para.avant:
            p.space_before = Pt(para.avant * 0.5)
        if st.puce:
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(E(st.retrait)))
            pPr.set("indent", str(-E(st.retrait)))
            clr = etree.SubElement(pPr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr")).set("val", st.puce.upper())
            etree.SubElement(pPr, qn("a:buSzPct")).set("val", "70000")
            etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
            etree.SubElement(pPr, qn("a:buChar")).set("char", "■")
        for m in para.morceaux:
            if m.texte == "\n":
                p.add_line_break()
                continue
            r = p.add_run()
            r.text = m.texte
            f = r.font
            f.name = POLICE
            f.size = Pt(st.taille * 0.5)
            f.bold = bool(st.gras or m.gras)
            couleur = (BLANC if st.sombre else BF) if m.em else st.couleur
            f.color.rgb = rgb(couleur)
            if m.em and st.sombre:
                f.underline = True
            rPr = r._r.get_or_add_rPr()
            rPr.set("lang", "fr-FR")
            if st.capitales:
                rPr.set("cap", "all")
            if st.approche:
                rPr.set("spc", str(int(round(st.approche * st.taille * 50))))
            if m.sup or m.sub:
                rPr.set("baseline", "30000" if m.sup else "-25000")
        endp = p._p.find(qn("a:endParaRPr"))
        if endp is None:
            endp = etree.SubElement(p._p, qn("a:endParaRPr"))
        endp.set("lang", "fr-FR")
        endp.set("sz", str(int(round(st.taille * 50))))


def sans_style(shape):
    """Retire le style de thème d'une forme : ni ombre, ni couleur de texte imposée."""
    style = shape._element.find(qn("p:style"))
    if style is not None:
        shape._element.remove(style)


def decoratif(shape):
    """Marque une image ou une forme comme décorative : un lecteur d'écran la saute."""
    cNvPr = shape._element.xpath("./*[1]/p:cNvPr")[0]
    ext_lst = cNvPr.find(qn("a:extLst"))
    if ext_lst is None:
        ext_lst = etree.SubElement(cNvPr, qn("a:extLst"))
    ext = etree.SubElement(ext_lst, qn("a:ext"))
    ext.set("uri", "{C183D7F6-B498-43B3-948B-1728B52AA6E4}")
    dec = etree.SubElement(ext, "{http://schemas.microsoft.com/office/drawing/2017/decorative}decorative")
    dec.set("val", "1")


# ---------- La toile : une slide, en pixels de la scène ----------

class Toile:
    def __init__(self, deck, slide, n, total, source):
        self.deck = deck
        self.slide = slide
        self.formes = slide.shapes
        self.n, self.total = n, total
        self.source = source
        self.debords = []

    def signaler(self, ou, quoi):
        self.debords.append(f"slide {self.n} ({self.source.comp}) · {ou} : {quoi}")

    # Formes
    def rect(self, x, y, l, h, fond=None, trait=None, epaisseur=1, nom=None, forme=MSO_SHAPE.RECTANGLE, pointille=False):
        sh = self.formes.add_shape(forme, E(x), E(y), E(max(l, 1)), E(max(h, 1)))
        sans_style(sh)
        if fond:
            sh.fill.solid()
            sh.fill.fore_color.rgb = rgb(fond)
        else:
            sh.fill.background()
        if trait:
            sh.line.color.rgb = rgb(trait)
            sh.line.width = E(epaisseur)
            if pointille:
                ln = sh._element.spPr.find(qn("a:ln"))
                etree.SubElement(ln, qn("a:prstDash")).set("val", "dash")
        else:
            sh.line.fill.background()
        if nom:
            sh.name = nom
        decoratif(sh)
        return sh

    def trait(self, x1, y1, x2, y2, couleur, epaisseur, fleche=False, nom=None):
        c = self.formes.add_connector(MSO_CONNECTOR.STRAIGHT, E(x1), E(y1), E(x2), E(y2))
        sans_style(c)
        c.line.color.rgb = rgb(couleur)
        c.line.width = E(epaisseur)
        if fleche:
            ln = c._element.spPr.find(qn("a:ln"))
            bout = etree.SubElement(ln, qn("a:tailEnd"))
            bout.set("type", "triangle")
            bout.set("w", "med")
            bout.set("len", "med")
        if nom:
            c.name = nom
        decoratif(c)
        return c

    def image(self, flux, x, y, l, h, nom, descr=None):
        pic = self.formes.add_picture(flux, E(x), E(y), E(l), E(h))
        pic.name = nom
        if descr:
            pic._element.nvPicPr.cNvPr.set("descr", descr)
        else:
            decoratif(pic)
        return pic

    def icone(self, nom_icone, x, y, cote, couleur):
        return self.image(self.deck.icone(nom_icone, couleur), x, y, cote, cote, f"Icône {nom_icone[2:]}")

    def pastille(self, x, y, cote, fond, icone=None, couleur=BLANC, texte=None, taille=36):
        """Un carré plein, avec une icône ou un numéro au centre."""
        sh = self.rect(x, y, cote, cote, fond=fond)
        if icone:
            c = cote * 42 / 72
            self.icone(icone, x + (cote - c) / 2, y + (cote - c) / 2, c, couleur)
        if texte is not None:
            tf = sh.text_frame
            preparer_cadre_texte(tf, "m")
            ecrire(tf, [Paragraphe(simple(texte), Style(taille, lh=1.0, gras=True, couleur=couleur, align="c"))])
        return sh

    # Textes
    def texte(self, x, y, l, h, paragraphes, nom, ancre="h", fond=None):
        if fond:
            sh = self.formes.add_shape(MSO_SHAPE.RECTANGLE, E(x), E(y), E(l), E(h))
            sans_style(sh)
            sh.fill.solid()
            sh.fill.fore_color.rgb = rgb(fond)
            sh.line.fill.background()
        else:
            sh = self.formes.add_textbox(E(x), E(y), E(l), E(max(h, 1)))
        sh.name = nom
        preparer_cadre_texte(sh.text_frame, ancre)
        ecrire(sh.text_frame, paragraphes)
        return sh

    def bloc(self, x, l, paragraphes, ou, ancre="h", equilibre=False):
        """Mesure un texte de largeur l ; renvoie (hauteur, dessin(y)). Signale un mot plus large que sa zone.
        equilibre : lignes de longueur voisine, pour un titre de bloc."""
        if not paragraphes or not any(p.morceaux for p in paragraphes):
            return 0.0, lambda y: None
        m = mesurer(paragraphes, l)
        if equilibre:
            l = equilibrer(paragraphes, l)
        if m.mot_trop_long:
            self.signaler(ou, "un mot ne tient pas sur la largeur de sa zone : le raccourcir ou le couper")

        def dessin(y, h=None):
            return self.texte(x, y, l, h if h is not None else m.hauteur, paragraphes, ou, ancre)
        return m.hauteur, dessin

    def titre(self, x, y, l, h, paragraphes, ancre="h"):
        """Le titre de la slide, dans le champ titre : PowerPoint s'en sert pour le plan et les lecteurs d'écran."""
        ph = self.slide.shapes.title
        ph.left, ph.top, ph.width, ph.height = E(x), E(y), E(l), E(h)
        ph.name = "Titre"
        tf = ph.text_frame
        tf.clear()
        preparer_cadre_texte(tf, ancre)
        p0 = tf.paragraphs[0]
        for r in list(p0._p):
            if r.tag != qn("a:pPr"):
                p0._p.remove(r)
        ecrire(tf, paragraphes)
        return ph


# ---------- Mise en page commune ----------

def P(noeud_ou_morceaux, taille, **style):
    """Un paragraphe à partir d'un emplacement (nœud) ou de morceaux déjà prêts."""
    avant = style.pop("avant", 0.0)
    mx = noeud_ou_morceaux if isinstance(noeud_ou_morceaux, list) else txt(noeud_ou_morceaux)
    return Paragraphe(mx, Style(taille, **style), avant)


class Pile:
    """Des éléments empilés de haut en bas : (marge avant, hauteur, dessin)."""

    def __init__(self):
        self.el = []

    def ajouter(self, marge, hauteur, dessin):
        if hauteur > 0:
            self.el.append((marge, hauteur, dessin))

    def hauteur(self):
        return sum(h + (m if k else 0) for k, (m, h, _) in enumerate(self.el))

    def poser(self, y):
        for k, (m, h, d) in enumerate(self.el):
            if k:
                y += m
            d(y)
            y += h
        return y


def aligner(colonnes):
    """Des colonnes dont les rangées s'alignent (comme une sous-grille) : chaque colonne est une liste
    de (marge avant, hauteur, dessin) ou None. Renvoie (hauteur totale, poser(y))."""
    nb = max(len(c) for c in colonnes)
    rangs = []
    for r in range(nb):
        hauteurs = [c[r][0] + c[r][1] for c in colonnes if r < len(c) and c[r] and c[r][1] > 0]
        rangs.append(max(hauteurs) if hauteurs else 0.0)
    # La marge de la première rangée occupée ne compte pas : le bloc commence à son premier élément.
    premier = next((r for r in range(nb) if rangs[r] > 0), 0)
    retrait = min((c[premier][0] for c in colonnes if premier < len(c) and c[premier] and c[premier][1] > 0), default=0)
    total = sum(rangs) - retrait

    def poser(y):
        # Colonne par colonne : l'ordre de lecture d'un lecteur d'écran suit une carte entière, puis la suivante.
        hauts = []
        for r in range(nb):
            hauts.append(y - retrait)
            y += rangs[r]
        for c in colonnes:
            for r in range(nb):
                if r < len(c) and c[r] and c[r][1] > 0:
                    c[r][2](hauts[r] + c[r][0])
    return total, poser


def marque(t, x, y, u):
    """Le bloc-marque de l'État à l'unité u (règles du DSFR) : Marianne, intitulé, devise. Renvoie (largeur, hauteur)."""
    st = Style(1.05 * u, lh=1.0317, gras=True, couleur=INK, approche=-0.01, capitales=True)
    paras = [Paragraphe(simple(ligne), st) for ligne in t.deck.source.marque]
    l_texte = max((largeur_naturelle([p]) for p in paras), default=0) + 2
    l = max(2.75 * u, l_texte)
    t.image(t.deck.image("marianne.png"), x, y, 2.75 * u, u, "Marianne", descr=None)
    y_texte = y + u + u / 3
    h_texte = len(paras) * st.ligne()
    t.texte(x, y_texte, l, h_texte, paras, "Bloc-marque")
    t.image(t.deck.image("devise.png", INK), x, y_texte + h_texte + u / 3, 2.625 * u, 1.875 * u, "Devise")
    return l, u + u / 3 + h_texte + 2.2083 * u


def hauteur_marque(u, lignes=2):
    return u + u / 3 + lignes * 1.05 * u * 1.0317 + 2.2083 * u


def pied(t, x, fin, y):
    """Pied de page : le sujet en gras, sa précision, puis le numéro de la slide."""
    texte = t.deck.source.pied
    i = texte.find(" · ")
    mx = simple(texte, gras=True) if i < 0 else simple(texte[:i], gras=True) + simple(texte[i:])
    for m in mx:
        m.em = False
    st = Style(24, lh=1.2, couleur=INK3)
    page = f"{t.n} / {t.total}"
    l_page = largeur(page, 24, True) + 8
    t.texte(x, y, fin - x - l_page - 24, 60, [Paragraphe(mx, st)], "Pied de page", "m")
    t.texte(fin - l_page, y, l_page, 60, [Paragraphe(simple(page, gras=True), Style(24, lh=1.2, couleur=INK, align="d"))],
            "Numéro de slide", "m")


def bandeau(t, s):
    """Le haut d'une slide de contenu : bloc-marque, séparateur, rubrique, fil de l'histoire."""
    u = 12
    l_bm, _ = marque(t, PAD, 36 + (72 - hauteur_marque(u, len(t.deck.source.marque))) / 2, u)
    x = PAD + l_bm + 28
    t.rect(x, 47, 1, 50, fond=LIGNE, nom="Séparateur")
    x += 29
    temps = t.deck.source.temps
    actif = int(s.attrs.get("data-temps", "0") or 0) if (s.attrs.get("data-temps", "") or "").isdigit() else 0
    fin = PAD + CONTENU
    if len(temps) > 1 and 1 <= actif <= len(temps):
        cases = []
        for j, nom_temps in enumerate(temps, 1):
            on = j == actif
            st = Style(24, lh=1.0, gras=True, couleur=BLANC if on else INK3)
            mx = simple(str(j)) + simple(" " + nom_temps)
            l_case = largeur_naturelle([Paragraphe(mx, st)]) + 32 + 2
            cases.append((l_case, mx, st, on))
        x_fil = fin - sum(c[0] for c in cases) - 6 * (len(cases) - 1)
        xc = x_fil
        for l_case, mx, st, on in cases:
            t.texte(xc, 36 + 13, l_case, 46, [Paragraphe(mx, Style(24, lh=1.0, gras=True, couleur=st.couleur, align="c"))],
                    "Fil de l'histoire", "m", fond=BF if on else ALT)
            xc += l_case + 6
        fin = x_fil - 28
    rubrique = s.attrs.get("data-rubrique", "")
    if rubrique:
        ton = s.attrs.get("data-ton", "")
        couleur = ORANGE if ton == "risque" else VERT if ton == "acquis" else BF
        para = Paragraphe(simple(rubrique), Style(26, lh=1.0, gras=True, couleur=couleur, approche=0.08, capitales=True))
        if largeur_naturelle([para]) > fin - x:
            t.signaler("data-rubrique", "la rubrique ne tient pas entre le bloc-marque et le fil de l'histoire : la raccourcir")
        t.texte(x, 36, max(fin - x, 40), 72, [para], "Rubrique", "m")


def cadre(t, s, avec_titre=True, haut_corps=30):
    """Pose le cadre d'une slide de contenu et son titre ; renvoie (haut, bas) de la zone du corps."""
    bandeau(t, s)
    y = 36 + 72
    if avec_titre:
        y += 26
        para = P(s.un("titre"), 64, lh=1.1, gras=True, couleur=INK, approche=-0.018)
        m = mesurer([para], CONTENU)
        if m.mot_trop_long:
            t.signaler("titre", "un mot ne tient pas sur la largeur du titre")
        t.titre(PAD, y, equilibrer([para], CONTENU), m.hauteur, [para])
        y += m.hauteur
        chapo = s.un("chapo")
        if chapo is not None:
            h, dessin = t.bloc(PAD, CONTENU, [P(chapo, 32, lh=1.25)], "chapo")
            dessin(y + 12)
            y += 12 + h
    return y + haut_corps, 1020 - 26


def verifier_hauteur(t, ou, besoin, dispo):
    if besoin > dispo + 1:
        t.signaler(ou, f"le contenu demande {round(besoin)} px de haut pour {round(dispo)} disponibles : raccourcir les textes "
                       "ou retirer un élément")


def couleur_ton(ton, defaut=BF):
    return VERT if ton == "acquis" else ORANGE if ton == "risque" else defaut


# ---------- Les seize compositions ----------

def c_couverture(t, s):
    aside_x = LARGEUR - 760
    t.rect(aside_x, 0, 760, HAUTEUR, fond=BF, nom="Volet bleu")
    x, l = PAD, aside_x - 80 - PAD
    _, h_bm = marque(t, x, 72, 22)
    pile = Pile()
    for nom, taille, style, marge in (
        ("surtitre", 26, dict(lh=1.3, gras=True, couleur=BF, approche=0.08, capitales=True), 0),
    ):
        h, d = t.bloc(x, l, [P(s.un(nom), taille, **style)], nom) if s.un(nom) is not None else (0, None)
        pile.ajouter(marge, h, d)
    para_titre = P(s.un("titre"), 124, lh=0.98, gras=True, couleur=INK, approche=-0.035)
    m = mesurer([para_titre], l)
    if m.mot_trop_long:
        t.signaler("titre", "un mot ne tient pas sur la largeur du titre")
    l_titre = equilibrer([para_titre], l)
    pile.ajouter(24, m.hauteur, lambda y, h=m.hauteur: t.titre(x, y, l_titre, h, [para_titre]))
    if s.un("accroche") is not None:
        pile.ajouter(32, *t.bloc(x, l, [P(s.un("accroche"), 38, lh=1.3)], "accroche"))
    pile.ajouter(52, 6, lambda y: t.rect(x, y, 96, 6, fond=BF, nom="Filet"))
    bas = []
    if s.un("auteur") is not None:
        bas.append((28, *t.bloc(x, l, [P(s.un("auteur"), 38, lh=1.2, gras=True, couleur=INK)], "auteur")))
    if s.un("fonction") is not None:
        bas.append((4 if bas else 28, *t.bloc(x, l, [P(s.un("fonction"), 30, lh=1.3)], "fonction")))
    for marge, h, d in bas:
        pile.ajouter(marge, h, d)
    fin = HAUTEUR - 76 - (0 if bas else 28)
    debut = fin - pile.hauteur()
    verifier_hauteur(t, "surtitre, titre et accroche", pile.hauteur(), fin - (72 + h_bm + 40))
    pile.poser(debut)

    # Le plan, dans le volet bleu
    xa, la = aside_x + 72, 760 - 144
    pile = Pile()
    pile.ajouter(0, *t.bloc(xa, la, [P(s.un("plan-intitule"), 24, lh=1.3, gras=True, couleur=BF850, approche=0.08,
                                       capitales=True)], "plan-intitule"))
    for j, it in enumerate(s.items.get("temps", []), 1):
        zone = la - 92 - 56
        paras = [P(it.slots["temps-titre"][0], 40, lh=1.1, gras=True, couleur=INK, approche=-0.01)]
        if it.slots.get("temps-texte"):
            paras.append(P(it.slots["temps-texte"][0], 30, lh=1.2, avant=6))
        m = mesurer(paras, zone)
        h_item = m.hauteur + 48

        def dessin(y, j=j, paras=paras, h_item=h_item):
            t.rect(xa, y, la, h_item, fond=BLANC, nom=f"Temps {j}")
            t.texte(xa, y, 92, h_item, [Paragraphe(simple(str(j)), Style(50, lh=1.0, gras=True, couleur=BF, align="c"))],
                    f"Temps {j} · numéro", "m", fond=BF925)
            t.texte(xa + 92 + 28, y + 24, zone, h_item - 48, paras, f"Temps {j}", "m")
        pile.ajouter(30 if j == 1 else 20, h_item, dessin)
    verifier_hauteur(t, "plan", pile.hauteur(), HAUTEUR - 160)
    pile.poser((HAUTEUR - pile.hauteur()) / 2)


def c_conclusion(t, s):
    aside_x = LARGEUR - 780
    t.rect(aside_x, 0, 780, HAUTEUR, fond=BF, nom="Volet bleu")
    x, fin_x = PAD, aside_x - 72
    l = fin_x - x
    _, h_bm = marque(t, x, 64, 16)
    y = 64 + h_bm + 52
    if s.un("surtitre") is not None:
        h, d = t.bloc(x, l, [P(s.un("surtitre"), 26, lh=1.3, gras=True, couleur=BF, approche=0.08, capitales=True)], "surtitre")
        d(y)
        y += h + 20
    para = P(s.un("titre"), 76, lh=1.06, gras=True, couleur=INK, approche=-0.025)
    m = mesurer([para], l)
    t.titre(x, y, equilibrer([para], l), m.hauteur, [para])
    y += m.hauteur + 40
    pile = Pile()
    for j, it in enumerate(s.items.get("gain", []), 1):
        paras = [P(it.slots["gain-titre"][0], 40, lh=1.15, gras=True, couleur=INK, approche=-0.01)]
        if it.slots.get("gain-texte"):
            paras.append(P(it.slots["gain-texte"][0], 28, lh=1.25, avant=2))
        mz = mesurer(paras, l - 96)
        h_item = max(72, mz.hauteur)

        def dessin(yy, it=it, paras=paras, h_item=h_item, hz=mz.hauteur, j=j):
            t.pastille(x, yy + (h_item - 72) / 2, 72, BF, icone=it.attrs.get("data-icone", "i-check"))
            t.texte(x + 96, yy + (h_item - hz) / 2, l - 96, hz, paras, f"Gain {j}")
        pile.ajouter(22, h_item, dessin)
    verifier_hauteur(t, "gains", pile.hauteur(), 1020 - 24 - y)
    pile.poser(y)
    t.trait(x, 1020, fin_x, 1020, LIGNE, 1, nom="Filet du pied")
    pied(t, x, fin_x, 1020)

    # La demande, dans le volet bleu
    xa, la = aside_x + 64, 780 - 128
    pile = Pile()
    pile.ajouter(0, *t.bloc(xa, la, [P(s.un("demande-intitule"), 24, lh=1.3, gras=True, couleur=BF850, approche=0.08,
                                       capitales=True)], "demande-intitule"))
    for j, it in enumerate(s.items.get("demande", []), 1):
        premier = j == 1
        zone = la - 68
        paras = [P(it.slots["demande-quand"][0], 24, lh=1.2, gras=True, couleur=BF if premier else BF850, approche=0.08,
                   capitales=True),
                 P(it.slots["demande-texte"][0], 46 if premier else 38, lh=1.14, gras=True, couleur=BF if premier else BLANC,
                   approche=-0.015, sombre=not premier, avant=10)]
        m = mesurer(paras, zone)
        h_item = m.hauteur + 60

        def dessin(yy, premier=premier, paras=paras, h_item=h_item, j=j):
            if premier:
                t.rect(xa, yy, la, h_item, fond=BLANC, nom="Demande 1")
            else:
                t.rect(xa + 1.5, yy + 1.5, la - 3, h_item - 3, trait=BF850, epaisseur=3, pointille=True, nom=f"Demande {j}")
            t.texte(xa + 34, yy + 30, zone, h_item - 60, paras, f"Demande {j}", "m")
        pile.ajouter(26 if premier else 22, h_item, dessin)
    verifier_hauteur(t, "demande", pile.hauteur(), HAUTEUR - 128)
    pile.poser((HAUTEUR - pile.hauteur()) / 2)


def c_enonce(t, s):
    haut, bas = cadre(t, s, avec_titre=False)
    pile = Pile()
    para = P(s.un("titre"), 104, lh=1.04, gras=True, couleur=INK, approche=-0.03)
    m = mesurer([para], 1600)
    if m.mot_trop_long:
        t.signaler("titre", "un mot ne tient pas sur la largeur du titre")
    pile.ajouter(0, m.hauteur, lambda y: t.titre(PAD, y, equilibrer([para], 1600), m.hauteur, [para]))
    if s.un("appui") is not None:
        pile.ajouter(36, *t.bloc(PAD, 1400, [P(s.un("appui"), 40, lh=1.3)], "appui"))
    verifier_hauteur(t, "titre et appui", pile.hauteur(), bas - haut)
    pile.poser(haut + (bas - haut - pile.hauteur()) / 2)


def c_section(t, s):
    haut, bas = cadre(t, s, avec_titre=False, haut_corps=44)
    t.texte(PAD, haut, 420, bas - haut, [P(s.un("numero"), 300, lh=1.0, gras=True, couleur=BLANC, approche=-0.04, align="c",
                                            sombre=True)], "Numéro du temps", "m", fond=BF)
    x = PAD + 420 + 64
    l = PAD + CONTENU - x
    pile = Pile()
    para = P(s.un("titre"), 96, lh=1.04, gras=True, couleur=INK, approche=-0.03)
    m = mesurer([para], l)
    pile.ajouter(0, m.hauteur, lambda y: t.titre(x, y, equilibrer([para], l), m.hauteur, [para]))
    if s.un("chapo") is not None:
        pile.ajouter(28, *t.bloc(x, l, [P(s.un("chapo"), 40, lh=1.3)], "chapo"))
    verifier_hauteur(t, "titre et chapo", pile.hauteur(), bas - haut)
    pile.poser(haut + (bas - haut - pile.hauteur()) / 2)


def colonnes(n, gouttiere, x=PAD, l=CONTENU):
    largeur_col = (l - gouttiere * (n - 1)) / n
    return [x + k * (largeur_col + gouttiere) for k in range(n)], largeur_col


def c_chiffres(t, s):
    haut, bas = cadre(t, s)
    items = s.items.get("chiffre", [])
    seul = len(items) == 1
    xs, lc = colonnes(len(items), 24)
    px = 72 if seul else 40
    zone = lc - 2 * px
    tailles = (232, 52, 36) if seul else (112, 38, 30)
    marges = (30, 14) if seul else (18, 10)
    cols = []
    for k, it in enumerate(items):
        ton = it.attrs.get("data-ton", "")
        couleur_val = VERT if ton == "acquis" else ORANGE if ton == "risque" else BF
        val = P(it.slots["valeur"][0], tailles[0], lh=1.0, gras=True, couleur=couleur_val, approche=-0.035)
        if largeur_naturelle([val]) > zone:
            t.signaler(f"chiffre {k + 1} · valeur", "le chiffre est plus large que sa carte : l'écrire plus court")
        col = [(0, val.style.ligne(), lambda y, x=xs[k], val=val: t.texte(x + px, y, zone, val.style.ligne(), [val],
                                                                           f"Chiffre {k + 1}"))]
        col.append((marges[0], *t.bloc(xs[k] + px, zone, [P(it.slots["libelle"][0], tailles[1], lh=1.18, gras=True, couleur=INK)],
                                         f"chiffre {k + 1} · libelle")))
        if it.slots.get("detail"):
            col.append((marges[1], *t.bloc(xs[k] + px, zone, [P(it.slots["detail"][0], tailles[2], lh=1.25)],
                                             f"chiffre {k + 1} · detail")))
        cols.append(col)
    for k, it in enumerate(items):
        ton = it.attrs.get("data-ton", "")
        fond = VERT975 if ton == "acquis" else ORANGE975 if ton == "risque" else BF975
        filet = VERT if ton == "acquis" else ORANGE645 if ton == "risque" else BF
        t.rect(xs[k], haut, lc, bas - haut, fond=fond, nom=f"Carte {k + 1}")
        t.rect(xs[k], haut, lc, 8, fond=filet, nom=f"Carte {k + 1} · filet")
    total, poser = aligner(cols)
    dedans_haut, dedans_bas = haut + 36, bas - 28
    verifier_hauteur(t, "chiffres", total, dedans_bas - dedans_haut)
    poser(dedans_haut + (dedans_bas - dedans_haut - total) / 2)


def c_cartes(t, s):
    haut, bas = cadre(t, s)
    items = s.items.get("carte", [])
    xs, lc = colonnes(len(items), 24)
    zone = lc - 64
    cols = []
    for k, it in enumerate(items):
        x = xs[k] + 32
        col = [(0, 72, lambda y, x=x, it=it: t.pastille(x, y, 72, BF, icone=it.attrs.get("data-icone", "i-check")))]
        col.append((24, *t.bloc(x, zone, [P(it.slots["carte-titre"][0], 38, lh=1.14, gras=True, couleur=INK, approche=-0.012)],
                                 f"carte {k + 1} · carte-titre")))
        col.append((12, *t.bloc(x, zone, [P(it.slots["carte-texte"][0], 30, lh=1.27)], f"carte {k + 1} · carte-texte")))
        cols.append(col)
    for k in range(len(items)):
        t.rect(xs[k], haut, lc, bas - haut, fond=ALT, nom=f"Carte {k + 1}")
        t.rect(xs[k], haut, lc, 8, fond=BF, nom=f"Carte {k + 1} · filet")
    total, poser = aligner(cols)
    verifier_hauteur(t, "cartes", total, bas - haut - 68)
    poser(haut + 40 + (bas - haut - 68 - total) / 2)


def c_contraste(t, s):
    haut, bas = cadre(t, s)
    cotes = s.items.get("cote", [])
    l_cote = (CONTENU - 72) / 2
    for k, it in enumerate(cotes[:2]):
        x = PAD + k * (l_cote + 72)
        sombre = k == 1
        if sombre:
            t.rect(x, haut, l_cote, bas - haut, fond=BF, nom="Côté 2")
            xt, zone = x + 48, l_cote - 96
        else:
            t.rect(x, haut, l_cote, bas - haut, fond=ALT, nom="Côté 1")
            t.rect(x, haut, 8, bas - haut, fond=INK3, nom="Côté 1 · filet")
            xt, zone = x + 56, l_cote - 104
        pile = Pile()
        pile.ajouter(0, *t.bloc(xt, zone, [P(it.slots["etiquette"][0], 24, lh=1.2, gras=True, couleur=BF850 if sombre else INK3,
                                             approche=0.08, capitales=True)], f"cote {k + 1} · etiquette"))
        pile.ajouter(14, *t.bloc(xt, zone, [P(it.slots["cote-titre"][0], 46, lh=1.12, gras=True, couleur=BLANC if sombre else INK,
                                              approche=-0.015, sombre=sombre)], f"cote {k + 1} · cote-titre", equilibre=True))
        points = [P(p, 32, lh=1.28, couleur=BF925 if sombre else INK2, sombre=sombre, puce=BF925 if sombre else INK2, retrait=34,
                    avant=12) for p in it.slots.get("point", [])]
        pile.ajouter(22, *t.bloc(xt, zone, points, f"cote {k + 1} · point"))
        verifier_hauteur(t, f"cote {k + 1}", pile.hauteur(), bas - haut - 72)
        pile.poser(haut + (bas - haut - pile.hauteur()) / 2)
    c = 52
    t.icone("i-arrow-right", PAD + l_cote + (72 - c) / 2, (haut + bas - c) / 2, c, INK3)


def c_etapes(t, s):
    haut, bas = cadre(t, s)
    items = s.items.get("etape", [])
    xs, lc = colonnes(len(items), 8)
    cols = []
    for k, it in enumerate(items):
        dernier = k == len(items) - 1
        zone = lc - 30 - (30 if dernier else 66)
        x = xs[k] + 30
        col = [(0, 64, lambda y, x=x, k=k, dernier=dernier: t.pastille(x, y, 64, BLANC if dernier else BF, texte=str(k + 1),
                                                                       couleur=BF if dernier else BLANC))]
        col.append((20, *t.bloc(x, zone, [P(it.slots["etape-titre"][0], 34, lh=1.14, gras=True, couleur=BLANC if dernier else INK,
                                            sombre=dernier)], f"etape {k + 1} · etape-titre")))
        col.append((10, *t.bloc(x, zone, [P(it.slots["etape-texte"][0], 26, lh=1.27, couleur=BF925 if dernier else INK2,
                                            sombre=dernier)], f"etape {k + 1} · etape-texte")))
        cols.append(col)
    for k in range(len(items)):
        if k == len(items) - 1:
            t.rect(xs[k], haut, lc, bas - haut, fond=BF, nom=f"Étape {k + 1}")
        else:
            sh = t.rect(xs[k], haut, lc, bas - haut, fond=BF950, nom=f"Étape {k + 1}", forme=MSO_SHAPE.PENTAGON)
            sh.adjustments[0] = 40 / min(lc, bas - haut)
    total, poser = aligner(cols)
    verifier_hauteur(t, "étapes", total, bas - haut - 56)
    poser(haut + 28 + (bas - haut - 56 - total) / 2)


def c_liste(t, s):
    haut, bas = cadre(t, s)
    items = s.items.get("ligne", [])
    n = len(items)
    h_ligne = (bas - haut - 14 * (n - 1)) / n
    x_txt = PAD + 104 + 32
    zone = PAD + CONTENU - 32 - x_txt
    for k, it in enumerate(items):
        y = haut + k * (h_ligne + 14)
        t.rect(PAD, y, CONTENU, h_ligne, fond=ALT, nom=f"Ligne {k + 1}")
        t.rect(PAD, y, 104, h_ligne, fond=BF, nom=f"Ligne {k + 1} · icône")
        t.icone(it.attrs.get("data-icone", "i-check"), PAD + 26, y + (h_ligne - 52) / 2, 52, BLANC)
        paras = [P(it.slots["ligne-titre"][0], 40, lh=1.14, gras=True, couleur=INK, approche=-0.012)]
        if it.slots.get("ligne-texte"):
            paras.append(P(it.slots["ligne-texte"][0], 30, lh=1.25, avant=4))
        m = mesurer(paras, zone)
        if m.mot_trop_long:
            t.signaler(f"ligne {k + 1}", "un mot ne tient pas sur la largeur de la ligne")
        verifier_hauteur(t, f"ligne {k + 1}", m.hauteur, h_ligne - 8)
        t.texte(x_txt, y + (h_ligne - m.hauteur) / 2, zone, m.hauteur, paras, f"Ligne {k + 1}")


def bordure(tcPr, cote, couleur=None, epaisseur=0):
    ln = etree.SubElement(tcPr, qn(f"a:ln{cote}"))
    if couleur:
        ln.set("w", str(E(epaisseur)))
        sf = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(sf, qn("a:srgbClr")).set("val", couleur.upper())
    else:
        ln.set("w", "0")
        etree.SubElement(ln, qn("a:noFill"))


def c_tableau(t, s):
    haut, bas = cadre(t, s)
    entetes = s.slots.get("entete", [])
    rangees = s.items.get("rangee", [])
    nc = len(entetes)
    lc = CONTENU / nc
    zone = lc - 44
    st_tete = dict(lh=1.25, gras=True, couleur=BF, approche=0.07, capitales=True)
    tete = [P(e, 24, **st_tete) for e in entetes]
    h_tete = max(mesurer([p], zone).hauteur for p in tete) + 16 + 3
    lignes = []
    for r, it in enumerate(rangees):
        cellules = [P(c, 28, lh=1.25, gras=(j == 0), couleur=INK if j == 0 else INK2) for j, c in enumerate(it.slots.get("cellule", []))]
        lignes.append((cellules, max(mesurer([p], zone).hauteur for p in cellules) + 32))
        for j, p in enumerate(cellules):
            if mesurer([p], zone).mot_trop_long:
                t.signaler(f"rangee {r + 1} · cellule {j + 1}", "un mot ne tient pas sur la largeur de la colonne")
    total = h_tete + sum(h for _, h in lignes)
    verifier_hauteur(t, "tableau", total, bas - haut)
    y = haut + max(0, (bas - haut - total) / 2)
    gf = t.formes.add_table(len(rangees) + 1, nc, E(PAD), E(y), E(CONTENU), E(total))
    gf.name = "Tableau"
    tbl = gf.table
    style = tbl._tbl.tblPr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # « Aucun style, aucune grille »
    tbl.first_row, tbl.horz_banding = True, False
    for j in range(nc):
        tbl.columns[j].width = E(lc)
    tbl.rows[0].height = E(h_tete)
    for r, (_, h) in enumerate(lignes, 1):
        tbl.rows[r].height = E(h)

    def remplir(cell, para, fond, ancre, bas_trait=None, haut_marge=16):
        cell.margin_left = cell.margin_right = E(22)
        cell.margin_top, cell.margin_bottom = E(haut_marge), E(16)
        cell.vertical_anchor = ANCRE[ancre]
        tf = cell.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        for r in list(p0._p):
            if r.tag != qn("a:pPr"):
                p0._p.remove(r)
        ecrire(tf, [para])
        tcPr = cell._tc.get_or_add_tcPr()
        for enfant in list(tcPr):
            tcPr.remove(enfant)
        bordure(tcPr, "L")
        bordure(tcPr, "R")
        bordure(tcPr, "T")
        bordure(tcPr, "B", *(bas_trait or (None, 0)))
        if fond:
            sf = etree.SubElement(tcPr, qn("a:solidFill"))
            etree.SubElement(sf, qn("a:srgbClr")).set("val", fond.upper())
        else:
            etree.SubElement(tcPr, qn("a:noFill"))

    for j, p in enumerate(tete):
        remplir(tbl.cell(0, j), p, None, "b", (BF, 3), haut_marge=0)
    for r, (cellules, _) in enumerate(lignes, 1):
        for j, p in enumerate(cellules):
            remplir(tbl.cell(r, j), p, ALT if r % 2 == 1 else None, "m")


def c_frise(t, s):
    haut, bas = cadre(t, s)
    items = s.items.get("jalon", [])
    xs, lc = colonnes(len(items), 0)
    zone = lc - 32
    cols, carres = [], []
    for k, it in enumerate(items):
        ton = it.attrs.get("data-ton", "")
        retenir = "data-retenir" in it.attrs
        couleur_date = VERT if ton == "acquis" else ORANGE if ton == "risque" else BF
        x = xs[k]
        col = [(0, *t.bloc(x, zone, [P(it.slots["jalon-date"][0], 36, lh=1.15, gras=True, couleur=couleur_date, approche=-0.01)],
                           f"jalon {k + 1} · jalon-date"))]
        trait_c = VERT if ton == "acquis" else ORANGE645 if ton == "risque" else BF
        fond_c = VERT if ton == "acquis" else ORANGE645 if ton == "risque" else BF if retenir else BLANC
        col.append((0, 92, lambda y, x=x, f=fond_c, c=trait_c: carres.append((x, y + 24, f, c))))
        col.append((0, *t.bloc(x, zone, [P(it.slots["jalon-titre"][0], 34, lh=1.16, gras=True, couleur=INK, approche=-0.01)],
                               f"jalon {k + 1} · jalon-titre")))
        if it.slots.get("jalon-texte"):
            col.append((10, *t.bloc(x, zone, [P(it.slots["jalon-texte"][0], 28, lh=1.26)], f"jalon {k + 1} · jalon-texte")))
        cols.append(col)
    total, poser = aligner(cols)
    verifier_hauteur(t, "frise", total, bas - haut)
    libre = max(0, bas - haut - total)
    poser(haut + libre / 2.2)
    if carres:
        y_axe = carres[0][1] + 20
        t.trait(PAD, y_axe, PAD + CONTENU, y_axe, BF850, 4, nom="Axe de la frise")
        for k, (x, y, fond, trait) in enumerate(carres):
            t.rect(x + 3, y + 3, 34, 34, fond=fond, trait=trait, epaisseur=6, nom=f"Jalon {k + 1} · repère")


def zone_graphique(t, s, haut, bas):
    """Réserve la place de la source sous un graphique ; renvoie le bas de la zone du dessin."""
    source = s.un("source")
    if source is None:
        return bas
    h, dessin = t.bloc(PAD, CONTENU, [P(source, 24, lh=1.5, couleur=INK3)], "source")
    dessin(bas - h)
    return bas - h - 10


def chart_commun(gf, descr):
    gf._element.nvGraphicFramePr.cNvPr.set("descr", descr)
    chart = gf.chart
    chart.has_legend = False
    chart.has_title = False
    chart.font.name = POLICE
    chart.font.size = Pt(14)
    chart.font.color.rgb = rgb(INK2)
    va = chart.value_axis
    va.has_major_gridlines = False
    va.has_minor_gridlines = False
    va.minimum_scale = 0
    va.visible = False
    ca = chart.category_axis
    ca.major_tick_mark = XL_TICK_MARK.NONE
    ca.minor_tick_mark = XL_TICK_MARK.NONE
    ca.has_major_gridlines = False
    ca.format.line.color.rgb = rgb(INK3)
    ca.format.line.width = E(3)
    return chart


def etiquette(point, texte, taille, couleur, position):
    dl = point.data_label
    tf = dl.text_frame
    tf.text = texte
    tf._txBody.find(qn("a:bodyPr")).set("wrap", "none")   # une valeur ne se coupe pas
    for p in tf.paragraphs:
        for r in p.runs:
            r.font.name = POLICE
            r.font.size = Pt(taille * 0.5)
            r.font.bold = True
            r.font.color.rgb = rgb(couleur)
    dl.position = position


def c_barres(t, s):
    haut, bas = cadre(t, s)
    bas_dessin = zone_graphique(t, s, haut, bas)
    items = s.items.get("barre", [])
    n = len(items)
    libelles = [" ".join(m.texte for m in txt(it.slots["barre-libelle"][0]) if m.texte != "\n") for it in items]
    affichees = [" ".join(m.texte for m in txt(it.slots["barre-valeur"][0]) if m.texte != "\n") for it in items]
    valeurs = [nombre(it.attrs.get("data-valeur")) for it in items]
    for k, lib in enumerate(libelles):
        if largeur(lib, 32, True) > 2 * 400 * 0.97 or any(largeur(mot, 32, True) > 400 for mot in lib.split()):
            t.signaler(f"barre {k + 1} · barre-libelle", "libellé trop long pour la colonne des libellés : le raccourcir")
    h = min(bas_dessin - haut, n * 128 + 24)
    y = haut + (bas_dessin - haut - h) / 2
    cd = CategoryChartData()
    cd.categories = libelles
    cd.add_series("Valeur", valeurs)
    gf = t.formes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, E(PAD), E(y), E(CONTENU), E(h), cd)
    gf.name = "Graphique en barres"
    titre = " ".join(m.texte for m in txt(s.un("titre")))
    chart = chart_commun(gf, f"Graphique en barres. {titre}. " + " ; ".join(f"{a} : {b}" for a, b in zip(libelles, affichees)) + ".")
    chart.value_axis.maximum_scale = (max(valeurs) or 1) / 0.82
    ca = chart.category_axis
    ca.reverse_order = True
    ca.tick_labels.font.size = Pt(16)
    ca.tick_labels.font.bold = True
    ca.tick_labels.font.color.rgb = rgb(INK)
    ca._element.get_or_add_lblOffset().set("val", "300")
    plot = chart.plots[0]
    plot.gap_width = 70
    plot.vary_by_categories = False
    accent = any("data-retenir" in it.attrs for it in items)
    for k, (it, point) in enumerate(zip(items, plot.series[0].points)):
        ton = it.attrs.get("data-ton", "")
        if "data-retenir" in it.attrs:
            fond, couleur = BF, BF
        elif ton == "acquis":
            fond, couleur = VERT, VERT
        elif ton == "risque":
            fond, couleur = ORANGE645, ORANGE
        elif accent:
            fond, couleur = RETRAIT, INK3
        else:
            fond, couleur = BF, INK
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = rgb(fond)
        point.format.line.fill.background()
        etiquette(point, "\u2002" + affichees[k].replace(" ", "\u00a0"), 40, couleur, XL_LABEL_POSITION.OUTSIDE_END)


def c_courbe(t, s):
    haut, bas = cadre(t, s)
    bas_dessin = zone_graphique(t, s, haut, bas)
    items = s.items.get("point", [])
    libelles = [" ".join(m.texte for m in txt(it.slots["point-libelle"][0]) if m.texte != "\n") for it in items]
    affichees = [" ".join(m.texte for m in txt(it.slots["point-valeur"][0]) if m.texte != "\n") for it in items]
    valeurs = [nombre(it.attrs.get("data-valeur")) for it in items]
    l_col = CONTENU / max(1, len(items))
    for k, lib in enumerate(libelles):
        if largeur(lib, 28) > l_col * 0.9:
            t.signaler(f"point {k + 1} · point-libelle", "libellé plus large que sa colonne : le raccourcir")
    cd = CategoryChartData()
    cd.categories = libelles
    cd.add_series("Valeur", valeurs)
    gf = t.formes.add_chart(XL_CHART_TYPE.LINE_MARKERS, E(PAD), E(haut), E(CONTENU), E(bas_dessin - haut), cd)
    gf.name = "Courbe"
    titre = " ".join(m.texte for m in txt(s.un("titre")))
    chart = chart_commun(gf, f"Courbe. {titre}. " + " ; ".join(f"{a} : {b}" for a, b in zip(libelles, affichees)) + ".")
    chart.value_axis.maximum_scale = (max(valeurs) or 1) / 0.84
    chart.category_axis.tick_labels.font.size = Pt(14)
    chart.category_axis.tick_labels.font.color.rgb = rgb(INK2)
    serie = chart.plots[0].series[0]
    serie.smooth = False
    serie.format.line.color.rgb = rgb(BF)
    serie.format.line.width = E(6)
    serie.marker.style = XL_MARKER_STYLE.SQUARE
    serie.marker.size = 10
    serie.marker.format.fill.solid()
    serie.marker.format.fill.fore_color.rgb = rgb(BLANC)
    serie.marker.format.line.color.rgb = rgb(BF)
    serie.marker.format.line.width = E(6)
    for k, (it, point) in enumerate(zip(items, serie.points)):
        retenir = "data-retenir" in it.attrs
        if retenir:
            point.marker.style = XL_MARKER_STYLE.SQUARE
            point.marker.size = 16
            point.marker.format.fill.solid()
            point.marker.format.fill.fore_color.rgb = rgb(BF)
            point.marker.format.line.color.rgb = rgb(BF)
        etiquette(point, affichees[k].replace(" ", "\u00a0"), 46 if retenir else 36, BF if retenir else INK2,
                  XL_LABEL_POSITION.ABOVE)


def c_flux(t, s):
    haut, bas = cadre(t, s)
    blocs = s.items.get("bloc", [])
    n = len(blocs)
    l_lien = 176
    l_bloc = (CONTENU - l_lien * (n - 1)) / n
    xs = [PAD + k * (l_bloc + l_lien) for k in range(n)]
    zone = l_bloc - 56
    cols = []
    for k, it in enumerate(blocs):
        retenir = "data-retenir" in it.attrs
        x = xs[k] + 28
        col = [(0, 72, lambda y, x=x, it=it, r=retenir: t.pastille(x, y, 72, BLANC if r else BF, icone=it.attrs.get("data-icone", "i-check"),
                                                                    couleur=BF if r else BLANC))]
        col.append((24, *t.bloc(x, zone, [P(it.slots["bloc-titre"][0], 36, lh=1.14, gras=True, couleur=BLANC if retenir else INK,
                                            approche=-0.012, sombre=retenir)], f"bloc {k + 1} · bloc-titre")))
        if it.slots.get("bloc-texte"):
            col.append((12, *t.bloc(x, zone, [P(it.slots["bloc-texte"][0], 28, lh=1.27, couleur=BF925 if retenir else INK2,
                                                sombre=retenir)], f"bloc {k + 1} · bloc-texte")))
        cols.append(col)
    for k, it in enumerate(blocs):
        retenir = "data-retenir" in it.attrs
        t.rect(xs[k], haut, l_bloc, bas - haut, fond=BF if retenir else ALT, nom=f"Bloc {k + 1}")
        t.rect(xs[k], haut, l_bloc, 8, fond=BF, nom=f"Bloc {k + 1} · filet")
    total, poser = aligner(cols)
    verifier_hauteur(t, "blocs", total, bas - haut - 68)
    poser(haut + 40 + (bas - haut - 68 - total) / 2)
    milieu = (haut + bas) / 2
    for k, it in enumerate(blocs[:-1]):
        x0 = xs[k] + l_bloc
        t.trait(x0 + 16, milieu, x0 + l_lien - 16, milieu, BF, 4, fleche=True, nom=f"Lien {k + 1}")
        vers = it.slots.get("bloc-vers")
        if vers:
            para = P(vers[0], 24, lh=1.2, gras=True, couleur=BF, align="c")
            h, dessin = t.bloc(x0 + 12, l_lien - 24, [para], f"bloc {k + 1} · bloc-vers")
            dessin(milieu - 14 - h)


def c_couloirs(t, s):
    haut, bas = cadre(t, s)
    etapes = s.slots.get("etape-nom", [])
    couloirs = s.items.get("couloir", [])
    n = len(etapes)
    x0 = PAD + 250
    lc = (CONTENU - 250) / n
    zone = lc - 16
    tetes = []
    for j, e in enumerate(etapes):
        paras = [Paragraphe(simple(str(j + 1)), Style(34, lh=1.15, gras=True, couleur=INK, align="c")),
                 P(e, 24, lh=1.15, gras=True, couleur=BF, approche=0.05, capitales=True, align="c", avant=4)]
        tetes.append((paras, mesurer(paras, zone)))
        if tetes[-1][1].mot_trop_long:
            t.signaler(f"etape-nom {j + 1}", "un mot ne tient pas sur la largeur de la colonne")
    h_tete = max(m.hauteur for _, m in tetes) + 14
    for j, (paras, m) in enumerate(tetes):
        t.texte(x0 + j * lc + 8, haut + h_tete - 14 - m.hauteur, zone, m.hauteur, paras, f"Étape {j + 1}")
    h_couloir = (bas - haut - h_tete) / max(1, len(couloirs))
    for k, it in enumerate(couloirs):
        retenir = "data-retenir" in it.attrs
        y = haut + h_tete + k * h_couloir
        t.trait(PAD, y + 1, PAD + CONTENU, y + 1, LIGNE, 2, nom=f"Couloir {k + 1} · filet")
        nom = P(it.slots["couloir-nom"][0], 30, lh=1.15, gras=True, couleur=INK)
        m = mesurer([nom], 250 - 40)
        verifier_hauteur(t, f"couloir {k + 1} · couloir-nom", m.hauteur, h_couloir - 26)
        t.rect(PAD, y + 2, 250, h_couloir - 2, fond=ALT, nom=f"Couloir {k + 1} · fond du nom")
        t.texte(PAD + 20, y + 2 + (h_couloir - 2 - m.hauteur) / 2, 210, m.hauteur, [nom], f"Couloir {k + 1}")
        milieu = y + 2 + (h_couloir - 2) / 2
        t.trait(x0, milieu, PAD + CONTENU, milieu, BF850, 2, nom=f"Couloir {k + 1} · ligne")
        for j, case in enumerate(it.slots.get("case", [])):
            if not case.texte():
                continue
            para = P(case, 24, lh=1.2, gras=True, couleur=BLANC if retenir else INK, align="c", sombre=retenir)
            mc = mesurer([para], zone - 26)
            if mc.mot_trop_long:
                t.signaler(f"couloir {k + 1} · case {j + 1}", "un mot ne tient pas sur la largeur de la case")
            h_noeud = mc.hauteur + 30
            verifier_hauteur(t, f"couloir {k + 1} · case {j + 1}", h_noeud, h_couloir - 20)
            xn = x0 + j * lc + 8
            t.rect(xn + 1.5, milieu - h_noeud / 2 + 1.5, zone - 3, h_noeud - 3, fond=BF if retenir else BLANC, trait=BF, epaisseur=3,
                   nom=f"Couloir {k + 1} · case {j + 1} · cadre")
            t.texte(xn + 13, milieu - mc.hauteur / 2, zone - 26, mc.hauteur, [para], f"Couloir {k + 1} · case {j + 1}")


def c_citation(t, s):
    haut, bas = cadre(t, s)
    t.rect(PAD, haut, 12, bas - haut, fond=BF, nom="Filet de la citation")
    x = PAD + 12 + 56
    l = min(1560, PAD + CONTENU - x)
    pile = Pile()
    pile.ajouter(0, *t.bloc(x, l, [P(s.un("citation"), 64, lh=1.2, couleur=INK, approche=-0.012)], "citation", equilibre=True))
    legende = [P(s.un("auteur"), 36, lh=1.3, gras=True, couleur=INK)]
    if s.un("contexte") is not None:
        legende.append(P(s.un("contexte"), 32, lh=1.3))
    pile.ajouter(36, *t.bloc(x, l, legende, "auteur et contexte"))
    verifier_hauteur(t, "citation", pile.hauteur(), bas - haut)
    pile.poser(haut + (bas - haut - pile.hauteur()) / 2)


CONSTRUCTEURS = {
    "couverture": c_couverture, "conclusion": c_conclusion, "enonce": c_enonce, "section": c_section,
    "chiffres": c_chiffres, "cartes": c_cartes, "contraste": c_contraste, "etapes": c_etapes, "liste": c_liste,
    "tableau": c_tableau, "frise": c_frise, "barres": c_barres, "courbe": c_courbe, "flux": c_flux,
    "couloirs": c_couloirs, "citation": c_citation,
}


# ---------- Le fichier PowerPoint ----------

NOMS_DISPOSITIONS = {
    "Title Slide": "Titre", "Title and Content": "Titre et contenu", "Section Header": "En-tête de section",
    "Two Content": "Deux contenus", "Comparison": "Comparaison", "Title Only": "Titre seul", "Blank": "Vide",
    "Content with Caption": "Contenu avec légende", "Picture with Caption": "Image avec légende",
    "Title and Vertical Text": "Titre et texte vertical", "Vertical Title and Text": "Titre vertical et texte",
}


class Deck:
    """Le PowerPoint en construction, ses images et ses débordements."""

    def __init__(self, source):
        self.source = source
        self.prs = Presentation()
        self._images = {}
        self.preparer_modele()

    def preparer_modele(self):
        """Format 16:9, polices et couleurs du thème à la charte, dispositions remises à l'échelle."""
        prs = self.prs
        ancien = prs.slide_width
        prs.slide_width, prs.slide_height = E(LARGEUR), E(HAUTEUR)
        k = prs.slide_width / ancien
        for forme_parent in [prs.slide_master] + list(prs.slide_layouts):
            for sh in forme_parent.shapes:
                if sh.left is not None:
                    sh.left, sh.width = int(sh.left * k), int(sh.width * k)
        for disposition in prs.slide_layouts:
            disposition._element.cSld.set("name", NOMS_DISPOSITIONS.get(disposition.name, disposition.name))
        theme = prs.slide_master.part.part_related_by(RT.THEME)
        xml = theme.blob.decode("utf-8")
        xml = re.sub(r'<a:latin typeface="[^"]*"', f'<a:latin typeface="{POLICE}"', xml)
        couleurs = {"dk2": BF, "lt2": ALT, "accent1": BF, "accent2": "e1000f", "accent3": VERT, "accent4": ORANGE,
                    "accent5": "6a6af4", "accent6": INK3}
        for nom, valeur in couleurs.items():
            xml = re.sub(rf"<a:{nom}>.*?</a:{nom}>", f'<a:{nom}><a:srgbClr val="{valeur.upper()}"/></a:{nom}>', xml, flags=re.S)
        xml = re.sub(r'<a:clrScheme name="[^"]*"', '<a:clrScheme name="DSFR"', xml)
        xml = re.sub(r'<a:fontScheme name="[^"]*"', '<a:fontScheme name="Marianne"', xml)
        theme._blob = xml.encode("utf-8")
        cp = prs.core_properties
        cp.title = self.source.titre
        cp.author = ""
        cp.last_modified_by = ""
        cp.language = "fr-FR"
        cp.subject = self.source.pied
        cp.keywords = ""
        cp.comments = ""
        cp.revision = 1
        maintenant = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None)
        cp.created = cp.modified = maintenant   # le gabarit de python-pptx date de 2013

    def finir(self):
        """Propriétés de l'application : format et nombre de slides (le gabarit annonce du 4:3 et aucune slide)."""
        app = self.prs.part.package.part_related_by(RT.EXTENDED_PROPERTIES)
        xml = app.blob.decode("utf-8")
        xml = re.sub(r"<PresentationFormat>[^<]*</PresentationFormat>", "<PresentationFormat>Widescreen</PresentationFormat>", xml)
        xml = re.sub(r"<Slides>\d+</Slides>", f"<Slides>{len(self.prs.slides)}</Slides>", xml)
        xml = re.sub(r"<Application>[^<]*</Application>", "<Application>python-pptx</Application>", xml)
        app._blob = xml.encode("utf-8")

    def image(self, nom, couleur=None):
        """Une image du skill, recolorée si c'est un masque ; renvoie un flux lisible par python-pptx."""
        cle = (nom, couleur)
        if cle not in self._images:
            img = Image.open(os.path.join(IMAGES, nom)).convert("RGBA")
            if couleur:
                plein = Image.new("RGBA", img.size, tuple(int(couleur[i:i + 2], 16) for i in (0, 2, 4)) + (255,))
                plein.putalpha(img.getchannel("A"))
                img = plein
            flux = io.BytesIO()
            img.save(flux, "PNG", optimize=True)
            self._images[cle] = flux.getvalue()
        return io.BytesIO(self._images[cle])

    def icone(self, nom, couleur):
        return self.image(os.path.join("icones", f"{nom}.png"), couleur)

    def construire(self):
        debords = []
        disposition = next(d for d in self.prs.slide_layouts if d.name == "Titre seul")
        total = len(self.source.slides)
        for n, s in enumerate(self.source.slides, 1):
            slide = self.prs.slides.add_slide(disposition)
            slide._element.cSld.set("name", s.comp)
            t = Toile(self, slide, n, total, s)
            CONSTRUCTEURS[s.comp](t, s)
            if s.comp not in ("couverture", "conclusion"):   # le pied en dernier dans l'ordre de lecture
                t.trait(0, 1020, LARGEUR, 1020, LIGNE, 1, nom="Filet du pied")
                pied(t, PAD, PAD + CONTENU, 1020)
            # Notes d'orateur : une ligne par note.
            if s.notes:
                tf = slide.notes_slide.notes_text_frame
                for k, note in enumerate(s.notes):
                    p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                    p.text = "".join(m.texte for m in morceaux(note)).replace("\n", " ")
            debords += t.debords
        self.finir()
        return debords


def construire(html, sortie):
    """Construit le PowerPoint ; renvoie (débordements, nombre de slides)."""
    deck = Deck(lire_deck(html))
    debords = deck.construire()
    deck.prs.save(sortie)
    return debords, len(deck.source.slides)


def mesurer_source(html):
    """Les débordements d'un deck, sans écrire de fichier (pour la planche)."""
    deck = Deck(lire_deck(html))
    return deck.construire()


def main(argv):
    if len(argv) not in (2, 3) or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(argv) == 2 and argv[1] in ("-h", "--help") else 2
    chemin = argv[1]
    sortie = argv[2] if len(argv) == 3 else os.path.join(os.path.dirname(os.path.abspath(chemin)), "deck.pptx")
    try:
        with open(chemin, encoding="utf-8") as f:
            html = f.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"Fichier illisible : {chemin} ({e})", file=sys.stderr)
        return 2
    erreurs, avertissements, nb = controler(html)
    print(f"{chemin} : {nb} slides")
    if erreurs:
        for e in erreurs:
            print(f"ERREUR · {e}")
        for a in avertissements:
            print(f"AVERTISSEMENT · {a}")
        print(f"Résultat : {len(erreurs)} erreur(s), {len(avertissements)} avertissement(s). "
              "PowerPoint non construit : corriger la source, puis relancer.")
        return 1
    debords, _ = construire(html, sortie)
    print(f"Écrit : {sortie}")
    for d in debords:
        print(f"ERREUR · {d}")
    for a in avertissements:
        print(f"AVERTISSEMENT · {a}")
    print(f"Résultat : {len(debords)} erreur(s), {len(avertissements)} avertissement(s).")
    return 1 if debords else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
