"""
Open and select videos to process

# -- A améliorer --
# on veut lancer une vidéo à la fois et non pas créer touts les dossiers à la fois
"""

import csv
import os
import re
import sys
# from pathlib import Path
# si VIDEOS_TO_PROCESS est définies comme var. d'env. dans le terminal
# VIDEOS_TO_PROCESS  = Path(os.environ["VIDEOS_TO_PROCESS"]) 


ROOT = "/marbec-data/megafauna-deep/indonesia"
DATA = os.path.join(ROOT, "Data/MAN") # A renommer en DATA un de ces jours
OUTPUT = os.path.join(ROOT, "photoID")

# Etape 1 remplir manuellement le fichier avec les vidéos qu'on veut traiter
#VIDEOS_TO_PROCESS = os.path.join("/marbec-data/megafauna-deep/cmonchy/photo_id", "videos_to_process.csv")
VIDEOS_TO_PROCESS = os.path.join("/marbec-data/megafauna-deep/indonesia/photoID", "videos_to_process.csv")


ATTRIBUTES = ["video", "path", "pistes", "verdict"]
DATE_VOL = re.compile(r"/Scientific/(\d{8})/")


# Extract video metadata : site and date
def video_metadata(video_path):
    """Extract video metadata from its path: site and date

    Args:
        video_path (str): DATA/<site>-island-monitoring/Scientific/<date>/area/pilot/<vol>/<video>.MP4 ;

    Returns:
        tuple[str, str]: (site: « sangihe » or « um », date: AAAAMMJJ) ; 
        STOP if video is different from name video in path
        STOP if the path has no folder Scientific/AAAAMMJJ.
    """
    # check video and path consistency
    if video != os.path.splitext(os.path.basename(video_path))[0]:
        sys.exit(f"STOP : le champ video « {video} » ne correspond pas au nom du fichier dans le chemin : {video_path}")
        
    for path in (os.path.realpath(video_path), video_path):
        #chemin = chemin.replace("\\", "/")
        date = DATE_VOL.search(path)
        if date:
            return ("UM" if "um-island" in path.lower() else "SANGIHE"), date.group(1)
    sys.exit(f"STOP : pas de dossier Scientific/AAAAMMJJ dans : {video_path}")
    

    
# Ouverture et lecture du CSV (la première ligne contient les noms de colonnes)
with open(VIDEOS_TO_PROCESS, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
 
    # Parcours chaque ligne du tableau
    for row in reader:
        video = row["video"].strip()
 
        # Skip empty rows
        if not video:
            continue
        # Site and date come from the video path   
        site, date = video_metadata(row["path"].strip())
        # Create the folder OUTPUT/<site>/<date>_<video>
        folder = os.path.join(OUTPUT, site, f"{date}_{video}")
        
        if os.path.exists(folder):
            sys.exit(f"STOP : la video a déjà été traitée : {folder}")
 
        # Création du dossier OUTPUT/<site>/<date>_<nom de la vidéo>
        os.makedirs(folder, exist_ok=True)
        print(f"Dossier créé : {folder}")