# Lancer une vidéo, pas à pas

On répète toujours la même boucle :

1. Lancer `python3 code/main.py`. Il ne lance aucun calcul : il affiche la suite.
2. Lire la ligne sous le nom de la vidéo.
3. Faire ce qu'elle dit.
4. Recommencer.

| Étape | Qui travaille | Résultat |
|---|---|---|
| 1. Chercher les animaux | le GPU | un PDF des pistes |
| 2. Choisir les pistes | vous | une case remplie |
| 3. Suivre les animaux choisis | le GPU | une vidéo de tracking |
| 4. Vérifier le tracking | vous | une case remplie |
| 5. Valider | une commande | la vidéo validée |
| 6. Choisir les meilleures images | le serveur | le top 10 % de chaque piste |
| 7. Comparer | le serveur | les paires d'animaux qui se ressemblent |

Les exemples prennent la vidéo `DJI_0042`, filmée le 20260508, et les pistes 1 et 3. Dans les affichages, `…` remplace un texte trop long.

## Avant de commencer

Ouvrir un terminal dans JupyterLab : bouton **+**, puis **Terminal**. Taper les commandes une par une.

Aller dans le dossier de travail :
```bash
cd /marbec-data/megafauna-deep/indonesia/photo_id
```
Prendre la dernière version du code :
```bash
git -C code pull --ff-only
```

### Trouver la vidéo

Choisir le site : `Sangihe-island-monitoring` ou `Um-island-monitoring`.
```bash
SITE=Sangihe-island-monitoring
```
Lister les noms de toutes les vidéos du site :
```bash
find /marbec-data/megafauna-deep/indonesia/Data/MAN/$SITE/Scientific -type f -name "*.MP4" -exec basename {} \;
```
Donner le nom de la vidéo, sans `.MP4` :
```bash
NOM=DJI_0042
```
Récupérer son chemin :
```bash
VIDEO=$(find /marbec-data/megafauna-deep/indonesia/Data/MAN/$SITE/Scientific -type f -name "$NOM.MP4")
echo $VIDEO
```
Le chemin doit contenir `Scientific/AAAAMMJJ`. Cette date sert de début au nom du dossier de résultats. Si `echo` affiche plusieurs lignes, le nom existe dans plusieurs vols : garder la bonne ligne.

On lit les vidéos de Laura, on n'y écrit rien.

À retaper dans chaque nouveau terminal : `SITE`, `NOM` et `VIDEO`. Sans eux, les commandes `tail` ne trouvent rien.

### Remplir le tableau des vidéos

Sur une installation neuve seulement, créer les deux tableaux. S'ils existent déjà, ces commandes ne changent rien :
```bash
mkdir -p resultats
[ -f resultats/videos_a_traiter.csv ] || echo video,chemin,pistes,verdict > resultats/videos_a_traiter.csv
[ -f resultats/identites_pistes.csv ] || echo video,piste,animal,vol,source > resultats/identites_pistes.csv
```
Ajouter la vidéo au tableau. Relancer la commande ne crée pas de doublon :
```bash
grep -qF "$NOM,$VIDEO," resultats/videos_a_traiter.csv || echo "$NOM,$VIDEO,," >> resultats/videos_a_traiter.csv
```
`main.py` affiche toutes les vidéos du tableau. Celles marquées `VALIDÉE` sont déjà faites.

## 1. Chercher les animaux

```bash
python3 code/main.py
```
On lit :
```
DJI_0042
  COMMANDE : sbatch --job-name=flair1_20260508_DJI_0042 --partition=gpu … 00:00:00 00:10:00 60 700'
```
Copier toute la ligne, de `sbatch` jusqu'à la dernière apostrophe. La coller dans le terminal, puis Entrée. On lit `Submitted batch job 12345`.

Voir si le calcul a démarré. `PD` veut dire qu'il attend un GPU, `R` qu'il tourne :
```bash
squeue -u $USER
```
Suivre son journal jusqu'à `=== FIN NORMALE`, puis `Ctrl+C`. Cela arrête l'affichage, pas le calcul :
```bash
tail -f resultats/*/*_$NOM/*_1_flair_output/*_etape1_*.log
```
Si `tail` répond `No such file`, le calcul n'a pas encore démarré.

## 2. Choisir les pistes (vous)

```bash
python3 code/main.py
```
On lit `OPÉRATEUR : 1. ouvrir le PDF des pistes : …/20260508_DJI_0042_all_masks.pdf`.

1. Ouvrir le PDF. Dans l'explorateur de gauche : `photo_id` → `resultats` → le site → `date_vidéo` → `…_1_flair_output`. Double-clic sur le PDF.
2. Noter les numéros des pistes qui sont des dugongs.
3. Ouvrir le tableau : clic droit sur `resultats/videos_a_traiter.csv` → *Open With* → *Editor*. Pas en affichage tableau : une colonne ajoutée par erreur arrête `main.py`.
4. Remplir la 3e case de la ligne de la vidéo, puis `Cmd+S` (ou `Ctrl+S`).

