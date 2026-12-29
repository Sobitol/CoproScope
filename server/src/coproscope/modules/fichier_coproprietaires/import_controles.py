from collections import Counter

from . import identite, schema

REGLES = ("date_effet", "notification")


def dates(R, K):
    out = set()
    for t in schema.chainees():
        valide = R._valide(t) if t in schema.ANNULABLES else "x.tx_id <= :K"
        for nom, definition in schema.colonnes(schema.T[t]):
            if f"date({nom}) IS {nom}" in definition:
                q = f"SELECT DISTINCT x.{nom} FROM {t} x WHERE x.{nom} IS NOT NULL AND {valide}"
                out.update(r[0] for r in R.db.execute(q, {"K": K}))
    return sorted(out)


def _en_defaut(jours, controle):
    defauts = [D for D in jours if controle(D)]
    return {"dates_en_defaut": len(defauts), "premiere": defauts[0] if defauts else None}


def _sans_detenteur(R, jours, K, regle):
    par_date = {D: R.lots_sans_detenteur(D, K, regle) for D in jours}
    return {**_en_defaut(jours, par_date.get), "lots": len(set().union(*par_date.values()))}


def _cles_non_controlees(R, jours, K):
    cles = {D: R.cles_a(D, K) for D in jours}
    return {"dates_sans_cle": sum(1 for D in jours if not cles[D]),
            "dates_cle_sans_base": sum(1 for D in jours if any(R.base_cle(c, D, K) is None for c in cles[D]))}


def egalites_de_coordonnees(R, K):
    q = (f"SELECT count(*) FROM (SELECT 1 FROM coordonnees x WHERE {R._valide('coordonnees')} "
         "GROUP BY x.personne_id, x.type, COALESCE(x.date_effet, x.date_piece) HAVING count(*) > 1)")
    return R.db.execute(q, {"K": K}).fetchone()[0]


def attestations_en_conflit(R, K):
    n = 0
    for t in schema.REFERENCABLES:
        dits = [c for c in schema.DITS if c in dict(schema.colonnes(schema.T[t]))]
        if not dits:
            continue
        conflit = " OR ".join(f"count(DISTINCT NULLIF({c}, '{schema.ABSENCE}')) > 1" for c in dits)
        q = (f"SELECT count(*) FROM (SELECT cle FROM (SELECT ligne_cible AS cle, 0 AS vivante, {', '.join(dits)} FROM refs "
             f"WHERE table_cible = '{t}' AND tx_id <= :K UNION ALL SELECT CAST(x.ligne_id AS TEXT), 1, "
             f"{', '.join('x.' + c for c in dits)} FROM {t} x WHERE {R._valide(t)}) "
             f"GROUP BY cle HAVING max(vivante) = 1 AND ({conflit}))")
        n += R.db.execute(q, {"K": K}).fetchone()[0]
    return n


def controler(R, K):
    with R.memoire():
        jours = dates(R, K)
        out = {f"parts ({regle})": _en_defaut(jours, lambda D, r=regle: R.ecarts_de_parts(D, K, r)) for regle in REGLES}
        out.update({f"lots_sans_detenteur ({regle})": _sans_detenteur(R, jours, K, regle) for regle in REGLES})
        out["cles"] = {**_en_defaut(jours, lambda D: R.ecarts_de_cles(D, K)), **_cles_non_controlees(R, jours, K)}
        out["orphelins"] = len(R.orphelins(K))
        out["coordonnees_a_egalite"] = egalites_de_coordonnees(R, K)
        out["attestations_en_conflit"] = attestations_en_conflit(R, K)
    return out


def valeurs_nouvelles(R, tx):
    out = Counter()
    for table, col in identite.LIBELLES_OUVERTS.items():
        q = f"SELECT count(*) FROM (SELECT {col} FROM {table} WHERE tx_id = ? EXCEPT SELECT {col} FROM {table} WHERE tx_id < ?)"
        n = R.db.execute(q, (tx, tx)).fetchone()[0]
        if n:
            out[f"{table}.{col}"] = n
    return out
