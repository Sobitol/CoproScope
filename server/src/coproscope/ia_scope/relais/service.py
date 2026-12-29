# -*- coding: utf-8 -*-
from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
from typing import Any

from ...core.mode_ia import NATURE_INVENTEE, NOM_DU_FICHIER_D_INSTANCE, nature_de_l_instance
from ...recherche.lecteur import CONSEIL_SYNDICAL
from . import consigne as consigne_du_relais
from . import environnement, liste_fermee, profil, refus, releve
from .envoi import Envoi
from .flux import s_encode
from .lancement import DELAI_DU_RELAIS, Lancement, LancementRefuse, commande, trouver_le_cli
from .usage import PANNES_DU_REGISTRE, Usage

CARACTERES_MAX = 40_000
PLAFOND_DE_QUESTIONS = 10


def est_inventee(instance: Any) -> bool:
    chemin = getattr(instance, "path", None)
    if not isinstance(chemin, Path) or chemin.name != NOM_DU_FICHIER_D_INSTANCE:
        return False
    return nature_de_l_instance(chemin.parent) == NATURE_INVENTEE


class Refus(Exception):

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

    @property
    def statut(self) -> int:
        return refus.statut(self.code)

    @property
    def phrase(self) -> str:
        return refus.phrase(self.code)


