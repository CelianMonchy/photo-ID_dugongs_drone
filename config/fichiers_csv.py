"""Rôle   : lit un fichier CSV, de la même façon dans tout le dépôt.
Entrée : le chemin du fichier.
Sortie : une liste de lignes (dictionnaires).
Usage  : importé par les programmes ; from fichiers_csv import lire_csv
"""
import csv
import os


def lire_csv(chemin, vide_si_absent=False):
    """Lit un CSV séparé par des virgules, ou par des points-virgules s'il vient d'un tableur français.

    Args:
        chemin (str): le fichier CSV.
        vide_si_absent (bool): True = rend une liste vide si le fichier n'existe pas ; False = arrêt avec une erreur.

    Returns:
        list[dict]: une ligne par dictionnaire, clés = noms des colonnes.
    """
    if vide_si_absent and not os.path.exists(chemin):
        return []
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        separateur = ";" if ";" in f.readline() else ","
        f.seek(0)
        return list(csv.DictReader(f, delimiter=separateur))
