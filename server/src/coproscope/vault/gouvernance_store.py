from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

GOUVERNANCE_DB_FILE = "gouvernance.sqlite3"

ORIGINE_EXTRAIT = "EXTRAIT"
ORIGINE_CORRIGE = "CORRIGE_HUMAIN"

ORIGINES = (ORIGINE_EXTRAIT, ORIGINE_CORRIGE)

COLONNES_REQUISES = ("doc_id", "origine")


class GouvernanceStoreIndisponible(RuntimeError):
    pass


class SchemaDeGouvernanceDivergent(RuntimeError):
    pass


def _vault_local_root(instance: Any) -> Path | None:
    settings = instance.settings()
    vault = settings.get("vault") or settings.get("coffre") or {}
    if not isinstance(vault, dict):
        return None
    local = vault.get("local_root") or vault.get("local") or vault.get("cache_root")
    if not local:
        return None
    return instance.resolve_path(str(local))


def store_path(instance: Any) -> Path:
    racine = _vault_local_root(instance)
    if racine is None:
        raise GouvernanceStoreIndisponible(
            "Le coffre local n'est pas declare dans instance.yml (settings.vault.local_root)."
        )
    return Path(racine) / GOUVERNANCE_DB_FILE


def _connect(chemin: Path) -> sqlite3.Connection:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(chemin))
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def connexion(instance: Any) -> Iterator[sqlite3.Connection]:
    with closing(_connect(store_path(instance))) as connection:
        yield connection


TABLE_RESOLUTIONS = "resolutions"
CLES_RESOLUTIONS = ("resolution_id", "etat", "origine")


def ensure_schema(
    connection: sqlite3.Connection,
    colonnes: Sequence[str],
    *,
    table: str = TABLE_RESOLUTIONS,
    cles: Sequence[str] = CLES_RESOLUTIONS,
) -> None:
    champs = ", ".join(f'"{nom}" TEXT' for nom in colonnes)
    cle = ", ".join(f'"{nom}"' for nom in cles)
    index = ""
    for colonne in ("doc_id", "ag_id"):
        if colonne in colonnes:
            index += (
                f'CREATE INDEX IF NOT EXISTS idx_{table}_{colonne} '
                f'ON "{table}"("{colonne}");\n'
            )
    connection.executescript(
        f"""
        CREATE TABLE IF NOT EXISTS "{table}" ({champs},
            PRIMARY KEY ({cle})
        );
        {index}
        """
    )
    _rattraper_colonnes(connection, colonnes, table=table)
    _verifier_cle(connection, cles, table=table)


def _rattraper_colonnes(
    connection: sqlite3.Connection, colonnes: Sequence[str], *, table: str
) -> None:
    existantes = {
        row["name"] for row in connection.execute(f'PRAGMA table_info("{table}")')
    }
    for nom in colonnes:
        if nom not in existantes:
            connection.execute(f'ALTER TABLE "{table}" ADD COLUMN "{nom}" TEXT')


def _verifier_cle(
    connection: sqlite3.Connection, cles: Sequence[str], *, table: str
) -> None:
    reelle = tuple(
        row["name"]
        for row in sorted(
            (r for r in connection.execute(f'PRAGMA table_info("{table}")') if r["pk"]),
            key=lambda r: r["pk"],
        )
    )
    if reelle and reelle != tuple(cles):
        raise SchemaDeGouvernanceDivergent(
            f"table '{table}': la base porte la cle primaire {reelle}, le code "
            f"declare {tuple(cles)}. `CREATE TABLE IF NOT EXISTS` ne recree pas "
            "une table existante: ecrire malgre l'ecart ferait ecraser en "
            "silence des lignes que la cle du code distingue. Reconstruire la "
            "table ou revenir a la cle de la base."
        )


def collisions_de_cle(
    lignes: Iterable[dict[str, str]],
    cles: Sequence[str] = CLES_RESOLUTIONS,
) -> dict[tuple[str, ...], int]:
    vues: dict[tuple[str, ...], int] = {}
    for ligne in lignes:
        cle = tuple(str(ligne.get(nom, "") or "") for nom in cles)
        vues[cle] = vues.get(cle, 0) + 1
    return {cle: n for cle, n in vues.items() if n > 1}


