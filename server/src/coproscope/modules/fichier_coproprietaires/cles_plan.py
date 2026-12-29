from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field

from . import cles
from .cles_feuille import LISIBLES, Refus

ORIGINE = "EXTRAIT"


@dataclass
class Plan:
    empreinte: str
    deja: int | None = None
    definissante: bool | None = None
    refus: list = field(default_factory=list)
    source: dict | None = None
    cles_a_creer: list = field(default_factory=list)
    etats_a_etendre: list = field(default_factory=list)
    lots_a_creer: list = field(default_factory=list)
    annuler: list = field(default_factory=list)
    retenues: list = field(default_factory=list)
    confirmations: Counter = field(default_factory=Counter)
    contradictions: list = field(default_factory=list)
    non_retenues: Counter = field(default_factory=Counter)
    temoins_sans_valeur: Counter = field(default_factory=Counter)
    ancres_sans_date: list = field(default_factory=list)
    deja_connus: Counter = field(default_factory=Counter)
    etats_de_temoin_differents: list = field(default_factory=list)


def empreinte_feuille(R, canon):
    alea = R.alea_racine()
    return hashlib.sha256((bytes.fromhex(alea) if alea else b"") + canon).hexdigest()


def _depart(ligne):
    return ligne["date_effet"] if ligne["date_effet"] is not None else ligne["date_piece"]


def _ligne_de(position):
    return position.split(".")[0]


def planifier(R, K, feuille):
    p = feuille.piece
    plan = Plan(empreinte_feuille(R, feuille.canon))
    deja = R.db.execute("SELECT min(tx_id) FROM lectures_cles WHERE empreinte_feuille = ? AND tx_id <= ?",
                        (plan.empreinte, K)).fetchone()[0]
    if deja is not None:
        plan.deja = deja
        return plan
    sid, depart = p["source_id"], p["valent_depuis"] or p["date_piece"]
    sources = set(R._ancres("sources", K))
    _source(plan, p, sources)
    plan.definissante = _definissante(R, K, plan, p, sources)
    autre = R.db.execute(f"SELECT 1 FROM lectures_cles x WHERE x.empreinte_piece = :e AND x.source_id <> :s "
                         f"AND {R._valide('lectures_cles')} LIMIT 1", {"e": p["empreinte_piece"], "s": sid, "K": K})
    if autre.fetchone():
        plan.refus.append(Refus("PIECE_DEJA_IMPORTEE_SOUS_AUTRE_SOURCE", "piece", "empreinte_piece"))
    remplacees = _reextraction(R, K, sid, plan)
    _cles(R, K, feuille, plan, sources | {sid}, depart, R._sources_definissantes(K))
    lots = _lots(R, K, feuille, plan)
    registre = {c: _du_registre(R, K, c, remplacees) for c in feuille.cles}
    _portees(feuille, plan, lots, registre)
    if not plan.refus:
        _decider(feuille, plan, registre, depart, R._sources_definissantes(K))
    return plan


def _source(plan, p, sources):
    if p["source_id"] in sources:
        plan.deja_connus["source"] += 1
    elif p["creer_source"]:
        plan.source = {"source_id": p["source_id"], "nature": p["nature"], "date_piece": p["date_piece"],
                       "intitule": p["intitule"]}
    else:
        plan.refus.append(Refus("SOURCE_INCONNUE", "piece", "source_id"))


def _definissante(R, K, plan, p, sources):
    if p["source_id"] not in sources:
        return p["nature"] in cles.DEFINISSANTES
    natures = {e["nature"] for e in R._lignes_valides("sources_etats", "x.source_id = :s", {"s": p["source_id"], "K": K})}
    if p["nature"] not in natures:
        plan.refus.append(Refus("NATURE_DISCORDANTE", "piece", "nature"))
    return p["source_id"] in R._sources_definissantes(K)


def _reextraction(R, K, sid, plan):
    lectures = R._lignes_valides("lectures_cles", "x.source_id = :s AND x.origine = :o", {"s": sid, "o": ORIGINE, "K": K})
    txs = {l["tx_id"] for l in lectures}
    valeurs = [v for v in R._lignes_valides("lots_copropriete", "x.source_id = :s AND x.origine = :o",
                                            {"s": sid, "o": ORIGINE, "K": K}) if v["tx_id"] in txs]
    plan.annuler = [("lectures_cles", l["ligne_id"]) for l in lectures] + [("lots_copropriete", v["ligne_id"]) for v in valeurs]
    return {"lectures_cles": {l["ligne_id"] for l in lectures}, "lots_copropriete": {v["ligne_id"] for v in valeurs}}


def _en_place(etat, definies):
    return (("source_id", etat["source_id"]), ("depart", _depart(etat)), ("definissante", etat["source_id"] in definies),
            ("base", etat["base_tantiemes"]), ("base_englobante", etat["base_englobante"]))


def _valeur_en_place(valeur):
    return (("source_id", valeur["source_id"]), ("depart", _depart(valeur)), ("definissante", False),
            ("tantiemes", valeur["tantiemes"]))


