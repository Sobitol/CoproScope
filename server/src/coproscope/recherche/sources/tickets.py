from __future__ import annotations

from datetime import date
from typing import Any

from ...core.reconnaissance_des_mots import Nature
from ...modules.tickets import etats, lecture
from ...vault import gouvernance_store
from ...web.tickets_view import jjmmaaaa
from .. import acces
from ..declarations import ABSENTE, ILLISIBLE, LUE, VIDE, ChampDeclare, Etat, Fiche, Source
from ..lecteur import Lecteur
from ._aides import ERREURS_DE_LECTURE, empreinte_de_fichiers, jour_iso, raison_de

OUVERT, CLOS = "ouvert", "clos"
OUI, NON = "oui", "non"
SYNDIC_DOIT_QUELQUE_CHOSE = "le syndic doit quelque chose"

CHAMPS = (
    ChampDeclare("numéro", Nature.REFERENCE, poids=3),
    ChampDeclare("objet", Nature.TEXTE, poids=3),
    ChampDeclare("ouverture", Nature.DATE, poids=2),
    ChampDeclare("état", Nature.TEXTE, poids=1, filtrable=True, phrases=((OUVERT, "État ouvert"), (CLOS, "État clos"))),
)
FACETTES = (ChampDeclare(
    SYNDIC_DOIT_QUELQUE_CHOSE, Nature.TEXTE, filtrable=True, signe="?", valeur_du_signe=OUI,
    phrases=((OUI, "Le syndic doit quelque chose"), (NON, "Le syndic ne doit rien")),
    autres_noms=((OUI, "attente"),)),)


def lire(instance: Any, lecteur: Lecteur) -> tuple[Etat, list[Fiche]]:
    try:
        acces.exiger_une_regle(lecteur)
    except acces.AucuneRegleDAcces as erreur:
        return Etat(ILLISIBLE, str(erreur)), []
    try:
        magasin = lecture.lire(instance)
        if magasin.etat == lecture.MAGASIN_ABSENT:
            return Etat(ABSENTE, "le coffre local n'est pas déclaré : aucun magasin de tickets"), []
        calcul = etats.calculer(magasin, date.today())
    except ERREURS_DE_LECTURE as erreur:
        return Etat(ILLISIBLE, raison_de(erreur)), []
    if not calcul.tickets:
        return Etat(VIDE), []
    tickets = sorted(calcul.tickets, key=lambda t: t.numero)
    tickets.sort(key=lambda t: t.ouvert_le or "", reverse=True)
    tickets.sort(key=lambda t: not t.ouvert)
    fiches = []
    for ticket in tickets:
        jour = jour_iso(ticket.ouvert_le)
        fiches.append(Fiche(
            cle=ticket.ticket_id, libelle=f"{ticket.numero} · {ticket.objet}",
            detail=_detail(ticket.ouvert, jour),
            lien=f"/tickets?fiche={ticket.ticket_id}",
            valeurs={"numéro": ticket.numero, "objet": ticket.objet, "ouverture": jour,
                     "état": OUVERT if ticket.ouvert else CLOS,
                     SYNDIC_DOIT_QUELQUE_CHOSE: OUI if ticket.attend_le_syndic else NON},
        ))
    return Etat(LUE), fiches


def _detail(ouvert: bool, jour: str | None) -> str:
    if not jour:
        return OUVERT if ouvert else CLOS
    quand = f"ouvert le {jjmmaaaa(jour)}"
    return quand if ouvert else f"{CLOS} · {quand}"


def empreinte(instance: Any) -> str:
    try:
        chemin = gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return "absent"
    return empreinte_de_fichiers(chemin, chemin.with_name(chemin.name + "-wal"))


SOURCE = Source(
    cle="tickets", type="ticket", titre="Tickets", nom_du_type="Ticket", champs=CHAMPS, lire=lire, empreinte=empreinte, facettes=FACETTES,
)
