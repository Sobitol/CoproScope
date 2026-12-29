from __future__ import annotations

import re

from . import schema
from .gestes import GesteRefuse
from .niveaux import CONFIRME, NIVEAUX

MOT_MIN, MOT_MAX = (int(n) for n in re.search(
    r"BETWEEN (\d+) AND (\d+)", dict(schema.colonnes(schema.T["mots_des_niveaux"]))["mot"]).groups())


def _role(role):
    if role not in NIVEAUX:
        raise GesteRefuse("R5", "role")
    return role


def _mot(texte):
    mot = " ".join(str(texte or "").split())
    if not mot:
        raise GesteRefuse("R4", "mot")
    if not MOT_MIN <= len(mot) <= MOT_MAX or not mot.isprintable():
        raise GesteRefuse("R5", "mot")
    return mot


def _entier(valeur, champ):
    v = str("" if valeur is None else valeur).strip()
    if not v.isdigit() or int(v) < 1:
        raise GesteRefuse("R6", champ)
    return int(v)


def saisir_un_mot(g, role, mot, page):
    return g.ecrire("mots_des_niveaux", "mot", role=_role(role), assertion="saisi", mot=_mot(mot), page=_entier(page, "page"))


def _proposition(g, role, ligne):
    role, ligne = _role(role), _entier(ligne, "ligne")
    visee = next((d for d in g.R.mot_du_niveau(role, g.K).dits if d.ligne_id == ligne and d.assertion == "lu"), None)
    if visee is None:
        raise GesteRefuse("visee", "ligne")
    return role, ligne, visee


def confirmer_un_mot(g, role, ligne):
    role, ligne, visee = _proposition(g, role, ligne)
    if visee.statut == CONFIRME:
        raise GesteRefuse("rien", "ligne")
    return g.ecrire("mots_des_niveaux", "ligne", role=role, assertion="confirme", cible=ligne)


def contredire_un_mot(g, role, ligne):
    role, ligne, _ = _proposition(g, role, ligne)
    return g.ecrire("mots_des_niveaux", "ligne", role=role, assertion="contredit", cible=ligne)