```
avant   DJI_0042,/chemin/DJI_0042.MP4,,
après   DJI_0042,/chemin/DJI_0042.MP4,1 3,
```
Séparer les numéros par un espace, jamais par une virgule. Si aucune piste n'est bonne, écrire `aucun` et aller à [Cliquer l'animal](#cliquer-lanimal).

## 3. Suivre les animaux choisis

```bash
python3 code/main.py
```
On lit `COMMANDE : sbatch --job-name=flair2_20260508_DJI_0042 … garder 1,3'`. Copier la ligne depuis `sbatch`, la coller, Entrée.

Suivre le journal jusqu'à `=== FIN NORMALE`, puis `Ctrl+C` :
```bash
tail -f resultats/*/*_$NOM/*_1_flair_output/*_etape2_*.log
```

## 4. Vérifier le tracking (vous)

Dans l'explorateur de gauche, ouvrir le dossier `photo_id`. Cliquer sur **+**, puis *Notebook*, puis **Python 3 (ipykernel)**. Coller ceci dans la cellule, avec le nom de la vidéo, puis `Maj+Entrée` :
```python
import sys; sys.path.insert(0, "code/outils")
from visionner_videos import grille
grille(["DJI_0042"])
```
Regarder toute la vidéo. Le masque coloré reste-t-il sur le bon animal ?

Si le dossier de travail a été changé avec `PHOTOID_RACINE`, le carnet ne reçoit pas cette variable. Il peut alors montrer une vidéo de l'ancien dossier. Dans ce cas, ouvrir le fichier que `main.py` indique (clic droit → *Download*).

```bash
python3 code/main.py
```
On lit deux lignes :
```
par, si le tracking est bon :
   DJI_0042,…,1 3,valide 20261208_110000
ou, sinon, avec les images où recliquer l'animal (numéros ou m:ss) :
   DJI_0042,…,1 3,annoter 990 1:39 20261208_110000
```
Recopier une des deux lignes dans le tableau, puis enregistrer. Le dernier nombre est le repère de la vidéo regardée : le garder tel qu'il est affiché. Avec `annoter`, remplacer `990 1:39` par les moments où le tracking se trompe, par exemple `0:12 1:05`.

## 5. Valider

```bash
python3 code/main.py
```
On lit `COMMANDE : bash code/etapes/1_flair/lancer_segmentation_etape2.sh 20260508_DJI_0042 valider`.

Copier depuis `bash`, coller, Entrée. Cette commande efface les images extraites de la vidéo. La vidéo d'origine n'est pas touchée.

Après un `annoter`, la commande finit par `annoter 0:12 1:05`. La lancer de la même façon, puis aller à [Cliquer l'animal](#cliquer-lanimal).

## 6. Choisir les meilleures images

```bash
python3 code/main.py
```
Tout en bas, on lit `SCORE :` puis une ligne `sbatch --job-name=chaine_score …`. La copier, la coller, Entrée. Puis suivre le journal :
```bash
tail -f resultats/*/*_$NOM/*_2_frame_selection/*_chaine.log
```
Attendre `=== FIN NORMALE`, puis `Ctrl+C`.

## 7. Comparer

```bash
python3 code/main.py
```
Tout en bas, on lit `SIFT :` puis une ligne qui contient `divers/sift_<date>_<heure>`. La copier, la coller, Entrée. Elle compare les vidéos du tableau, et seulement elles.

Suivre le journal. Remplacer le nom du dossier par celui de la ligne copiée :
```bash
tail -f divers/sift_<date>_<heure>/sift.log
```
Les résultats sont dans ce dossier :
- `planches_inter/` : les images des meilleures paires, avec leurs points communs ;
- `top5_interpistes/` : le tableau.

## Cliquer l'animal

À faire seulement après `aucun` (étape 2) ou `annoter` (étape 4).

1. Après `aucun` seulement : `python3 code/main.py` affiche un `sbatch` qui finit par `aucun`. Le lancer, puis attendre `=== FIN (carnet prêt)` et faire `Ctrl+C` :
   ```bash
   tail -f resultats/*/*_$NOM/*_1_flair_output/*_etape2_*.log
   ```
   Après `annoter`, le carnet est déjà prêt : passer au point 2.
2. Lancer `python3 code/main.py`. Il donne le chemin du carnet `20260508_DJI_0042_annotation.ipynb`. L'ouvrir.
3. Exécuter la 1re cellule (`Maj+Entrée`).
4. Choisir l'image. Choisir l'animal dans « Je clique sur » (`ind_1`, `ind_2`…). Cliquer sur son corps. Le même `ind_` désigne le même animal sur toutes les images. Le bouton « + individu » en ajoute un. Le bouton « annuler » retire le dernier point.
5. Exécuter la 2e cellule. Elle enregistre. Sans elle, rien n'est gardé.
6. Lancer `python3 code/main.py`, puis le `sbatch` qui finit par `points …`. Reprendre ensuite à l'étape 4.

## Ce que veut dire l'affichage

| Mot | Quoi faire |
|---|---|
| `COMMANDE` | copier la ligne et la lancer |
| `OPÉRATEUR` | c'est à vous : suivre les consignes numérotées |
| `ATTENTE` | un calcul tourne ; revenir plus tard (`squeue -u $USER`) |
| `PROBLÈME` | lire le journal indiqué |
| `VALIDÉE` | cette partie est faite |

Pour comprendre ce que fait chaque étape : [le README](../README.md#utiliser).
