from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from . import cles_ecriture
from .cles_feuille import RAISONS
from .import_commande import REGISTRE, ROLES, ImportRefuse, _lire, chemin_du_registre


def importer_feuille(instance, fichier, auteur, *, essai=False):
    if auteur not in ROLES:
        raise ImportRefuse("rôle hors liste ; rôles admis : " + ", ".join(ROLES))
    chemin = chemin_du_registre(instance)
    contenu = _lire(fichier)
    try:
        if essai and not chemin.exists():
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
                cr = cles_ecriture.importer(Path(dossier) / REGISTRE, contenu, auteur,
                                            instance_id=instance.instance_id, lieu=Path(dossier), essai=True)
        else:
            chemin.parent.mkdir(parents=True, exist_ok=True)
            cr = cles_ecriture.importer(chemin, contenu, auteur, instance_id=instance.instance_id,
                                        lieu=chemin.parent.resolve(), essai=essai)
    except (sqlite3.Error, OSError) as erreur:
        from .version_schema import raison_du_registre
        raise ImportRefuse(raison_du_registre(erreur)) from None
    return cr.code, rapport(cr)


def rapport(cr):
    if not cr.lisible:
        return {"essai": cr.essai, "statut": "illisible", "raison": cr.raison}
    if cr.deja is not None:
        return {"essai": cr.essai, "statut": "deja_importee", "transaction": cr.deja}
    statut = "refuse" if cr.refus else "ecrit" if cr.ecrit else "essai" if cr.essai else "rien_a_ecrire"
    return {
        "essai": cr.essai, "statut": statut, "piece_qui_definit": cr.definissante,
        "ecrites": dict(sorted(cr.ecrites.items())), "annulees": dict(sorted(cr.annulees.items())),
        "deja_connus": dict(sorted(cr.deja_connus.items())),
        "confirmations": [{"cle": c, "source_confirmee": s, "lectures": n} for (c, s), n in sorted(cr.confirmations.items())],
        "contradictions": cr.contradictions,
        "non_retenues": [{"cle": c, "etat": e, "lectures": n} for (c, e), n in sorted(cr.non_retenues.items())],
        "temoins_sans_valeur": [{"cle": c, "lectures": n} for c, n in sorted(cr.temoins_sans_valeur.items())],
        "colonnes_non_importees": [{"position": p, "motif": m, "laissees": n} for p, m, n in cr.non_importees],
        "ancres_sans_date": cr.ancres_sans_date,
        "etats_de_temoin_differents": [{"position": p, "cle": c, "en_place": [dict(e) for e in etats]}
                                       for p, c, etats in cr.etats_de_temoin_differents],
        "refusees": len(cr.refus),
        "refus": [{"position": r.position, "code": r.code, "libelle": RAISONS[r.code],
                   **({"champ": r.champ} if r.champ else {}), **({"texte": r.texte} if r.texte else {}),
                   **({"en_place": [dict(e) for e in r.en_place]} if r.en_place else {})}
                  for r in cr.refus],
        "controles_apres": cr.controles,
        "anomalies_de_chaine": cr.anomalies_de_chaine,
        "transaction": cr.tx,
        "tete": cr.tete,
    }
