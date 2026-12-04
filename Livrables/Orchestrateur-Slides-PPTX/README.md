# Orchestrateur de slides, version PowerPoint

La chaîne d'agents de l'[orchestrateur de slides](../Orchestrateur-Slides/), qui livre un fichier PowerPoint (`.pptx`) au lieu d'un deck HTML. Un orchestrateur questionne le besoin, un planificateur écrit l'histoire, l'utilisateur la valide, un travailleur écrit les slides dans une source courte, un script en construit le PowerPoint à la charte de l'État, un vérificateur contrôle le fond puis la forme. Aucun agent ne lit plus de 350 lignes de skills.

Version 0.4.0 du 26 novembre 2026, à valider. Schéma de la chaîne : [schema.html](schema.html).

## Ce qui change par rapport à la version HTML

| | Version HTML (0.3.0) | Version PowerPoint (0.4.0) |
|---|---|---|
| Livrable | `deck/deck.html`, ouvert dans un navigateur | `deck/deck.pptx`, ouvert dans PowerPoint ou LibreOffice Impress |
| Ce que le modèle écrit | `deck/deck.html` | `deck/slides.html` : la même écriture, sans lien vers des styles |
| Mise en page | `deck.js` et `slides.css`, dans le navigateur | `construire_pptx.py`, une fonction par composition |
| Débordements | mesurés par le navigateur | mesurés par le script, avec la police Marianne |
| Planche | Firefox ou Chromium | LibreOffice et Poppler |
| Graphiques et tableau | dessinés en HTML | graphiques et tableau natifs de PowerPoint, modifiables |
| Il faut | Python 3, un navigateur pour la planche | Python 3 et python-pptx, LibreOffice pour la planche |
| Skills | `orchestrateur-slides`, `histoire-slides`, `charte-dsfr` | `orchestrateur-slides-pptx`, `histoire-slides` (identique), `charte-dsfr-pptx` |

Les seize compositions, leurs emplacements, leurs limites et leurs exemples sont ceux de la version HTML : une carte des messages sert aux deux versions, et un deck HTML se convertit en retirant ses balises `link` et `script`. Les deux versions s'installent côte à côte : leurs skills portent des noms différents, sauf `histoire-slides`, identique dans les deux.

## Ce que contient ce dossier

| Élément | Rôle |
|---|---|
| [schema.html](schema.html) | la chaîne en un schéma : agents, objectifs, skills, lignes lues |
| [skills/orchestrateur-slides-pptx/](skills/orchestrateur-slides-pptx/) | le déroulé en sept étapes, les trois briefs de rôle (`references/role-*.md`), le contrôle de la carte |
| [skills/histoire-slides/](skills/histoire-slides/) | l'histoire d'un deck : fil rouge, un message par slide, carte des messages, critique |
| [skills/charte-dsfr-pptx/](skills/charte-dsfr-pptx/) | la source vide, seize compositions de slide, la construction du PowerPoint, la mesure des textes, la planche |
| [exemple/catalogue/](exemple/catalogue/) | le PowerPoint des seize compositions (`catalogue.pptx`), sa source et sa planche |
| [exemple/essai-petit-modele/](exemple/essai-petit-modele/) | ce qu'un petit modèle a produit avec la chaîne, sur un sujet et des chiffres inventés |
| [dist/](dist/) | un zip des trois skills par outil, à dézipper à la racine d'un projet |
| [outils/budget_contexte.py](outils/budget_contexte.py) | mesure ce que chaque agent lit, et échoue au-delà de 350 lignes de skills |
| [outils/construire_zips.py](outils/construire_zips.py) | reconstruit les zips de `dist/` après une modification des skills |
| [outils/generer_images.py](outils/generer_images.py) | refait les images du skill (icônes, Marianne, devise) depuis `outils/sources-images/` |

## La chaîne

| Étape | Qui | Produit |
|---|---|---|
| 1. Cadrage | orchestrateur, avec l'utilisateur | `brief.md` |
| 2. Histoire | planificateur | `carte.md`, la carte des messages |
| 3. Revue du fond | vérificateur | `revue-fond.md` |
| 4. Accord | orchestrateur, avec l'utilisateur | la carte validée |
| 5. Slides | travailleur | `deck/slides.html`, puis `deck/deck.pptx` construit par script |
| 6. Revue de la forme | vérificateur | `revue-forme.md` |
| 7. Livraison | orchestrateur | le PowerPoint et ses réserves |

Le cadrage pose jusqu'à vingt questions, par séries de cinq au plus ; l'utilisateur peut dire « stop » à tout moment, les réponses par défaut s'appliquent au reste. Rien ne change ici par rapport à la version HTML.

