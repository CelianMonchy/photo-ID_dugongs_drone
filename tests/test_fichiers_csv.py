#!/usr/bin/env python3
"""Rôle   : vérifie la lecture des CSV (virgules, points-virgules, fichier absent).
Entrée : de petits fichiers fabriqués par le test.
Sortie : des lignes « OK » ; arrêt au premier contrôle raté.
Usage  : python tests/test_fichiers_csv.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config"))
from fichiers_csv import lire_csv

with tempfile.TemporaryDirectory() as t:
    virgules, points_virgules, absent = (os.path.join(t, n) for n in ("a.csv", "b.csv", "absent.csv"))
    with open(virgules, "w", encoding="utf-8") as f:
        f.write("video,piste\nV1,2\n")
    with open(points_virgules, "w", encoding="utf-8-sig") as f:      # tableur français : points-virgules, avec BOM
        f.write("video;piste\nV1;2\n")
    assert lire_csv(virgules) == [{"video": "V1", "piste": "2"}]
    print("OK   virgules")
    assert lire_csv(points_virgules) == [{"video": "V1", "piste": "2"}]
    print("OK   points-virgules et BOM")
    assert lire_csv(absent, vide_si_absent=True) == []
    print("OK   fichier absent : liste vide si on le demande")
    try:
        lire_csv(absent)
        raise AssertionError("aurait dû s'arrêter")
    except FileNotFoundError:
        print("OK   fichier absent : erreur sinon")
print("TOUT EST OK")
