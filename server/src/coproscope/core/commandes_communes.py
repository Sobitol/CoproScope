# -*- coding: utf-8 -*-
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from ..recherche import grammaire, signes

BARRE, NOTE = "barre", "note"
ENDROITS: Mapping[str, str] = {BARRE: "la barre de recherche", NOTE: "les notes d'un ticket"}
SIGNE, OPERATEUR, TOUCHE, BOUTON = "signe", "operateur", "touche", "bouton"
GENRES = (SIGNE, OPERATEUR, TOUCHE, BOUTON)
A_VENIR = "à venir"


@dataclass(frozen=True)
class Sens:
    texte: str
    a_venir: bool = False
    court: str = ""
    du_moteur: bool = False


@dataclass(frozen=True)
class Commande:
    id: str
    genre: str
    touche: str
    nom: str
    sens: Mapping[str, Sens] = field(default_factory=dict)
    noms: Mapping[str, str] = field(default_factory=dict)

    def nom_ici(self, endroit: str) -> str:
        return self.noms.get(endroit, self.nom)

    def agit_ici(self, endroit: str) -> bool:
        return endroit in self.sens

    def en_json(self, endroit: str) -> dict[str, Any]:
        ici = self.sens.get(endroit)
        return {
            "id": self.id, "genre": self.genre, "touche": self.touche, "nom": self.nom_ici(endroit),
            "agit_ici": ici is not None, "a_venir": bool(ici and ici.a_venir), "sens": ici.texte if ici else "",
            "court": ici.court if ici else "",
            "ailleurs": [{"endroit": cle, "nom": ENDROITS[cle], "sens": s.texte, "a_venir": s.a_venir}
                         for cle, s in self.sens.items() if cle != endroit],
        }


def _s(texte: str) -> Sens:
    return Sens(texte)


def _v(texte: str) -> Sens:
    return Sens(texte, a_venir=True)


@dataclass(frozen=True)
class _SensDuMoteur:

    texte: str


def _moteur(texte: str) -> _SensDuMoteur:
    return _SensDuMoteur(texte)


def lu_par_le_moteur(id_: str, touche: str) -> bool:
    ecrits = touche.split()
    if ecrits and all(e in signes.SIGNES for e in ecrits):
        return all(signes.SIGNES[e].lire_par for e in ecrits)
    return id_ in grammaire.OPERATEURS_LUS


def _c(id_: str, genre: str, touche: str, nom: str, noms: Mapping[str, str] | None = None, **sens: Sens | _SensDuMoteur) -> Commande:
    lus = {endroit: Sens(s.texte, a_venir=not lu_par_le_moteur(id_, touche), du_moteur=True) if isinstance(s, _SensDuMoteur) else s
           for endroit, s in sens.items()}
    return Commande(id_, genre, touche, nom, lus, dict(noms or {}))


def _pas_encore(quoi: str) -> Sens:
    return Sens("ne relie pas encore : la recherche ne lit pas encore %s ; le texte tapé reste dans la note, sans lien" % quoi,
                a_venir=True, court="ne relie pas encore")


