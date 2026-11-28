# Vocabulaire

Application **GNOME** (GTK 4 / libadwaita, Python) pour faire réviser le
vocabulaire **anglais ↔ français** aux enfants : un mot s'affiche, l'enfant
écrit sa traduction, l'application corrige tout de suite.

Elle est distribuée au format **Flatpak** et fonctionne telle quelle sur
**Fedora Silverblue**.

| Choix de la liste | Interrogation | Score final | Espace parents |
|---|---|---|---|
| ![Accueil](data/screenshots/home.png) | ![Interrogation](data/screenshots/quiz.png) | ![Résultat](data/screenshots/results.png) | ![Modification d'une liste](data/screenshots/editor.png) |

## Fonctionnalités

**Pour l'enfant**

- Choix d'une liste de mots et du sens : anglais → français,
  français → anglais, ou les deux au hasard.
- Réponse au clavier, correction immédiate (« Bravo », « Presque ! Attention
  aux accents », ou la bonne réponse), barre de progression et score.
- Bouton « Je ne sais pas » pour voir la réponse.
- À la fin, **score affiché en grand** (par exemple « 6 / 8 », 75 % de
  bonnes réponses), liste des mots à revoir et meilleur score retenu pour
  chaque liste.
- Puis, au choix : **revoir seulement les erreurs**, ou lancer une
  **nouvelle série dans le désordre** : toute la liste est remélangée, et
  l'ordre est toujours différent de celui de la série précédente. La touche
  Entrée lance directement la suite.

**Pour les parents** (bouton cadenas, protégé par mot de passe)

- Créer, renommer et supprimer des listes.
- Ajouter, modifier et supprimer des mots un par un (avec « Annuler »).
- **Ajouter des mots en bloc** : coller une liste ou ouvrir un fichier texte
  ou CSV (Excel, LibreOffice Calc).
- Exporter une liste en CSV.
- Régler la correction :
  - **accents obligatoires** ou non (sinon « elephant » est accepté pour
    « éléphant », avec un avertissement) ;
  - **articles facultatifs** : « chat » est accepté pour « le chat » et
    « eat » pour « to eat » (mais « la chat » est refusé).
- Changer le mot de passe.

Majuscules, espaces en trop, ponctuation finale et apostrophes typographiques
(’) ne comptent jamais comme des fautes.

## Format des listes de mots

Un mot par ligne : le mot anglais, un séparateur, le mot français.

```text
anglais;français
the cat;le chat
dog = chien
bird, oiseau
car / automobile;la voiture
```

- Séparateurs reconnus : `;`, tabulation, `,`, `=`, `:`, ` - `.
- Une première ligne d'en-tête `anglais;français` (ou `français;anglais`,
  `english;french`…) est reconnue et fixe l'ordre des colonnes ; sinon,
  l'ordre se choisit dans la fenêtre d'import.
- Plusieurs traductions acceptées : séparez-les par `/`.
- Les lignes vides et celles qui commencent par `#` sont ignorées.
- Les fichiers CSV enregistrés par Excel (Windows-1252) sont acceptés.

## Installation sur Fedora Silverblue

Sur Silverblue, on construit le Flatpak sans rien installer sur le système
grâce à `org.flatpak.Builder` :

```sh
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user flathub org.gnome.Sdk//49 org.gnome.Platform//49 org.flatpak.Builder

git clone https://github.com/blegalludec/Test.git
cd Test/vocabulaire
flatpak run org.flatpak.Builder --user --install --force-clean build-dir \
  build-aux/flatpak/io.github.blegalludec.Vocabulaire.yml

flatpak run io.github.blegalludec.Vocabulaire
```

L'application apparaît ensuite dans la vue d'ensemble de GNOME.

### Fichier `.flatpak` pour d'autres ordinateurs

```sh
flatpak run org.flatpak.Builder --repo=repo --force-clean build-dir \
  build-aux/flatpak/io.github.blegalludec.Vocabulaire.yml
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
  repo vocabulaire.flatpak io.github.blegalludec.Vocabulaire
```

Sur l'autre poste : `flatpak install --user vocabulaire.flatpak`.

L'intégration continue GitHub construit aussi ce fichier à chaque
modification (artefact `vocabulaire.flatpak` de l'action « Vocabulaire »).

## Données et confidentialité

Le Flatpak n'a **aucun accès** au réseau ni aux fichiers personnels : les
fichiers à importer ou exporter passent par la fenêtre de sélection du
système (portail).

| Contenu | Emplacement |
|---|---|
| Listes de mots et meilleurs scores | `~/.var/app/io.github.blegalludec.Vocabulaire/data/vocabulaire/lists.json` |
| Réglages et mot de passe (haché, PBKDF2) | `~/.var/app/io.github.blegalludec.Vocabulaire/config/vocabulaire/config.json` |

Le mot de passe empêche un enfant de modifier les listes depuis
l'application. Ce n'est pas une protection contre quelqu'un qui a accès aux
fichiers de la session.

**Mot de passe oublié ?** Supprimez le fichier de réglages : les listes sont
conservées, et l'application demandera de créer un nouveau mot de passe.

```sh
rm ~/.var/app/io.github.blegalludec.Vocabulaire/config/vocabulaire/config.json
```

## Développement

Sans Flatpak (Fedora : `python3-gobject gtk4 libadwaita` ; Debian/Ubuntu :
`python3-gi gir1.2-gtk-4.0 gir1.2-adw-1`) :

```sh
cd vocabulaire
python3 bin/vocabulaire
```

Tests :

```sh
python3 -m unittest discover -s tests -v
# test de l'interface + captures d'écran (Xvfb, xwd et ImageMagick requis)
GTK_A11Y=none xvfb-run -a -s "-screen 0 1280x1024x24" dbus-run-session -- \
  python3 build-aux/screenshots.py data/screenshots
```

| Fichier | Rôle |
|---|---|
| `src/vocabulaire/quiz.py` | Correction des réponses (accents, articles, variantes) et déroulement |
| `src/vocabulaire/importer.py` | Lecture des listes collées ou importées, export CSV |
| `src/vocabulaire/storage.py` | Enregistrement des listes, réglages, mot de passe |
| `src/vocabulaire/window.py` | Interface : accueil, interrogation, résultats, espace parents |
| `src/vocabulaire/main.py` | Application GTK |
| `build-aux/flatpak/` | Manifeste Flatpak |
| `build-aux/screenshots.py` | Test de l'interface et captures d'écran |

## Licence

GPL-3.0-or-later.
