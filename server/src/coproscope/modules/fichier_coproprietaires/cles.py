from __future__ import annotations

from collections import Counter
from types import MappingProxyType

LISIBLES = ("lue", "corrigee")
DEFINISSANTES = ("reglement_edd",)
CONTRADICTIONS = ("somme_superieure_a_la_base", "lecture_contredite", "total_imprime_different",
                  "base_atteinte_avec_lots_inconnus")
PARTIELS = ("lots_inconnus", "somme_inferieure_a_la_base", "base_inconnue_a_cette_date", "piece_de_definition_non_lue",
            "lot_sans_piece_de_definition", "lecture_incertaine_differente")
INFORMATIONS = ("temoin_contredit", "lot_lu_par_les_seuls_temoins", "total_non_compare",
                "total_de_cle_different_de_la_base", "base_du_temoin_differente", "valeur_de_temoin_non_retenue")
MOTIFS = CONTRADICTIONS + PARTIELS + INFORMATIONS
CHAMPS_DE_LECTURE = ("ligne_id", "lot_id", "nature", "portee", "valeur", "etat_lecture", "page", "date_effet",
                     "date_piece", "source_id", "origine", "tx_id")


def _base(etat):
    return etat["base_tantiemes"], etat["base_englobante"]


def _citee(lecture, definies):
    return {"valeur": lecture["valeur"], "etat_lecture": lecture["etat_lecture"], "source_id": lecture["source_id"],
            "page": lecture["page"], "ligne_id": lecture["ligne_id"], "definissante": lecture["source_id"] in definies}


def _depart(ligne):
    return ligne["date_effet"] if ligne["date_effet"] is not None else ligne["date_piece"]


def _derniere(lignes, D):
    avant = [l for l in lignes if D is not None and _depart(l) is not None and _depart(l) <= D]
    return max(avant, key=lambda l: (_depart(l), -l["ligne_id"]), default=None)


def _retenue(lignes, D, definies):
    return _derniere([l for l in lignes if l["source_id"] in definies], D)


def _du_temoin(lignes, D, definies):
    return _derniere([l for l in lignes if l["source_id"] not in definies], D)


