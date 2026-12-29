from __future__ import annotations

import re
from fractions import Fraction

from . import identite, schema, silences
from .calculs import A_DESIGNER, _seul
from .registre import VOTANT_NON_ETABLI

MUTATIONS = {"vente": "vente", "donation": "donation", "succession": "succession", "partage": "partage",
             "licitation": "licitation", "apport": "apport", "adjudication": "adjudication",
             "extinction_usufruit": "extinction d'usufruit", "cession_droits_indivis": "cession de droits indivis",
             "autre": "autre changement de propriétaire"}
LIENS = {"mandataire_commun": "mandataire commun", "organe_legal": "organe légal", "liquidateur": "liquidateur",
         "tuteur": "tuteur", "curateur": "curateur", "mandataire_special": "mandataire spécial",
         "mandataire_protection_future": "mandataire de protection future", "mandataire_ad_hoc": "mandataire ad hoc",
         "administrateur_legal": "administrateur légal", "mandataire_posthume": "mandataire posthume"}
DROITS = {"pleine_propriete": "pleine propriété", "usufruit": "usufruit", "nue_propriete": "nue-propriété",
          "usage": "droit d'usage", "habitation": "droit d'habitation", "indivis": "indivisaire"}
COLLECTIFS = {"indivision": "indivision", "hoirie": "succession", "demembrement": "démembrement"}
DU_COLLECTIF = {"indivision": "de l'indivision", "hoirie": "de la succession", "demembrement": "du démembrement"}
SOURCES = {"liste_syndic_art32": "liste du syndic (art. 32)", "pv_ag": "procès-verbal d'assemblée",
           "convocation": "convocation", "notification_art6": "notification de mutation", "acte_notarie": "acte notarié",
           "registre_entreprises": "registre des entreprises", "etat_des_soldes": "état des soldes",
           "releve_eau": "relevé d'eau", "reglement_edd": "règlement de copropriété", "courrier": "courrier",
           "declaration": "déclaration", "autre": "autre pièce"}
NATURE_NON_ETABLIE = "nature_non_etablie"
FORMES = {"physique": "personne", "morale": "personne morale", "plusieurs": "plusieurs titulaires",
          NATURE_NON_ETABLIE: "nature non établie", **COLLECTIFS}
NOMBRES = {2: "deux", 3: "trois", 4: "quatre"}
RAISON_INTROUVABLE = "raison introuvable au registre"
VOTANT_SANS_NATURE = "votant non établi : la nature du titulaire n'est pas établie"
ACTIONS = {"representation": "représentant à compléter", "mandataire_commun": "mandataire commun à désigner",
           "titulaire_inconnu": "titulaire inconnu à cet état", NATURE_NON_ETABLIE: "nature non établie",
           "part_sans_titulaire": "part sans titulaire connu",
           "parts_excedent": "parts en excédent", "notification": "notification au syndic à réclamer",
           "courriel_a_demander": "courriel à demander", "courriel_a_confirmer": "courriel à confirmer",
           "coordonnee_a_confirmer": "coordonnée à confirmer"}
ROLES_URGENCE = {"occupant": "occupant", "detenteur_des_cles": "détenteur des clés", "proche": "proche",
                 "voisin": "voisin", "gardien": "gardien"}
ACCORDS = {"oui": "accord donné", "non": "refusé", "inconnu": "non recueilli"}
TYPES_COORDONNEES = {"courriel": "courriel", "telephone": "téléphone", "domicile_reel": "domicile réel",
                     "domicile_elu": "domicile élu"}


def mot(table, valeur):
    return table.get(valeur) or (valeur or "").replace("_", " ")


def fr(jour):
    return "/".join(reversed(jour.split("-"))) if jour else ""


def ordre_lot(lot_id):
    return tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.findall(r"\d+|\D+", str(lot_id)))


def etage(valeur):
    if not valeur:
        return ""
    if str(valeur).isdigit():
        n = int(valeur)
        return "rez-de-chaussée" if n == 0 else "1er" if n == 1 else f"{n}e"
    return str(valeur)


def fraction(f):
    return f"{f.numerator}/{f.denominator}"


def telephone(valeur):
    return bool(valeur) and re.fullmatch(r"\+?[\d][\d .\-()]{5,}", valeur.strip()) is not None


def telephones(coordonnees):
    return sorted((c for c in coordonnees if c["type"] != identite.TYPE_A_ACCORD and telephone(c.get("valeur"))),
                  key=lambda c: (c["date_effet"] or c["date_piece"], c["ligne_id"]), reverse=True)


def libelle_personne(p):
    if p is None:
        return "personne inconnue à cet état"
    if p.get("identite_effacee"):
        return "identité effacée"
    if p["nature"] is None:
        return p.get("mention_syndic") or "personne sans nature ni mention"
    if p["nature"] == "morale":
        return p.get("denomination") or "personne morale sans dénomination"
    if p["nature"] == "collectif":
        return p.get("intitule") or f"{mot(COLLECTIFS, p.get('type_collectif'))} sans intitulé"
    return " ".join(x for x in (p.get("prenoms"), p.get("nom")) if x) or "nom à compléter"


