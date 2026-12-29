from __future__ import annotations

from collections import Counter
from fractions import Fraction

from . import identite, silences
from .ecran import (DROITS, DU_COLLECTIF, FORMES, MUTATIONS, NATURE_NON_ETABLIE, Lecture,
                    forme_personne, fr, fraction, libelle_personne, mot, ordre_lot)
from .import_lecture import PAR_NATURE

CHAMPS = {"civilite": "Civilité", "prenoms": "Prénoms", "nom": "Nom", "nom_naissance": "Nom de naissance",
          "forme": "Forme", "denomination": "Dénomination", "siege": "Siège", "siren": "SIREN", "intitule": "Intitulé",
          "fait_generateur": "Ce qui l'a fait naître", "mention_syndic": "Mention de la liste du syndic"}
NON_ETABLI, NON_ETABLIE = "non établi : {}", "non établie : {}"
TAISABLES_DE_LA_FICHE = silences.TAISABLES_DE_LA_FICHE


def lire(R, D, K=None, fiche=""):
    tete = R.tete()
    if tete is None:
        return {"vide": True, "D": D, "K": None, "date": fr(D)}
    K = tete["tx_id"] if K is None else K
    with R.memoire():
        vue = _Vue(Lecture(R, D, K))
        out = vue.rendre()
        out["fiche"] = vue.fiche(fiche) if fiche else None
        return out


