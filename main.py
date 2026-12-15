#!/usr/bin/env python3
"""Rôle   : le seul programme à lancer : dit la prochaine étape de chaque vidéo.
Entrée : videos_a_traiter.csv et les dossiers des vidéos (resultats/).
Sortie : à l'écran, les commandes et les choix à faire ; rien n'est lancé sans --executer.
Usage  : python3 main.py [--executer]   (depuis photo_id ; python3 code/main.py si le dépôt est cloné sous code/)
"""
import csv
import datetime
import getpass
import glob
import io
import json
import os
import re
import shlex
import subprocess
import sys

sys.dont_write_bytecode = True   # importer chemins.py ne doit rien écrire à côté du code

# L'OPÉRATEUR remplit un fichier HORS DU DÉPÔT, resultats/videos_a_traiter.csv (chemins.VIDEOS_REL), une ligne par vidéo :
#   video   : nom unique « numéro_vol » (lettres, chiffres, _ ou -), ex. DJI_0042_M171
#   chemin  : fichier vidéo chez Laura (Data/MAN/.../Scientific/AAAAMMJJ/...), relatif à photo_id ou absolu
#   pistes  : vide = pas encore choisi ; « 2 5 » = numéros des pistes gardées (lus dans le PDF) ;
#             « aucun » = aucune piste bonne : on cliquera l'animal dans un carnet
#   verdict : vide = vidéo de tracking pas encore regardée ; sinon recopier la ligne proposée par le programme :
#             « valide <repère> » (tracking bon) ou « annoter <images> <repère> » (recliquer l'animal sur ces images)
# Les identités déjà connues sont dans resultats/identites_pistes.csv (chemins.IDENTITES_REL),
# nécessaire pour SIFT et matching.
# Hors du dépôt : modifier ces fichiers sur le serveur ne gêne jamais un git pull.

CHAMPS = ["video", "chemin", "pistes", "verdict"]
REGLES = {"video": r"[A-Za-z0-9_-]+", "chemin": r"[^\"]+", "pistes": r"|aucun|\d+([ ,]+\d+)*",
          # le dernier mot du verdict désigne la vidéo de tracking regardée
          "verdict": r"|(valide|annoter( (\d+:)?\d+)+) \d{8}_\d{6}"}
REGLAGES_ETAPE1 = ["00:00:00", "00:10:00", "60", "700"]   # début, fin, taille min et max du masque (px à 1920)


# ======================================== OUTILS COMMUNS (lecture seule) ========================================
def charger_chemins():
    """Importe config/chemins.py, qui dit où sont les dossiers.

    Returns:
        module: chemins. Il vient du dépôt, ou du dossier PHOTOID_CODE s'il est donné (essais).
    """
    depot = os.environ.get("PHOTOID_CODE") or os.path.dirname(os.path.abspath(__file__))
    if not os.path.isfile(os.path.join(depot, "config", "chemins.py")):
        sys.exit(f"STOP : config/chemins.py introuvable dans {depot}")
    sys.path.insert(0, os.path.join(depot, "config"))
    import chemins
    return chemins


def chemin_du_code(chemins, *morceaux):
    """Écrit le chemin d'un fichier du dépôt, vu depuis le dossier de travail.

    Args:
        chemins (module): config/chemins.py.
        *morceaux (str): le chemin dans le dépôt, ex. "etapes", "1_flair", "lancer_segmentation_etape1.sh".

    Returns:
        str: ex. etapes/1_flair/lancer_segmentation_etape1.sh, ou code/etapes/… si le dépôt est cloné sous code/.
    """
    return os.path.normpath(os.path.join(chemins.CODE_REL, *morceaux))


