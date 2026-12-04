# Maintenance du skill charte-dsfr-pptx

À lire pour modifier le skill, jamais pour faire un deck.

## Ce que fait chaque fichier

| Fichier | Rôle |
|---|---|
| `scripts/compositions.py` | source unique des limites et des exemples de chaque composition |
| `scripts/reference.py` | affiche à l'agent les règles et les compositions de son deck |
| `scripts/controle_deck.py` | contrôle la source `slides.html` : structure, emplacements, longueurs |
| `scripts/construire_pptx.py` | construit le PowerPoint : une fonction `c_<composition>` par composition, le cadre, le thème |
| `scripts/mesure.py` | met en forme les textes (espaces insécables) et mesure leurs lignes avec la police Marianne |
| `scripts/planche.py` | rend le PowerPoint par LibreOffice et assemble la planche |
| `scripts/generer_reference.py` | crée les decks de vérification : catalogue, aux limites, au minimum |
| `assets/gabarit/slides.html` | la source vide, copiée par l'agent |
| `assets/images/` | icônes et devise (masques recolorés au besoin), Marianne du bloc-marque ; produites par `outils/generer_images.py` |
| `assets/polices/` | Marianne normale et grasse, en TTF, pour la mesure et pour le rendu de la planche (LibreOffice ne lit pas le WOFF2) |

## Changer une limite ou un exemple

1. Modifier `scripts/compositions.py`. `scripts/reference.py` en tire ce qu'il affiche à l'agent : aucun fichier de référence n'est à régénérer.
2. Si le tableau « Choisir la composition » change (nature ou phrase « quand »), le recopier dans `SKILL.md` : un test le compare à la source.
3. Lancer `python3 -m unittest test_charte` depuis `scripts/`. Le test `test_catalogue_limites_et_minimum_sans_debordement` construit trois decks (catalogue, aux limites, au minimum) et exige zéro débordement mesuré.
4. Regarder le rendu aux limites : `python3 scripts/generer_reference.py --limites <dossier>`, puis `python3 scripts/construire_pptx.py <dossier>/slides.html` et `python3 scripts/planche.py <dossier>/deck.pptx`. Aucune slide ne doit être encadrée en rouge, aucun texte ne doit chevaucher un autre.
5. Regarder l'autre extrême avec `--minimum` : aucune slide ne doit paraître vide.

## Ajouter une composition

En plus des étapes ci-dessus :

- écrire sa fonction `c_<nom>` dans `scripts/construire_pptx.py` et l'ajouter à `CONSTRUCTEURS` ; mesurer chaque texte (`Toile.bloc`, `mesurer`) et signaler ce qui ne tient pas (`Toile.signaler`, `verifier_hauteur`) ;
- écrire son exemple en écriture courte : des emplacements `data-slot`, des éléments répétés `data-item`, sans classe ;
- déclarer ce que ses éléments répétés admettent, dans `G(...)` : `icone`, `valeur`, `retenir` ; un emplacement qui peut rester vide se déclare `S(..., vide=True)` ;
- si des emplacements doivent être en même nombre, le dire par la clé `alignement` ; si le dernier élément n'a pas de lien vers un suivant, par la clé `vers` ;
- ajouter sa nature au tableau du skill `histoire-slides` et aux valeurs par défaut de `orchestrateur-slides-pptx/scripts/controle_carte.py` : deux tests le vérifient.

## Choix de conception

- **Même écriture que la version HTML.** La source `slides.html` s'écrit comme le `deck.html` de la version 1 (0.3.0) : mêmes compositions, mêmes emplacements, mêmes limites, mêmes exemples. Seuls changent l'en-tête (plus de lien vers des styles) et ce qui en sort. Un deck de la version 1 se convertit en retirant ses balises `link` et `script`.
- **Une scène de 1920 × 1080.** Les mesures du script reprennent celles des styles de la version 1, en pixels : 1 px = 6 350 EMU = 0,5 pt, et la slide fait 13,33 × 7,5 pouces (16:9). Les compositions gardent leur dessin.
- **Mesure plutôt que rendu.** Un PowerPoint n'a pas de navigateur pour signaler un débordement. Le script mesure chaque ligne avec la police Marianne (Pillow, sans crénage, comme PowerPoint par défaut), coupe aux espaces ordinaires et après un trait d'union, jamais à une espace insécable, et compare la hauteur obtenue à sa zone. Une ligne est mesurée contre 97 % de sa zone, pour absorber l'écart entre moteurs de rendu.
- **Titres équilibrés.** Un titre sur plusieurs lignes reçoit la zone la plus étroite qui garde son nombre de lignes, plus 1,5 % : l'équivalent de `text-wrap: balance`. Écart mesuré entre la mesure et le rendu de LibreOffice : environ 1 % sur un titre de 64 px.
- **Natif quand PowerPoint sait le faire.** Barres et courbe sont des graphiques PowerPoint (données modifiables, axe à zéro, étiquettes de valeur écrites telles que la source les donne) ; le tableau est un tableau PowerPoint. Frise, flux et couloirs sont des formes et des connecteurs.
- **Accessibilité.** Le titre de chaque slide est dans son champ titre (plan, lecteurs d'écran). L'ordre de lecture suit le titre, le bandeau, chaque carte entière, puis le pied. Icônes et formes de décor sont marquées décoratives ; un graphique porte un texte de remplacement qui reprend ses données. Le texte est en français (`lang="fr-FR"`).
- **Thème.** Les polices du thème sont Marianne, ses couleurs celles du DSFR : une slide ajoutée à la main dans PowerPoint en hérite. Les propriétés du fichier ne gardent ni auteur ni dernier modificateur.
- **Numéro de slide en texte.** Un champ « numéro de slide » se rend plus haut que le pied dans LibreOffice ; le numéro est donc écrit en clair.

## Vérifications faites (26 novembre 2026)

- 44 tests passants (`python3 -m unittest test_charte`), dont la construction sans débordement des trois decks de vérification.
- Rendu regardé dans LibreOffice 24.2 : catalogue, deck aux limites, deck au minimum.
- Les trois PowerPoint passent le validateur OOXML du skill pptx d'Anthropic (schéma, relations, types de contenu, graphiques).
- Sur un poste sans Marianne (dossiers de polices de l'utilisateur masqués), la planche emploie la Marianne du skill.

## Limites connues

- **Rendu PowerPoint non vu.** La planche est celle de LibreOffice. PowerPoint emploie les mêmes chasses de police, mais son rendu des graphiques et des interlignes n'a pas été comparé.
- **La police Marianne doit être installée** sur le poste qui ouvre le PowerPoint. Elle n'est pas incorporée au fichier ; sans elle, PowerPoint la remplace et les retours à la ligne changent. La planche, elle, emploie les polices du skill.
- **Retouches à la main perdues** à la construction suivante : la source fait foi.
- **Graphiques** : une seule série, des valeurs positives. Une courbe dont les valeurs sont proches paraît plate, parce que l'axe part de zéro. La largeur de la colonne des libellés d'un graphique en barres est choisie par PowerPoint, pas par le script.
- **Schémas** : deux formes seulement, le flux en ligne et les couloirs.
- Les règles officielles de l'intitulé du bloc-marque n'ont pas été vérifiées.
