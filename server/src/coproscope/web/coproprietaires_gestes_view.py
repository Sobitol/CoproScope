# -*- coding: utf-8 -*-
import re
import unicodedata
from typing import Any, Callable

from ..modules.fichier_coproprietaires import gestes, identite, schema, silences
from ..modules.fichier_coproprietaires.ecran import (ACCORDS, FORMES, LIENS, NATURE_NON_ETABLIE, ROLES_URGENCE, SOURCES,
                                                      TYPES_COORDONNEES, fr, libelle_personne, mot)
from ..modules.fichier_coproprietaires.ecran_vue import CHAMPS
from ..modules.fichier_coproprietaires.import_commande import ROLES
from ..modules.fichier_coproprietaires.import_lecture import NATURE_TUE, PAR_NATURE
from ..modules.fichier_coproprietaires.silences import TAISABLES_DE_LA_FICHE

ROUTE_GESTE = "/coproprietaires/geste"
TITRES = {
    "contact": "Ajouter un contact d'urgence",
    "contact_crayon": "Modifier un contact d'urgence",
    "coordonnee": "Ajouter une coordonnée",
    "accord": "Accord exprès pour les courriels",
    "coordonnee_fin": "Une coordonnée qui ne sert plus",
    "succession": "Renseigner la succession",
}
BILANS = {
    "contact": "Le contact entre au fichier du lot, à son rang d'appel, avec la pièce qui le dit. Rien ne s'efface : un "
               "contact qu'on n'appelle plus prend fin à une date.",
    "contact_crayon": "Une erreur de saisie s'annule et se réécrit, même personne, même départ : l'annulation garde ce "
                      "qui était écrit. Un changement survenu à une date ferme l'ancienne ligne ce jour-là : elle reste "
                      "vraie avant. Un contact qu'on n'appelle plus prend fin à sa date ; l'histoire du lot le garde.",
    "coordonnee": "La coordonnée entre au fichier avec sa pièce. Un courriel que la personne déclare pour les "
                  "convocations devient celui qui vaut pour elles.",
    "accord": "La pièce se joint à la ligne du courriel : elle dit l'accord, ou le refus, sans réécrire la ligne.",
    "coordonnee_fin": "La coordonnée prend fin à la date dite ; rien ne s'efface.",
    "succession": "La succession s'écrit comme une mutation, avec la date de l'acte et celle de la notification au "
                  "syndic ; si le fichier n'en a pas, elle naît, et chaque lot de la succession la reçoit par la pièce. "
                  "Une date laissée vide garde ce que le fichier dit déjà. Chaque héritier devient membre de "
                  "l'indivision successorale. Le fichier ne sait pas encore écrire la date du décès, la nature de "
                  "l'acte, l'auteur de la notification, ni un représentant à un autre titre que ceux de la liste : "
                  "ils ne sont pas demandés.",
}
AUTEURS = {"conseil_syndical": "conseil syndical", "syndic_benevole": "syndic bénévole", "syndic": "syndic",
           "coproprietaire": "copropriétaire"}
NATURES = {"physique": "personne physique", "morale": "personne morale (société, association)"}
NATURES_SANS = "nature non établie (la pièce ne la dit pas)"
QUOI = {"corriger": "corriger une erreur de saisie (rôle, ordre d'appel, accord)",
        "changer": "son rôle, son ordre d'appel ou son accord a changé à une date",
        "telephone": "son numéro de téléphone a changé",
        "terminer": "ne plus l'appeler"}
MESSAGES = {
    "R4": "à remplir",
    "R5": "à choisir parmi les propositions",
    "R6": "illisible",
    "R8": "introuvable dans le fichier à cette date",
    "R9": "déjà enregistré",
    "R11": "la notification au syndic ne peut pas précéder l'acte",
    "R14": "quatre héritiers au plus par enregistrement",
    "R16": "deux mutations différentes sont dites pour cette succession : à vérifier avant de la compléter",
    "homonyme": "une personne au fichier porte déjà ce nom",
    "rien": "rien à enregistrer : le fichier le dit déjà",
    "visee": "cette ligne n'est plus en cours : rouvrez la fiche",
    "avenir": "une pièce ne se reçoit pas après aujourd'hui",
}
DEJA = {"contact": "cette personne est déjà un contact de ce lot",
        "succession": "cette personne est déjà membre de la succession"}
