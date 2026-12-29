from fractions import Fraction

SOMMES = {"pleine propriété + usufruit": ("pleine_propriete", "usufruit"),
          "pleine propriété + nue-propriété": ("pleine_propriete", "nue_propriete")}
A_DESIGNER = "MANDATAIRE COMMUN À DÉSIGNER (art. 23)"


def _ecarts(totaux):
    if set(totaux) <= {"pleine_propriete"}:
        return {droit: total for droit, total in totaux.items() if total != 1}
    sommes = {f"la somme {nom}": sum((totaux.get(d, 0) for d in droits), Fraction(0)) for nom, droits in SOMMES.items()}
    return {nom: total for nom, total in sommes.items() if total != 1}


def _inconnu(ecarts):
    return "inconnu à cet état, à vérifier : " + " ; ".join(
        f"{nom} totalise {total} au lieu de 1 ({'il manque' if total < 1 else 'excédent de'} {abs(1 - total)})"
        for nom, total in sorted(ecarts.items())) + " ; écrire la vente, ou une fin avec sa pièce"


def _titulaires(dets):
    return ", ".join(f"{r['personne_id']} ({r['droit']} {r['qp_num']}/{r['qp_den']}, rattachement {r['ligne_id']})" for r in dets)


def _seul(dets):
    pids = {r["personne_id"] for r in dets}
    return min(pids) if len(pids) == 1 and {r["droit"] for r in dets} == {"pleine_propriete"} else None


def _forme(dets):
    return "en indivision" if {r["droit"] for r in dets} == {"pleine_propriete"} else "démembré"


class Calculs:
    @staticmethod
    def _total_parts(dets):
        total = {}
        for r in dets:
            total[r["droit"]] = total.get(r["droit"], 0) + Fraction(r["qp_num"], r["qp_den"])
        return total

    def parts(self, lot, D, K, regle="date_effet"):
        return self._total_parts(self.detenteurs(lot, D, K, regle))

    def ecarts_de_parts(self, D, K, regle="date_effet"):
        return [f"lot {lot} : {nom} totalise {total} au lieu de 1 ; écrire la vente, ou une fin avec sa pièce"
                for lot in self.lots_a(D, K) for nom, total in sorted(_ecarts(self.parts(lot, D, K, regle)).items())]

    def lots_sans_detenteur(self, D, K, regle="date_effet"):
        return [lot for lot in self.lots_a(D, K) if not self.detenteurs(lot, D, K, regle)]

    def _a_reclamer(self, lot, D, K, regle):
        if regle != "notification":
            return ""
        lignes = self._lignes_valides("rattachements_lot", "x.lot_id = :lot", {"lot": lot, "K": K})
        fins = self._fins("rattachements_lot", K)
        mids = {l["mutation_id"] for l in lignes} | {fins[str(l["ligne_id"])]["mutation_id"] for l in lignes if str(l["ligne_id"]) in fins}
        manque = []
        for m in sorted(x for x in mids if x):
            mu = self.mutation(m, K)
            if mu and not mu["notifie_syndic_le"] and (mu["date_acte"] is None or mu["date_acte"] <= D):
                manque.append(f"{m} (acte du {mu['date_acte'] or 'date inconnue'})")
        return f" ; à vérifier : notification de {', '.join(manque)} à réclamer" if manque else ""

    def _mandataire_du_lot(self, lot, pids, D, K):
        for p in sorted(pids):
            r = self._dernier_etat("liens_personnes", "x.personne_id = :p AND x.type_lien = 'mandataire_commun' AND x.lot_id = :lot "
                                   f"AND (x.lie_id IS NULL OR {self._ancre_valide('personnes', 'x', 'lie_id')})",
                                   {"p": p, "lot": lot, "D": D, "K": K})
            if r and r[0]["lie_id"]:
                return f"{r[0]['lie_id']} (mandataire_commun)"
        return None

    def _votant_du_lot(self, lot, dets, D, K):
        par = {}
        for r in dets:
            par.setdefault(r["droit"], set()).add(r["personne_id"])
        accord = self._mandataire_du_lot(lot, {r["personne_id"] for r in dets}, D, K)
        if accord:
            return accord
        pp, nue = par.get("pleine_propriete", set()), par.get("nue_propriete", set())
        if "usufruit" in par or nue:
            return f"{min(nue)} (nu-propriétaire, art. 23)" if len(nue) == 1 and not pp else A_DESIGNER
        return f"{min(pp)} (propriétaire, art. 23)" if len(pp) == 1 else A_DESIGNER

    def _lot_a_calculer(self, lot, D, K, p):
        t = self.tantiemes(lot, p["cle"], D, K)
        dets = self.detenteurs(lot, D, K, p["regle_detenteur"])
        note = self._a_reclamer(lot, D, K, p["regle_detenteur"])
        if t is None or not dets:
            return t, dets, "inconnu à cet état" + note, note
        ecarts = _ecarts(self._total_parts(dets))
        return t, dets, (_inconnu(ecarts) + note) if ecarts else None, note

    def _appel_de_fonds_v1(self, D, K, p):
        base = self.base_cle(p["cle"], D, K)
        lignes = []
        for lot in self.lots_a(D, K):
            t, dets, inconnu, note = self._lot_a_calculer(lot, D, K, p)
            if base is None or inconnu:
                lignes.append({"lot_id": lot, "personne_id": None, "montant_centimes": None, "detail": inconnu or "inconnu à cet état"})
                continue
            montant, seul = p["montant_centimes"] * t // base, _seul(dets)
            if seul and len(dets) == 1:
                r = dets[0]
                detail = f"{t}/{base} x {r['qp_num']}/{r['qp_den']} ; rattachement {r['ligne_id']} (tx {r['tx_id']})"
            elif seul:
                detail = f"{t}/{base} ; titulaire seul, en plusieurs rattachements : {_titulaires(dets)}"
            else:
                detail = (f"{t}/{base} ; lot {_forme(dets)}, un seul montant ; qui le doit entre ses titulaires, aucun texte "
                          f"relu ne le fixe : à vérifier ; titulaires : {_titulaires(dets)}")
            lignes.append({"lot_id": lot, "personne_id": seul, "montant_centimes": montant, "detail": detail + note})
        return lignes

    def _feuille_presence_v1(self, D, K, p):
        lignes = []
        for lot in self.lots_a(D, K):
            t, dets, inconnu, note = self._lot_a_calculer(lot, D, K, p)
            if inconnu:
                lignes.append({"lot_id": lot, "personne_id": None, "votant": None, "voix": None, "detail": inconnu})
                continue
            seul = _seul(dets)
            if seul and len(dets) == 1:
                r = dets[0]
                detail = f"{t} tantièmes x {r['qp_num']}/{r['qp_den']} ; rattachement {r['ligne_id']}"
            elif seul:
                detail = f"{t} tantièmes ; titulaire seul, en plusieurs rattachements : {_titulaires(dets)}"
            else:
                detail = f"{t} tantièmes, comptés une fois pour le lot {_forme(dets)} ; titulaires : {_titulaires(dets)}"
            votant = self.votant(seul, D, K, lot) if seul else self._votant_du_lot(lot, dets, D, K)
            lignes.append({"lot_id": lot, "personne_id": seul, "votant": votant, "voix": t, "detail": detail + note})
        return lignes

    CALCULS = {("appel_de_fonds", "1"): "_appel_de_fonds_v1", ("feuille_presence", "1"): "_feuille_presence_v1"}

    def executer(self, nature, version, D, K, p):
        return getattr(self, self.CALCULS[(nature, version)])(D, K, p)