def lire_videos(fichier):
    """Lit le fichier des vidéos rempli par l'opérateur.

    Args:
        fichier (str): chemin de videos_a_traiter.csv.

    Returns:
        list[dict]: une ligne par vidéo, avec les champs video, chemin, pistes et verdict. Une case vide vaut "".
        Le programme s'arrête si le fichier manque ou si son en-tête n'est pas video,chemin,pistes,verdict.
    """
    if not os.path.isfile(fichier):
        sys.exit(f"STOP : fichier des vidéos introuvable : {fichier}\n  le créer avec la ligne d'en-tête "
                 f"{','.join(CHAMPS)} (exemple : docs/exemples/videos_a_traiter.csv)")
    with open(fichier, newline="", encoding="utf-8") as f:
        lecteur = csv.DictReader(f)
        if lecteur.fieldnames != CHAMPS:
            sys.exit(f"STOP : {fichier} : l'en-tête doit être exactement {','.join(CHAMPS)} (lu : "
                     f"{','.join(lecteur.fieldnames or [])})")
        return [{k: l[k] or "" for k in CHAMPS} for l in lecteur if any((l[k] or "").strip() for k in CHAMPS)]


def verifier_videos(videos):
    """Contrôle les vidéos remplies par l'opérateur avant de s'en servir.

    Args:
        videos (list[dict]): les lignes du fichier des vidéos.

    Returns:
        list[dict]: les mêmes lignes, sans espaces autour des textes.
        Le programme s'arrête à la première erreur : champ manquant, valeur refusée, ou même vidéo deux fois.
    """
    propres = []
    for i, v in enumerate(videos, 1):
        if set(v) != set(CHAMPS):
            sys.exit(f"STOP : fichier des vidéos, vidéo {i} : il faut exactement les champs {', '.join(CHAMPS)}")
        v = {k: str(v[k]).strip() for k in CHAMPS}
        for champ, regle in REGLES.items():
            if not re.fullmatch(regle, v[champ], re.ASCII):
                sys.exit(f"STOP : fichier des vidéos, vidéo {i} : {champ} invalide : « {v[champ]} »")
        propres.append(v)
    # même nom à deux dates = deux vidéos : la date du chemin fait partie de la clé
    cles = [(v["video"], "".join(re.findall(r"/Scientific/(\d{8})/", v["chemin"])[:1])) for v in propres]
    if len(cles) != len(set(cles)):
        sys.exit("STOP : fichier des vidéos : deux fois la même vidéo (même nom, même date)")
    return propres


def texte_du_fichier(fichier):
    """Lit un fichier texte.

    Args:
        fichier (str): le chemin du fichier.

    Returns:
        str: son texte. Les caractères illisibles sont remplacés.
    """
    with open(fichier, encoding="utf-8", errors="replace") as f:
        return f.read()


def derniere_ligne_du_journal(journal):
    """Lit la dernière ligne d'un journal de calcul. Elle dit si le calcul est fini.

    Args:
        journal (str): le chemin du journal.

    Returns:
        str: la dernière ligne, ou "" si le journal est vide.
    """
    return (texte_du_fichier(journal).rstrip().splitlines() or [""])[-1]


def sbatch_gpu(divers, travail, memoire, duree, *arguments):
    """Écrit la commande SLURM d'un calcul sur GPU, à lancer depuis photo_id.

    Args:
        divers (str): le dossier des journaux SLURM, depuis photo_id.
        travail (str): le nom du travail SLURM.
        memoire (str): la mémoire demandée, ex. "48G".
        duree (str): la durée maximale, ex. "02:00:00".
        *arguments (str): le script, puis ses arguments. Bash les reçoit.

    Returns:
        str: la commande sbatch.
    """
    return (f"sbatch --job-name={travail} --partition=gpu --gres=gpu:1 --cpus-per-task=8 --mem={memoire} "
            f"--time={duree} "
            f"--output={divers}/{travail}_%j.out --wrap {shlex.quote(shlex.join(['bash', *arguments]))}")


