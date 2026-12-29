# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Mapping

from . import attentes as attentes_mod
from . import etats, historique, lecture, paves, schema
from .etats import EtatTicket

ABSENT, VIDE, TICKETS = "absent", "vide", "tickets"
INTENSITES = {"urgent": "plein", "moyennement_urgent": "clair", "pas_urgent": "filet", schema.SANS_NIVEAU: "aucune"}
MOTS_QUI = {"conseil": "Conseil syndical", "syndic": "Syndic", "autre": "Autre interlocuteur",
            "personne": "À vous de décider", "clos": "Clos"}
BOUTONS_QUI = ("conseil", "syndic", "autre", "personne")
RAISONS = {schema.JAMAIS_QUALIFIE: "pas encore évalué", schema.NIVEAU_RETIRE: "niveau retiré",
           schema.ECHU: "urgence passée"}
GENRES_DATE = {"limite": "date limite", "fin_urgence": "fin de l'urgence", "a_faire": "à faire"}
TRI_TEXTE = "Tri : les plus urgents, puis les plus anciens"
GENRES_MOUVEMENT = {"echange_note": "échange", "piece_demandee": "pièce", "etape_franchie": "tâche",
                    "urgence_declaree": "suivi", "attribution": "suivi"}
CATEGORIES_MOTS = {attentes_mod.CONSEIL: "Conseil syndical", attentes_mod.SYNDIC: "Syndic"}
INTERLOCUTEUR_NON_NOMME = "Interlocuteur non nommé"
MEMBRE_NON_NOMME = "un membre du conseil"


def _relance_dite(n: int) -> str:
    return "relancé %d fois" % n


def _taches_restantes_dites(libelles: tuple[str, ...]) -> str:
    n = len(libelles)
    return "Il reste %d tâche%s ouverte%s : %s" % (n, "s" if n > 1 else "", "s" if n > 1 else "", " ; ".join(libelles))


TEXTES = {
    "decider": MOTS_QUI["personne"],
    "decider_suite": "%s la suite" % MOTS_QUI["personne"],
    "aide_qui": ("Chaque ticket ouvert compte une fois, chez qui doit agir maintenant. « %s » : personne n'est attendu, "
                 "c'est à vous de choisir la suite. Les nombres comptent des tickets ouverts." % MOTS_QUI["personne"]),
    "absent_titre": "Les données de cette copropriété ne sont pas installées sur ce poste",
    "absent_texte": ("Rien ne peut être enregistré tant que le coffre local de la copropriété n'est pas déclaré dans la "
                     "configuration de l'instance."),
    "ce_qui_s_est_passe": "ce qui s'est passé",
    "ajouter_ce_qui_s_est_passe": "Ajouter ce qui s'est passé",
    "relance_dite": _relance_dite,
    "taches_restantes": _taches_restantes_dites,
}


@dataclass(frozen=True)
class Bouton:
    cle: str
    libelle: str
    compte: int
    actif: bool
    adresse: str
    intensite: str = ""


@dataclass(frozen=True)
class Bascule:
    cle: str
    libelle: str
    actif: bool
    adresse: str


@dataclass(frozen=True)
class Niveau:
    cle: str
    libelle: str
    intensite: str
    raison: str = ""
    passee_le: str = ""
    jusqu_au: str = ""


@dataclass(frozen=True)
class DateProchaine:
    date: str
    genre: str
    libelle_genre: str
    sur_quoi: str = ""
    depassee_depuis: int | None = None
    ligne_id: str = ""


@dataclass(frozen=True)
class Attend:

    categorie: str
    debiteur: str
    sortes: tuple[str, ...]
    depuis_le: str = ""
    jours: int | None = None
    relances: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class LigneDeroule:
    date: str
    auteur: str
    genre: str
    resume: str
    ligne: str