def _cles(R, K, feuille, plan, sources, depart, definies):
    ancres = set(R._ancres("cles_repartition", K))
    for k in feuille.cles.values():
        if k.base_lue.startswith("piece:") and k.base_lue[len("piece:"):] not in sources:
            plan.refus.append(Refus("BASE_NON_LUE", k.position, "base_lue"))
        neuve = k.cle not in ancres
        etats = [] if neuve else R._lignes_valides("cles_etats", "x.cle_repartition = :c", {"c": k.cle, "K": K})
        du_reglement = [e for e in etats if e["source_id"] in definies]
        temoins = [e for e in etats if e["source_id"] not in definies]

        def differe(e, k=k):
            return (e["base_tantiemes"], e["base_englobante"]) != (k.base, k.base_englobante)
        ecarts = [e for e in temoins if differe(e)]
        if ecarts:
            plan.etats_de_temoin_differents.append((k.position, k.cle, tuple(_en_place(e, definies) for e in ecarts)))
        discordants = [e for e in du_reglement if differe(e)]
        ecrit = not du_reglement or depart < min(_depart(e) for e in du_reglement)
        au_meme_depart = [e for e in temoins if _depart(e) == depart]
        if discordants:
            plan.refus.append(Refus("BASE_DISCORDANTE", k.position, "base",
                                    en_place=tuple(_en_place(e, definies) for e in discordants)))
        elif not etats and k.libelle is None:
            plan.refus.append(Refus("CLE_INCONNUE", k.position, "cle"))
        elif not plan.definissante and not etats:
            plan.refus.append(Refus("CREATION_PAR_UN_TEMOIN", k.position, "creer_cle"))
        elif not plan.definissante:
            plan.deja_connus["cles"] += 1
        elif neuve:
            plan.cles_a_creer.append(k)
            if feuille.piece["valent_depuis"] is None:
                plan.ancres_sans_date.append(k.position)
        elif ecrit and au_meme_depart:
            plan.refus.append(Refus("ETAT_D_UN_TEMOIN_AU_MEME_DEPART", k.position, "base",
                                    en_place=tuple(_en_place(e, definies) for e in au_meme_depart)))
        elif ecrit:
            dernier = max(etats, key=lambda e: (_depart(e), e["ligne_id"]))["libelle"] if etats else k.libelle
            plan.etats_a_etendre.append((k, dernier))
        else:
            plan.deja_connus["cles"] += 1


def _lots(R, K, feuille, plan):
    existants = set(R._ancres("lots", K))
    for lot, attributs in feuille.lots_a_creer.items():
        if lot in existants:
            plan.deja_connus["lots"] += 1
            continue
        if not plan.definissante:
            plan.refus.append(Refus("CREATION_PAR_UN_TEMOIN", attributs["position"], "lot"))
            continue
        plan.lots_a_creer.append((lot, {c: v for c, v in attributs.items() if c != "position"}))
        if feuille.piece["valent_depuis"] is None:
            plan.ancres_sans_date.append(attributs["position"])
    lots = existants | set(feuille.lots_a_creer)
    vus = set()
    for lu in feuille.lectures:
        for lot, position in ([(lu.lot, _ligne_de(lu.position))] if lu.lot else [(x, lu.position) for x in lu.lots]):
            if lot not in lots and (lot, position) not in vus:
                vus.add((lot, position))
                plan.refus.append(Refus("LOT_INCONNU", position, "lot" if lu.lot else "portee"))
    return lots


def _du_registre(R, K, cle, remplacees):
    lectures, valeurs = {}, {}
    for l in R._lignes_valides("lectures_cles", "x.cle_repartition = :c AND x.nature = 'cellule'", {"c": cle, "K": K}):
        if l["ligne_id"] not in remplacees["lectures_cles"]:
            lectures.setdefault(l["lot_id"], []).append(l)
    for v in R._lignes_valides("lots_copropriete", "x.cle_repartition = :c", {"c": cle, "K": K}):
        if v["ligne_id"] not in remplacees["lots_copropriete"]:
            valeurs.setdefault(v["lot_id"], []).append(v)
    return lectures, valeurs


def _portees(feuille, plan, lots, registre):
    cellules = {(lu.cle, lu.lot) for lu in feuille.lectures if lu.nature == "cellule"}
    for lu in feuille.lectures:
        if lu.portee != "lots":
            continue
        lectures, valeurs = registre[lu.cle]
        if any(lot in lots and (lu.cle, lot) not in cellules and lot not in lectures and lot not in valeurs
               for lot in lu.lots):
            plan.refus.append(Refus("PORTEE_VIDE", lu.position, "portee"))


def _decider(feuille, plan, registre, depart, definies):
    for lu in feuille.lectures:
        if lu.nature != "cellule":
            continue
        if not lu.lisible:
            plan.non_retenues[(lu.cle, lu.etat)] += 1
            continue
        lectures, valeurs = registre[lu.cle]
        autres = sorted({l["valeur"] for l in lectures.get(lu.lot, ()) if l["etat_lecture"] in LISIBLES
                         and l["source_id"] in definies} - {lu.valeur})
        retenues = [v for v in valeurs.get(lu.lot, []) if v["source_id"] in definies]
        au_meme_depart = [v for v in valeurs.get(lu.lot, []) if v["source_id"] not in definies and _depart(v) == depart]
        if autres or any(v["tantiemes"] != lu.valeur for v in retenues):
            plan.contradictions.append({
                "position": lu.position, "lot": lu.lot, "cle": lu.cle, "valeur_lue": lu.valeur,
                "valeurs_retenues": [{"valeur": v["tantiemes"], "source_id": v["source_id"], "depart": _depart(v)}
                                     for v in retenues],
                "lectures": autres})
        elif not retenues and not plan.definissante:
            plan.temoins_sans_valeur[lu.cle] += 1
        elif plan.definissante and (not retenues or depart < min(_depart(v) for v in retenues)) and au_meme_depart:
            plan.refus.append(Refus("VALEUR_D_UN_TEMOIN_AU_MEME_DEPART", lu.position, "valeur",
                                    en_place=tuple(_valeur_en_place(v) for v in au_meme_depart)))
        elif not retenues:
            plan.retenues.append((lu, False))
        elif plan.definissante and depart < min(_depart(v) for v in retenues):
            plan.retenues.append((lu, True))
        else:
            plan.confirmations[(lu.cle, min(retenues, key=lambda v: (_depart(v), v["ligne_id"]))["source_id"])] += 1