class Cles:

    def _etat_retenu(self, cle, D, K):
        return _retenue(self._lignes_valides("cles_etats", "x.cle_repartition = :c", {"c": cle, "K": K}), D,
                        self._sources_definissantes(K))

    def _valeur_retenue(self, lot, cle, D, K):
        return _retenue(self._lignes_valides("lots_copropriete", "x.lot_id = :lot AND x.cle_repartition = :c",
                                             {"lot": lot, "c": cle, "K": K}), D, self._sources_definissantes(K))

    def _sources_definissantes(self, K):
        def lire():
            natures = {}
            for sid, nature in self.db.execute(f"SELECT x.source_id, x.nature FROM sources_etats x "
                                               f"WHERE {self._valide('sources_etats')}", {"K": K}):
                natures.setdefault(sid, set()).add(nature)
            return frozenset(sid for sid, n in natures.items() if n <= set(DEFINISSANTES))
        return self._garde(("sources_definissantes", K), lire)

    def _pieces_de_definition_non_lues(self, D, K):
        def lire():
            dates, lues = {}, set()
            for sid, date in self.db.execute(f"SELECT x.source_id, x.date_piece FROM sources_etats x "
                                             f"WHERE {self._valide('sources_etats')} ORDER BY x.ligne_id", {"K": K}):
                dates[sid] = date
            for table in ("lectures_cles", "lots_copropriete"):
                lues.update(sid for sid, in self.db.execute(
                    f"SELECT DISTINCT x.source_id FROM {table} x WHERE {self._valide(table)}", {"K": K}))
            return tuple((sid, dates[sid]) for sid in sorted(self._sources_definissantes(K) - lues)
                         if dates[sid] is None or D is None or dates[sid] <= D)
        return self._garde(("pieces_de_definition_non_lues", D, K), lire)

    def _lots_couverts(self, K):
        def lire():
            definies, couverts = self._sources_definissantes(K), set()
            for table, filtre in (("lots_copropriete", ""), ("lectures_cles", " AND x.nature = 'cellule'")):
                couverts.update(lot for lot, sid in self.db.execute(
                    f"SELECT DISTINCT x.lot_id, x.source_id FROM {table} x WHERE {self._valide(table)}{filtre}", {"K": K})
                    if sid in definies)
            return frozenset(couverts)
        return self._garde(("lots_couverts", K), lire)

    def _lectures_de_cle(self, cle, K):
        def lire():
            portees = {}
            for lecture_id, lot in self.db.execute(
                    "SELECT p.lecture_id, p.lot_id FROM lectures_cles_portees p JOIN lectures_cles x "
                    "ON x.ligne_id = p.lecture_id WHERE x.cle_repartition = :c AND p.tx_id <= :K ORDER BY p.ligne_id",
                    {"c": cle, "K": K}):
                portees.setdefault(lecture_id, []).append(lot)
            return tuple(MappingProxyType({**l, "lots": tuple(portees.get(l["ligne_id"], ()))})
                         for l in self._lignes_valides("lectures_cles", "x.cle_repartition = :c", {"c": cle, "K": K}))
        return self._garde(("lectures_de_cle", cle, K), lire)

    def lectures_de_cle(self, cle, K):
        return [{**{c: l[c] for c in CHAMPS_DE_LECTURE}, "lots": list(l["lots"])} for l in self._lectures_de_cle(cle, K)]

    def _retenues_de_cle(self, cle, D, K, definies):
        par_lot, sources = {}, {}
        for l in self._lignes_valides("lots_copropriete", "x.cle_repartition = :c", {"c": cle, "K": K}):
            l["depart"] = _depart(l)
            par_lot.setdefault(l["lot_id"], []).append(l)
            sources.setdefault(l["lot_id"], set()).add(l["source_id"])
        retenues = {lot: r for lot, ls in par_lot.items() if (r := _retenue(ls, D, definies)) is not None}
        du_temoin = {lot: t for lot, ls in par_lot.items() if (t := _du_temoin(ls, D, definies)) is not None}
        return retenues, sources, du_temoin

    def etat_des_cles(self, D, K):
        lots, valides = set(self.lots_a(D, K)), self._ancres_ensemble("lots", K)
        cles = self._ancres_a("cles_repartition", D, K)
        sans_piece = sorted(lots - self._lots_couverts(K))
        return [self._etat_de_cle(cle, D, K, lots, valides, sans_piece) for cle in cles]

    def _etats_de_base(self, cle, D, K, definies):
        etats = self._lignes_valides("cles_etats", "x.cle_repartition = :c", {"c": cle, "K": K})
        return _retenue(etats, D, definies), _du_temoin(etats, D, definies)

    def _etat_de_cle(self, cle, D, K, lots, valides, sans_piece):
        definies = self._sources_definissantes(K)
        du_reglement, du_temoin = self._etats_de_base(cle, D, K, definies)
        base, englobante = (du_reglement["base_tantiemes"], du_reglement["base_englobante"]) if du_reglement else (None, None)
        source_de_la_base = ({"source_id": du_reglement["source_id"], "depart": _depart(du_reglement),
                              "definissante": True} if du_reglement else None)
        source_de_la_base_du_temoin = ({"source_id": du_temoin["source_id"], "depart": _depart(du_temoin)}
                                       if du_temoin else None)
        retenues, valeurs, du_temoin_par_lot = self._retenues_de_cle(cle, D, K, definies)
        retenues = {lot: v for lot, v in retenues.items() if lot in lots}
        valeurs = {lot: sources for lot, sources in valeurs.items() if lot in lots}
        non_retenues = self._valeurs_de_temoin_non_retenues(retenues, du_temoin_par_lot, lots)
        lectures = self._lectures_de_cle(cle, K)
        cellules, hors = {}, []
        for l in lectures:
            if l["nature"] == "cellule" and l["lot_id"] in lots:
                cellules.setdefault(l["lot_id"], []).append(l)
            elif l["nature"] == "cellule":
                hors.append(l)
        inconnus, contredites, temoins_seuls = self._inconnus(cellules, retenues, valeurs, definies)
        doutes = self._incertaines_differentes(cellules, retenues, definies)
        somme = sum(v["tantiemes"] for v in retenues.values())
        totaux = [self._total(l, lots, valides, retenues, somme, inconnus, hors, definies)
                  for l in lectures if l["nature"] == "total"]
        motifs = set()
        if base is None:
            motifs.add("base_inconnue_a_cette_date")
        elif somme > base:
            motifs.add("somme_superieure_a_la_base")
        elif somme < base:
            motifs.add("somme_inferieure_a_la_base")
        elif inconnus:
            motifs.add("base_atteinte_avec_lots_inconnus")
        if inconnus:
            motifs.add("lots_inconnus")
        retenues_contredites = [l for c in contredites if c["valeur_retenue"] is not None for l in c["lectures"]]
        ecarts = [t for t in totaux if t["compare"] and t["ecart"]]
        if any(l["definissante"] for l in retenues_contredites):
            motifs.add("lecture_contredite")
        if any(t["definissante"] for t in ecarts):
            motifs.add("total_imprime_different")
        if not all(x["definissante"] for x in retenues_contredites + ecarts):
            motifs.add("temoin_contredit")
        if temoins_seuls:
            motifs.add("lot_lu_par_les_seuls_temoins")
        if any(not t["compare"] for t in totaux):
            motifs.add("total_non_compare")
        if base is not None and any(t["portee"] == "cle" and t["etat_lecture"] in LISIBLES and t["valeur"] != base
                                    for t in totaux):
            motifs.add("total_de_cle_different_de_la_base")
        par_source = Counter((v["source_id"], v["depart"]) for v in retenues.values())
        if non_retenues:
            motifs.add("valeur_de_temoin_non_retenue")
        if du_temoin is not None and du_reglement is not None and _base(du_temoin) != _base(du_reglement):
            motifs.add("base_du_temoin_differente")
        premier = min((v["depart"] for v in retenues.values()), default=None)
        non_lues = [sid for sid, date in self._pieces_de_definition_non_lues(D, K)
                    if premier is None or date is None or date > premier]
        if non_lues:
            motifs.add("piece_de_definition_non_lue")
        if sans_piece:
            motifs.add("lot_sans_piece_de_definition")
        if doutes:
            motifs.add("lecture_incertaine_differente")
        etat =("contradiction" if motifs & set(CONTRADICTIONS) else "partiel" if motifs & set(PARTIELS) else "complet")
        sur_la_cle = set(cellules) | set(retenues) | {i["lot"] for i in inconnus}
        return {"cle": cle, "base_declaree": base, "base_englobante": englobante, "source_de_la_base": source_de_la_base,
                "base_du_temoin": du_temoin["base_tantiemes"] if du_temoin else None,
                "base_englobante_du_temoin": du_temoin["base_englobante"] if du_temoin else None,
                "source_de_la_base_du_temoin": source_de_la_base_du_temoin,
                "somme_retenue": somme,
                "lots_retenus": len(retenues), "lots_inconnus": inconnus, "lectures_contredites": contredites,
                "lots_lus_par_les_seuls_temoins": temoins_seuls,
                "totaux_lus": totaux, "lots_du_registre_hors_cle": sorted(lots - sur_la_cle),
                "lectures_hors_registre": len(hors),
                "valeurs_retenues_par_source": [{"source_id": s, "depart": d, "lots": n, "definissante": s in definies}
                                                for (s, d), n in sorted(par_source.items())],
                "pieces_de_definition_non_lues": non_lues, "lots_sans_piece_de_definition": sans_piece,
                "valeurs_de_temoin_non_retenues": non_retenues,
                "lectures_incertaines_differentes": doutes,
                "etat": etat, "motifs": [m for m in MOTIFS if m in motifs]}

    @staticmethod
    def _valeurs_de_temoin_non_retenues(retenues, du_temoin, lots):
        out = []
        for lot, t in sorted(du_temoin.items()):
            r = retenues.get(lot)
            if lot in lots and (r is None or r["tantiemes"] != t["tantiemes"]):
                out.append({"lot": lot, "valeur_du_temoin": t["tantiemes"],
                            "source_du_temoin": {"source_id": t["source_id"], "depart": t["depart"]},
                            "valeur_retenue": r["tantiemes"] if r else None,
                            "source_de_la_valeur_retenue": {"source_id": r["source_id"], "depart": r["depart"]} if r
                            else None})
        return out

    @staticmethod
    def _incertaines_differentes(cellules, retenues, definies):
        doutes = []
        for lot, r in sorted(retenues.items()):
            lues = [l for l in cellules.get(lot, []) if l["etat_lecture"] == "incertaine" and l["source_id"] in definies
                    and l["valeur"] is not None and l["valeur"] != r["tantiemes"]]
            if lues:
                doutes.append({"lot": lot, "valeur_retenue": r["tantiemes"],
                               "source_de_la_valeur": {"source_id": r["source_id"], "depart": r["depart"]},
                               "lectures": [_citee(l, definies) for l in lues]})
        return doutes

    @staticmethod
    def _inconnus(cellules, retenues, valeurs, definies):
        inconnus, contredites, temoins_seuls = [], [], []
        valorises = {lot for lot, sources in valeurs.items() if sources & definies}
        for lot in sorted(set(cellules) | valorises):
            lues = cellules.get(lot, [])
            lisibles = [l for l in lues if l["etat_lecture"] in LISIBLES]
            r = retenues.get(lot)
            if r is not None:
                autres = [l for l in lisibles if l["valeur"] != r["tantiemes"]]
                if autres:
                    contredites.append({"lot": lot, "valeur_retenue": r["tantiemes"],
                                        "lectures": [_citee(l, definies) for l in autres]})
                continue
            if len({l["valeur"] for l in lisibles}) > 1:
                contredites.append({"lot": lot, "valeur_retenue": None, "lectures": [_citee(l, definies) for l in lisibles]})
            definissantes = [l for l in lues if l["source_id"] in definies]
            valeurs_definies = valeurs.get(lot, set()) & definies
            if not definissantes and not valeurs_definies:
                temoins_seuls.append({"lot": lot, "lectures": [_citee(l, definies) for l in lues]})
                continue
            lisibles = [l for l in definissantes if l["etat_lecture"] in LISIBLES]
            causes = [etat for etat in ("illisible", "incertaine")
                      if any(l["etat_lecture"] == etat for l in definissantes)]
            if len({l["valeur"] for l in lisibles}) > 1:
                causes.append("contredite")
            if valeurs_definies:
                causes.append("aucune_valeur_avant_le_depart")
            elif lisibles and "contredite" not in causes:
                causes.append("non_retenue")
            if not definissantes:
                causes.append("aucune_lecture_d_une_piece_qui_definit")
            inconnus.append({"lot": lot, "causes": causes})
        return inconnus, contredites, temoins_seuls

    @staticmethod
    def _total(l, lots, valides, retenues, somme, inconnus, hors, definies):
        t = {"ligne_id": l["ligne_id"], "portee": l["portee"], "lots": list(l["lots"]), "source_id": l["source_id"],
             "definissante": l["source_id"] in definies, "page": l["page"], "valeur": l["valeur"],
             "etat_lecture": l["etat_lecture"], "somme_retenue": None, "ecart": None, "compare": False, "motif": None}
        partiel = l["portee"] == "lots"
        cites = l["lots"] if partiel else sorted({h["lot_id"] for h in hors
                                                  if not t["definissante"] or h["source_id"] in definies})
        if l["etat_lecture"] not in LISIBLES:
            t["motif"] = f"lecture_{l['etat_lecture']}"
        elif partiel and not cites:
            t["motif"] = "portee_vide_annuler_le_total"
        elif any(lot not in valides for lot in cites):
            t["motif"] = "portee_cite_un_lot_annule"
        elif any(lot not in lots for lot in cites):
            t["motif"] = "portee_cite_un_lot_absent_a_cette_date"
        elif any(lot not in retenues for lot in cites) if partiel else inconnus:
            t["motif"] = "lots_inconnus_sur_la_portee"
        else:
            t["somme_retenue"] = sum(retenues[lot]["tantiemes"] for lot in cites) if partiel else somme
            t["ecart"], t["compare"] = l["valeur"] - t["somme_retenue"], True
        return t