ATTENDUS = {"date": "une date complète", "telephone": "des chiffres, six au moins",
            "courriel": "une adresse de la forme nom@domaine", "part": "une fraction, par exemple 1/3",
            "siren": "neuf chiffres", "valeur": "nom@domaine pour un courriel, des chiffres pour un téléphone"}
HERITIERS = gestes.HERITIERS_MAX
_COLONNE = re.compile(r"^\w+(?:\.\w+)? : ")


def _plat(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)).casefold()


def _id(nom: str) -> str:
    return "fcp-g-" + re.sub(r"[^a-z0-9]+", "-", nom.lower()).strip("-")


def _champ(nom, libelle, sorte="texte", valeur="", options=(), requis=False, aide="", si="", attendu="", liste=""):
    return {"nom": nom, "id": _id(nom), "libelle": libelle, "sorte": sorte, "valeur": valeur or "",
            "options": [{"valeur": v, "libelle": l} for v, l in options], "requis": requis, "aide": aide, "si": si,
            "attendu": attendu, "liste": liste, "erreur": ""}


def _et(*conditions: str) -> str:
    return ";".join(c for c in conditions if c)


def _raison(nom, libelle, valeur, requis, si):
    return _champ(nom, libelle, "choix", valeur(nom), [("", "choisir une raison")] +
                  [(c, silences.CAUSES[c]) for c in silences.CAUSES_DONNEES], requis=requis, si=si)