def forme_personne(p):
    if p is None:
        return "physique"
    if p["nature"] is None:
        return NATURE_NON_ETABLIE
    return p.get("type_collectif") if p["nature"] == "collectif" else p["nature"]


class Lecture:

    def __init__(self, R, D, K):
        self.R, self.D, self.K = R, D, K
        self.connues = frozenset(R.personnes(K))
        self._personnes, self._coordonnees = {}, {}

    def personne(self, pid):
        if pid not in self._personnes:
            self._personnes[pid] = self.R.personne(pid, self.K)
        return self._personnes[pid]

    def coordonnees(self, pid):
        if pid not in self._coordonnees:
            self._coordonnees[pid] = self.R.coordonnees(pid, self.D, self.K)
        return self._coordonnees[pid]

    def source(self, sid):
        s = self.R._courant("sources_etats", "source_id", sid, self.K)
        return {"nature": mot(SOURCES, s["nature"]), "date": fr(s["date_piece"]), "intitule": s.get("intitule") or ""} if s else None

    def raison(self, table, cible, champ):
        return silences.raison(self.R, table, cible, champ, self.K) or RAISON_INTROUVABLE

    def cles(self):
        out = []
        for cle in self.R.cles_a(self.D, self.K):
            etat = self.R._dernier_etat("cles_etats", "x.cle_repartition = :cle", {"cle": cle, "D": self.D, "K": self.K})
            out.append((cle, etat[0]["libelle"] if etat else cle, self.R.base_cle(cle, self.D, self.K)))
        return out

    def lot(self, lot_id):
        info = self.R.lot(lot_id, self.K) or {}
        situation = ", ".join(x for x in (info.get("bloc"), info.get("entree"), etage(info.get("etage"))) if x)
        nature = info.get("nature") or "lot"
        return {"id": lot_id, "nature": nature, "situation": situation, "etage": etage(info.get("etage")),
                "libelle": f"{nature} {lot_id}" + (f" ({situation})" if situation else "")}

    def votant(self, lot_id, dets):
        seul = _seul(dets)
        reponse = self.R.votant(seul, self.D, self.K, lot_id) if seul else self.R._votant_du_lot(lot_id, dets, self.D, self.K)
        tete, _, reste = reponse.partition(" (")
        if reponse in self.connues or tete in self.connues:
            pid = reponse if reponse in self.connues else tete
            titre = "" if pid == reponse else reste.rstrip(")")
            return {"personne_id": pid, "libelle": libelle_personne(self.personne(pid)), "titre": mot(LIENS, titre),
                    "repli": None}
        return {"personne_id": None, "libelle": "", "titre": "", "repli": reponse,
                "manque": VOTANT_SANS_NATURE if reponse == VOTANT_NON_ETABLI else ""}

    def egalites(self, pid, usage):
        aqv = self.R.adresse_qui_vaut(pid, usage, self.D, self.K)
        declarees = [c for c in aqv["candidats"] if c["usage_retenu"]["declare_par_interesse"] == "oui"]
        if aqv["vaut"] is not None or not declarees:
            return [], aqv
        debut = lambda c: c["usage_retenu"]["date_effet"] or c["usage_retenu"]["date_piece"]
        dernier = max(debut(c) for c in declarees)
        return list({c["ligne_id"]: c for c in declarees if debut(c) == dernier}.values()), aqv

    def contact(self, pid):
        if pid is None:
            return {"courriel": None, "courriels": 0, "telephone": None, "aucune": True, "egalite": False}
        coords = self.coordonnees(pid)
        courriels = [c for c in coords if c["type"] == identite.TYPE_A_ACCORD]
        valent = set()
        for usage in {u["usage"] for c in courriels for u in c["usages"]}:
            vaut = self.R.adresse_qui_vaut(pid, usage, self.D, self.K)["vaut"]
            if vaut is not None and vaut["type"] == identite.TYPE_A_ACCORD:
                valent.add(vaut["ligne_id"])
        retenu = [c for c in courriels if c["ligne_id"] in valent] or (courriels if len(courriels) == 1 else [])
        tels = telephones(coords)
        return {"courriel": retenu[0]["valeur"] if len(retenu) == 1 else None, "courriels": len(courriels),
                "telephone": tels[0]["valeur"] if tels else None, "aucune": not coords,
                "egalite": len(courriels) > 1 and len(retenu) != 1}

    def mutation_de(self, detention):
        return self.R.ce_que_dit("rattachements_lot", detention["ligne_id"], self.K)["mutation_id"]["valeur"]

    def contacts(self, lot_id):
        out = []
        for c in self.R.contacts_urgence(lot_id, self.D, self.K):
            autre = c["role"] == identite.REPLI and c.get("precision")
            out.append({"ligne": c["ligne_id"], "lot": lot_id, "ordre": c["ordre"], "role_code": c["role"],
                        "role": c["precision"] if autre else mot(ROLES_URGENCE, c["role"]),
                        "precision": c.get("precision") or "", "accord": c["accord"], "accord_libelle": mot(ACCORDS, c["accord"]),
                        "personne_id": c["personne_id"], "libelle": libelle_personne(c["personne"]),
                        "telephone": self.contact(c["personne_id"])["telephone"]})
        return out

    def fiche_coordonnees(self, pid):
        out = []
        for c in self.coordonnees(pid):
            courriel = c["type"] == identite.TYPE_A_ACCORD
            out.append({"ligne": c["ligne_id"], "type_code": c["type"], "courriel": courriel,
                        "type": mot(TYPES_COORDONNEES, c["type"]), "valeur": c.get("valeur") or "",
                        "precision": c.get("precision") or "",
                        "accord": c.get("accord_expres") or "",
                        "accord_libelle": mot(ACCORDS, c.get("accord_expres") or schema.ABSENCE) if courriel else "",
                        "communique_le": fr(c.get("communique_le")),
                        "depuis": fr(c["date_effet"] or c["date_piece"]),
                        "a_verifier": [champ for champ, d in c["dit"].items() if d["a_verifier"]],
                        "usages": [{"usage": u["usage"], "declare": u["declare_par_interesse"]} for u in c["usages"]]})
        return out

    def action_representation(self, titulaires, repli):
        if repli == A_DESIGNER or len(titulaires) > 1:
            return {"code": "mandataire_commun", "libelle": "à compléter : mandataire commun à désigner"}
        t = titulaires[0]
        if t["forme"] == NATURE_NON_ETABLIE:
            return {"code": NATURE_NON_ETABLIE, "libelle": f"nature non établie : "
                    f"{self.raison('personnes', t['personne_id'], 'nature')} ; à établir par une pièce qui la dit"}
        if t["nature"] == "collectif":
            if t["forme"] == "hoirie":
                return {"code": "representation", "libelle": "à compléter : qui représente la succession"}
            if t["forme"] in ("indivision", "demembrement"):
                return {"code": "mandataire_commun", "libelle": "à compléter : mandataire commun à désigner"}
            return {"code": "representation", "libelle": "à compléter : qui le représente"}
        if t["nature"] == "morale":
            return {"code": "representation", "libelle": "à compléter : qui la représente"}
        return {"code": "titulaire_inconnu", "libelle": "à vérifier : titulaire inconnu à cet état"}

    def actions_parts(self, t):
        out, par_droit = [], {}
        for m in self.R.composition(t["personne_id"], self.D, self.K):
            par_droit.setdefault(m["droit"], []).append(m)
        for droit, membres in sorted(par_droit.items()):
            if any(m["qp_num"] is None for m in membres):
                continue
            somme = sum((Fraction(m["qp_num"], m["qp_den"]) for m in membres), Fraction(0))
            de_quoi = DU_COLLECTIF.get(t["forme"], "du collectif") if droit == "indivis" else f"du droit {mot(DROITS, droit)}"
            if somme < 1:
                out.append({"code": "part_sans_titulaire",
                            "libelle": f"à compléter : {fraction(1 - somme)} {de_quoi} sans titulaire connu"})
            elif somme > 1:
                out.append({"code": "parts_excedent", "libelle": f"à vérifier : les parts {de_quoi} totalisent {fraction(somme)}"})
        return out

    def actions_notification(self, mids):
        out = []
        for mid in sorted(mids):
            m = self.R.mutation(mid, self.K)
            if m and not m["notifie_syndic_le"] and (m["date_acte"] is None or m["date_acte"] <= self.D):
                quand = f"du {fr(m['date_acte'])}" if m["date_acte"] else "(date de l'acte inconnue)"
                out.append({"code": "notification", "mutation": mid,
                            "libelle": f"{mot(MUTATIONS, m['nature'])} {quand} : notification au syndic à réclamer"})
        return out

    def actions_courriel(self, pid):
        coords = self.coordonnees(pid)
        out = []
        if not any(c["type"] == identite.TYPE_A_ACCORD for c in coords):
            out.append({"code": "courriel_a_demander", "libelle": "courriel à demander"})
        usages = sorted({u["usage"] for c in coords for u in c["usages"]})
        for usage in usages:
            egales, _ = self.egalites(pid, usage)
            if len(egales) >= 2:
                types = {c["type"] for c in egales}
                quoi = mot({}, next(iter(types))) if len(types) == 1 else "coordonnée"
                code = "courriel_a_confirmer" if types == {identite.TYPE_A_ACCORD} else "coordonnee_a_confirmer"
                pour = f" pour « {usage} »" if len(usages) > 1 else ""
                out.append({"code": code, "libelle": f"{quoi} à confirmer : "
                            f"{NOMBRES.get(len(egales), len(egales))} déclarés le même jour{pour}"})
        return out
