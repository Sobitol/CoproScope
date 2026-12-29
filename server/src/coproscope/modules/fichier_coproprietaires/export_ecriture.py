from __future__ import annotations

import json
from collections import Counter, defaultdict

from . import export_perte, export_propagation as P
from . import import_ecriture as E
from .import_lecture import FORMAT
from .registre import Registre

AUTEUR_A_BLANC = "conseil_syndical"
INTERNES = {"R1", "R2", "R8", "R9"}


class ExportEchoue(Exception):
    pass


def serialiser(noeuds) -> bytes:
    lignes = [{"fait": "entete", "format": FORMAT}] + [n.ligne_du_fichier() for n in noeuds]
    return "".join(json.dumps(x, ensure_ascii=False, separators=(", ", ": ")) + "\n" for x in lignes).encode("utf-8")


def _a_blanc(contenu):
    R = Registre(creer=True)
    try:
        return E.importer_dans(R, contenu, AUTEUR_A_BLANC, essai=True)
    finally:
        R.db.close()


def construire(noeuds, regles):
    noeuds.sort(key=lambda n: E.RANG.index(n.sorte))
    par_regle = P.appliquer_les_regles(noeuds, regles)
    for _ in range(len(noeuds) + 1):
        P.Propagation(noeuds).calculer()
        ecrits = [n for n in noeuds if n.cause is None]
        contenu = serialiser(ecrits)
        cr = _a_blanc(contenu)
        if not cr.lisible:
            raise ExportEchoue("le fichier produit n'est pas lisible par l'import")
        if not cr.refus:
            return contenu, ecrits, par_regle, cr
        for r in cr.refus:
            i = r.ligne - 2
            if not 0 <= i < len(ecrits) or r.raison in INTERNES:
                raise ExportEchoue(f"le fichier produit est refusé par l'import ({r.raison}, ligne {r.ligne}) : défaut de l'exporteur")
            ecrits[i].cause = "identite_effacee" if ecrits[i].efface else "non_portable"
            ecrits[i].code = r.raison
    raise ExportEchoue("l'écart des faits non portables ne se stabilise pas : défaut de l'exporteur")


def _par_sorte(compte):
    return {s: n for s, n in sorted(compte.items())}


def compte_rendu(lecteur, noeuds, regles, par_regle, ecrits, cr, ecrit) -> dict:
    cause = P.comptes(noeuds)
    non_portables = defaultdict(Counter)
    for n in noeuds:
        if n.cause == "non_portable" and not n.attestation:
            non_portables[n.sorte][n.code] += 1
    hors_regles = ("orpheline", "identite_effacee", "non_portable")
    statut = "exporte_avec_ecarts" if any(cause[c] for c in hors_regles) else "exporte"
    return {
        "statut": statut, "ecrit": ecrit, "etat_lu": {"transaction": lecteur.K},
        "lignes_ecrites": len(ecrits),
        "ecrites": _par_sorte(Counter(n.sorte for n in ecrits if not n.attestation)),
        "attestations_ecrites": _par_sorte(Counter(n.sorte for n in ecrits if n.attestation)),
        "ecartees_par_regle": _par_sorte(cause["regle"]),
        "ecartees_par_propagation": _par_sorte(cause["propagation"]),
        "ecartees_orphelines": _par_sorte(cause["orpheline"]),
        "ecartees_identite_effacee": _par_sorte(cause["identite_effacee"]),
        "ecartees_non_portables": {s: dict(sorted(c.items())) for s, c in sorted(non_portables.items())},
        "regles": [{"numero": r.numero, "sorte": r.sorte, "champ": r.champ, "ecartes": par_regle[r.numero]} for r in regles],
        "a_blanc": {"refusees": len(cr.refus), "ecrites": dict(sorted(cr.ecrites.items())),
                    "fusionnees": dict(sorted(cr.fusionnees.items())), "deja_vues": dict(sorted(cr.deja_vues.items())),
                    "mises_a_jour": dict(sorted(cr.mises_a_jour.items())), "incompletes": dict(sorted(cr.incompletes.items())),
                    "cascade": dict(sorted(cr.cascade.items())), "apres_refus": dict(sorted(cr.apres_refus.items()))},
        "perdu": export_perte.mesurer(lecteur, noeuds),
    }