@dataclass(frozen=True)
class LigneTicket:
    ticket_id: str
    numero: str
    objet: str
    ouvert: bool
    type_cle: str
    type_libelle: str
    qui_cle: str
    qui_libelle: str
    principale: Attend | None
    autres: tuple[Attend, ...]
    urgence: Niveau | None
    prochaine_date: DateProchaine | None
    dates: tuple[DateProchaine, ...]
    en_charge: str
    concerne: str
    pieces_attendues: int
    dernier_date: str
    dernier_genre: str
    clos_le: str
    motif: str
    propose_de_clore: bool
    historique: tuple[LigneDeroule, ...]
    taches_ouvertes: tuple[str, ...] = ()


@dataclass(frozen=True)
class EntreeAgenda:

    date: DateProchaine
    ticket_id: str
    numero: str
    objet: str


@dataclass(frozen=True)
class GroupeAgenda:
    cle: str
    libelle: str
    debut: str
    fin: str
    entrees: tuple[EntreeAgenda, ...]


GROUPES_AGENDA = {"depassees": "Dépassées", "semaine": "Cette semaine", "suivante": "La semaine suivante",
                  "plus_tard": "Plus tard"}


def agenda_des_lignes(lignes: tuple[LigneTicket, ...], aujourdhui: date) -> tuple[GroupeAgenda, ...]:
    lundi = aujourdhui - timedelta(days=aujourdhui.weekday())
    bornes = {"semaine": (lundi, lundi + timedelta(days=6)), "suivante": (lundi + timedelta(days=7), lundi + timedelta(days=13))}
    rangees: dict[str, list[EntreeAgenda]] = {cle: [] for cle in GROUPES_AGENDA}
    for ligne in lignes:
        for d in ligne.dates:
            jour = date.fromisoformat(d.date)
            cle = ("depassees" if jour < aujourdhui else "semaine" if jour <= bornes["semaine"][1]
                   else "suivante" if jour <= bornes["suivante"][1] else "plus_tard")
            rangees[cle].append(EntreeAgenda(d, ligne.ticket_id, ligne.numero, ligne.objet))
    return tuple(GroupeAgenda(cle, mot, *(b.isoformat() for b in bornes.get(cle, ())) if cle in bornes else ("", ""),
                              tuple(sorted(rangees[cle], key=lambda e: (e.date.date, e.numero))))
                 for cle, mot in GROUPES_AGENDA.items())


@dataclass(frozen=True)
class PageTickets:
    etat: str
    qui: tuple[Bouton, ...] = ()
    urgence: tuple[Bouton, ...] = ()
    echues: Bouton | None = None
    derriere: Bouton | None = None
    tri_texte: str = TRI_TEXTE
    tri_bulle: str = ""
    types: tuple[tuple[str, str], ...] = ()
    type_actif: str = ""
    bascules: tuple[Bascule, ...] = ()
    lignes: tuple[LigneTicket, ...] = ()
    compte: int = 0
    filtres_actifs: tuple[tuple[str, str, str], ...] = ()
    filtres_ignores: tuple[tuple[str, str], ...] = ()
    vide: str = ""
    adresse_sans_filtre: str = ""
    vue: str = "liste"
    bascule_vue: tuple[Bascule, ...] = ()
    agenda: tuple[GroupeAgenda, ...] = ()


def _jours(aujourdhui: date, jour: str) -> int | None:
    return (aujourdhui - date.fromisoformat(jour)).days if jour else None


def nom_interlocuteur(magasin: lecture.Magasin, interlocuteur_id: str) -> str:
    dernier = None
    for ligne in magasin.journal:
        if ligne.type == "interlocuteur" and ligne.contenu.get("interlocuteur") == interlocuteur_id:
            dernier = ligne
    if dernier is None:
        return INTERLOCUTEUR_NON_NOMME
    libelle = str(dernier.contenu.get("libelle", "")).strip()
    categorie = str(dernier.contenu.get("categorie", ""))
    return libelle or CATEGORIES_MOTS.get(categorie) or categorie.replace("_", " ").capitalize()


