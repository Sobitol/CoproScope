from __future__ import annotations

from typing import NamedTuple

from ._actes_seuils_normes import ENTREES_SEUIL


class Ordre(NamedTuple):

    nom: str
    jointure: str
    cle: str
    tri: str


ORDRE_PROBANT = Ordre(
    nom="probant",
    jointure="",
    cle="l.provenance || '/' || l.force_probatoire",
    tri="""
        ORDER BY CASE l.provenance
                    WHEN 'HUMAIN_CONFIRME' THEN 0
                    WHEN 'COPROSCOPE_CALCULE' THEN 1
                    WHEN 'SYNDIC_AFFIRME' THEN 2 ELSE 3 END,
                 CASE l.force_probatoire
                    WHEN 'PIECE_PRODUITE' THEN 0
                    WHEN 'AFFIRME_SANS_PIECE' THEN 1 ELSE 2 END,
                 l.lien_id
""",
)

ORDRE_CHRONOLOGIQUE = Ordre(
    nom="chronologique",
    jointure=(
        " LEFT JOIN v_actes t"
        " ON t.acte_id = l.target_id AND l.target_kind = 'acte' "
    ),
    cle="COALESCE(t.date_effet, '')",
    tri="ORDER BY COALESCE(t.date_effet, '') DESC",
)

COLONNES_SOURCE: tuple[str, ...] = ("doc_id", "page", "ancre")

CELLULES_LIEES: dict[str, str] = {
    **{n.relation: n.prefixe for n in ENTREES_SEUIL},
    "AVIS_CS": "avis_cs",
    "RAPPORT_CS": "rapport_cs",
    "ANNEXE_VISEE": "annexe",
    "DEVIS_RETENU": "devis",
}

ORDRE_PAR_RELATION: dict[str, Ordre] = {
    **{n.relation: ORDRE_CHRONOLOGIQUE for n in ENTREES_SEUIL},
    "AVIS_CS": ORDRE_PROBANT,
    "RAPPORT_CS": ORDRE_PROBANT,
    "ANNEXE_VISEE": ORDRE_PROBANT,
    "DEVIS_RETENU": ORDRE_PROBANT,
}


class RelationSansOrdre(KeyError):
    pass


def ordre_de(relation: str) -> Ordre:
    try:
        return ORDRE_PAR_RELATION[relation]
    except KeyError:
        raise RelationSansOrdre(
            f"La relation {relation!r} ne declare aucun ordre. Une relation qui "
            "porte un CONSTAT sur une piece se tranche par la force probatoire; "
            "une relation qui porte une NORME votee se tranche par la date de la "
            "deliberation. Choisir n'est pas un detail d'implementation: "
            "l'inscrire dans ORDRE_PAR_RELATION."
        ) from None


def _base(relation: str, *, lien_vivant: str) -> str:
    return (
        "l.source_kind = 'acte' AND l.source_id = a.acte_id "
        f"AND l.relation = '{relation}' AND ({lien_vivant})"
    )


def lien_retenu(
    relation: str,
    colonne: str,
    *,
    table: str,
    lien_vivant: str,
    ordre: Ordre,
    defaut: str = "",
) -> str:
    lue = colonne if "." in colonne else f"l.{colonne}"
    return f"""COALESCE((
        SELECT {lue} FROM {table} l{ordre.jointure}
        WHERE {_base(relation, lien_vivant=lien_vivant)}
        {ordre.tri}
        LIMIT 1), '{defaut}')"""


def cle_retenue(relation: str, *, table: str, lien_vivant: str, ordre: Ordre) -> str:
    return f"""COALESCE((
        SELECT {ordre.cle} FROM {table} l{ordre.jointure}
        WHERE {_base(relation, lien_vivant=lien_vivant)}
        {ordre.tri}
        LIMIT 1), '')"""


def combien(relation: str, *, table: str, lien_vivant: str) -> str:
    return f"""(SELECT COUNT(*) FROM {table} l
        WHERE {_base(relation, lien_vivant=lien_vivant)})"""


def combien_ex_aequo(
    relation: str, *, table: str, lien_vivant: str, ordre: Ordre
) -> str:
    base = _base(relation, lien_vivant=lien_vivant)
    return f"""COALESCE((
        SELECT COUNT(DISTINCT l.target_kind || ':' || l.target_id)
        FROM {table} l{ordre.jointure}
        WHERE {base} AND ({ordre.cle}) = (
            SELECT {ordre.cle} FROM {table} l{ordre.jointure}
            WHERE {base}
            {ordre.tri}
            LIMIT 1)), 0)"""


def colonnes_citation(*, table: str, lien_vivant: str) -> str:
    bouts: list[str] = []
    for relation, prefixe in CELLULES_LIEES.items():
        ordre = ordre_de(relation)
        for colonne in COLONNES_SOURCE:
            bouts.append(
                lien_retenu(relation, colonne, table=table,
                            lien_vivant=lien_vivant, ordre=ordre)
                + f" AS src_{prefixe}_{colonne}"
            )
        bouts.append(
            combien(relation, table=table, lien_vivant=lien_vivant)
            + f" AS nb_{prefixe}"
        )
        bouts.append(
            combien_ex_aequo(relation, table=table,
                             lien_vivant=lien_vivant, ordre=ordre)
            + f" AS nb_{prefixe}_ex_aequo"
        )
        bouts.append(
            cle_retenue(relation, table=table,
                        lien_vivant=lien_vivant, ordre=ordre)
            + f" AS cle_{prefixe}"
        )
    return "".join("    " + bout + ",\n" for bout in bouts)