class Relais:
    def __init__(
        self, instance: Any, *, profil: Path | None, cli: Sequence[str] | None = None,
        supplement_env: Mapping[str, str] | None = None, delai: float = DELAI_DU_RELAIS, plafond: int = PLAFOND_DE_QUESTIONS,
        source_env: Mapping[str, str] | None = None,
    ) -> None:
        self._instance = instance
        self._profil = profil
        self._cli, self._supplement, self._delai, self._plafond = cli, supplement_env, delai, plafond
        self._source_env = source_env
        self._usage = Usage(profil) if profil is not None else None
        self._verrou = threading.Lock()
        self._allume = False
        self._choix_confirme: tuple[str, str] | None = None
        self._questions = 0
        self._en_cours: Envoi | object | None = None
        self._comptes_perdus = 0
        self._verrou_des_comptes = threading.Lock()

    def _maintenant(self) -> datetime:
        return datetime.now().astimezone()

    def _noter_un_compte_perdu(self) -> None:
        with self._verrou_des_comptes:
            self._comptes_perdus += 1

    def etat(self) -> dict[str, Any]:
        confirme = self._choix_confirme
        usage: dict[str, object] | None = None
        illisible = False
        if self._usage is not None:
            try:
                usage = self._usage.semaine(self._maintenant())
            except PANNES_DU_REGISTRE:
                illisible = True
        return {
            "allume": self._allume, "instance_inventee": est_inventee(self._instance), "questions": self._questions,
            "plafond": self._plafond, "en_cours": self._en_cours is not None,
            "choix": {"modele": confirme[0], "effort": confirme[1]} if confirme else
            {"modele": liste_fermee.MODELE_PAR_DEFAUT.cle, "effort": liste_fermee.EFFORT_PAR_DEFAUT.cle},
            "usage": usage, "usage_illisible": illisible, "comptes_perdus": self._comptes_perdus,
        }

    def catalogue(self) -> dict[str, Any]:
        return {**liste_fermee.catalogue(), "phrases": refus.catalogue(), "caracteres_max": CARACTERES_MAX,
                "conservation_du_releve": releve.CONSERVATION}

    def _refuser(self, code: str) -> Refus:
        if self._usage is not None:
            try:
                self._usage.compter_refus(code, self._maintenant())
            except PANNES_DU_REGISTRE:
                self._noter_un_compte_perdu()
        return Refus(code)

    def _conditions_d_entree(self) -> None:
        if not est_inventee(self._instance):
            raise self._refuser("instance")
        if environnement.variables_interdites(self._source_env):
            raise self._refuser("environnement")

    def allumer(self) -> None:
        self._conditions_d_entree()
        if self._profil is None or profil.raison_du_lieu(self._profil):
            raise self._refuser("lieu")
        try:
            self._usage.purger(self._maintenant())
        except PANNES_DU_REGISTRE:
            raise self._refuser("lieu") from None
        self._allume = True

    def eteindre(self) -> None:
        self._allume = False
        self.couper()

    def choisir(self, cle_du_modele: object, cle_de_l_effort: object) -> dict[str, str]:
        try:
            choix = liste_fermee.choisir(cle_du_modele, cle_de_l_effort)
        except liste_fermee.HorsListe:
            raise self._refuser("liste") from None
        self._choix_confirme = (choix.modele.cle, choix.effort.cle)
        return {"modele": choix.modele.cle, "effort": choix.effort.cle}

    def couper(self) -> bool:
        envoi = self._en_cours
        if isinstance(envoi, Envoi):
            envoi.couper()
            return True
        return False

    def regler_la_conservation(self, jours: object) -> int:
        if self._usage is None:
            raise self._refuser("lieu")
        try:
            return self._usage.regler(jours)
        except ValueError:
            raise self._refuser("forme") from None
        except PANNES_DU_REGISTRE:
            raise self._refuser("lieu") from None

    def environnement_du_fils(self) -> dict[str, str]:
        return environnement.construire(self._source_env, self._supplement)

    def _lire_la_demande(self, demande: object) -> tuple[str, list[str], str, str, str | None]:
        if not isinstance(demande, dict):
            raise self._refuser("forme")
        texte, conversation = demande.get("texte"), demande.get("conversation")
        if not isinstance(texte, str) or not isinstance(demande.get("modele"), str) or not isinstance(demande.get("effort"), str) \
                or not (conversation is None or isinstance(conversation, str)):
            raise self._refuser("forme")
        joints = releve.joints_propres(demande.get("joints"))
        if not all(s_encode(t) for t in (texte, *joints, *([conversation] if conversation else []))):
            raise self._refuser("forme")
        if not texte.strip():
            raise self._refuser("vide")
        if len(texte) > CARACTERES_MAX:
            raise self._refuser("taille")
        return texte, joints, demande["modele"], demande["effort"], conversation

    def _reserver(self) -> object:
        with self._verrou:
            if self._en_cours is not None:
                raise self._refuser("occupe")
            self._en_cours = place = object()
            return place

    def _liberer(self, quoi: object) -> None:
        with self._verrou:
            if self._en_cours is quoi:
                self._en_cours = None

    def ouvrir(self, demande: object, lecteur: Any) -> Envoi:
        if getattr(lecteur, "public", None) != CONSEIL_SYNDICAL:
            raise self._refuser("lecteur")
        if not self._allume:
            raise self._refuser("eteint")
        self._conditions_d_entree()
        texte, joints, cle_modele, cle_effort, conversation = self._lire_la_demande(demande)
        try:
            choix = liste_fermee.choisir(cle_modele, cle_effort)
        except liste_fermee.HorsListe:
            raise self._refuser("liste") from None
        if choix.au_dessus_du_defaut and self._choix_confirme != (cle_modele, cle_effort):
            raise self._refuser("geste")
        if self._questions >= self._plafond:
            raise self._refuser("plafond")
        place = self._reserver()
        parti = False
        try:
            envoi = self._partir(place, texte, joints, choix, conversation)
            parti = True
            return envoi
        finally:
            if not parti:
                self._liberer(place)

    def _partir(self, place: object, texte: str, joints: list[str], choix: liste_fermee.Choix, conversation: str | None) -> Envoi:
        if self._profil is None or profil.raison_du_lieu(self._profil):
            raise self._refuser("lieu")
        cli = list(self._cli) if self._cli is not None else trouver_le_cli()
        if cli is None:
            raise self._refuser("cli")
        corps = consigne_du_relais.corps_envoye(texte)
        envoi_id = releve.nouvel_identifiant()
        pile = ExitStack()
        rendu = False
        try:
            travail = pile.enter_context(profil.dossier_de_travail(self._profil))
            try:
                conversation = releve.ecrire_le_depart(
                    self._instance, conversation=conversation, envoi=envoi_id, corps=corps.decode("utf-8"), joints=joints,
                    consigne=consigne_du_relais.CONSIGNE, modele=choix.modele.cle, effort=choix.effort.cle,
                    au_dessus=choix.au_dessus_du_defaut)
            except releve.ConversationInconnue:
                raise self._refuser("conversation") from None
            except releve.ReleveIndisponible:
                raise self._refuser("releve") from None
            self._questions += 1
            lancement = Lancement(
                commande(cli, choix.modele.identifiant, choix.effort.argument, consigne_du_relais.CONSIGNE),
                self.environnement_du_fils(), travail, corps, self._delai)
            envoi = Envoi(
                instance=self._instance, conversation=conversation, envoi=envoi_id, modele=choix.modele.cle,
                effort=choix.effort.cle, au_dessus=choix.au_dessus_du_defaut, lancement=lancement, pile=pile,
                ecrire_l_issue=releve.ecrire_l_issue, delai=self._delai, liberer=self._liberer,
                compte_perdu=self._noter_un_compte_perdu,
                compter_question=lambda **k: self._usage.compter_question(maintenant=self._maintenant(), **k),
                compter_arret=lambda code: self._usage.compter_arret(code, self._maintenant()))
            with self._verrou:
                self._en_cours = envoi
            try:
                lancement.demarrer()
            except LancementRefuse as echec:
                envoi.fermer_sans_avoir_tourne(echec.code)
                raise Refus(echec.code) from None
            rendu = True
            return envoi
        finally:
            if not rendu:
                pile.close()