Le travailleur fait en boucle : écrire quatre slides dans `slides.html`, lancer `construire_pptx.py`, corriger ce qu'il signale. Le script contrôle d'abord la source (s'il y trouve une erreur, il ne construit rien), puis écrit le PowerPoint et mesure chaque texte dans sa zone. Le travailleur ne lit jamais le `.pptx`, un fichier binaire : il lit les lignes `ERREUR` du script, puis regarde la planche.

## Ce que chaque agent lit

Plafond : 350 lignes de fichiers de skills par agent. Mesure de `python3 outils/budget_contexte.py` :

| Agent | Fichiers de skills lus | Lignes | Marge |
|---|---|---:|---:|
| Orchestrateur | `orchestrateur-slides-pptx/SKILL.md` | 122 | 228 |
| Planificateur | `role-planificateur.md`, `histoire-slides/SKILL.md` | 152 | 198 |
| Vérificateur, sur le fond | `role-verificateur.md`, `histoire-slides/SKILL.md` | 179 | 171 |
| Travailleur | `role-travailleur.md`, `charte-dsfr-pptx/SKILL.md`, la source vide, la référence de son deck | 331 au plus | 19 |
| Vérificateur, sur la forme | `role-verificateur.md`, `charte-dsfr-pptx/SKILL.md` | 164 | 186 |

Comme en version HTML, le travailleur ne reçoit que les compositions de son deck (dix au plus) ; 331 est le pire cas. Les scripts de construction (64 000 caractères) ne sont lus par personne : les agents les lancent. Sans sous-agents, un seul agent tient tous les rôles et lit 661 lignes.

## Ce que contient le PowerPoint

- **Du texte modifiable** dans des zones de texte, en Marianne, aux couleurs du DSFR. Le titre de chaque slide est dans son champ titre : le plan, le mode présentateur et les lecteurs d'écran le trouvent.
- **Des graphiques natifs** pour `barres` et `courbe` : un clic droit, « Modifier les données », change les nombres. L'axe part de zéro, les étiquettes de valeur reprennent le texte de la source (« 19 jours »).
- **Un tableau natif** pour `tableau`.
- **Des formes et des connecteurs** pour `frise`, `flux` et `couloirs`, et les icônes en images.
- **Les notes d'orateur** de la source.
- **Un thème à la charte** : polices Marianne, couleurs du DSFR. Une slide ajoutée à la main en hérite.
- **L'accessibilité de base** : ordre de lecture (titre, bandeau, chaque carte entière, pied), formes de décor marquées décoratives, texte de remplacement des graphiques avec leurs données, langue française.
- **Aucune trace d'auteur** dans les propriétés du fichier.

Ce que le PowerPoint ne fait pas : il n'incorpore pas la police Marianne. Sur un poste où elle n'est pas installée, PowerPoint la remplace et les retours à la ligne changent. Les postes des administrations l'ont souvent, pas toujours : à vérifier avant une présentation.

## Installer et essayer

Un zip par outil, dans [dist/](dist/), à dézipper à la racine du projet. Le contenu est le même dans les quatre ; seul le dossier change.

| Outil | Zip | Dossier créé | Appeler l'orchestrateur |
|---|---|---|---|
| Claude Code | `orchestrateur-slides-pptx-0.4.0-claude-code.zip` | `.claude/skills/` | par une phrase, ou `/orchestrateur-slides-pptx` |
| OpenCode | `orchestrateur-slides-pptx-0.4.0-opencode.zip` | `.opencode/skills/` | par une phrase, ou `@orchestrateur-slides-pptx` |
| Codex | `orchestrateur-slides-pptx-0.4.0-codex.zip` | `.agents/skills/` | par une phrase, ou `$orchestrateur-slides-pptx` |
| DeepSeek Harness | `orchestrateur-slides-pptx-0.4.0-deepseek-harness.zip` | `.dsh/skills/` | par une phrase |

1. Installer python-pptx : `pip install python-pptx` (il apporte Pillow et lxml).
2. Dans le dossier du projet : `unzip chemin/vers/le.zip`.
3. Demander : « Lance l'orchestrateur de slides PowerPoint : je dois présenter … ».
4. Pour voir le rendu sans la chaîne : ouvrir [exemple/catalogue/catalogue.pptx](exemple/catalogue/catalogue.pptx).

À savoir :

- **La planche demande LibreOffice et Poppler** (`soffice`, `pdftoppm`). Sans eux, le rendu est déclaré « non contrôlé » et la personne ouvre le PowerPoint elle-même ; la mesure des débordements, elle, tourne sans eux.
- **Les deux versions dans un même projet** : possible, les skills ont des noms différents. Un seul zip par version, pour la même raison qu'en version HTML (OpenCode et DeepSeek Harness lisent plusieurs dossiers).
- **Après une modification des skills**, `python3 outils/construire_zips.py` refait les quatre zips.

## Ce qui est vérifié, ce qui ne l'est pas

Vérifié le 26 novembre 2026 :

- **le plafond** : `outils/budget_contexte.py` rend « 0 dépassement(s) » ;
- **les scripts** : 44 tests pour la charte (`python3 -m unittest test_charte`, depuis `skills/charte-dsfr-pptx/scripts/`) et 11 pour le contrôle de la carte, tous passants ;
- **le calibrage** : un deck dont chaque emplacement est rempli à sa limite, et un deck réduit au minimum d'éléments, se construisent sans débordement mesuré ; leurs planches ont été regardées, comme celle du catalogue ;
- **la mesure** : sur un titre de 64 px, la largeur mesurée et la largeur rendue par LibreOffice diffèrent d'environ 1 % ;
- **le fichier** : les PowerPoint du catalogue, du deck aux limites, du deck au minimum et de l'essai passent le validateur OOXML du skill pptx d'Anthropic (schéma, relations, types de contenu, graphiques) ;
- **la compatibilité avec la version HTML** : la source écrite par Haiku lors de l'essai de la version 0.3.0, une fois retirées ses balises `link` et `script`, se construit à 0 erreur ;
- **le travailleur joué par un petit modèle** (Claude Haiku, sous-agent lancé par le seul message de cinq lignes, sur la carte de l'essai de la version HTML) : PowerPoint de 9 slides construit à « 0 erreur(s) », planche regardée par le sous-agent puis à la relecture, aucun débordement. Il a raccourci un nom de couloir trop long (« Service comptable » devenu « Comptabilité »), passé en notes deux éléments qui ne tenaient pas, remplacé un texte d'exemple resté en place, et l'a signalé. Le résultat est dans [exemple/essai-petit-modele/](exemple/essai-petit-modele/), tel qu'il l'a écrit, reconstruit avec le script final ;
- **le zip** pour Claude Code, dézippé dans un projet neuf : référence affichée, catalogue construit et rendu, carte contrôlée, 44 tests passants ;
- **la planche sur un poste sans Marianne** (dossiers de polices de l'utilisateur masqués) : LibreOffice emploie la Marianne du skill.

Non vérifié :

- **aucune ouverture dans PowerPoint.** Le rendu regardé est celui de LibreOffice 24.2. PowerPoint emploie les mêmes chasses de police, mais l'aspect des graphiques et des interlignes peut différer : c'est le premier essai à mener, sous Windows et sous macOS ;
- **la chaîne entière n'a pas été jouée** : seul le travailleur l'a été. L'orchestrateur, le planificateur et le vérificateur sont inchangés par rapport à la version HTML, à leurs chemins près, mais le vérificateur sur la forme n'a pas été essayé avec la construction et la planche du PowerPoint ;
- **aucun essai avec les modèles visés** (256 000 tokens de contexte, faibles sur les visuels) ;
- **évaluation par cas non menée**, comme en version HTML ;
- **les zips** n'ont été essayés que dans Claude Code.

## À savoir avant de diffuser

- **`histoire-slides` reprend la méthode d'un skill tiers**, `slide-crafting` (licences MIT et CC-BY-4.0) ; `skills/histoire-slides/meta/origine.md` le cite. Son auteur n'y est pas nommé : ajouter son nom avec son accord.
- **La charte de l'État est réservée à l'État.** Le dépôt officiel du DSFR indique « Utilisation interdite en dehors des sites Internet de l'État ».
- **La police Marianne** est livrée dans le skill (TTF, normal et gras) pour la mesure et la planche, comme la version HTML livrait ses polices en WOFF2. LibreOffice ne lit pas le WOFF2 : en TTF, la planche emploie Marianne même sur un poste où elle n'est pas installée.

## Points à valider

1. **Une source HTML pour un livrable PowerPoint.** Le modèle écrit la même source qu'en version HTML, ce qui garde les seize compositions, les limites, les contrôles et l'essai du petit modèle. L'autre voie, un format propre au PowerPoint (YAML ou Markdown), obligerait à tout refaire sans gain démontré pour le modèle.
2. **Graphiques natifs plutôt que dessinés.** Ils se modifient dans PowerPoint, au prix d'un rendu que le script ne règle pas au pixel (largeur de la colonne des libellés, position des étiquettes).
3. **La police non incorporée.** L'incorporer demanderait de convertir Marianne au format de PowerPoint, que python-pptx ne sait pas écrire ; ce n'est pas tenté.
4. **Une retouche à la main est perdue** à la construction suivante. C'est voulu (la source fait foi), mais une personne qui retouche le PowerPoint doit le savoir.
