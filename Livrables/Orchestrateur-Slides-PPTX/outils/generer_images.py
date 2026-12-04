#!/usr/bin/env python3
"""Produit les images du skill charte-dsfr-pptx : icônes, Marianne du bloc-marque, devise.

Script de maintenance, lancé une fois quand une source change : un deck ne s'en sert pas.
Les sources vectorielles sont dans outils/sources-images/ (icônes du gabarit HTML de la
version 1, Marianne et devise du bloc-marque du DSFR). Elles sont rendues par Firefox sans
écran, puis découpées : chaque icône et la devise deviennent un masque (noir, fond
transparent) que construire_pptx.py recolore ; la Marianne garde ses couleurs.

Usage : python3 generer_images.py
Variable NAVIGATEUR : chemin d'un Firefox à employer.
Code de sortie : 0 images écrites · 1 rendu impossible.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

ICI = os.path.dirname(os.path.abspath(__file__))
SOURCES = os.path.join(ICI, "sources-images")
SORTIE = os.path.join(os.path.dirname(ICI), "skills", "charte-dsfr-pptx", "assets", "images")
COTE = 192          # côté d'une icône rendue, en pixels
MARGE = 32          # espace entre deux icônes sur la page de rendu
COLONNES = 6
U = 160             # unité du bloc-marque pour le rendu de la Marianne et de la devise


def firefox():
    choix = os.environ.get("NAVIGATEUR")
    if choix:
        return choix
    trouves = sorted(glob.glob(os.path.expanduser("~/.cache/ms-playwright/firefox-*/firefox/firefox")))
    return trouves[-1] if trouves else shutil.which("firefox")


def environnement():
    env = dict(os.environ)
    for cle in list(env):
        if cle.startswith(("GTK_", "GDK_", "GIO_", "GSETTINGS_")) or cle == "LOCPATH":
            if "/snap/" in env[cle]:
                del env[cle]
    if env.get("XDG_DATA_DIRS_VSCODE_SNAP_ORIG"):
        env["XDG_DATA_DIRS"] = env["XDG_DATA_DIRS_VSCODE_SNAP_ORIG"]
    env["MOZ_HEADLESS"] = "1"
    return env


def lire(nom):
    with open(os.path.join(SOURCES, nom), encoding="utf-8") as f:
        return f.read()


def page():
    """La page de rendu : les icônes en grille, puis la Marianne et la devise. Renvoie (html, positions, largeur, hauteur)."""
    sprite = lire("icones.svg")
    icones = re.findall(r'<symbol id="([^"]+)"', sprite)
    pas = COTE + MARGE
    positions, morceaux = {}, []
    for k, nom in enumerate(icones):
        x, y = MARGE + (k % COLONNES) * pas, MARGE + (k // COLONNES) * pas
        positions[nom] = (x, y, COTE, COTE)
        morceaux.append(f'<svg style="position:absolute;left:{x}px;top:{y}px" width="{COTE}" height="{COTE}"><use href="#{nom}"/></svg>')
    y0 = MARGE + ((len(icones) + COLONNES - 1) // COLONNES) * pas
    # Marianne : un rectangle bleu et rouge de 2,75u × u, la Marianne blanche par-dessus (règles du DSFR).
    marianne = re.sub(r"^<svg[^>]*>|</svg>$", "", lire("marianne.svg").strip())
    l, h = round(2.75 * U), U
    positions["marianne"] = (MARGE, y0, l, h)
    morceaux.append(
        f'<svg style="position:absolute;left:{MARGE}px;top:{y0}px" width="{l}" height="{h}" viewBox="0 0 44 16">'
        '<rect width="22" height="16" fill="#000091"/><rect x="22" width="22" height="16" fill="#e1000f"/>'
        f'<svg y="-1" width="44" height="18" viewBox="0 0 44 18">{marianne}</svg></svg>')
    # Devise : le quart haut-gauche de l'image du DSFR (126 × 90 sur 252 × 180), affiché en 2,625u × 1,875u.
    devise = lire("devise.svg").replace("viewBox='0 0 252 180'", "viewBox='0 0 126 90'")
    devise = devise.replace("<svg ", f"<svg width='{round(2.625 * U)}' height='{round(1.875 * U)}' ", 1)
    yd = y0 + h + MARGE
    positions["devise"] = (MARGE, yd, round(2.625 * U), round(1.875 * U))
    morceaux.append(f'<div style="position:absolute;left:{MARGE}px;top:{yd}px;line-height:0">{devise}</div>')
    largeur = MARGE + COLONNES * pas
    hauteur = yd + round(1.875 * U) + MARGE
    html = ('<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#fff}'
            'svg{display:block}</style></head><body>'
            f'<div style="display:none">{sprite}</div>' + "".join(morceaux) + "</body></html>")
    return html, positions, largeur, hauteur


def masque(img):
    """Noir sur blanc vers noir sur transparent : l'opacité suit la noirceur."""
    gris = img.convert("L")
    alpha = gris.point(lambda v: 255 - v)
    sortie = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sortie.putalpha(alpha)
    return sortie


def main():
    navigateur = firefox()
    if not navigateur:
        print("Firefox introuvable : indiquer son chemin par la variable NAVIGATEUR.", file=sys.stderr)
        return 1
    html, positions, largeur, hauteur = page()
    with tempfile.TemporaryDirectory(prefix="images-") as tmp:
        chemin_page, capture = os.path.join(tmp, "page.html"), os.path.join(tmp, "capture.png")
        with open(chemin_page, "w", encoding="utf-8") as f:
            f.write(html)
        profil = os.path.join(tmp, "profil")
        os.makedirs(profil)
        subprocess.run([navigateur, "--headless", "--no-remote", "--profile", profil, f"--window-size={largeur},{hauteur}",
                        "--screenshot", capture, "file://" + chemin_page], env=environnement(), timeout=90,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if not os.path.isfile(capture):
            print("Firefox n'a produit aucune image.", file=sys.stderr)
            return 1
        image = Image.open(capture).convert("RGB")
    os.makedirs(os.path.join(SORTIE, "icones"), exist_ok=True)
    for nom, (x, y, l, h) in positions.items():
        morceau = image.crop((x, y, x + l, y + h))
        if nom == "marianne":
            morceau.save(os.path.join(SORTIE, "marianne.png"), optimize=True)
        elif nom == "devise":
            masque(morceau).save(os.path.join(SORTIE, "devise.png"), optimize=True)
        else:
            masque(morceau).save(os.path.join(SORTIE, "icones", f"{nom}.png"), optimize=True)
    print(f"Écrit : {len(positions)} images dans {SORTIE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