def remplacer_pour_documents(
    instance: Any,
    colonnes: Sequence[str],
    lignes: Iterable[dict[str, str]],
    doc_ids: Sequence[str],
    *,
    table: str = TABLE_RESOLUTIONS,
    cles: Sequence[str] = CLES_RESOLUTIONS,
    relations: Sequence[str] | None = None,
) -> int:
    manquantes = [nom for nom in COLONNES_REQUISES if nom not in colonnes]
    if manquantes:
        raise ValueError(
            f"table '{table}': colonnes requises absentes {manquantes}. "
            "`doc_id` identifie le document d'origine, `origine` protege les "
            "lignes CORRIGE_HUMAIN du remplacement."
        )
    if relations is not None:
        if not relations:
            raise ValueError(
                f"table '{table}': `relations` vide. Une liste vide ne dit pas si "
                "le remplacement efface tout ou rien: dire ce que l'ecrivain possede."
            )
        if "relation" not in colonnes:
            raise ValueError(
                f"table '{table}': `relations` demandee mais la table ne porte pas "
                "la colonne `relation`. Le remplacement ne saurait pas quoi borner."
            )
    elif "relation" in colonnes and doc_ids:
        raise ValueError(
            f"table '{table}': porte une colonne `relation`, donc plusieurs ecrivains y ecrivent pour un meme "
            "document, et un remplacement sans `relations` effacerait les lignes de TOUS. Dire ce que "
            "l'ecrivain possede: `relations=` (`ECRIVAIN_DES_RELATIONS`). Sans document a effacer, "
            "rien ne s'efface et la borne n'est pas exigee."
        )
    chemin = store_path(instance)
    lignes = list(lignes)
    with closing(_connect(chemin)) as connection, connection:
        ensure_schema(connection, colonnes, table=table, cles=cles)
        if doc_ids:
            marques = ",".join("?" for _ in doc_ids)
            borne = ""
            valeurs: tuple[str, ...] = (*doc_ids, ORIGINE_CORRIGE)
            if relations is not None:
                borne = " AND relation IN (" + ",".join("?" for _ in relations) + ")"
                valeurs = (*valeurs, *relations)
            connection.execute(
                f'DELETE FROM "{table}" WHERE doc_id IN ({marques}) AND origine <> ?{borne}',
                valeurs,
            )
        if lignes:
            champs = ",".join(f'"{nom}"' for nom in colonnes)
            valeurs = ",".join("?" for _ in colonnes)
            connection.executemany(
                f'INSERT OR REPLACE INTO "{table}" ({champs}) VALUES ({valeurs})',
                [tuple(ligne.get(nom, "") for nom in colonnes) for ligne in lignes],
            )
    return len(lignes) - sum(n - 1 for n in collisions_de_cle(lignes, cles).values())


def lire(
    instance: Any,
    *,
    table: str = TABLE_RESOLUTIONS,
    ordre: str = "ag_id DESC, CAST(position AS INTEGER)",
) -> list[dict[str, str]]:
    try:
        chemin = store_path(instance)
    except GouvernanceStoreIndisponible:
        return []
    if not chemin.exists():
        return []
    with closing(_connect(chemin)) as connection:
        try:
            curseur = connection.execute(f'SELECT * FROM "{table}" ORDER BY {ordre}')
        except sqlite3.OperationalError as exc:
            if "no such table" in str(exc):
                return []
            raise SchemaDeGouvernanceDivergent(
                f"table '{table}': la lecture a echoue sur \"{exc}\" alors que "
                f"la table existe. Tri demande: {ordre!r}. Une liste vide ici "
                "serait indiscernable d'un registre vide, et l'ecran "
                "accuserait la source au lieu du schema."
            ) from exc
        return [{cle: (row[cle] or "") for cle in row.keys()} for row in curseur]
