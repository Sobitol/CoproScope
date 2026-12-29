from __future__ import annotations

import functools, hashlib, sqlite3
from types import MappingProxyType

from .schema import schema_sql

VERSIONS = MappingProxyType({
    "b584c0cd71b7e35f40972afbfae580830419b3781d19061212a380d519883567": 1,
    "12d731676a059542b48234f92e7ba2ffb148acb4b1cc38b4f4a66137cd5955cd": 2,
    "bb9d7cd38f8e4aed555bbf046bf820a16fc37db19475420362a8c95b4e44feac": 3,
})
HISTOIRE = "migrations_schema"
COMMANDE = "coprocs fichier migrer"
LIGNE = f"{COMMANDE} --instance-root <dossier de l'instance> --auteur <rôle> --garde <dossier de garde>"
CODE_NON_DECLARE = "le schéma du code n'est déclaré dans aucune version : ajouter sa ligne à VERSIONS"


class RegistreIncompatible(sqlite3.DatabaseError):
    code = "SCHEMA_INCONNU"


class RegistreAMigrer(RegistreIncompatible):
    code = "REGISTRE_A_MIGRER"


class RegistrePlusRecentQueLeCode(RegistreIncompatible):
    code = "PLUS_RECENT_QUE_LE_CODE"


class SchemaDuRegistreInconnu(RegistreIncompatible):
    code = "SCHEMA_INCONNU"


def raison_du_registre(erreur):
    if isinstance(erreur, RegistreIncompatible):
        return str(erreur)
    return f"registre indisponible ({type(erreur).__name__})"


def _normal(sql):
    return " ".join(sql.split())


def empreinte_regle(sql):
    return None if sql is None else hashlib.sha256(_normal(sql).encode()).hexdigest()


def empreinte_schema(db, base="main"):
    h = hashlib.sha256()
    for typ, nom, sql in db.execute(f"SELECT type, name, sql FROM {base}.sqlite_master WHERE sql IS NOT NULL "
                                    "AND name NOT LIKE 'sqlite_%' ORDER BY type, name"):
        h.update(f"{typ}\t{nom}\t{_normal(sql)}\n".encode())
    return h.hexdigest()


def version(db, base="main"):
    emp = empreinte_schema(db, base)
    return VERSIONS.get(emp), emp


@functools.lru_cache(maxsize=8)
def _empreinte_du_texte(sql):
    db = sqlite3.connect(":memory:")
    try:
        db.executescript(f"BEGIN;\n{sql}\nCOMMIT;")
        return empreinte_schema(db)
    finally:
        db.close()


def empreinte_du_code():
    return _empreinte_du_texte(schema_sql())


def histoire(db, base="main"):
    if not db.execute(f"SELECT 1 FROM {base}.sqlite_master WHERE type = 'table' AND name = ?", (HISTOIRE,)).fetchone():
        return None
    r = db.execute(f"SELECT version_apres, empreinte_apres FROM {base}.{HISTOIRE} ORDER BY ligne_id DESC LIMIT 1").fetchone()
    return None if r is None else (r[0], r[1])


def controler_a_l_ouverture(db):
    emp_code = empreinte_du_code()
    n, emp = version(db)
    if emp == emp_code:
        return
    m = VERSIONS.get(emp_code)
    if m is None:
        raise RuntimeError(CODE_NON_DECLARE)
    if n is not None and n < m:
        raise RegistreAMigrer(f"registre à la version {n}, code à la version {m} : le migrer par « {LIGNE} », "
                              "essai d'abord, la même ligne suivie de --essai")
    h = histoire(db) if n is None else (n, emp)
    if h is not None and h[0] > m:
        raise RegistrePlusRecentQueLeCode(f"registre à la version {h[0]}, plus récente que celle du code ({m}) : "
                                          "l'ouvrir avec un code à jour")
    raise SchemaDuRegistreInconnu("schéma du registre inconnu du code : aucune version déclarée ne lui correspond, et "
                                  "rien n'y est lu ni écrit ; le garder tel quel et le signaler avec son empreinte "
                                  f"({emp[:16]})")
