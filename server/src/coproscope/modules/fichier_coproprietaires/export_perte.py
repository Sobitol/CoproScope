from __future__ import annotations

from collections import Counter

from . import schema
from . import import_ecriture as E
from .import_lecture import SORTES

PORTEES = {t for t, *_ in SORTES.values()} | set(E.ANCRES.values()) | {"usages_coordonnees"}
META = set(schema.CIBLES) | {"transactions", "fiches_identite", "empreintes_identite", "effacements"}


def _tables_de_donnees(R):
    for (nom,) in R.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND substr(name, 1, 7) <> 'sqlite_' ORDER BY name"):
        if nom in PORTEES or nom in META:
            continue
        if any(c[1] == "tx_id" for c in R.db.execute(f"PRAGMA table_info({nom})")):
            yield nom


def tables_non_portees(R, K) -> dict:
    out = {}
    for nom in _tables_de_donnees(R):
        if nom in schema.ANNULABLES:
            n = R.db.execute(f"SELECT COUNT(*) FROM {nom} x WHERE {R._valide(nom)}", {"K": K}).fetchone()[0]
        else:
            n = R.db.execute(f"SELECT COUNT(*) FROM {nom} WHERE tx_id <= ?", (K,)).fetchone()[0]
        if n:
            out[nom] = n
    return out


def mesurer(lecteur, noeuds) -> dict:
    R, K = lecteur.R, lecteur.K
    ecrits = [n for n in noeuds if n.cause is None]
    faits = [n for n in ecrits if not n.attestation]
    ecarts = Counter(c for n in faits for c in n.ecarts)
    annulations = {effet: n for effet, n in R.db.execute(
        "SELECT effet, COUNT(*) FROM annulations WHERE tx_id <= ? GROUP BY effet ORDER BY effet", (K,))}
    return {
        "origines": dict(sorted(Counter(n.origine for n in faits if n.origine).items())),
        "annulations": annulations,
        "etats_anterieurs": sum(n.anterieurs for n in faits),
        "valeurs_non_portees": dict(sorted(ecarts.items())),
        "silences_non_gardes": sum(n.silences_perdus for n in faits),
        "attestations_fusionnees": sum(1 for n in ecrits if n.attestation),
        "fiches_effacees_ecrites_sans_valeur": sum(1 for n in faits if n.efface),
        **{nom: {k: dict(v) if isinstance(v, Counter) else v for k, v in sorted(compte.items())}
           for nom, compte in sorted(lecteur.perte.items())},
        "tables_non_portees": tables_non_portees(R, K),
    }
