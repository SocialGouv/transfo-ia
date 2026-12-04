---
name: charte-dsfr-pptx
description: "Produit un PowerPoint (.pptx) à la charte de l'État (DSFR : Marianne, bloc-marque, bleu France), frises, schémas et graphiques compris, et vérifie que chaque texte tient dans sa zone. À utiliser dès qu'il faut produire, corriger ou contrôler un PowerPoint pour une administration de l'État, même si la demande dit seulement « aux couleurs du ministère » ou « en DSFR ». Ne pas utiliser hors de l'État, à qui le DSFR est interdit, ni pour décider du contenu d'un deck (histoire-slides)."
metadata:
  version: "0.4.0"
  date: "2026-11-26"
---

# Charte DSFR pour un PowerPoint

Ce skill produit un PowerPoint à la charte de l'État : une source à remplir, seize compositions de slide et trois scripts. Tu choisis une composition et tu écris les textes dans ses emplacements, dans la source. Un script construit le PowerPoint : il pose la mise en page, trace les frises, les schémas et les graphiques, et mesure chaque texte. Tu n'écris ni style, ni position, ni dessin, parce qu'une mise en page improvisée déborde ou sort de la charte.

Les chemins partent du dossier de ce skill. Il te faut le contenu de chaque slide (une carte des messages, ou des textes fournis) : sans lui, demande-le, ce skill ne décide pas de l'histoire.

## Quand cette charte s'applique

- Le deck est fait pour une administration de l'État ou en son nom. Le dépôt officiel du DSFR indique « Utilisation interdite en dehors des sites Internet de l'État » : pour toute autre organisation, n'emploie pas ce skill et dis-le.
- Le bloc-marque affiche par défaut « République Française ». L'intitulé propre à une administration se demande, il ne se devine pas. Il s'écrit dans le réglage `deck-marque`, une barre oblique entre les lignes (« Ministère / de l'exemple »).

## Choisir la composition

| La slide montre | Composition | Quand |
|---|---|---|
| couverture | `couverture` | La première slide : le sujet, la promesse et les temps de l'histoire. |
| énoncé seul | `enonce` | Un message qui se suffit : une phrase à retenir, sans preuve à montrer à l'écran. |
| comparaison | `contraste` | Deux états à opposer : avant et après, problème et réponse, sans et avec. |
| section | `section` | Ouvrir un temps de l'histoire, dans un deck de plus de dix slides. |
| étapes | `etapes` | Trois à cinq étapes dans l'ordre. La dernière est l'arrivée : elle ressort en bleu France. |
| idées de même rang | `cartes` | Deux à quatre idées de même rang, sans ordre entre elles (des rôles, des volets, des options). |
| schéma à couloirs | `couloirs` | Qui fait quoi à chaque étape : deux à quatre acteurs en lignes, trois à six étapes en colonnes. |
| schéma de flux | `flux` | Deux à quatre acteurs ou systèmes, et ce que chacun passe au suivant. |
| tableau | `tableau` | Des éléments à croiser selon les mêmes critères. Quatre colonnes et cinq lignes au plus : au-delà, c'est un document. |
| chiffre | `chiffres` | Un à trois chiffres portent le message. Chaque chiffre a son libellé, et si possible son point de comparaison. |
| graphique en barres | `barres` | Deux à six grandeurs à comparer entre elles. L'axe part de zéro, le gabarit trace les barres. |
| courbe | `courbe` | Une évolution dans le temps, en trois à huit points. L'axe part de zéro, le gabarit trace la courbe. |
| frise datée | `frise` | Trois à six jalons dans le temps : un calendrier, un historique, une trajectoire. |
| liste | `liste` | Trois à cinq points de même nature, un par ligne (des règles, des engagements, des constats). |
| citation | `citation` | La parole de quelqu'un, mot pour mot, avec sa source. Jamais une phrase inventée. |
| conclusion | `conclusion` | La dernière slide : ce que l'auditoire retient, et ce qu'on lui demande. |

Si aucune composition ne convient, le message porte sans doute deux idées : signale-le au lieu d'inventer une mise en page. Un deck emploie dix compositions différentes au plus, pour garder son unité.

## Procédure

### 1. Copier la source

```bash
mkdir -p <dossier de sortie>/deck && cp assets/gabarit/slides.html <dossier de sortie>/deck/slides.html
```

La source est `deck/slides.html`, le seul fichier que tu lis et que tu modifies. Le PowerPoint `deck/deck.pptx` sort du script de l'étape 4 : ne le lis pas (c'est un fichier binaire) et ne le modifie pas, parce que la construction suivante l'écraserait.

