# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

EFFETS = ("lit", "ecrit", "supprime", "publie_ou_envoie", "decision_humaine")
EFFETS_QUI_ECRIVENT = tuple(e for e in EFFETS if e != "lit")
EFFETS_JAMAIS_EXECUTES_PAR_L_IA = ("supprime", "publie_ou_envoie", "decision_humaine")
NIVEAUX_IA = (0, 1, 2)
ETATS_ECRAN = ("active", "à valider", "à venir")
ENDROITS = ("menu", "ligne", "barre", "dollar")
GENRES = ("court", "long", "choix", "date", "nombre", "oui_non")
METHODES_D_ECRITURE = ("POST", "PUT", "PATCH", "DELETE")
PLANCHER_DES_PETITS_COMPTES: int | None = None

_IDENTIFIANT = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+")
_ROUTE = re.compile(r"(GET|POST|PUT|PATCH|DELETE) /\S*")
_MOT_DE_COMMANDE = re.compile(r"[a-z0-9][a-z0-9._-]*")


class DeclarationInvalide(ValueError):
    pass


@dataclass(frozen=True)
class Champ:

    nom: str
    genre: str
    requis: bool = True
    borne: int | None = None
    choix: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.nom.strip():
            raise DeclarationInvalide("un champ sans nom")
        if self.genre not in GENRES:
            raise DeclarationInvalide(f"champ « {self.nom} » : genre « {self.genre} » inconnu")
        if (self.genre == "choix") != bool(self.choix):
            raise DeclarationInvalide(f"champ « {self.nom} » : les choix vont avec le genre « choix », et lui seul")
        if self.borne is not None and self.borne <= 0:
            raise DeclarationInvalide(f"champ « {self.nom} » : la borne doit être positive")


@dataclass(frozen=True)
class Reference:

    nom: str
    sorte: str
    cible: bool = False

    def __post_init__(self) -> None:
        if not self.nom.strip() or not self.sorte.strip():
            raise DeclarationInvalide("une référence sans nom ou sans sorte")


@dataclass(frozen=True)
class Condition:

    etats: tuple[str, ...] = ()
    sauf: str = ""
    refus_dit: str = ""

    def __post_init__(self) -> None:
        if (self.etats or self.sauf) and not self.refus_dit:
            raise DeclarationInvalide("une condition sans le modèle de phrase de son refus")


@dataclass(frozen=True)
class NomParticulier:

    endroit: str
    texte: str
    raison: str
    ligne_du_registre: str

    def __post_init__(self) -> None:
        if self.endroit not in ENDROITS:
            raise DeclarationInvalide(f"nom particulier : endroit « {self.endroit} » inconnu")
        if not (self.texte.strip() and self.raison.strip() and self.ligne_du_registre.strip()):
            raise DeclarationInvalide(f"nom particulier ({self.endroit}) : le texte, sa raison et la ligne du registre sont requis")


@dataclass(frozen=True)
class Compte:

    nom: str
    de: str
    designe_une_personne: bool

    def __post_init__(self) -> None:
        if not self.nom.strip() or not self.de.strip():
            raise DeclarationInvalide("un compte sans nom ou sans sujet")
        if self.designe_une_personne and PLANCHER_DES_PETITS_COMPTES is None:
            raise DeclarationInvalide(
                f"compte « {self.nom} » : un compte qui désigne une personne ne se déclare pas tant que le plancher n'est pas fixé")


@dataclass(frozen=True)
class Contexte:

    instance: Any
    lecteur: Any
    auteur: str
    maintenant: datetime


