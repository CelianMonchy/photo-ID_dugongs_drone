"""Rôle   : le seul endroit qui connaît l'arborescence des données.
Entrée : le nom d'une vidéo (et son chemin si elle est nouvelle).
Sortie : le dossier d'une étape pour cette vidéo.
Usage  : importé par les programmes ; python chemins.py <flair|selection|sift|matching|images|id> <nom> [vidéo]
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

# DEPOT = le dossier de ce dépôt. RACINE = le dossier de travail « photo_id » : résultats, journaux, environnements Python.
# Le dépôt est copié dans photo_id, ou cloné dans photo_id sous le nom code/ : dans les deux cas RACINE se trouve seul.
# Pour travailler ailleurs : variable d'environnement PHOTOID_RACINE.
DEPOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RACINE = os.environ.get("PHOTOID_RACINE") or (os.path.dirname(DEPOT) if os.path.basename(DEPOT) == "code" else DEPOT)
CODE_REL = os.path.relpath(DEPOT, RACINE)      # « . » ou « code » : où est le dépôt, vu de RACINE
if CODE_REL.startswith(".."):                  # dépôt hors de RACINE : on écrit son chemin complet
    CODE_REL = DEPOT
CHECKPOINTS = os.path.join(RACINE, "checkpoints")       # poids de SAM 2
# Vidéos et classeurs de Laura : à côté de photo_id, dans ../Data/MAN. On les lit, on n'y écrit jamais.
# Variable d'environnement PHOTOID_DONNEES pour un autre emplacement.
DONNEES = os.environ.get("PHOTOID_DONNEES") or os.path.normpath(os.path.join(RACINE, "..", "Data", "MAN"))
# Noms des dossiers : les fonctions les joignent à RACINE au moment de l'appel
RESULTATS_REL = "resultats"                         # résultats : <site>/<date>_<vidéo>/<date>_<vidéo>_<numéro>_<étape>
# ce qui n'appartient à aucune vidéo (matching entre toutes les vidéos, journaux SLURM)
DIVERS_REL = "divers"
# rempli par l'opérateur, lu par main.py : video,chemin,pistes,verdict
VIDEOS_REL = os.path.join(RESULTATS_REL, "videos_a_traiter.csv")
# identités déjà connues (video,piste,animal,vol,source), pour SIFT et matching
IDENTITES_REL = os.path.join(RESULTATS_REL, "identites_pistes.csv")
RESULTATS = os.path.join(RACINE, RESULTATS_REL)
# classeurs des vols (annotation manuelle)
CLASSEURS = {"sangihe": os.path.join(DONNEES, "Sangihe-island_MAN_flights.xlsx"),
             "um": os.path.join(DONNEES, "Um-island-MAN_flights.xlsx")}
RECAP = os.path.join(RESULTATS, "recap_videos.csv")   # une ligne par vidéo passée dans FLAIR
# nom court -> dossier de l'étape, dans le dossier de la vidéo
ETAPES = {"flair": "1_flair_output", "selection": "2_frame_selection", "sift": "3_sift_output",
          "matching": "4_matching_output"}


DATE_VOL = re.compile(r"/Scientific/(\d{8})/")     # dossier du vol chez Laura : .../Scientific/AAAAMMJJ/...
IDENTIFIANT = re.compile(r"^\d{8}_")               # une vidéo = <date>_<nom sans suffixe de vol> ; ce préfixe est devant TOUS les noms


def depuis_video(video):
    """Lit le site et la date du vol dans le chemin d'une vidéo de Laura. Ces dossiers ne sont jamais modifiés.

    Args:
        video (str): le chemin de la vidéo, ex. .../Sangihe-island-monitoring/Scientific/20251105/Bukide/Dika/<vol>/<vidéo>.MP4.
        Un raccourci est suivi jusqu'au vrai chemin.

    Returns:
        tuple[str, str]: (site, date). Le site est « sangihe » ou « um ». La date est AAAAMMJJ.
        Le programme s'arrête si le chemin n'a pas de dossier Scientific/AAAAMMJJ.
    """
    for chemin in (os.path.realpath(video), video):
        chemin = chemin.replace("\\", "/")
        date = DATE_VOL.search(chemin)
        if date:
            return ("um" if "um-island" in chemin.lower() else "sangihe"), date.group(1)
    sys.exit(f"STOP : pas de dossier Scientific/AAAAMMJJ dans le chemin de la vidéo : {video}")


def mission(video):
    """Lit le nom du vol (dossier MAN_...) dans le chemin d'une vidéo. Ce nom sert au classeur de Laura.

    Args:
        video (str): le chemin de la vidéo.

    Returns:
        str: le nom du vol. À Um, la vidéo est dans un sous-dossier du vol : on prend le dernier dossier MAN_.
    """
    morceaux = video.replace("\\", "/").split("/")
    vols = [m for m in morceaux[:-1] if m.startswith("MAN_")]
    return vols[-1] if vols else os.path.basename(os.path.dirname(video))


def dossiers_flair(nom="*"):
    """Liste les dossiers 1_flair_output déjà rangés.

    Args:
        nom (str): la vidéo cherchée. C'est un nom exact (DJI_0356), un identifiant exact (20260327_DJI_0356) ou "*" pour toutes.
        L'identifiant est obligatoire si deux vidéos de dates différentes ont le même nom.

    Returns:
        list[str]: les chemins <racine>/resultats/<site>/<date>_<nom>/<date>_<nom>_1_flair_output, triés.
    """
    ident = nom if IDENTIFIANT.match(nom) else "????????_" + nom
    return sorted(glob.glob(os.path.join(glob.escape(RACINE), RESULTATS_REL, "*", ident, ident + "_" + ETAPES["flair"])))


def trouver(nom):
    """Retrouve une vidéo déjà rangée, grâce à son dossier 1_flair_output.

    Args:
        nom (str): le nom de la vidéo, ou son identifiant <date>_<nom>.

    Returns:
        tuple[str, str]: (site, identifiant <date>_<nom>). Le programme s'arrête s'il n'y a pas exactement un dossier.
    """
    trouves = dossiers_flair(nom)
    if len(trouves) != 1:
        sys.exit(f"STOP : {len(trouves)} dossier(s) {ETAPES['flair']} pour « {nom} » sous "
                 f"{os.path.join(RACINE, RESULTATS_REL)}/*/ ; "
                 "donner le chemin de la vidéo pour une nouvelle vidéo, ou l'identifiant <date>_<nom> si deux dates ont le même nom.")
    morceaux = trouves[0].split(os.sep)
    return morceaux[-3], morceaux[-2]          # .../<site>/<date>_<nom>/<date>_<nom>_1_flair_output


def dossier_video(nom, video=None):
    """Donne le dossier d'une vidéo : resultats/<site>/<date>_<nom>/.

    Args:
        nom (str): le nom de la vidéo.
        video (str | None): le chemin de la vidéo. Il faut le donner pour une nouvelle vidéo.

    Returns:
        str: le chemin du dossier.
    """
    if video:
        site, date = depuis_video(video)
        return os.path.join(RACINE, RESULTATS_REL, site, f"{date}_{nom}")
    site, ident = trouver(nom)
    return os.path.join(RACINE, RESULTATS_REL, site, ident)


def identifiant(nom, video=None):
    """Donne l'identifiant d'une vidéo, <date>_<nom>. Il commence tous les noms de dossiers et de fichiers de la vidéo.

    Args:
        nom (str): le nom de la vidéo, ou déjà son identifiant.
        video (str | None): le chemin de la vidéo. Il faut le donner pour une nouvelle vidéo.

    Returns:
        str: l'identifiant, ex. 20260327_DJI_0356.
    """
    return os.path.basename(dossier_video(nom, video))


def fichier(dossier, suffixe):
    """Donne le chemin d'un fichier ou d'un sous-dossier de vidéo : <dossier>/<date>_<nom>_<suffixe>.

    Args:
        dossier (str): le dossier qui le contient, sous resultats/<site>/<date>_<nom>/.
        suffixe (str): le nom sans l'identifiant, ex. recap.csv ou masques_gardes.

    Returns:
        str: le chemin. Hors d'un dossier de vidéo, le suffixe reste tel quel.
    """
    morceaux = os.path.abspath(dossier).split(os.sep)
    ident = ""
    if RESULTATS_REL in morceaux:          # resultats / <site> / <date>_<nom>
        i = morceaux.index(RESULTATS_REL) + 2
        if i < len(morceaux) and IDENTIFIANT.match(morceaux[i]):
            ident = morceaux[i]
    return os.path.join(dossier, f"{ident}_{suffixe}" if ident else suffixe)


def dossier(etape, nom, video=None):
    """Donne le dossier d'une étape pour une vidéo.

    Args:
        etape (str): flair, selection, sift ou matching. Une autre valeur arrête le programme.
        nom (str): le nom de la vidéo.
        video (str | None): comme pour dossier_video.

    Returns:
        str: le chemin du dossier.
    """
    if etape not in ETAPES:
        sys.exit(f"STOP : étape « {etape} » inconnue (attendu : {', '.join(ETAPES)}).")
    d = dossier_video(nom, video)
    return os.path.join(d, f"{os.path.basename(d)}_{ETAPES[etape]}")


def flair(nom, video=None):
    """Donne le dossier 1_flair_output : images extraites, masques, vidéo de tracking, récapitulatif.

    Args:
        nom (str): le nom de la vidéo.
        video (str | None): comme pour dossier_video.

    Returns:
        str: le chemin du dossier.
    """
    return dossier("flair", nom, video)


def images_1920(nom, video=None):
    """Donne le dossier des images extraites par ffmpeg, larges de 1920 px.

    Args:
        nom (str): le nom de la vidéo.
        video (str | None): comme pour dossier_video.

    Returns:
        str: le chemin du dossier.
    """
    return fichier(flair(nom, video), "images_1920")


def video_d_origine(nom):
    """Retrouve la vidéo d'origine (chez Laura) d'une vidéo passée dans FLAIR.

    Args:
        nom (str): le nom de la vidéo.

    Returns:
        str: le chemin écrit par FLAIR dans <date>_<nom>_temps.json. "" si ce fichier manque ou ne donne pas la vidéo.
        Ce chemin peut ne pas exister : à l'appelant de le vérifier.
    """
    temps = fichier(flair(nom), "temps.json")
    if not os.path.exists(temps):
        return ""
    with open(temps, encoding="utf-8") as f:
        return json.load(f).get("video", "")


def _test():
    """Vérifie les fonctions sur un faux dossier de résultats.
    Le test contrôle : la date lue chez Laura, la vidéo retrouvée par son nom, les deux dispositions du dépôt,
    et l'arrêt du programme si le nom est absent ou l'étape inconnue.

    Returns:
        None. Le programme s'arrête si un contrôle échoue.
    """
    global RACINE
    ancienne = RACINE
    ailleurs = subprocess.run([sys.executable, "-B", "-c", "import chemins; print(chemins.RESULTATS, chemins.DONNEES)"], text=True, capture_output=True,
                              cwd=os.path.dirname(os.path.abspath(__file__)), env=dict(os.environ, PHOTOID_RACINE="/x/indonesia/photo_id")).stdout.split()
    assert ailleurs == ["/x/indonesia/photo_id/resultats", "/x/indonesia/Data/MAN"], ailleurs     # PHOTOID_RACINE déplace tout
    # le dépôt copié dans photo_id, ou cloné dans photo_id sous le nom code/ : RACINE se trouve seul
    sans_variable = {k: v for k, v in os.environ.items() if k not in ("PHOTOID_RACINE", "PHOTOID_DONNEES")}
    with tempfile.TemporaryDirectory() as t:
        for depot, racine, code in (("photo_id", "photo_id", "."), (os.path.join("photo_id", "code"), "photo_id", "code")):
            os.makedirs(os.path.join(t, depot, "config"))
            shutil.copy(os.path.abspath(__file__), os.path.join(t, depot, "config", "chemins.py"))
            lu = subprocess.run([sys.executable, "-B", "-c", "import chemins; print(chemins.RACINE, chemins.CODE_REL, chemins.DONNEES)"],
                                text=True, capture_output=True, env=sans_variable, cwd=os.path.join(t, depot, "config")).stdout.split()
            base = os.path.realpath(t)
            assert lu == [os.path.join(base, racine), code, os.path.join(base, "Data", "MAN")], (depot, lu)
    chez_laura = "/x/Sangihe-island-monitoring/Scientific/20251105/Bukide/Dika/MAN_X_M1/V1.MP4"
    assert depuis_video(chez_laura) == ("sangihe", "20251105") and mission(chez_laura) == "MAN_X_M1"
    assert depuis_video("/x/Um-island-monitoring/Scientific/20260101/Um/MAN_UM_M2/V1.MP4") == ("um", "20260101")
    with tempfile.TemporaryDirectory() as r:
        RACINE = r
        v1 = os.path.join(r, "resultats", "sangihe", "20251105_V1")
        os.makedirs(os.path.join(v1, "20251105_V1_1_flair_output"))
        os.makedirs(os.path.join(r, "resultats", "sangihe", "20260214_V3", "20260214_V3_1_flair_output"))
        os.makedirs(os.path.join(r, "resultats", "sangihe", "20260509_V3", "20260509_V3_1_flair_output"))    # même nom, autre date
        assert trouver("V1") == ("sangihe", "20251105_V1") and trouver("20260509_V3") == ("sangihe", "20260509_V3")
        assert dossier("sift", "V1") == os.path.join(v1, "20251105_V1_3_sift_output")
        assert dossier("sift", "V2", chez_laura) == os.path.join(r, "resultats", "sangihe", "20251105_V2", "20251105_V2_3_sift_output")
        assert flair("V1") == os.path.join(v1, "20251105_V1_1_flair_output")
        assert images_1920("V1") == os.path.join(flair("V1"), "20251105_V1_images_1920")
        assert identifiant("V1") == "20251105_V1" and identifiant("V2", chez_laura) == "20251105_V2"
        assert fichier(flair("V1"), "recap.csv") == os.path.join(flair("V1"), "20251105_V1_recap.csv")
        assert fichier(os.path.join(r, "divers", "x"), "recap.csv") == os.path.join(r, "divers", "x", "recap.csv")
        assert video_d_origine("V1") == ""                                    # temps.json pas encore écrit
        with open(fichier(flair("V1"), "temps.json"), "w") as f:
            json.dump({"video": chez_laura}, f)
        assert video_d_origine("V1") == chez_laura                            # rendu tel quel, même s'il n'existe pas ici
        with open(fichier(flair("V1"), "temps.json"), "w") as f:
            json.dump({"debut_s": 0}, f)                                      # ancien fichier sans la clé video
        assert video_d_origine("V1") == ""
        assert flair("V1") in dossiers_flair() and len(dossiers_flair()) == 3 and dossiers_flair("absent") == []
        for faux in (lambda: trouver("absent"), lambda: trouver("V3"), lambda: dossier("megadescriptor", "V1"),   # V3 : deux dates, ambigu
                     lambda: depuis_video("/x/sans/date/V1.MP4")):
            try:
                faux()
                raise AssertionError("aurait dû s'arrêter")
            except SystemExit:
                pass
    RACINE = ancienne
    print("test OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        _test()
        sys.exit()
    if sys.argv[1:] == ["racine"]:
        print(RACINE)
        sys.exit()
    if len(sys.argv) < 3 or sys.argv[1] not in tuple(ETAPES) + ("images", "id"):
        sys.exit("Usage : python chemins.py <flair|selection|sift|matching|images|id> <nom> [chemin de la "
                 "vidéo]  |  racine  |  --test")
    video = sys.argv[3] if len(sys.argv) > 3 else None
    if sys.argv[1] == "id":
        print(identifiant(sys.argv[2], video))
    else:
        print(images_1920(sys.argv[2], video) if sys.argv[1] == "images" else dossier(sys.argv[1], sys.argv[2], video))
