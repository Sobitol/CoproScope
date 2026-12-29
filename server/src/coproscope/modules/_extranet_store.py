from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from typing import Any, Iterator, Sequence

from ..vault import gouvernance_store
from ..vault.gouvernance_store import (
    GouvernanceStoreIndisponible,
    store_path,
)
from ._extranet_schema import (
    CLOTURES,
    ETATS_RUBRIQUE,
    INDEX,
    ORIGINE_CORRIGE,
    TABLES,
)

TABLE_PASSAGES = "extranet_passages"
TABLE_RUBRIQUES = "extranet_rubriques"
TABLE_PIECES = "extranet_pieces"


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
            cx.execute(f'CREATE INDEX IF NOT EXISTS {nom} ON "{table}" ({champs})')


def _ecrire(instance: Any, table: str, lignes: Sequence[dict[str, str]]) -> int:
    colonnes, cles, _ = TABLES[table]
    connues = set(colonnes)
    for ligne in lignes:
        inconnues = sorted(set(ligne) - connues)
        if inconnues:
            raise ValueError(
                f"table '{table}': colonnes inconnues {inconnues}. "
                "Un champ non declare serait perdu en silence."
            )
        for champ, permis in (("etat", ETATS_RUBRIQUE), ("cloture", CLOTURES)):
            valeur = ligne.get(champ)
            if valeur is not None and valeur not in permis:
                raise ValueError(
                    f"table '{table}': valeur inconnue pour '{champ}': "
                    f"{valeur!r}. Valeurs declarees: {list(permis)}."
                )
    return gouvernance_store.remplacer_pour_documents(
        instance, colonnes, lignes, (), table=table, cles=cles
    )


def _existe(instance: Any, passage_id: str) -> bool:
    return any(
        p.get("passage_id") == passage_id for p in _lire(instance, TABLE_PASSAGES)
    )


def _effacer_passage(instance: Any, passage_id: str) -> None:
    with connexion(instance) as cx, cx:
        for table in (TABLE_PIECES, TABLE_RUBRIQUES, TABLE_PASSAGES):
            try:
                cx.execute(
                    f'DELETE FROM "{table}" WHERE passage_id = ? AND origine <> ?',
                    (passage_id, ORIGINE_CORRIGE),
                )
            except sqlite3.OperationalError:
                pass


def ecrire_passage(
    instance: Any,
    passage: dict[str, str],
    rubriques: Sequence[dict[str, str]],
    pieces: Sequence[dict[str, str]],
    *,
    remplacer: bool = False,
) -> dict[str, int]:
    if not passage.get("passage_id"):
        raise ValueError("Un passage doit porter un `passage_id`.")
    if not passage.get("debut"):
        raise ValueError(
            "Un passage doit porter un `debut`. Sans horodatage, deux passages "
            "ne sont pas ordonnables et la comparaison peut s'inverser."
        )
    if not rubriques:
        raise ValueError(
            "Un passage sans couverture ne permet de conclure aucune absence. "
            "Declarer au moins une rubrique, meme NON_EXPLOREE."
        )
    preparer(instance)
    humaine = passage.get("origine") == ORIGINE_CORRIGE
    if _existe(instance, passage["passage_id"]) and not remplacer and not humaine:
        raise ValueError(
            f"Le passage {passage['passage_id']!r} existe deja. "
            "Passer `remplacer=True` pour le reecrire - ses lignes machine "
            "seront remplacees, ses corrections humaines conservees."
        )
    if remplacer:
        _effacer_passage(instance, passage["passage_id"])
    return {
        "passages": _ecrire(instance, TABLE_PASSAGES, [passage]),
        "rubriques": _ecrire(instance, TABLE_RUBRIQUES, list(rubriques)),
        "pieces": _ecrire(instance, TABLE_PIECES, list(pieces)),
    }


def _lire(instance: Any, table: str) -> list[dict[str, str]]:
    _, _, ordre = TABLES[table]
    return gouvernance_store.lire(instance, table=table, ordre=ordre)


def lister_passages(instance: Any) -> list[dict[str, str]]:
    return _lire(instance, TABLE_PASSAGES)


def lire_passage(instance: Any, passage_id: str) -> dict[str, Any]:
    entetes = [p for p in _lire(instance, TABLE_PASSAGES) if p.get("passage_id") == passage_id]
    return {
        "passage": entetes[0] if entetes else {},
        "rubriques": [
            r for r in _lire(instance, TABLE_RUBRIQUES) if r.get("passage_id") == passage_id
        ],
        "pieces": [
            p for p in _lire(instance, TABLE_PIECES) if p.get("passage_id") == passage_id
        ],
    }


def deux_derniers(instance: Any) -> tuple[str, str]:
    passages = lister_passages(instance)
    if not passages:
        return "", ""
    if len(passages) == 1:
        return "", passages[0].get("passage_id", "")
    return passages[1].get("passage_id", ""), passages[0].get("passage_id", "")
