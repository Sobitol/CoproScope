from __future__ import annotations

import re
import sqlite3
from contextlib import closing, contextmanager
from typing import Any, Iterator, Sequence

from ..vault import gouvernance_store
from ..vault.gouvernance_store import (
    GouvernanceStoreIndisponible,
    SchemaDeGouvernanceDivergent,
    store_path,
)
from . import _actes_lectures as lectures
from . import _actes_recherches as recherches
from . import _actes_requetes as requetes
from . import _actes_vocabulaire as vocabulaire
from ._actes_schema import (
    COLONNES_DATE,
    DateNonOrdonnable,
    INDEX,
    TABLE_ACTES,
    TABLE_DOSSIERS,
    TABLE_LIENS,
    TABLE_NOTES,
    TABLE_OPERATIONS,
    TABLE_TRACES,
    TABLES,
    date_iso,
    montant_texte,
)
from ._montants import MontantIllisible, taux_normalise
from ._actes_vues import NOMS_VUES, VUES


@contextmanager
def connexion(instance: Any) -> Iterator[sqlite3.Connection]:
    chemin = gouvernance_store.store_path(instance)
    with closing(gouvernance_store._connect(chemin)) as cx:
        yield cx


def preparer(instance: Any) -> None:
    with connexion(instance) as cx, cx:
        for table, (colonnes, cles, _) in TABLES.items():
            gouvernance_store.ensure_schema(cx, colonnes, table=table, cles=cles)
        for table, nom, colonnes in INDEX:
            champs = ", ".join(f'"{c}"' for c in colonnes)
            cx.execute(
                f'CREATE INDEX IF NOT EXISTS {nom} ON "{table}" ({champs})'
            )
        _recreer_vues(cx)


def _recreer_vues(cx: sqlite3.Connection) -> None:
    for nom in NOMS_VUES:
        cx.execute(f"DROP VIEW IF EXISTS {nom}")
    for sql in VUES:
        cx.executescript(sans_commentaires(sql))


_TEXTE_OU_COMMENTAIRE = re.compile(
    r"""('(?:[^']|'')*'|"(?:[^"]|"")*"|`[^`]*`|\[[^\]]*\])|--[^\n]*|/\*.*?(?:\*/|\Z)""", re.DOTALL
)


def sans_commentaires(sql: str) -> str:
    return _TEXTE_OU_COMMENTAIRE.sub(lambda trouve: trouve.group(1) or " ", sql)


_ESPACES = re.compile(r"\s+")
_CREATION_DE_VUE = re.compile(
    r"^CREATE\s+VIEW\s+(?:IF\s+NOT\s+EXISTS\s+)?", re.IGNORECASE
)


def _forme_comparable(sql: str) -> str:
    aplati = _ESPACES.sub(" ", sql.strip().rstrip(";")).strip()
    return _CREATION_DE_VUE.sub("CREATE VIEW ", aplati, count=1)


def vues_perimees(cx: sqlite3.Connection, *, hors_commentaires: bool = False) -> list[str]:
    attendues = {
        nom: _forme_comparable(sans_commentaires(sql)) for nom, sql in zip(NOMS_VUES, VUES, strict=True)
    }
    presentes = {
        row["name"]: _forme_comparable(
            sans_commentaires(row["sql"] or "") if hors_commentaires else row["sql"] or ""
        )
        for row in cx.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'view'"
        )
    }
    return [nom for nom, sql in attendues.items() if presentes.get(nom) != sql]


def rafraichir_vues(instance: Any) -> list[str]:
    with connexion(instance) as cx:
        perimees = vues_perimees(cx)
        if not perimees:
            return []
        try:
            with cx:
                _recreer_vues(cx)
        except sqlite3.OperationalError:
            if vues_perimees(cx, hors_commentaires=True):
                raise
            return []
    return perimees