class _Contexte:

    def __init__(self, R: Any, vue: dict[str, Any], demande: dict[str, Any]) -> None:
        self.D, self.fiche = vue["D"], vue["fiche"]
        self.saisie, self.refus = demande.get("saisie") or {}, demande.get("refus")
        lots: dict[str, list[str]] = {}
        for c in vue["comptes"]:
            for t in c["titulaires"]:
                lots.setdefault(t["personne_id"], []).append(c["lots_libelle"])
        self.personnes = [(pid, p, lots.get(pid, [])) for pid in R.personnes(vue["K"])
                          if (p := R.personne(pid, vue["K"])) and not p.get("identite_effacee")]
        self.libelles = {pid: libelle_personne(p) for pid, p, _ in self.personnes}
        self.listes = {f"fcp-g-liste-{c}": sorted({p[c] for _, p, _ in self.personnes if p.get(c)}, key=_plat)
                       for c in identite.NON_DESIGNANTS}

    def valeur(self, nom: str, defaut: str = "") -> str:
        return self.saisie.get(nom, "") if self.saisie else defaut

    def connues(self, natures) -> list[tuple[str, str]]:
        out = [(pid, self.libelles[pid] + (f" ({FORMES[NATURE_NON_ETABLIE]})" if p["nature"] is None else "")
                + (f" · {', '.join(lots)}" if lots else ""))
               for pid, p, lots in self.personnes if p["nature"] in natures or p["nature"] is None]
        return sorted(out, key=lambda o: (_plat(o[1]), o[0]))

    def homonymes(self, bloc: str) -> list[str]:
        r = self.refus
        if r is None or r.raison != "homonyme" or r.champ.partition(".")[0] != bloc:
            return []
        return [self.libelles.get(pid, pid) for pid in r.personnes]

    def bloc(self, nom, titre, natures=tuple(NATURES), telephone_requis=False, part=False, si=""):
        v, connues, champs = self.valeur, self.connues(natures), []
        nouvelle = f"{nom}.mode=nouvelle" if connues else ""
        if connues:
            champs.append(_champ(f"{nom}.mode", "Qui est-ce ?", "radio", v(f"{nom}.mode", "nouvelle"),
                                 [("nouvelle", "une personne nouvelle au fichier"),
                                  ("connue", "une personne déjà au fichier")]))
            champs.append(_champ(f"{nom}.pid", "Personne déjà au fichier", "choix", v(f"{nom}.pid"),
                                 [("", "choisir dans la liste")] + connues, si=f"{nom}.mode=connue"))
        if len(natures) > 1:
            champs.append(_champ(f"{nom}.nature", "Nature", "radio", v(f"{nom}.nature", natures[0]),
                                 [(n, NATURES[n]) for n in natures] + [(NATURE_NON_ETABLIE, NATURES_SANS)], si=nouvelle))
            si_sans = _et(nouvelle, f"{nom}.nature={NATURE_NON_ETABLIE}")
            champs.append(_champ(f"{nom}.{NATURE_TUE[0]}", "Libellé lu sur la pièce", valeur=v(f"{nom}.{NATURE_TUE[0]}"),
                                 requis=True, si=si_sans, aide="tel que la pièce l'écrit : il désigne la personne"))
            champs.append(_raison(f"{nom}.raison_nature", "Pourquoi la nature n'est pas établie", v, True, si_sans))
        for n in natures:
            exiges, propres = PAR_NATURE[n]
            si_nature = _et(nouvelle, f"{nom}.nature={n}" if len(natures) > 1 else "")
            for c in (c for c in CHAMPS if c in propres):
                liste = f"fcp-g-liste-{c}" if c in identite.NON_DESIGNANTS else ""
                champs.append(_champ(f"{nom}.{c}", CHAMPS[c], valeur=v(f"{nom}.{c}"),
                                     requis=c in exiges and c not in TAISABLES_DE_LA_FICHE, si=si_nature,
                                     liste=liste, attendu=ATTENDUS.get(c, "")))
                if c in exiges and c in TAISABLES_DE_LA_FICHE:
                    champs.append(_raison(f"{nom}.raison_{c}", f"Si le champ « {CHAMPS[c]} » reste vide : pourquoi", v,
                                          False, si_nature))
        champs.append(_champ(f"{nom}.telephone", "Téléphone", valeur=v(f"{nom}.telephone"), requis=telephone_requis,
                             attendu=ATTENDUS["telephone"]))
        champs.append(_champ(f"{nom}.courriel", "Courriel", valeur=v(f"{nom}.courriel"), attendu=ATTENDUS["courriel"]))
        champs.append(_champ(f"{nom}.accord", "Elle donne son accord exprès pour recevoir les notifications par courriel",
                             "case", v(f"{nom}.accord")))
        if part:
            champs.append(_champ(f"{nom}.part", "Quote-part", valeur=v(f"{nom}.part"), attendu=ATTENDUS["part"],
                                 aide="facultative : 1/2, 1/3… ; laissée vide, le fichier dit qu'il ne la connaît pas"))
        homonymes = self.homonymes(nom)
        if homonymes or v(f"{nom}.homonyme_ecarte"):
            champs.append(_champ(f"{nom}.homonyme_ecarte", "Ce n'est pas la même personne : l'enregistrer comme une "
                                 "personne nouvelle", "case", v(f"{nom}.homonyme_ecarte")))
        exemple = "Mme Alix EXEMPLE, 06 00 00 00 00, alix@example.org" if "physique" in natures \
            else "SCI Exemple, SIREN 000 000 000, 1 rue Exemple, 00000 Exemple"
        return {"nom": nom, "titre": titre, "champs": champs, "homonymes": homonymes, "si": si, "exemple": exemple,
                "natures": " ".join(natures)}


def _groupes_de_contacts(f: dict[str, Any]) -> list[dict[str, Any]]:
    if f["sorte"] == "lot":
        return [{"lot": f["lot"], "lignes": f["contacts"]}]
    return f.get("contacts", []) if f["sorte"] == "compte" else []