class _Vue:
    def __init__(self, L):
        self.L = L
        R, D, K = L.R, L.D, L.K
        self.lots = sorted(R.lots_a(D, K), key=ordre_lot)
        self.cles = L.cles()
        self.infos = {lot: L.lot(lot) for lot in self.lots}
        self.dets = {lot: R.detenteurs(lot, D, K) for lot in self.lots}
        self.tant = {(lot, cle): R.tantiemes(lot, cle, D, K) for lot in self.lots for cle, _, _ in self.cles}
        self.votants = {lot: L.votant(lot, d) for lot, d in self.dets.items() if d}
        groupes = {}
        for lot in self.lots:
            if self.dets[lot]:
                groupes.setdefault(tuple(sorted({(r["personne_id"], r["droit"]) for r in self.dets[lot]})), []).append(lot)
        self.comptes = [self.compte(cle, lots) for cle, lots in groupes.items()]
        self.compte_du_lot = {lot: c for c in self.comptes for lot in c["lot_ids"]}
        self.anciens = self.lire_anciens({pid for cle in groupes for pid, _ in cle})

    def rendre(self):
        L = self.L
        natures = Counter(self.infos[lot]["nature"] for lot in self.lots)
        cles = [{"cle": c, "libelle": l, "base": b,
                 "somme": sum(self.tant[(lot, c)] for lot in self.lots if self.tant[(lot, c)] is not None),
                 "sans_valeur": [lot for lot in self.lots if self.tant[(lot, c)] is None]} for c, l, b in self.cles]
        return {
            "vide": False, "D": L.D, "K": L.K, "date": fr(L.D),
            "cles": cles,
            "generales": [c["cle"] for c in cles if not c["sans_valeur"]],
            "comptes": self.comptes,
            "lots": [self.ligne_lot(lot) for lot in self.lots],
            "anciens": self.anciens,
            "natures": [{"nature": n, "nombre": k} for n, k in sorted(natures.items(), key=lambda x: (-x[1], x[0]))],
            "controles": {"ecarts_de_parts": L.R.ecarts_de_parts(L.D, L.K),
                          "lots_sans_detenteur": L.R.lots_sans_detenteur(L.D, L.K),
                          "ecarts_de_cles": L.R.ecarts_de_cles(L.D, L.K)},
        }

    def libelle_lots(self, lots):
        groupes = {}
        for lot in lots:
            info = self.infos[lot]
            groupes.setdefault(info["nature"], []).append(f"{lot} ({info['situation']})" if info["etage"] else lot)
        return " · ".join(f"{nature} {', '.join(ids)}" for nature, ids in groupes.items())

    def tantiemes(self, lots):
        out = {}
        for cle, _, _ in self.cles:
            valeurs = [self.tant[(lot, cle)] for lot in lots]
            out[cle] = None if any(v is None for v in valeurs) else sum(valeurs)
        return out

    def ligne_lot(self, lot):
        c = self.compte_du_lot.get(lot)
        return {"lot": self.infos[lot], "tantiemes": {cle: self.tant[(lot, cle)] for cle, _, _ in self.cles},
                "compte": {"id": c["id"], "libelle": c["libelle"], "actions": c["actions"]} if c else None,
                "vote": self.votants.get(lot)}

    def titulaire(self, pid, droit, lots):
        p = self.L.personne(pid)
        parts = [{"lot": lot, "part": fraction(Fraction(r["qp_num"], r["qp_den"]))} for lot in lots for r in self.dets[lot]
                 if r["personne_id"] == pid and r["droit"] == droit and r["qp_num"] != r["qp_den"]]
        forme = forme_personne(p)
        return {"personne_id": pid, "droit": droit, "droit_libelle": mot(DROITS, droit), "libelle": libelle_personne(p),
                "nature": p["nature"] if p else None, "forme": forme,
                "forme_libelle": (p.get("forme") if p and p["nature"] == "morale" else None) or mot(FORMES, forme),
                "parts": parts}

    def compte(self, cle, lots):
        L = self.L
        titulaires = [self.titulaire(pid, droit, lots) for pid, droit in cle]
        votes = {lot: self.votants[lot] for lot in lots}
        actions = []
        sans = [lot for lot in lots if votes[lot]["personne_id"] is None]
        if sans:
            actions.append(L.action_representation(titulaires, votes[sans[0]]["repli"]))
        for t in titulaires:
            if t["nature"] == "collectif":
                actions += L.actions_parts(t)
        actions += L.actions_notification({m for lot in lots for r in self.dets[lot] if (m := L.mutation_de(r))})
        dest = titulaires[0]["personne_id"] if len(titulaires) == 1 and \
            titulaires[0]["forme"] in ("morale", NATURE_NON_ETABLIE) else votes[lots[0]]["personne_id"]
        if dest:
            actions += L.actions_courriel(dest)
        seul = len(titulaires) == 1
        return {
            "id": lots[0], "lot_ids": lots, "titulaires": titulaires,
            "libelle": titulaires[0]["libelle"] if seul else " et ".join(
                f"{t['libelle']} ({t['droit_libelle']})" for t in titulaires),
            "forme": titulaires[0]["forme"] if seul else "plusieurs",
            "forme_libelle": titulaires[0]["forme_libelle"] if seul else mot(FORMES, "plusieurs"),
            "lots_libelle": self.libelle_lots(lots), "natures": sorted({self.infos[lot]["nature"] for lot in lots}),
            "tantiemes": self.tantiemes(lots),
            "votes": self.resume_votes(votes, {t["personne_id"] for t in titulaires}),
            "destinataire": dest,
            "contact": L.contact(dest if dest else titulaires[0]["personne_id"] if seul else None),
            "actions": actions,
        }

    @staticmethod
    def resume_votes(votes, titulaires):
        par = {}
        for lot, v in votes.items():
            par.setdefault((v["personne_id"], v["titre"], v["repli"]), []).append(lot)
        return [{"personne_id": pid, "lots": lots, "titre": titre, "manque": pid is None,
                 "manque_libelle": votes[lots[0]].get("manque") or "personne n'est désigné",
                 "libelle": ("le titulaire" if pid in titulaires and not titre else votes[lots[0]]["libelle"]) if pid else ""}
                for (pid, titre, repli), lots in par.items()]

    def mutation(self, mid):
        m = self.L.R.mutation(mid, self.L.K) if mid else None
        if not m:
            return None
        return {"id": mid, "nature": mot(MUTATIONS, m["nature"]), "acte": fr(m["date_acte"]),
                "notifiee": fr(m["notifie_syndic_le"]), "notaire": m.get("notaire") or "",
                "date_acte": m["date_acte"] or "", "notifie_syndic_le": m["notifie_syndic_le"] or "",
                "libelle": f"{mot(MUTATIONS, m['nature'])}" + (f" du {fr(m['date_acte'])}" if m["date_acte"] else "")}

    def lignes_du_lot(self, lot):
        L = self.L
        fins = L.R._fins("rattachements_lot", L.K)
        out = []
        for l in L.R._lignes_valides("rattachements_lot", "x.lot_id = :lot", {"lot": lot, "K": L.K}):
            if l["personne_id"] not in L.connues:
                continue
            fin = fins.get(str(l["ligne_id"]))
            out.append({"personne_id": l["personne_id"], "libelle": libelle_personne(L.personne(l["personne_id"])),
                        "droit": mot(DROITS, l["droit"]), "part": fraction(Fraction(l["qp_num"], l["qp_den"])),
                        "debut": l["date_effet"] or l["date_piece"], "fin": fin["date_fin"] if fin else None,
                        "entree": self.mutation(L.mutation_de(l)), "sortie": self.mutation(fin["mutation_id"]) if fin else None,
                        "source": L.source(l["source_id"])})
        return sorted(out, key=lambda x: (x["debut"], x["fin"] or "9999"))

    def lire_anciens(self, courants):
        par = {}
        for lot in self.lots:
            for l in self.lignes_du_lot(lot):
                if l["personne_id"] in courants or l["fin"] is None or l["fin"] > self.L.D:
                    continue
                par.setdefault(l["personne_id"], []).append(dict(l, lot=self.infos[lot]))
        return [{"personne_id": pid, "libelle": periodes[0]["libelle"], "periodes": periodes,
                 "lots_libelle": self.libelle_lots(sorted({p["lot"]["id"] for p in periodes}, key=ordre_lot)),
                 "sortie": max(p["fin"] for p in periodes)}
                for pid, periodes in sorted(par.items(), key=lambda x: ordre_lot(x[1][0]["lot"]["id"]))]

    def fiche(self, cible):
        sorte, _, ident = cible.partition(":")
        if sorte == "compte" and ident in self.compte_du_lot:
            return self.fiche_compte(self.compte_du_lot[ident])
        if sorte == "lot" and ident in self.infos:
            return self.fiche_lot(ident)
        ancien = next((a for a in self.anciens if a["personne_id"] == ident), None) if sorte == "ancien" else None
        if ancien:
            return {"sorte": "ancien", "ancien": ancien, "identite": self.identite(ident),
                    "coordonnees": self.L.fiche_coordonnees(ident)}
        return {"sorte": "inconnue"}

    def identite(self, pid):
        p = self.L.personne(pid) or {}
        portes = identite.IDENTITE["personnes_etats"]
        ordre = [c for c in CHAMPS if c in portes] + [c for c in portes if c not in CHAMPS]
        efface = p.get("identite_effacee")
        tus = () if efface else \
            [c for c in PAR_NATURE.get(p.get("nature"), ((), ()))[0] if c in TAISABLES_DE_LA_FICHE and not p.get(c)]
        champs = [(CHAMPS.get(c, c), p.get(c) or NON_ETABLI.format(self.L.raison("personnes_etats", p["ligne_id"], c)))
                  for c in ordre if p.get(c) or c in tus]
        if p and p.get("nature") is None and not efface:
            champs.insert(0, ("Nature", NON_ETABLIE.format(self.L.raison("personnes", pid, "nature"))))
        if p.get("etat_registre"):
            champs.append(("État au registre des entreprises", p["etat_registre"]
                           + (f" (constaté le {fr(p['etat_constate_le'])})" if p.get("etat_constate_le") else "")))
        return {"libelle": libelle_personne(p or None), "nature": mot(FORMES, forme_personne(p or None)), "champs": champs,
                "effacee": bool(p.get("identite_effacee"))}

    def membres(self, t):
        L = self.L
        membres = L.R.composition(t["personne_id"], L.D, L.K)
        lignes = [{"personne_id": m["membre_id"], "libelle": libelle_personne(L.personne(m["membre_id"])),
                   "droit": mot(DROITS, m["droit"]),
                   "part": fraction(Fraction(m["qp_num"], m["qp_den"])) if m["qp_num"] is not None else ""} for m in membres]
        return {"titre": f"Membres {DU_COLLECTIF.get(t['forme'], 'du collectif')}", "lignes": lignes,
                "manques": [a["libelle"] for a in L.actions_parts(t)]}

    def fiche_compte(self, c):
        L = self.L
        personnes = [t["personne_id"] for t in c["titulaires"] if t["nature"] != "collectif"]
        collectifs = [self.membres(t) for t in c["titulaires"] if t["nature"] == "collectif"]
        personnes += [m["personne_id"] for g in collectifs for m in g["lignes"]]
        personnes += [v["personne_id"] for v in c["votes"] if v["personne_id"]]
        vus = list(dict.fromkeys(personnes))
        return {"sorte": "compte", "compte": c,
                "identites": [dict(self.identite(t["personne_id"]), droit=t["droit_libelle"], parts=t["parts"])
                              for t in c["titulaires"]],
                "collectifs": collectifs,
                "lots": [self.fiche_lot_du_compte(lot) for lot in c["lot_ids"]],
                "cles": [{"cle": k, "libelle": l} for k, l, _ in self.cles],
                "coordonnees": [{"personne_id": pid, "libelle": libelle_personne(L.personne(pid)),
                                 "lignes": L.fiche_coordonnees(pid)} for pid in vus],
                "contacts": [{"lot": self.infos[lot], "lignes": L.contacts(lot)} for lot in c["lot_ids"]]}

    def fiche_lot_du_compte(self, lot):
        courantes = [l for l in self.lignes_du_lot(lot) if l["fin"] is None or l["fin"] > self.L.D]
        return {"lot": self.infos[lot], "tantiemes": {k: self.tant[(lot, k)] for k, _, _ in self.cles},
                "depuis": fr(min((l["debut"] for l in courantes), default=None)),
                "entree": next((l["entree"] for l in courantes if l["entree"]), None)}

    def fiche_lot(self, lot):
        c = self.compte_du_lot.get(lot)
        histoire = self.lignes_du_lot(lot)
        return {"sorte": "lot", "lot": self.infos[lot], "compte": c, "vote": self.votants.get(lot),
                "contacts": self.L.contacts(lot),
                "tantiemes": [{"libelle": l, "valeur": self.tant[(lot, k)], "base": b} for k, l, b in self.cles],
                "histoire": [dict(h, debut=fr(h["debut"]), fin=fr(h["fin"]), en_cours=h["fin"] is None or h["fin"] > self.L.D)
                             for h in histoire]}
