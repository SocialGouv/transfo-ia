#!/usr/bin/env python3
"""Produit la planche d'un PowerPoint : une image qui montre toutes les slides, pour contrôler le rendu.

Le rendu est celui de LibreOffice, proche de celui de PowerPoint sans lui être identique.
Si la source slides.html est à côté du PowerPoint, la planche encadre en rouge chaque slide
dont un texte déborde, et son étiquette nomme l'emplacement en cause. Il faut LibreOffice
(commande soffice) et Poppler (commande pdftoppm). Sans eux, le script le dit et s'arrête :
le rendu est alors « non contrôlé », à signaler dans le compte rendu.

Usage : python3 planche.py chemin/deck.pptx [sortie.png]
Sortie par défaut : planche.png, à côté du PowerPoint.
Variable SOFFICE : chemin de LibreOffice à employer en priorité.
Code de sortie : 0 image écrite · 1 le rendu a échoué · 2 outil absent ou usage incorrect.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

ICI = os.path.dirname(os.path.abspath(__file__))
POLICES = os.path.join(os.path.dirname(ICI), "assets", "polices")
CANDIDATS = ["soffice", "libreoffice", "/Applications/LibreOffice.app/Contents/MacOS/soffice",
             r"C:\Program Files\LibreOffice\program\soffice.exe"]
VIGNETTE = (960, 540)
MARGE, ENTETE = 24, 40


def trouver_soffice():
    choix = os.environ.get("SOFFICE")
    if choix:
        return choix if os.path.exists(choix) or shutil.which(choix) else None
    for nom in CANDIDATS:
        chemin = shutil.which(nom) or (nom if os.path.isfile(nom) else None)
        if chemin:
            return chemin
    return None


def config_polices(dossier):
    """Un fonts.conf qui ajoute les polices Marianne du skill à celles du système, pour un poste où elles manquent."""
    chemin = os.path.join(dossier, "fonts.conf")
    with open(chemin, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig>'
                '<include ignore_missing="yes">/etc/fonts/fonts.conf</include>'
                f"<dir>{POLICES}</dir><cachedir>{os.path.join(dossier, 'cache')}</cachedir></fontconfig>")
    return chemin


def rendre_pdf(soffice, pptx, dossier):
    env = dict(os.environ)
    env["FONTCONFIG_FILE"] = config_polices(dossier)
    profil = "file://" + os.path.join(dossier, "profil").replace(os.sep, "/")
    subprocess.run([soffice, f"-env:UserInstallation={profil}", "--headless", "--norestore", "--convert-to", "pdf",
                    "--outdir", dossier, pptx], env=env, timeout=240, check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pdf = os.path.join(dossier, os.path.splitext(os.path.basename(pptx))[0] + ".pdf")
    return pdf if os.path.isfile(pdf) else None


def debordements(pptx):
    """Les débordements mesurés sur la source slides.html voisine, par numéro de slide."""
    source = os.path.join(os.path.dirname(pptx), "slides.html")
    if not os.path.isfile(source):
        return None
    sys.path.insert(0, ICI)
    from construire_pptx import mesurer_source  # noqa: E402
    with open(source, encoding="utf-8") as f:
        lignes = mesurer_source(f.read())
    par_slide = {}
    for ligne in lignes:
        tete, _, reste = ligne.partition(" · ")
        n = int(tete.split()[1])
        par_slide.setdefault(n, []).append(reste.split(" : ")[0])
    return par_slide


def noms_des_slides(pptx):
    try:
        from pptx import Presentation
        return [s._element.cSld.get("name", "") for s in Presentation(pptx).slides]
    except Exception:  # la planche se fait aussi sans les noms
        return []


def assembler(images, noms, debords, sortie):
    l, h = VIGNETTE
    rangees = (len(images) + 1) // 2
    planche = Image.new("RGB", (2 * l + 3 * MARGE, rangees * (h + ENTETE) + MARGE + MARGE), (34, 35, 43))
    dessin = ImageDraw.Draw(planche)
    try:
        police = ImageFont.truetype(os.path.join(POLICES, "Marianne-Bold.ttf"), 20)
    except OSError:
        police = ImageFont.load_default()
    for k, chemin in enumerate(images):
        x = MARGE + (k % 2) * (l + MARGE)
        y = MARGE + (k // 2) * (h + ENTETE) + ENTETE - 8
        vignette = Image.open(chemin).convert("RGB").resize((l, h), Image.LANCZOS)
        planche.paste(vignette, (x, y))
        n = k + 1
        etiquette = f"slide {n}" + (f" · {noms[k]}" if k < len(noms) and noms[k] else "")
        couleur = (255, 255, 255)
        if debords and n in debords:
            etiquette += " · DÉBORDEMENT : " + ", ".join(debords[n])
            couleur = (255, 138, 128)
            dessin.rectangle((x, y, x + l - 1, y + h - 1), outline=(206, 5, 0), width=7)
        dessin.text((x, y - 28), etiquette[:110], fill=couleur, font=police)
    planche.save(sortie, optimize=True)


def main(argv):
    if len(argv) not in (2, 3) or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(argv) == 2 and argv[1] in ("-h", "--help") else 2
    pptx = os.path.abspath(argv[1])
    if not os.path.isfile(pptx):
        print(f"Fichier introuvable : {pptx}", file=sys.stderr)
        return 2
    sortie = os.path.abspath(argv[2]) if len(argv) == 3 else os.path.join(os.path.dirname(pptx), "planche.png")
    soffice, pdftoppm = trouver_soffice(), shutil.which("pdftoppm")
    if not soffice or not pdftoppm:
        manque = " et ".join(n for n, c in (("LibreOffice (soffice)", soffice), ("Poppler (pdftoppm)", pdftoppm)) if not c)
        print(f"{manque} introuvable : rendu non contrôlé. Ouvrir le PowerPoint pour regarder les slides.", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="planche-") as dossier:
        pdf = rendre_pdf(soffice, pptx, dossier)
        if not pdf:
            print("LibreOffice n'a produit aucun rendu : rendu non contrôlé.", file=sys.stderr)
            return 1
        subprocess.run([pdftoppm, "-png", "-scale-to-x", str(VIGNETTE[0]), "-scale-to-y", str(VIGNETTE[1]), pdf,
                        os.path.join(dossier, "s")], timeout=120, check=False)
        images = sorted(glob.glob(os.path.join(dossier, "s-*.png")), key=lambda p: int(p.rsplit("-", 1)[1][:-4]))
        if not images:
            print("Aucune image de slide : rendu non contrôlé.", file=sys.stderr)
            return 1
        debords = debordements(pptx)
        assembler(images, noms_des_slides(pptx), debords, sortie)
    message = f"Écrit : {sortie} ({len(images)} slides)."
    if debords is None:
        message += " Source slides.html absente : les débordements ne sont pas encadrés."
    else:
        message += " Un cadre rouge signale un débordement."
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