_VOCABULAIRES: dict[str, dict[str, tuple[str, ...]]] = {
    TABLE_ACTES: {
        "nature": vocabulaire.NATURES,
        "etat": vocabulaire.ETATS,
        "portee": vocabulaire.PORTEES,
        "resultat": vocabulaire.RESULTATS,
        "confiance": vocabulaire.CONFIANCES,
    },
    TABLE_LIENS: {
        "relation": vocabulaire.RELATIONS,
        "provenance": vocabulaire.PROVENANCES,
        "sens": vocabulaire.SENS,
        "nature_preuve": vocabulaire.NATURES_DE_PREUVE,
    },
    TABLE_TRACES: {
        "sujet_kind": vocabulaire.NIVEAUX_SUJET,
        "statut": vocabulaire.STATUTS_VERDICT,
    },
    TABLE_NOTES: {
        "sujet_kind": vocabulaire.NIVEAUX_SUJET,
        "par": vocabulaire.AUTEURS_DE_NOTE,
        "etat": vocabulaire.ETATS_DE_NOTE,
    },
    TABLE_OPERATIONS: {
        "fondement": vocabulaire.FONDEMENTS,
        "ancre_kind": vocabulaire.ANCRES,
        "etat": vocabulaire.ETATS_D_OPERATION,
    },
}


def _valider_vocabulaire(table: str, ligne: dict[str, str]) -> None:
    _valider_origine(table, ligne)
    attendus = _VOCABULAIRES.get(table)
    if not attendus:
        return
    for colonne, valeurs in attendus.items():
        valeur = (ligne.get(colonne) or "").strip()
        if valeur and valeur not in valeurs:
            raise ValueError(
                f"table '{table}': valeur inconnue pour '{colonne}': {valeur!r}. "
                f"Attendu l'une de {sorted(valeurs)}. Une valeur hors vocabulaire "
                "desactive silencieusement les controles qui s'appuient dessus."
            )


def _valider_recherche(table: str, ligne: dict[str, str]) -> None:
    if table != TABLE_LIENS:
        return
    if (ligne.get("origine") or "").strip() != vocabulaire.ORIGINE_EXTRAIT:
        return
    relation = (ligne.get("relation") or "").strip()
    if relation:
        recherches.exiger_une_recherche(relation, table=table)


_MONTANTS: dict[str, tuple[str, ...]] = {
    TABLE_ACTES: ("montant_autorise",),
    TABLE_LIENS: ("montant_impute",),
    TABLE_DOSSIERS: ("montant_ttc", "montant_ht", "tva_annoncee"),
}
_TAUX: dict[str, tuple[str, ...]] = {
    TABLE_DOSSIERS: ("taux_tva_annonce",),
}


def _normaliser_montants(table: str, ligne: dict[str, str]) -> dict[str, str]:
    colonnes = _MONTANTS.get(table, ())
    taux = _TAUX.get(table, ())
    if not colonnes and not taux:
        return dict(ligne)
    sortie = dict(ligne)
    for colonne, lecture in (
        *((c, montant_texte) for c in colonnes),
        *((c, taux_normalise) for c in taux),
    ):
        if colonne not in sortie:
            continue
        try:
            sortie[colonne] = lecture(sortie[colonne])
        except MontantIllisible as exc:
            raise MontantIllisible(
                exc.valeur,
                f"table '{table}', colonne '{colonne}': {exc.motif}",
            ) from exc
    return sortie

def _valider_origine(table: str, ligne: dict[str, str]) -> None:
    valeur = (ligne.get("origine") or "").strip()
    if valeur in gouvernance_store.ORIGINES:
        return
    if not valeur:
        raise ValueError(
            f"table '{table}': 'origine' est vide. Elle entre dans la cle "
            "primaire et decide si une re-extraction a le droit d'effacer la "
            f"ligne. Attendu l'une de {sorted(gouvernance_store.ORIGINES)}."
        )
    raise ValueError(
        f"table '{table}': origine inconnue {valeur!r}. Attendu l'une de "
        f"{sorted(gouvernance_store.ORIGINES)}. `origine` entre dans la cle "
        "primaire: une valeur nouvelle ne signale rien, elle fabrique un "
        "second objet pour un seul fait - deux lignes dans la matrice pour un "
        "acte, et son montant compte deux fois."
    )