### 2. Remplir l'en-tête

Dans `deck/slides.html`, remplace les valeurs entre accolades, et rien d'autre dans l'en-tête :

- `<title>` : le titre du deck, 70 caractères au plus ;
- `deck-pied` : le pied de page, sous la forme « Sujet · Précision », 70 caractères au plus ;
- `deck-fil` : les deux à quatre temps de l'histoire, séparés par une barre verticale, 12 caractères au plus chacun. Sans temps, laisse `content=""` et n'écris aucun `data-temps`.

### 3. Écrire les slides, quatre par appel

Affiche la référence des compositions de ton deck, et lis-la en entier :

```bash
python3 scripts/reference.py <chemin de la carte des messages>
```

Elle donne les règles d'écriture, puis, pour chaque composition du deck, ses limites et un exemple. Sans carte, nomme les compositions : `python3 scripts/reference.py chiffres frise`. Pour chaque slide, recopie l'exemple de sa composition et remplace ses textes, sous la limite de chaque emplacement.

Insère chaque lot de quatre slides juste au-dessus de la ligne `<!-- FIN DES SLIDES`, par une modification ciblée. Ne réécris pas le fichier entier, parce qu'une réponse est limitée en longueur et qu'une réécriture efface ce qui était juste.

Si un texte dépasse sa limite, raccourcis la formulation sans changer le sens ni les chiffres. Si le sens ne tient pas, la slide porte sans doute deux idées : signale-le au lieu de serrer le texte.

### 4. Construire et contrôler

```bash
python3 scripts/construire_pptx.py <dossier de sortie>/deck/slides.html
```

Le script contrôle la source, puis écrit `deck/deck.pptx` et mesure chaque texte dans sa zone, avec la police Marianne. Chaque ligne `ERREUR` nomme la slide, l'emplacement et la correction :

- une erreur de la source (emplacement trop long, manquant, inconnu, balise mal fermée) : le PowerPoint n'est pas construit ;
- un débordement (« ne tient pas », « demande … px de haut ») : le PowerPoint est construit, mais ce texte sort de sa zone. Raccourcis-le.

Corrige dans `deck/slides.html` par une modification ciblée, puis relance, jusqu'à « 0 erreur(s) ». Après trois passes sans y arriver, arrête-toi et rapporte les erreurs restantes. Une ligne `AVERTISSEMENT` ne bloque pas : reporte-la dans ton compte rendu.

Si le script répond qu'un module manque, python-pptx n'est pas installé : dis-le dans ton compte rendu (`pip install python-pptx`), n'essaie pas de construire le PowerPoint autrement.

### 5. Regarder le rendu

```bash
python3 scripts/planche.py <dossier de sortie>/deck/deck.pptx
```

Le script écrit `planche.png`, une image de toutes les slides rendues par LibreOffice. Si tu peux regarder une image, regarde-la : une slide encadrée en rouge déborde, et son étiquette nomme l'emplacement à raccourcir. Cherche aussi un texte coupé ou deux éléments qui se chevauchent. Sans LibreOffice, ou si tu ne peux pas regarder une image, écris « rendu non contrôlé » et la raison dans ton compte rendu : la personne ouvrira `deck.pptx` elle-même.

### 6. Livrer

`deck/deck.pptx` est le fichier à envoyer. Il s'affiche comme la planche sur un poste où la police Marianne est installée ; ailleurs, PowerPoint la remplace par une autre police et les retours à la ligne changent. Dis-le à la personne. Toute correction se fait dans `deck/slides.html`, suivie d'une nouvelle construction : une retouche faite à la main dans PowerPoint serait perdue.

## Corriger un deck existant

Modifie la slide visée dans `deck/slides.html`, puis relance la construction. Pour changer de composition, recopie le nouvel exemple et reportes-y les textes.

## Compte rendu

Dix lignes au plus : le chemin du PowerPoint, le nombre de slides, la ligne « Résultat » de la construction recopiée, le rendu (regardé sur la planche, ou non contrôlé et pourquoi), les textes raccourcis (slide, avant, après), les emplacements « [à fournir … ] » restants.