@dataclass(frozen=True, kw_only=True)
class Geste:

    id: str
    module: str
    libelle: str = ""
    cible: str = ""
    noms_particuliers: tuple[NomParticulier, ...] = ()
    parametres: tuple[Champ | Reference, ...] = ()
    s_applique_a: Condition = field(default_factory=Condition)
    etat_ecran: str | None = None
    droit: str | None = None
    multiple: bool = False
    effet: str | None = None
    lit: tuple[str, ...] | None = ()
    ecrit: tuple[str, ...] | None = ()
    niveau_ia: int = 0
    annulable_par: str = ""
    journal: str = ""
    lecture: tuple[str, ...] = ()
    executer_le_geste: Callable[..., Any] | None = field(default=None, compare=False)
    maquette: str = ""
    comptes: tuple[Compte, ...] = ()
    route: str = ""
    cle_de_route: str = ""
    commande: tuple[str, ...] = ()
    coulisse: bool = False

    def __post_init__(self) -> None:
        def refuse(phrase: str) -> None:
            raise DeclarationInvalide(f"geste « {self.id} » : {phrase}")

        if not _IDENTIFIANT.fullmatch(self.id):
            refuse("l'identifiant doit être « module.nom », en minuscules sans accent")
        if not self.id.startswith(self.module + "."):
            refuse("l'identifiant ne commence pas par son module")
        for mot in self.commande:
            if not _MOT_DE_COMMANDE.fullmatch(mot):
                refuse("un mot de la commande a une forme inadmissible")
        if self.route and not _ROUTE.fullmatch(self.route):
            refuse("la route doit s'écrire « MÉTHODE /chemin »")
        if self.cle_de_route and not self.route:
            refuse("une clé de route sans route")
        if self.route.startswith("GET ") and self.effet != "lit":
            refuse("une route de lecture porte l'effet « lit »")
        if self.niveau_ia == 3:
            refuse("le niveau 3 n'existe pas : aucun magasin ne porte l'origine d'une ligne écrite par une IA")
        if self.niveau_ia not in NIVEAUX_IA:
            refuse("le niveau pour l'IA est 0, 1 ou 2")
        noms = [p.nom for p in self.parametres]
        if len(set(noms)) != len(noms):
            refuse("deux paramètres portent le même nom")
        cibles = [p for p in self.parametres if isinstance(p, Reference) and p.cible]
        if len(cibles) > 1 or (self.multiple and not cibles):
            refuse("un seul paramètre vise l'objet, et un geste « multiple » en a un")
        if self.coulisse:
            self._verifier_une_coulisse(refuse)
        else:
            self._verifier_un_geste(refuse)

    def _verifier_une_coulisse(self, refuse: Callable[[str], None]) -> None:
        if self.niveau_ia != 0:
            refuse("une coulisse est de niveau 0 : une personne la lance, une IA jamais")
        if not self.commande or self.route:
            refuse("une coulisse se déclare par sa commande, sans route")
        if self.module != "coulisses":
            refuse("une coulisse appartient au module « coulisses »")

    def _verifier_un_geste(self, refuse: Callable[[str], None]) -> None:
        if not self.libelle.strip() or not self.maquette.strip():
            refuse("le nom de base et la ligne du registre des maquettes sont requis")
        if self.etat_ecran not in ETATS_ECRAN:
            refuse("l'état d'écran est « active », « à valider » ou « à venir »")
        if self.effet not in EFFETS or self.lit is None or self.ecrit is None:
            refuse("l'effet, ce qu'il lit et ce qu'il écrit se déclarent (la liste est fermée)")
        if self.effet == "lit" and (self.ecrit or not self.lit):
            refuse("un geste qui lit lit quelque chose et n'écrit rien")
        if self.effet in EFFETS_QUI_ECRIVENT and not self.ecrit:
            refuse("un geste qui écrit dit ce qu'il écrit")
        if self.etat_ecran == "à venir" and (self.niveau_ia or self.route or self.commande):
            refuse("un geste « à venir » ne s'offre nulle part : ni niveau, ni route, ni commande")
        if self.niveau_ia >= 1 and not (self.lecture and callable(self.executer_le_geste) and self.commande
                                        and self.etat_ecran == "active"):
            refuse("un geste ouvert à l'IA est actif, a une commande, une fonction, et la lecture qui montre ce qu'il écrit")
        self._verifier_les_noms(refuse)

    def _verifier_les_noms(self, refuse: Callable[[str], None]) -> None:
        base = self.libelle
        if "…" in base or "(" in base or not base[:1].isupper():
            refuse("le nom de base commence par une majuscule et ne porte ni points de suspension ni nombre : les règles les ajoutent")
        vus: set[str] = set()
        for exception in self.noms_particuliers:
            if exception.endroit in vus or exception.texte == base:
                refuse("une exception de nom doublonne le nom de base ou un autre endroit")
            vus.add(exception.endroit)


def ouvre_une_fenetre(geste: Geste) -> bool:
    return any(isinstance(p, Champ) for p in geste.parametres)


def nom_pour(geste: Geste, endroit: str, *, nombre: int | None = None) -> str:
    if endroit not in ENDROITS:
        raise DeclarationInvalide(f"endroit « {endroit} » inconnu")
    nom = next((e.texte for e in geste.noms_particuliers if e.endroit == endroit), geste.libelle)
    if endroit == "menu" and nombre is not None:
        nom += f" ({nombre})"
    return nom + ("…" if ouvre_une_fenetre(geste) else "")


def formes_permises_a_l_ia(geste: Geste) -> tuple[str, ...]:
    if geste.niveau_ia == 0:
        return ()
    if geste.effet in EFFETS_JAMAIS_EXECUTES_PAR_L_IA:
        return ("proposer",)
    return ("proposer", "executer")