def sortes_dues(attente: attentes_mod.Attente) -> tuple[str, ...]:
    dues = [e["sorte"] for e in attente.elements if not e["satisfait_le"]]
    mots = [attentes_mod.LIBELLES_ATTENDUS.get(s, s) for s in dict.fromkeys(dues)]
    if not mots and attente.attendu:
        mots = [attentes_mod.LIBELLES_ATTENDUS.get(attente.attendu, attente.attendu)]
    return tuple(mots)


def _attend(magasin: lecture.Magasin, attente: attentes_mod.Attente, aujourdhui: date) -> Attend:
    return Attend(
        attente.categorie, nom_interlocuteur(magasin, attente.debiteur), sortes_dues(attente), attente.depuis,
        _jours(aujourdhui, attente.depuis), tuple((str(d), str(l)) for d, l in attente.relances),
    )


def _niveau(etat: EtatTicket) -> Niveau | None:
    if not etat.ouvert:
        return None
    cle = etat.niveau
    if cle != schema.SANS_NIVEAU:
        return Niveau(cle, schema.LIBELLES_NIVEAUX[cle], INTENSITES[cle], jusqu_au=etat.urgence.jusqu_au)
    raison = etat.raison_sans_niveau
    passee = etat.urgence.jusqu_au if raison == schema.ECHU and etat.urgence else ""
    return Niveau(cle, schema.LIBELLES_NIVEAUX[cle], INTENSITES[cle], raison=RAISONS.get(raison, ""), passee_le=passee)


def dates_du_ticket(etat: EtatTicket, aujourdhui: date) -> tuple[DateProchaine, ...]:
    if not etat.ouvert:
        return ()
    trouvees = [DateProchaine(e.date, "limite", GENRES_DATE["limite"], e.porte_sur, e.depassee_depuis, e.ligne_id)
                for e in etat.echeances]
    if etat.urgence is not None and not etat.urgence.echue and etat.urgence.jusqu_au:
        retard = _jours(aujourdhui, etat.urgence.jusqu_au)
        trouvees.append(DateProchaine(etat.urgence.jusqu_au, "fin_urgence", GENRES_DATE["fin_urgence"], "",
                                      retard if retard and retard > 0 else None, etat.urgence.ligne_id))
    if etat.prochaine_action_le:
        retard = _jours(aujourdhui, etat.prochaine_action_le)
        ecrit = etat.ecrits.get("prochaine_action")
        trouvees.append(DateProchaine(etat.prochaine_action_le, "a_faire", GENRES_DATE["a_faire"],
                                      etat.prochaine_action, retard if retard and retard > 0 else None,
                                      ecrit.ligne_id if ecrit else ""))
    return tuple(sorted(trouvees, key=lambda d: d.date))


def _ligne_historique(ligne: historique.LigneHistorique) -> LigneDeroule:
    return LigneDeroule(ligne.date, ligne.auteur_dit, ligne.genre, ligne.resume, ligne.cle)


def ligne_du_ticket(magasin: lecture.Magasin, etat: EtatTicket, calcul: etats.Etats, aujourdhui: date,
                    historiques: Mapping[str, tuple[historique.LigneHistorique, ...]]) -> LigneTicket:
    attentes = [a for a in etat.attentes if a is not etat.principale]
    dates = dates_du_ticket(etat, aujourdhui)
    mouvement = etat.ecrits.get("dernier_mouvement")
    genre = ""
    if mouvement is not None and mouvement.ligne_id:
        ligne = magasin.ligne(mouvement.ligne_id)
        genre = GENRES_MOUVEMENT.get(ligne.type, "suivi") if ligne else ""
    elif mouvement is not None:
        genre = "pièce"
    rang = paves.rang(etat)
    type_cle = etat.type_ticket
    return LigneTicket(
        ticket_id=etat.ticket_id, numero=etat.numero, objet=etat.objet, ouvert=etat.ouvert,
        type_cle=type_cle, type_libelle=schema.LIBELLES_TYPES.get(type_cle, type_cle),
        qui_cle=rang, qui_libelle=MOTS_QUI[rang],
        principale=_attend(magasin, etat.principale, aujourdhui) if etat.principale is not None and etat.ouvert else None,
        autres=tuple(_attend(magasin, a, aujourdhui) for a in attentes) if etat.ouvert else (),
        urgence=_niveau(etat), prochaine_date=dates[0] if dates else None, dates=dates,
        en_charge=MEMBRE_NON_NOMME if "en_charge" in etat.ecrits else "", concerne=_concerne(etat),
        pieces_attendues=sum(1 for p in etat.pieces if p.etat in schema.PIECES_DUES),
        dernier_date=etat.dernier_mouvement, dernier_genre=genre,
        clos_le=etat.clos_le, motif=etat.motif, propose_de_clore=etat.cloture_proposee,
        historique=tuple(_ligne_historique(l) for l in historiques.get(etat.ticket_id, ())
                         if not historique.est_retiree(l))[-3:][::-1],
        taches_ouvertes=tuple(e.libelle for e in etat.etapes if not e.franchie_le) if etat.ouvert else (),
    )