def _cible(f: dict[str, Any], geste: str, d: dict[str, Any]) -> dict[str, Any] | None:
    groupes = _groupes_de_contacts(f)
    if geste == "contact":
        g = next((g for g in groupes if g["lot"]["id"] == d.get("lot")), groupes[0] if len(groupes) == 1 else None)
        return {"lot": g["lot"], "contacts": g["lignes"]} if g else None
    if geste == "contact_crayon":
        return next(({"contact": k, "nombre": len(g["lignes"]), "lot": g["lot"]} for g in groupes for k in g["lignes"]
                     if str(k["ligne"]) == d.get("ligne")), None)
    if f["sorte"] != "compte":
        return None
    if geste == "succession":
        collectifs = [t for t in f["compte"]["titulaires"] if t["nature"] == "collectif"]
        rang = next((i for i, t in enumerate(collectifs) if t["forme"] == "hoirie"), None)
        return None if rang is None else {"titulaire": collectifs[rang], "membres": f["collectifs"][rang]["lignes"]}
    for g in f["coordonnees"]:
        if geste == "coordonnee" and g["personne_id"] == d.get("personne"):
            return {"groupe": g, "type": d.get("type") if d.get("type") in gestes.TYPES else ""}
        for l in g["lignes"] if geste in ("accord", "coordonnee_fin") else ():
            if str(l["ligne"]) == d.get("ligne") and (geste == "coordonnee_fin" or l["courriel"]):
                return {"groupe": g, "coordonnee": l}
    return None


def _role(x: _Contexte, rang: int, actuel: dict[str, Any] | None = None, si: str = "") -> list[dict[str, Any]]:
    a, v = actuel or {}, x.valeur
    return [
        _champ("role", "Rôle", "choix", v("role", a.get("role_code", "")),
               [("", "choisir un rôle"), *ROLES_URGENCE.items(), (identite.REPLI, "autre, à préciser")], requis=True, si=si),
        _champ("precision", "Précision du rôle", valeur=v("precision", a.get("precision", "")),
               si=_et(si, f"role={identite.REPLI}"), aide="décrire sans nommer : « la fille de l'occupante »"),
        _champ("ordre", "Ordre d'appel", "choix", v("ordre", str(a.get("ordre", rang))),
               [(str(i), f"appelé en {i}{'er' if i == 1 else 'e'}") for i in range(1, rang + 1)], requis=True, si=si),
        _champ("accord", "Accord de la personne à être inscrite", "radio", v("accord", a.get("accord", schema.ABSENCE)),
               [(c, mot(ACCORDS, c)) for c in gestes.ACCORDS_CONTACT], requis=True, si=si),
    ]


def _contact(c: dict[str, Any], x: _Contexte) -> dict[str, Any]:
    n = len(c["contacts"])
    return {"contexte": f"{c['lot']['libelle']} : {n or 'aucun'} contact{'s' if n > 1 else ''} d'urgence au fichier.",
            "caches": {"lot": c["lot"]["id"]},
            "groupes": [{"titre": "La personne à appeler", "bloc": x.bloc("personne", "La personne à appeler",
                                                                          ("physique",), telephone_requis=True)},
                        {"titre": "Son rôle", "champs": _role(x, n + 1)}]}