def travaux_en_file():
    """Lit la file SLURM de l'utilisateur (squeue), pour ne pas relancer un calcul en cours. Ne change rien.

    Returns:
        set[str] | None: les noms des travaux en file, ou None si squeue n'existe pas.
    """
    try:
        reponse = subprocess.run(["squeue", "-u", getpass.getuser(), "-h", "-o", "%j"], capture_output=True, text=True,
                                 timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return set(reponse.stdout.split())


def ligne_du_fichier_des_videos(v):
    """Écrit une vidéo comme une ligne du fichier des vidéos.

    Args:
        v (dict): la vidéo, avec les champs video, chemin, pistes et verdict.

    Returns:
        str: la ligne CSV, avec des guillemets si une valeur en demande.
    """
    texte = io.StringIO()
    csv.writer(texte, lineterminator="").writerow([v[k] for k in CHAMPS])
    return texte.getvalue()


def consigne_pour_changer_le_csv(fichier, v, champ, *valeurs):
    """Écrit la consigne pour l'opérateur : quelle ligne du fichier des vidéos changer, et par quoi.

    Args:
        fichier (str): le fichier des vidéos.
        v (dict): la vidéo.
        champ (str): "pistes" ou "verdict".
        *valeurs (tuple): des couples (cas, nouvelle valeur), un par choix possible.

    Returns:
        str: la consigne, sur plusieurs lignes. Sans numéro de ligne si la vidéo n'est pas dans le fichier (essais).
    """
    numero = None
    if os.path.isfile(fichier):
        with open(fichier, newline="", encoding="utf-8") as f:
            numero = next((n for n, l in enumerate(csv.reader(f), 1) if n > 1 and [c.strip() for c in l[:2]] == [v["video"], v["chemin"]]), None)
    lignes = [f"     2. dans {fichier}{f', ligne {numero}' if numero else ''}, remplacer :",
              f"           {ligne_du_fichier_des_videos(v)}"]
    for i, (cas, valeur) in enumerate(valeurs):
        lignes += [f"        {'par' if i == 0 else 'ou'}, {cas} :",
                   f"           {ligne_du_fichier_des_videos(dict(v, **{champ: valeur}))}"]
    return "\n".join(lignes + ["     3. enregistrer, puis relancer main.py"])


# ======================== ÉTAPE 1 — FLAIR (etapes/1_flair) : vidéo -> masques de chaque animal ========================
# 1a. sbatch étape 1 (GPU) -> PDF des pistes ; 1b. l'OPÉRATEUR choisit les pistes (champ pistes) ;
# 1c. sbatch étape 2 -> vidéo de tracking (si pistes = "aucun" : l'OPÉRATEUR clique d'abord l'animal dans un carnet) ;
# 1d. l'OPÉRATEUR regarde la vidéo de tracking (champ verdict) ; 1e. « valider » (à taper) -> segmentation VALIDÉE.
def avancement_flair(chemins, v, file_slurm):
    """Dit où en est FLAIR pour une vidéo. Regarde d'abord la file SLURM, puis les fichiers.

    Args:
        chemins (module): config/chemins.py.
        v (dict): la vidéo.
        file_slurm (set): les noms des travaux en file.

    Returns:
        tuple[str, str]: (genre, texte).
        Le genre est COMMANDE, OPÉRATEUR, ATTENTE, PROBLÈME ou VALIDÉE.
        Le texte est la commande, la consigne ou l'explication. Pour VALIDÉE, c'est le journal du dernier calcul de l'étape 2 de FLAIR.
    """
    nom, video = v["video"], v["chemin"]
    ident = chemins.identifiant(nom, video)      # <date>_<nom> (date lue dans le chemin de la vidéo) : devant tous les noms
    if {f"flair1_{ident}", f"flair2_{ident}"} & file_slurm:
        return "ATTENTE", "travail dans la file SLURM"
    sortie = chemins.flair(nom, video)
    # les numéros DJI se répètent d'un jour à l'autre : c'est la date qui distingue deux vidéos du même nom.
    # Même nom ET même date (deux drones) : le vol noté par FLAIR doit être celui du chemin
    origine = chemins.video_d_origine(ident) if os.path.isdir(sortie) else ""
    vols = [chemins.mission(os.path.realpath(os.path.join(chemins.RACINE, p))) for p in (origine, video)]
    if origine and all(m.startswith("MAN_") for m in vols) and vols[0] != vols[1]:
        return "PROBLÈME", f"« {ident} » existe déjà pour un autre vol que chemin : {vols[0]} (attendu : {vols[1]})"
    journaux = {n: sorted(glob.glob(os.path.join(glob.escape(sortie), f"{ident}_etape{n}_*.log"))) for n in (1, 2)}
    suivie = os.path.join(sortie, f"{ident}_tracked.mp4")
    etape1 = chemin_du_code(chemins, "etapes", "1_flair", "lancer_segmentation_etape1.sh")
    etape2 = chemin_du_code(chemins, "etapes", "1_flair", "lancer_segmentation_etape2.sh")

    # --- 1a / 1b : avant l'étape 2 (étape 1 à lancer, en cours, ou choix des pistes)
    if not journaux[2]:
        if os.path.exists(suivie):
            return "PROBLÈME", f"vidéo de tracking sans journal d'étape 2 : état à vérifier à la main dans {sortie}"
        pdf = [p for p in (f"{ident}_all_masks.pdf",) if os.path.exists(os.path.join(sortie, p))]
        if journaux[1]:
            fin = derniere_ligne_du_journal(journaux[1][-1])
            # lancer_segmentation_etape1.sh écrit FIN NORMALE ou ÉCHEC ; sans l'un des deux, le calcul n'est pas fini
            if "=== ÉCHEC" in texte_du_fichier(journaux[1][-1]) or (fin.startswith("=== FIN") and not pdf):
                return "PROBLÈME", f"étape 1 en échec ou sans PDF : lire {journaux[1][-1]}"
            if not fin.startswith("=== FIN"):
                return "ATTENTE", f"étape 1 en cours (ou interrompue) : lire {journaux[1][-1]}"
        if not pdf:
            # chemin relatif à photo_id, comme les commandes
            if not os.path.isfile(os.path.join(chemins.RACINE, video)):
                return "PROBLÈME", f"vidéo introuvable : {video}"
            return "COMMANDE", sbatch_gpu(chemins.DIVERS_REL, f"flair1_{ident}", "48G", "02:00:00",
                                          etape1, nom, video,
                                          *REGLAGES_ETAPE1)
        if not v["pistes"]:   # 1b : choix de l'opérateur
            return "OPÉRATEUR", (f"1. ouvrir le PDF des pistes : {os.path.join(sortie, pdf[0])}\n"
                                 + consigne_pour_changer_le_csv(os.path.join(chemins.RACINE, chemins.VIDEOS_REL), v, "pistes",
                                               ("si les pistes 2 et 5 sont bonnes (mettre leurs numéros)", "2 5"),
                                               ("si aucune n'est bonne (on cliquera alors l'animal sur quelques images)",
                                                "aucun")))
        mode = ["aucun"] if v["pistes"] == "aucun" else ["garder", ",".join(re.findall(r"\d+", v["pistes"]))]
        return "COMMANDE", sbatch_gpu(chemins.DIVERS_REL, f"flair2_{ident}", "128G", "03:00:00", etape2, ident, *mode)

    # --- 1c : étape 2 lancée (en cours, en échec, carnet d'annotation, ou validée)
    journal = journaux[2][-1]
    fin = derniere_ligne_du_journal(journal)
    if fin.startswith("=== FIN (validé)"):
        # « valider » ne change pas les masques et peut venir après le score :
        # la référence est le dernier calcul d'étape 2 de FLAIR
        calculs = [j for j in journaux[2] if derniere_ligne_du_journal(j).startswith("=== FIN NORMALE")]
        return "VALIDÉE", calculs[-1] if calculs else journal
    if not fin.startswith("=== FIN"):
        if "Traceback" in texte_du_fichier(journal) or "STOP" in fin:
            return "PROBLÈME", f"étape 2 en échec : lire {journal} ; cause corrigée, renommer ce journal en .log.echec et relancer main.py"
        return "ATTENTE", f"étape 2 en cours (ou interrompue) : lire {journal}"
    if "carnet" in fin:   # pistes = "aucun" ou « annoter » : l'opérateur clique l'animal
        points = os.path.join(sortie, f"{ident}_points.json")
        if os.path.exists(points) and os.path.getmtime(points) > os.path.getmtime(journal):
            return "COMMANDE", sbatch_gpu(chemins.DIVERS_REL, f"flair2_{ident}", "128G", "03:00:00", etape2, ident,
                                          "points", points)
        return "OPÉRATEUR", (f"1. ouvrir dans JupyterLab le carnet {os.path.join(sortie, f'{ident}_annotation.ipynb')}\n"
                             f"     2. cliquer l'animal sur chaque image proposée, puis exécuter la 2e cellule\n"
                             f"     3. relancer : python3 {chemin_du_code(chemins, 'main.py')} (rien à changer dans main.py)")
    if not os.path.exists(suivie):
        return "PROBLÈME", f"étape 2 finie sans vidéo de tracking : lire {journal}"

    # --- 1d / 1e : verdict sur la vidéo de tracking. Il porte la date du journal de la vidéo regardée :
    #     un ancien « valide » ne peut pas effacer les images d'une vidéo de tracking plus récente
    repere = re.search(r"\d{8}_\d{6}(?=\.log$)", journal)[0]
    *verdict, vu = v["verdict"].split() or [""]
    if vu != repere:
        return "OPÉRATEUR", (f"1. regarder la vidéo de tracking : {suivie}\n"
                             + consigne_pour_changer_le_csv(os.path.join(chemins.RACINE, chemins.VIDEOS_REL), v, "verdict",
                                           ("si le tracking est bon", f"valide {repere}"),
                                           ("sinon, avec les images où recliquer l'animal (numéros ou m:ss)",
                                            f"annoter 990 1:39 {repere}")))
    return "COMMANDE", shlex.join(["bash", etape2, ident, *(["valider"] if verdict == ["valide"] else verdict)])


# ===================== ÉTAPE 2 — frame_selection (etapes/2_frame_selection) : masques -> top 10 % =====================
# Pour une vidéo VALIDÉE : seuils absolus, recadrages 4K, mesures, score (filtre reflets < 8 %), top 10 % par piste.
# Résultats dans <date>_<vidéo>/<date>_<vidéo>_2_frame_selection. Les vidéos à scorer sont regroupées dans UNE commande commune.
def avancement_selection(chemins, nom, video, journal, file_slurm):
    """Dit où en est la sélection des images (étape 2) d'une vidéo validée.

    Args:
        chemins (module): config/chemins.py.
        nom (str): l'identifiant <date>_<nom> de la vidéo.
        video (str): le chemin de la vidéo.
        journal (str): le journal du dernier calcul de l'étape 2 de FLAIR. Une sélection plus ancienne ne compte pas.
        file_slurm (set | None): les noms des travaux en file.

    Returns:
        tuple: (genre, message, score, a_lancer).
        Le score est (parametres.json, son contenu), ou None.
        a_lancer vaut True si la vidéo rejoint la commande commune.
    """
    dossier = chemins.dossier("selection", nom)
    chaine = chemins.fichier(dossier, "chaine.log")
    texte = texte_du_fichier(chaine) if os.path.isfile(chaine) else ""
    if "=== FIN NORMALE" in texte and os.path.getmtime(chaine) >= os.path.getmtime(journal):
        parametres = chemins.fichier(chemins.fichier(dossier, "score"), "parametres.json")
        if not os.path.exists(parametres):
            return "VALIDÉE", "sélection faite : aucune image retenue (seuils ou reflets), pas de SIFT", None, False
        try:
            with open(parametres, encoding="utf-8") as f:
                p = json.load(f)
        except (OSError, ValueError):
            p = {}
        if p.get("reflets_max_pct") == 8 and p.get("frames_notees_par_piste"):
            return "VALIDÉE", "score fait (filtre reflets 8 %)", (parametres, p), False
        return "PROBLÈME", (f"score illisible ou sans le filtre des reflets à 8 % : renommer le dossier {dossier} "
                            "et relancer main.py"), None, False
    if "chaine_score" in file_slurm:
        return "ATTENTE", "une chaîne de score est dans la file SLURM", None, False
    if texte and "=== FIN NORMALE" not in texte:
        return "PROBLÈME", (f"chaîne de score non finie : lire {chaine} ; si elle est arrêtée, "
                            "renommer ce journal en .log.echec et relancer main.py"), None, False
    return "VALIDÉE", "validée, score à lancer (commande commune en bas)", None, True


# ========= ÉTAPES 3 et 4 — SIFT et matching (etapes/3_sift, etapes/4_matching) : top 10 % -> top 5 par piste =========
# Points-clés dans chaque piste (<date>_<vidéo>_3_sift_output) puis paires entre toutes les pistes (<date>_<vidéo>_4_matching_output),
# lancés ensemble par lancer_appariement.sh, avec le fichier des identités (chemins.IDENTITES_REL).
def lancements_sift_de_la_video(divers, nom, depuis):
    """Cherche les lancements de lancer_appariement.sh qui contiennent la vidéo.

    Args:
        divers (str): le dossier divers (chemin complet), où chercher.
        nom (str): l'identifiant <date>_<nom> de la vidéo.
        depuis (float): la date du score. Un lancement plus ancien ne compte pas.

    Returns:
        tuple[list, list]: les journaux finis, puis les journaux non finis (divers/*/sift.log et divers/*/*/sift.log).
    """
    finis, ouverts = [], []
    for niveau in (["*"], ["*", "*"]):
        for journal in glob.glob(os.path.join(glob.escape(divers), *niveau, "sift.log")):
            try:
                with open(os.path.join(os.path.dirname(journal), "top10_fusion.csv"), newline="", encoding="utf-8") as f:
                    videos = {ligne["video"] for ligne in csv.DictReader(f)}
            except (OSError, ValueError, KeyError, csv.Error):
                continue   # fusion absente ou illisible : ce lancement ne compte pas
            if nom in videos and os.path.getmtime(journal) >= depuis:
                (finis if "=== FIN NORMALE" in texte_du_fichier(journal) else ouverts).append(journal)
    return finis, ouverts


def avancement_sift_et_matching(chemins, nom, score, file_slurm):
    """Dit où en sont SIFT et le matching (étapes 3 et 4) d'une vidéo dont le score est fait.

    Args:
        chemins (module): config/chemins.py.
        nom (str): l'identifiant <date>_<nom> de la vidéo.
        score (tuple): (parametres.json, son contenu) du score.
        file_slurm (set | None): les noms des travaux en file.

    Returns:
        tuple: (genre, message, comparable, a_lancer).
        comparable vaut True si la vidéo entre dans le prochain matching.
        a_lancer vaut True si la vidéo n'a pas encore été comparée.
    """
    parametres, p = score
    sift_finis, sift_ouverts = lancements_sift_de_la_video(os.path.join(chemins.RACINE, chemins.DIVERS_REL), nom,
                                                os.path.getmtime(parametres))
    if not sum(n for cle, n in p["frames_notees_par_piste"].items() if cle.startswith(nom + " p")):
        return "VALIDÉE", "score fait (filtre reflets 8 %) ; aucune image sous 8 % de reflets : pas de SIFT", False, False
    if sift_finis:
        return ("VALIDÉE", f"score fait, SIFT fait : {os.path.relpath(os.path.dirname(max(sift_finis, key=os.path.getmtime)), chemins.RACINE)}",
                True, False)
    if "sift" in file_slurm:
        return "ATTENTE", "score fait ; un SIFT est dans la file SLURM", False, False
    if sift_ouverts:
        return "PROBLÈME", (f"SIFT non fini : lire {sift_ouverts[-1]} ; s'il est arrêté, "
                            "renommer ce journal en .log.echec et relancer main.py"), False, False
    return "VALIDÉE", "score fait, SIFT à lancer (commande commune en bas)", True, True


# ============== LE PIPELINE, VIDÉO PAR VIDÉO : étape 1, puis 2 si validée, puis 3-4 si le score est fait ==============
def lister_les_consignes(chemins, videos, file_slurm, identites=None):
    """Parcourt les vidéos une par une et fait la liste de ce qu'il reste à faire.

    Args:
        chemins (module): config/chemins.py.
        videos (list[dict]): les vidéos vérifiées.
        file_slurm (set | None): les noms des travaux en file.
        identites (str | None): le fichier des identités des pistes, pour SIFT.

    Returns:
        list[dict]: les consignes, avec les champs videos, genre, message, commande et titre.
        Il y a une consigne par vidéo, puis les commandes communes SCORE et SIFT.
    """
    file_slurm = file_slurm or set()
    consignes = []

    def ajouter_une_consigne(noms, genre, message, titre=None):
        """Ajoute une consigne à la liste.

        Args:
            noms (list[str]): les vidéos concernées.
            genre (str): COMMANDE, OPÉRATEUR, ATTENTE, PROBLÈME ou VALIDÉE.
            message (str): la commande ou la consigne.
            titre (str | None): None pour une vidéo seule, « SCORE » ou « SIFT » pour une commande commune.

        Returns:
            None.
        """
        consignes.append({"videos": noms, "genre": genre, "message": message, "titre": titre,
                      "commande": message if genre == "COMMANDE" else None})

    a_scorer, comparables, nouvelles = [], [], []
    for v in verifier_videos(videos):
        nom = v["video"]
        ident = chemins.identifiant(nom, v["chemin"])        # <date>_<nom> : la clé de la vidéo après l'étape 1
        genre, message = avancement_flair(chemins, v, file_slurm)                              # étape 1
        if genre == "VALIDÉE":
            genre, message, score, a_lancer = avancement_selection(chemins, ident, v["chemin"], message, file_slurm)   # étape 2
            if a_lancer:
                a_scorer.append(ident)
            if score:
                genre, message, comparable, a_lancer = avancement_sift_et_matching(chemins, ident, score, file_slurm)   # étapes 3-4
                if comparable:
                    comparables.append(ident)
                if a_lancer:
                    nouvelles.append(ident)
        ajouter_une_consigne([nom], genre, message)
    # étape 2, commande commune : une chaîne de score pour toutes les vidéos validées
    if a_scorer:
        wrap = shlex.join(["bash", chemin_du_code(chemins, "etapes", "2_frame_selection", "lancer_selection.sh"), *a_scorer])
        ajouter_une_consigne(a_scorer, "COMMANDE",
                "sbatch --job-name=chaine_score --partition=cpu --cpus-per-task=16 --mem=64G --time=24:00:00 "
                f"--output={chemins.DIVERS_REL}/chaine_score_%j.out --wrap {shlex.quote(wrap)}", "SCORE")
    # étapes 3-4, commande commune : dès qu'une vidéo est nouvelle, le matching compare TOUTES les vidéos scorées
    if nouvelles:
        if not identites or not os.path.isfile(os.path.join(chemins.RACINE, identites)):
            ajouter_une_consigne(nouvelles, "OPÉRATEUR",
                    f"déposer le fichier des identités déjà connues (colonnes video,piste,animal,vol,source) : "
                    f"{os.path.join(chemins.RACINE, identites or chemins.IDENTITES_REL)}", "SIFT")
        else:
            sortie = f"{chemins.DIVERS_REL}/sift_{datetime.datetime.now():%Y-%m-%d_%Hh%M%S}"
            wrap = shlex.join(["bash", chemin_du_code(chemins, "etapes", "4_matching", "lancer_appariement.sh"), sortie, identites, *comparables])
            ajouter_une_consigne(comparables, "COMMANDE",
                    "sbatch --job-name=sift --partition=cpu --cpus-per-task=16 --mem=64G --time=03:00:00 "
                    f"--output={chemins.DIVERS_REL}/sift_%j.out --wrap {shlex.quote(wrap)}", "SIFT")
    return consignes


# ============================================ AFFICHAGE ET LANCEMENT ============================================
def afficher_les_consignes(chemins, consignes, file_inconnue=False, executer=False):
    """Met la liste des consignes en texte pour l'opérateur.

    Args:
        chemins (module): config/chemins.py.
        consignes (list[dict]): le résultat de lister_les_consignes.
        file_inconnue (bool): True si on n'a pas pu lire la file SLURM.
        executer (bool): True avec --executer. Le texte n'annonce alors plus « rien n'est lancé ».

    Returns:
        str: le texte à afficher.
    """
    entete = ("--executer : les commandes sbatch sont lancées après cette liste ; les autres restent à taper depuis :"
              if executer else "À BLANC : rien n'est lancé. Commandes à taper depuis :")
    texte = [entete, f"  cd {shlex.quote(chemins.RACINE)}", ""]
    if file_inconnue:
        texte.insert(0, "ATTENTION : file SLURM non consultée ; vérifier squeue avant de relancer une commande.")
    for a in consignes:
        if a["titre"] is None:
            texte.append(f"{a['videos'][0]}\n  {a['genre']} : {a['message']}")
        elif a["commande"]:
            texte += ["", f"{a['titre']} :", a["commande"]]
        else:
            texte += ["", f"{a['titre']} : {a['message']}"]
    return "\n".join(texte)


def executer_commande(commande, cwd):
    """Exécute une commande dans un shell.

    Args:
        commande (str): la commande.
        cwd (str): le dossier de départ.

    Returns:
        int: le code de sortie (0 = réussi).
    """
    return subprocess.run(commande, shell=True, cwd=cwd).returncode


def lancer_les_commandes(consignes, racine, executer=False, runner=executer_commande, dire=lambda texte: None):
    """Lance les commandes sbatch de la liste, dans l'ordre. Elle ne lance rien si executer vaut False.

    Args:
        consignes (list[dict]): le résultat de lister_les_consignes.
        racine (str): le dossier de départ des commandes.
        executer (bool): False = à blanc, rien n'est lancé.
        runner (callable): la fonction qui exécute une commande. Les tests la remplacent.
        dire (callable): la fonction qui affiche ce qui est lancé.

    Returns:
        list[tuple]: des couples (consigne, statut). Le statut est « lancée », « échec », « à blanc » ou « non lancée ».
        Après un échec, plus rien n'est lancé.
    """
    resultats, arret = [], False
    for action in consignes:
        commande = action["commande"]
        lancable = action["genre"] == "COMMANDE" and bool(commande) and commande.startswith("sbatch ")
        if not lancable:
            # opérateur, attente, problème, ou commande directe (valider, annoter) : jamais lancée
            statut = "non lancée"
        elif not executer:
            statut = "à blanc"
        elif arret:
            statut = "non lancée"
        else:
            dire(f"lance ({', '.join(action['videos'])}) : {commande}")
            statut = "lancée" if runner(commande, racine) == 0 else "échec"
            arret = statut == "échec"
        resultats.append((action, statut))
    return resultats


# ============================================== PROGRAMME PRINCIPAL ==============================================
def main(arguments, videos=None, identites=None):
    """Affiche l'état de chaque vidéo et, avec --executer, lance les commandes sbatch.

    Args:
        arguments (list[str]): les options de la ligne de commande.
        videos (list[dict] | None): des vidéos à la place du fichier (essais). None = lire le fichier.
        identites (str | None): un fichier d'identités à la place du fichier habituel (essais). None = le fichier habituel.

    Returns:
        None.
    """
    if {"-h", "--help", "--aide"} & set(arguments):
        print(__doc__ + "\n    python3 main.py              # à blanc : affiche, ne lance rien"
            "\n    python3 main.py --executer   # lance aussi les sbatch")
        return
    executer = "--executer" in arguments
    chemins = charger_chemins()
    fichier = os.path.join(chemins.RACINE, chemins.VIDEOS_REL)
    videos = lire_videos(fichier) if videos is None else videos
    identites = chemins.IDENTITES_REL if identites is None else identites
    if not videos:
        sys.exit(f"STOP : aucune vidéo ; en ajouter dans {fichier} (une ligne par vidéo)")
    file_slurm = travaux_en_file()
    if executer and file_slurm is None:   # sans la file, on pourrait lancer deux fois le même travail
        sys.exit("STOP : file SLURM non consultée (squeue indisponible) ; rien n'est lancé.")
    # calculées UNE fois : ce qui est affiché est ce qui est lancé
    consignes = lister_les_consignes(chemins, videos, file_slurm, identites)
    print(afficher_les_consignes(chemins, consignes, file_slurm is None, executer))
    if not executer:
        return
    os.makedirs(os.path.join(chemins.RACINE, chemins.DIVERS_REL), exist_ok=True)   # SLURM n'écrit pas ses journaux dans un dossier absent
    print("\n--executer : lancement des commandes sbatch")
    for action, statut in lancer_les_commandes(consignes, chemins.RACINE, True, dire=print):
        if statut in ("lancée", "échec"):
            print(f"  {statut} : {', '.join(action['videos'])}")


if __name__ == "__main__":
    main(sys.argv[1:])