def _normaliser_dates(table: str, ligne: dict[str, str]) -> None:
    for colonne in COLONNES_DATE.get(table, ()):
        if colonne not in ligne:
            continue
        try:
            ligne[colonne] = date_iso(ligne[colonne])
        except DateNonOrdonnable as exc:
            raise ValueError(f"table '{table}', colonne '{colonne}': {exc}") from exc


def _refuser_les_cles_en_double(
    table: str, cles: Sequence[str], lignes: Sequence[dict[str, str]]
) -> None:
    collisions = gouvernance_store.collisions_de_cle(lignes, cles)
    if collisions:
        cle, combien = next(iter(collisions.items()))
        raise ValueError(
            f"table '{table}': {combien} lignes du meme lot portent la cle "
            f"{dict(zip(cles, cle))}. L'ecriture en garderait une et jetterait "
            "les autres sans le dire. Deux faits distincts reclament ici la "
            "meme identite: c'est un numero, un sous-numero ou une date a "
            f"departager. Cles en collision dans ce lot: {len(collisions)}."
        )


def ecrire(
    instance: Any,
    table: str,
    lignes: Sequence[dict[str, str]],
    doc_ids: Sequence[str],
    *,
    relations: Sequence[str] | None = None,
) -> int:
    if table not in TABLES:
        raise ValueError(f"Table inconnue pour le lot actes: {table}")
    colonnes, cles, _ = TABLES[table]
    connues = set(colonnes)
    lignes = [dict(ligne) for ligne in lignes]
    for ligne in lignes:
        inconnues = sorted(set(ligne) - connues)
        if inconnues:
            raise ValueError(
                f"table '{table}': colonnes inconnues {inconnues}. "
                "Un champ non declare serait ecrit nulle part et perdu en silence."
            )
        _valider_vocabulaire(table, ligne)
        _valider_recherche(table, ligne)
        ligne.update(_normaliser_montants(table, ligne))
        _normaliser_dates(table, ligne)
    _refuser_les_cles_en_double(table, cles, lignes)
    preparer(instance)
    lectures.oublier()
    return gouvernance_store.remplacer_pour_documents(
        instance, colonnes, lignes, doc_ids, table=table, cles=cles, relations=relations
    )


def lire_table(instance: Any, table: str) -> list[dict[str, str]]:
    if table not in TABLES:
        raise ValueError(f"Table inconnue pour le lot actes: {table}")
    _, _, ordre = TABLES[table]
    return lectures.lire(instance, table, lambda: gouvernance_store.lire(instance, table=table, ordre=ordre))


def lire_vue(
    instance: Any,
    vue: str,
    criteres: Sequence[tuple[str, str, Any]] = (),
    *,
    ordre: str = "",
    limite: int | None = None,
) -> list[dict[str, Any]]:
    if vue not in NOMS_VUES:
        raise ValueError(f"Vue inconnue: {vue}")
    sql, params = requetes.construire_requete(
        criteres, vue=vue, ordre=ordre, limite=limite
    )
    try:
        chemin = gouvernance_store.store_path(instance)
    except GouvernanceStoreIndisponible:
        return []
    if not chemin.exists():
        return []
    rafraichir_vues(instance)
    with connexion(instance) as cx:
        try:
            curseur = cx.execute(sql, params)
        except sqlite3.OperationalError as exc:
            manquant = str(exc).split("no such table:")[-1].strip()
            if "no such table" in str(exc) and manquant not in NOMS_VUES:
                return []
            raise SchemaDeGouvernanceDivergent(
                f"vue '{vue}': la lecture a echoue sur \"{exc}\" alors que les "
                "vues viennent d'etre realignees sur le code. Une liste vide "
                "ici s'afficherait comme un modele non alimente."
            ) from exc
        return [dict(row) for row in curseur]
