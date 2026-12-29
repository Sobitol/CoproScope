from __future__ import annotations

from . import silences


def raison_d_avant(table, champ, ligne):
    if (table, champ) == ("personnes_etats", "siege") and ligne.get("origine") == "IMPORTE":
        return "import_fichier", None
    return None, "non_notee"


def silences_d_avant(R, tx):
    for table in silences.TABLE:
        for r in R.db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall():
            ligne = dict(r)
            for champ in silences.absents(table, ligne, silences.lire_fiche(R.db, table, ligne)):
                ecrivain, cause = raison_d_avant(table, champ, ligne)
                tx.ajouter("silences", table_cible=table, ligne_cible=silences.cle_de_ligne(table, ligne), champ=champ,
                           ecrivain=ecrivain, cause=cause, source_id=ligne["source_id"], origine=ligne["origine"])


ETAPES = {2: silences_d_avant}