def _contact_crayon(c: dict[str, Any], x: _Contexte) -> dict[str, Any]:
    k, v = c["contact"], x.valeur
    edition = "quoi=corriger|changer"
    return {"contexte": f"{c['lot']['libelle']} · {k['libelle']}, {k['role']}, appelé en {k['ordre']}"
                        f"{'er' if k['ordre'] == 1 else 'e'} · accord : {k['accord_libelle']}"
                        + (f" · {k['telephone']}" if k["telephone"] else " · aucun téléphone") + ".",
            "caches": {"ligne": str(k["ligne"])},
            "groupes": [{"titre": "Ce qui change", "champs": [
                            _champ("quoi", "Ce qui change", "radio", v("quoi"), QUOI.items(), requis=True)]},
                        {"titre": "Son rôle", "champs": _role(x, c["nombre"], k, si=edition), "si": edition},
                        {"titre": "Son numéro", "si": "quoi=telephone", "champs": [
                            _champ("telephone", "Nouveau numéro", valeur=v("telephone"), requis=True,
                                   attendu=ATTENDUS["telephone"], aide="l'ancien numéro prend fin à la date dite")]},
                        {"titre": "Quand", "si": "quoi=changer|telephone|terminer", "champs": [
                            _champ("le", "À partir du", "date", v("le", x.D), requis=True, attendu=ATTENDUS["date"])]}]}


def _coordonnee(c: dict[str, Any], x: _Contexte) -> dict[str, Any]:
    g, v = c["groupe"], x.valeur
    courriel = f"type={identite.TYPE_A_ACCORD}"
    return {"contexte": f"Coordonnées de {g['libelle']} : {len(g['lignes']) or 'aucune'} au fichier.",
            "caches": {"personne": g["personne_id"]},
            "groupes": [{"titre": "La coordonnée", "champs": [
                _champ("type", "Ce qui est reçu", "radio", v("type", c["type"]),
                       [(t, mot(TYPES_COORDONNEES, t)) for t in gestes.TYPES] + [(identite.REPLI, "autre, à préciser")],
                       requis=True),
                _champ("precision", "Précision", valeur=v("precision"), si=f"type={identite.REPLI}"),
                _champ("valeur", "Coordonnée", valeur=v("valeur"), requis=True, attendu=ATTENDUS["valeur"]),
                _champ("accord", "Accord exprès pour recevoir les notifications par courriel", "radio",
                       v("accord", schema.ABSENCE), [(a, mot(ACCORDS, a)) for a in gestes.ACCORDS_COURRIEL], si=courriel),
                _champ("convocation", "La personne le déclare pour recevoir les convocations", "case", v("convocation"),
                       si=courriel)]}]}


def _accord(c: dict[str, Any], x: _Contexte) -> dict[str, Any]:
    l = c["coordonnee"]
    dits = [a for a in gestes.ACCORDS_COURRIEL if a != schema.ABSENCE]
    return {"contexte": f"Courriel {l['valeur']} de {c['groupe']['libelle']} · accord exprès : {l['accord_libelle']}.",
            "caches": {"ligne": str(l["ligne"])},
            "groupes": [{"titre": "Ce que dit la pièce", "champs": [
                _champ("accord", "La personne", "radio", x.valeur("accord"), [(a, mot(ACCORDS, a)) for a in dits],
                       requis=True, aide="« non recueilli » ne s'enregistre pas : c'est l'absence de réponse")]}]}


def _coordonnee_fin(c: dict[str, Any], x: _Contexte) -> dict[str, Any]:
    l = c["coordonnee"]
    return {"contexte": f"{l['type']} {l['valeur']} de {c['groupe']['libelle']}, au fichier depuis le {l['depuis']}.",
            "caches": {"ligne": str(l["ligne"])},
            "groupes": [{"titre": "Quand", "champs": [
                _champ("le", "Ne sert plus à partir du", "date", x.valeur("le", x.D), requis=True,
                       attendu=ATTENDUS["date"])]}]}