def _concerne(etat: EtatTicket) -> str:
    return ", ".join(p for p in (*etat.parties_communes, etat.theme) if p)


def tri_bulle() -> str:
    ordre = ", puis ".join(schema.LIBELLES_NIVEAUX[n] for n in schema.ORDRE_DES_NIVEAUX)
    return "%s ; à niveau égal, l'attente la plus ancienne d'abord." % ordre


def _adresse(base: str, f: str, u: str, t: str, p30: bool, clos: bool, vue: str = "") -> str:
    morceaux = [("f", f), ("u", u), ("t", t), ("p30", "1" if p30 else ""), ("clos", "1" if clos else ""),
                ("vue", vue)]
    requete = "&".join("%s=%s" % (k, v) for k, v in morceaux if v)
    return base + ("?" + requete if requete else "")


def page_des_tickets(instance: Any, adresse: Mapping[str, str], aujourdhui: date,
                     base: str = "/tickets") -> PageTickets:
    magasin = lecture.lire(instance) if instance is not None else lecture.Magasin(lecture.MAGASIN_ABSENT)
    if magasin.etat == lecture.MAGASIN_ABSENT:
        return PageTickets(etat=ABSENT)
    calcul = etats.calculer(magasin, aujourdhui)
    if not calcul.tickets:
        return PageTickets(etat=VIDE)
    historiques = historique.historiques_des_tickets(magasin)

    cles_f = {c for c, _, _ in paves.PAVES_TICKETS}
    cles_u = set(schema.ORDRE_DES_NIVEAUX) | {"echues"}
    f, u, t = adresse.get("f", ""), adresse.get("u", ""), adresse.get("t", "")
    ignores = [(k, v) for k, v in adresse.items() if k not in ("f", "u", "t", "p30", "clos", "vue", "nouveau", "token")]
    if f and f not in cles_f:
        ignores.append(("f", f))
        f = ""
    if u and u not in cles_u:
        ignores.append(("u", u))
        u = ""
    types_valides = set(schema.TYPES_TICKET) | {schema.SANS_TYPE}
    if t and t not in types_valides:
        ignores.append(("t", t))
        t = ""
    p30 = adresse.get("p30") == "1"
    clos = adresse.get("clos") == "1"
    if clos and (f or u):
        ignores.append(("clos", "1"))
        clos = False

    vue_agenda = "agenda" if adresse.get("vue") == "agenda" else ""

    def _adr(b: str, f2: str, u2: str, t2: str, p2: bool, c2: bool) -> str:
        return _adresse(b, f2, u2, t2, p2, c2, vue_agenda)

    filtres = paves.Filtres(plus_de_30_jours=p30, type_ticket=t)
    tous = calcul.tickets
    pave_qui = f or "ouverts"
    candidats = paves.filtrer(tous, paves.PAVES_TICKETS, pave_qui, aujourdhui, filtres)
    comptes_urgence = paves.compter(candidats, paves.PAVES_URGENCE, aujourdhui, filtres)
    ouverts_u = paves.filtrer(tous, paves.PAVES_URGENCE, u, aujourdhui, filtres) if u else list(tous)
    ids_u = {e.ticket_id for e in ouverts_u}
    candidats_u = [e for e in tous if e.ticket_id in ids_u]
    comptes_qui = paves.compter(candidats_u, paves.PAVES_TICKETS, aujourdhui, filtres)

    def bouton(cle, libelle, compte, actif, f2, u2, intensite=""):
        return Bouton(cle, libelle, compte, actif, _adr(base, f2, u2, t, p30, False), intensite)

    qui = tuple(bouton(c, MOTS_QUI[c], comptes_qui[c], f == c, "" if f == c else c, u) for c in BOUTONS_QUI)
    urgence = tuple(
        bouton(n, schema.LIBELLES_NIVEAUX[n], comptes_urgence[n], u == n, f, "" if u == n else n, INTENSITES[n])
        for n in schema.ORDRE_DES_NIVEAUX)
    echues = bouton("echues", "urgence passée", comptes_urgence["echues"], u == "echues", f,
                    "" if u == "echues" else "echues")
    derriere = None
    if f in ("syndic", "syndic_derriere_conseil"):
        n = comptes_qui["syndic_derriere_conseil"]
        derriere = bouton("syndic_derriere_conseil", "derrière le conseil", n, f == "syndic_derriere_conseil",
                          "syndic" if f == "syndic_derriere_conseil" else "syndic_derriere_conseil", u)

    if clos:
        liste = paves.filtrer(tous, paves.PAVES_TICKETS, "ouverts", aujourdhui, filtres) + \
            paves.filtrer(tous, paves.PAVES_TICKETS, "clos", aujourdhui, filtres)
    else:
        liste = [e for e in paves.filtrer(tous, paves.PAVES_TICKETS, pave_qui, aujourdhui, filtres)
                 if e.ticket_id in ids_u]
    lignes = tuple(ligne_du_ticket(magasin, e, calcul, aujourdhui, historiques) for e in liste)

    actifs = []
    if f:
        actifs.append(("f", f, next(l for c, l, _ in paves.PAVES_TICKETS if c == f)))
    if u:
        actifs.append(("u", u, "urgence passée" if u == "echues" else schema.LIBELLES_NIVEAUX[u]))
    if t:
        actifs.append(("t", t, schema.LIBELLES_TYPES[t]))
    if p30:
        actifs.append(("p30", "1", "attente de plus de 30 jours"))
    vide = ""
    if not lignes:
        if actifs:
            vide = "Aucun ticket ne répond aux filtres : %s." % ", ".join(l for _, _, l in actifs)
        else:
            vide = "Aucun ticket ouvert."
    bascules = (
        Bascule("p30", "Attente de plus de 30 jours", p30, _adr(base, f, u, t, not p30, clos)),
        Bascule("clos", "Afficher les clos", clos, _adr(base, f, u, t, p30, not clos)),
    )
    types = tuple((c, schema.LIBELLES_TYPES[c]) for c in (*schema.TYPES_TICKET, schema.SANS_TYPE))
    return PageTickets(
        etat=TICKETS, qui=qui, urgence=urgence, echues=echues, derriere=derriere, tri_bulle=tri_bulle(), types=types,
        type_actif=t, bascules=bascules, lignes=lignes, compte=len(lignes), filtres_actifs=tuple(actifs),
        filtres_ignores=tuple(ignores), vide=vide, adresse_sans_filtre=base,
        vue=vue_agenda or "liste",
        bascule_vue=(Bascule("liste", "Liste", not vue_agenda, _adresse(base, f, u, t, p30, clos, "")),
                     Bascule("agenda", "Agenda", bool(vue_agenda), _adresse(base, f, u, t, p30, clos, "agenda"))),
        agenda=agenda_des_lignes(lignes, aujourdhui) if vue_agenda else (),
    )