LISTE: tuple[Commande, ...] = (
    _c("toutes_les_commandes", SIGNE, "/", "Toutes les commandes",
       barre=_v("ouvre cette liste ; les lettres tapées ensuite la filtrent"),
       note=_s("ouvre cette liste ; les lettres tapées ensuite la filtrent")),
    _c("filtre_tout_de_suite", SIGNE, "§", "Poser un filtre tout de suite",
       barre=_s("pose le filtre dès qu'une seule entrée répond (« §pe » : les personnes)")),
    _c("agir", SIGNE, "$", "Agir sur la ligne ou la sélection",
       barre=_s("montre les actions de la ligne en surbrillance, ou des lignes choisies")),
    _c("mention", SIGNE, "@", "Une personne, un groupe ou une entreprise",
       note=_s("relie une personne ou un lot : « concerné »")),
    _c("boucle", SIGNE, "+", "Mettre quelqu'un dans la boucle",
       note=_s("relie une personne : « dans la boucle »")),
    _c("lieu", SIGNE, "^", "Un lieu",
       note=_s("relie un lot : « concerné »")),
    _c("intervention", SIGNE, "!", "Urgent", {NOTE: "Intervention"},
       barre=_moteur("seul entre deux espaces : ne garder que l'urgent"),
       note=_s("une intervention : travaux urgents, faire intervenir une entreprise, travaux commencés, clore l'incident")),
    _c("affectation", SIGNE, "€", "À qui affecter la dépense",
       note=_s("relie une clé de répartition : « supporte la dépense »")),
    _c("document", SIGNE, "&", "Un document ou un ticket",
       note=_s("relie un document (reçu par courriel ou déposé) ou un autre ticket")),
    _c("demande_au_syndic", SIGNE, "%", "Une pièce à demander au syndic",
       note=_s("met une pièce dans la liste à demander au syndic")),
    _c("le_syndic_doit_quelque_chose", SIGNE, "?", "Le syndic doit quelque chose",
       barre=_moteur("seul entre deux espaces : ne garder que ce dont le syndic doit encore quelque chose, même quand le conseil agit d'abord")),
    _c("reference", SIGNE, "#", "Une référence",
       barre=_moteur("collé devant un mot : ne cherche que dans les références (« #A12 »)")),
    _c("sans_ce_mot", OPERATEUR, "-", "Sans ce mot",
       barre=_moteur("collé devant un mot : écarte ce qui le porte (« ascenseur -clos »)")),
    _c("expression_exacte", OPERATEUR, "\"…\"", "Expression exacte",
       barre=_moteur("les mots entre guillemets, dans cet ordre (« \"porte du parking\" »)")),
    _c("ou", OPERATEUR, "|", "Ou", barre=_moteur("l'un ou l'autre (« ascenseur | interphone »)")),
    _c("regrouper", OPERATEUR, "( )", "Regrouper", barre=_moteur("regroupe un « ou » dans une phrase plus longue")),
    _c("depuis_une_duree", OPERATEUR, "depuis 30j", "Depuis une durée", barre=_moteur("ne garder que le récent (« fuite depuis 30j »)")),
    _c("apres_avant_egal", OPERATEUR, "> < =", "Après, avant, égal à",
       barre=_moteur("une date ou un montant (« facture >2025 », « devis >1000 »)")),
    _c("ouvrir_la_recherche", TOUCHE, "Ctrl+K", "Ouvrir la recherche",
       barre=_s("ouvre la barre, depuis n'importe quel écran"), note=_s("ouvre la barre, depuis n'importe quel écran")),
    _c("une_tache", TOUCHE, "Ctrl+L", "Une tâche", note=_s("fait de la ligne une tâche, en case à cocher")),
    _c("rebondir", TOUCHE, "Tab", "Rebondir, ou une sous-tâche",
       barre=_s("cherche parmi ce qui est relié à la ligne"), note=_s("dans une tâche : fait une sous-tâche")),
    _c("revenir_d_un_cran", TOUCHE, "Maj+Tab", "Revenir d'un cran",
       barre=_s("après un rebond : revient à la recherche d'avant"), note=_s("dans une sous-tâche : remonte d'un niveau")),
    _c("parcourir", TOUCHE, "↑ ↓", "Parcourir",
       barre=_s("passe d'une ligne à l'autre de la liste"), note=_s("passe d'une ligne à l'autre de la liste")),
    _c("entree", TOUCHE, "Entrée", "Ouvrir, poser ou lancer",
       barre=_s("ouvre la ligne, pose le filtre, ou lance l'action choisie"),
       note=_s("liste ouverte : ajoute la suggestion ; sur une tâche : crée la case suivante ; sur une case vide : "
               "sort de la liste des tâches ; sinon : va à la ligne")),
    _c("choisir_une_ligne", TOUCHE, "Maj+Entrée", "Choisir une ligne", barre=_s("ajoute la ligne à la sélection")),
    _c("tout_choisir_ou_enregistrer", TOUCHE, "Ctrl+Entrée", "Tout choisir, ou enregistrer",
       barre=_v("choisit toutes les lignes, puis propose d'agir"), note=_s("enregistre la note")),
    _c("retour_arriere", TOUCHE, "Retour arrière", "Retirer une pastille",
       barre=_s("sur une pastille : la retire et rend son texte ; jusqu'au « $ » : revient à la recherche"),
       note=_s("efface du texte ; effacer un passage coloré retire son lien")),
    _c("echap", TOUCHE, "Échap", "Revenir, puis fermer",
       barre=_s("revient d'un cran ; une seconde fois : ferme la barre"),
       note=_s("ferme la liste ouverte, et efface le signe tapé s'il est seul ; une seconde fois : propose d'abandonner la note")),
    _c("clore_l_incident", BOUTON, "bouton", "Clore l'incident",
       note=_s("écrit « Incident clos » dans la note ; le ticket ne se clôt pas ici, mais par « Clore… » de la fiche ; "
               "s'obtient aussi par « ! »")),
    _c("dicter", BOUTON, "bouton", "Dicter", note=_v("dicter la note à voix haute")),
    _c("reformuler", BOUTON, "bouton", "Reformuler avec l'aide de l'IA", note=_v("reformuler le texte avec l'aide de l'IA")),
)
PAR_ID: Mapping[str, Commande] = {c.id: c for c in LISTE}
OUVRE_LA_LISTE = "toutes_les_commandes"


def pour(endroit: str) -> tuple[Commande, ...]:
    if endroit not in ENDROITS:
        raise KeyError(endroit)
    restantes = [c for c in LISTE if c.id != OUVRE_LA_LISTE]
    return tuple([c for c in restantes if c.agit_ici(endroit)] + [c for c in restantes if not c.agit_ici(endroit)])


def deux_sens() -> tuple[Commande, ...]:
    return tuple(c for c in LISTE if len({s.texte for s in c.sens.values()}) > 1)