def _succession(c: dict[str, Any], x: _Contexte) -> dict[str, Any]:
    t, v = c["titulaire"], x.valeur
    m = next((l["entree"] for l in x.fiche["lots"] if l.get("entree")), None) or {}
    heritiers = ", ".join(h["libelle"] for h in c["membres"]) or "aucun"
    contexte = (f"{t['libelle']} · acte : {fr(m.get('date_acte')) or 'pas encore connu'} · notification au syndic : "
                f"{fr(m.get('notifie_syndic_le')) or 'non connue'} · héritiers au fichier : {heritiers}.")
    rangs = [(str(i), f"l'héritier {i} saisi ci-dessous") for i in range(1, HERITIERS + 1)]
    choisi = "representant=" + "|".join([r for r, _ in rangs] + ["autre"])
    blocs = [{"titre": f"Héritier {i}", "plie": True,
              "ouvert": i == 1 or any(k.startswith(f"heritier_{i}.") and val and not k.endswith((".mode", ".nature"))
                                      for k, val in x.saisie.items()),
              "bloc": x.bloc(f"heritier_{i}", f"Héritier {i}", part=True)} for i in range(1, HERITIERS + 1)]
    return {"contexte": contexte, "caches": {"collectif": t["personne_id"]}, "nature": "acte_notarie",
            "groupes": [
                {"titre": "La mutation de succession", "champs": [
                    _champ("date_acte", "Date de l'acte qui établit la transmission", "date",
                           v("date_acte", m.get("date_acte", "")), attendu=ATTENDUS["date"]),
                    _champ("notifie_syndic_le", "Notifiée au syndic le", "date",
                           v("notifie_syndic_le", m.get("notifie_syndic_le", "")), attendu=ATTENDUS["date"]),
                    _champ("notaire", "Notaire", valeur=v("notaire", m.get("notaire", "")),
                           aide="l'étude chargée de la succession")]},
                *blocs,
                {"titre": "Qui représente la succession", "champs": [
                    _champ("representant", "Qui la représente", "radio", v("representant"),
                           [("", "pas encore connu"), *rangs, ("autre", "une autre personne, ou un membre déjà au fichier")]),
                    _champ("type_lien", "À quel titre", "choix", v("type_lien", gestes.PAR_LOT),
                           [(l, mot(LIENS, l)) for l in gestes.LIENS], si=choisi)],
                 "bloc": x.bloc("representant", "Le représentant", si="representant=autre")}]}


CONSTRUIRE: dict[str, Callable[[dict[str, Any], _Contexte], dict[str, Any]]] = {
    "contact": _contact, "contact_crayon": _contact_crayon, "coordonnee": _coordonnee, "accord": _accord,
    "coordonnee_fin": _coordonnee_fin, "succession": _succession}


def _piece(x: _Contexte, nature: str) -> list[dict[str, Any]]:
    v = x.valeur
    return [
        _champ("piece_nature", "D'où vient l'information", "choix", v("piece_nature", nature),
               [(p, mot(SOURCES, p)) for p in gestes.PIECES], requis=True),
        _champ("piece_date", "Date de la pièce", "date", v("piece_date", x.D), requis=True, attendu=ATTENDUS["date"],
               aide="le jour où l'information a été reçue, pas après aujourd'hui"),
        _champ("piece_precision", "Ce que dit la pièce", valeur=v("piece_precision"),
               aide="facultatif : « appel de l'occupante », « courrier du notaire »"),
        _champ("auteur", "Enregistré par", "choix", v("auteur", "conseil_syndical"), [(r, mot(AUTEURS, r)) for r in ROLES],
               requis=True)]


def message(refus: Any, geste: str, champ: dict[str, Any] | None = None) -> str:
    r = refus.raison
    if r == "R15":
        return "le fichier refuse : " + (_COLONNE.sub("", refus.texte) or "valeur refusée")
    if r == "R6" and champ and champ["attendu"]:
        return f"illisible ; attendu : {champ['attendu']}"
    if r == "R9":
        return DEJA.get(geste, MESSAGES["R9"])
    if r == "R8" and refus.champ == "representant":
        return "l'héritier choisi n'est pas saisi dans ce formulaire"
    return MESSAGES.get(r) or str(refus)


def _attacher(form: dict[str, Any], refus: Any) -> None:
    if refus is None:
        return
    for groupe in [*form["groupes"], {"champs": form["piece"]}]:
        bloc = groupe.get("bloc")
        for c, titre in [(c, "") for c in groupe.get("champs", [])] + [(c, bloc["titre"]) for c in (bloc or {}).get("champs", [])]:
            if c["nom"] == refus.champ:
                c["erreur"] = message(refus, form["geste"], c)
                form["erreurs"] = [{"id": c["id"], "libelle": f"{titre} · {c['libelle']}" if titre else c["libelle"],
                                    "message": c["erreur"]}]
                return
    form["erreurs"] = [{"id": "", "libelle": "", "message": message(refus, form["geste"])}]


def formulaire(R: Any, vue: dict[str, Any], demande: dict[str, Any]) -> dict[str, Any] | None:
    f, geste = vue.get("fiche"), demande.get("geste", "")
    if not f or geste not in TITRES:
        return None
    cible = _cible(f, geste, demande)
    if cible is None:
        return None
    x = _Contexte(R, vue, demande)
    corps = CONSTRUIRE[geste](cible, x)
    caches = {"geste": geste, "retour": demande.get("retour", ""), **corps["caches"]}
    form = {"geste": geste, "titre": TITRES[geste], "contexte": corps["contexte"], "bilan": BILANS[geste],
            "action": ROUTE_GESTE, "caches": [{"nom": k, "valeur": str(v)} for k, v in caches.items()],
            "groupes": corps["groupes"], "piece": _piece(x, corps.get("nature", "declaration")),
            "listes": {k: v for k, v in x.listes.items() if v}, "erreurs": []}
    _attacher(form, demande.get("refus"))
    return form


def actions_liees(adresse: Callable[..., str], compte: dict[str, Any]) -> list[dict[str, Any]]:
    fiche = f"compte:{compte['id']}"
    hoirie = any(t["forme"] == "hoirie" for t in compte["titulaires"])
    out = []
    for a in compte["actions"]:
        href = ""
        if hoirie and a["code"] in ("representation", "notification"):
            href = adresse(fiche=fiche, geste="succession")
        elif a["code"] == "courriel_a_demander" and compte.get("destinataire"):
            href = adresse(fiche=fiche, geste="coordonnee", personne=compte["destinataire"], type=identite.TYPE_A_ACCORD)
        out.append(dict(a, href=href))
    return out


def avec_gestes(adresse: Callable[..., str], f: dict[str, Any]) -> dict[str, Any]:
    if f["sorte"] == "lot":
        cle = f"lot:{f['lot']['id']}"
        compte = dict(f["compte"], actions=actions_liees(adresse, f["compte"])) if f["compte"] else None
        return dict(f, compte=compte, ajout_contact_href=adresse(fiche=cle, geste="contact"),
                    contacts=[dict(k, crayon_href=adresse(fiche=cle, geste="contact_crayon", ligne=k["ligne"]))
                              for k in f["contacts"]])
    if f["sorte"] != "compte":
        return f
    cle = f"compte:{f['compte']['id']}"
    contacts = [dict(g, ajout_href=adresse(fiche=cle, geste="contact", lot=g["lot"]["id"]),
                     lignes=[dict(k, crayon_href=adresse(fiche=cle, geste="contact_crayon", ligne=k["ligne"]))
                             for k in g["lignes"]]) for g in f["contacts"]]
    coordonnees = [dict(g, ajout_href=adresse(fiche=cle, geste="coordonnee", personne=g["personne_id"]),
                        lignes=[dict(l, fin_href=adresse(fiche=cle, geste="coordonnee_fin", ligne=l["ligne"]),
                                     accord_href=adresse(fiche=cle, geste="accord", ligne=l["ligne"]) if l["courriel"] else "")
                                for l in g["lignes"]]) for g in f["coordonnees"]]
    hoirie = any(t["forme"] == "hoirie" for t in f["compte"]["titulaires"])
    return dict(f, contacts=contacts, coordonnees=coordonnees,
                compte=dict(f["compte"], actions=actions_liees(adresse, f["compte"])),
                succession_href=adresse(fiche=cle, geste="succession") if hoirie else "")
