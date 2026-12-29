# -*- coding: utf-8 -*-
from __future__ import annotations

import copy
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator, Mapping

from ...vault import gouvernance_store
from . import contenu as contenu_mod
from . import schema
from .contenu import GesteRefuse


def nouvel_identifiant(prefixe: str) -> str:
    return "%s-%s" % (prefixe, uuid.uuid4().hex[:24])


def _controler_identifiant(contexte: str, nom: str, valeur: str) -> None:
    if valeur and not contenu_mod.identifiant_valide(valeur):
        raise GesteRefuse("%s : %s : identifiant attendu" % (contexte, nom))


class Ecrivain:

    def __init__(self, connection: sqlite3.Connection, *, auteur: str, maintenant: datetime) -> None:
        if not contenu_mod.identifiant_valide(auteur):
            raise GesteRefuse("auteur : identifiant attendu")
        self._cx = connection
        self.auteur = auteur
        self.ecrit_le = maintenant.isoformat(timespec="seconds")
        self.aujourdhui = maintenant.date()
        self._ordres: dict[str, int] = {}

    @property
    def connexion(self) -> sqlite3.Connection:
        return self._cx

    def au_nom_de(self, auteur: str) -> "Ecrivain":
        if not contenu_mod.identifiant_valide(auteur):
            raise GesteRefuse("auteur : identifiant attendu")
        signe = copy.copy(self)
        signe.auteur = auteur
        return signe

    def _prochain_ordre(self, table: str) -> int:
        if table not in self._ordres:
            (plus_grand,) = self._cx.execute(
                f'SELECT MAX(CAST(ordre AS INTEGER)) FROM "{table}"'
            ).fetchone()
            self._ordres[table] = int(plus_grand or 0)
        self._ordres[table] += 1
        return self._ordres[table]

    def _inserer(self, table: str, valeurs: Mapping[str, Any]) -> None:
        colonnes = schema.COLONNES[table]
        noms = ", ".join(f'"{nom}"' for nom in colonnes)
        marques = ", ".join("?" for _ in colonnes)
        self._cx.execute(
            f'INSERT INTO "{table}" ({noms}) VALUES ({marques})',
            tuple(str(valeurs.get(nom, "")) for nom in colonnes),
        )

    def ligne(
        self,
        type_ligne: str,
        contenu: Mapping[str, Any],
        *,
        ticket_id: str = "",
        element_id: str = "",
        date_fait: str = "",
        source: str = schema.SOURCE_SAISIE,
        import_id: str = "",
        ligne_id: str = "",
    ) -> str:
        if type_ligne not in schema.TYPES_LIGNE:
            raise GesteRefuse("type de ligne hors liste")
        normal = contenu_mod.valider(type_ligne, contenu)
        jour_fait = date_fait or self.aujourdhui.isoformat()
        jour = contenu_mod.jour(jour_fait)
        if jour is None:
            raise GesteRefuse("%s : date du fait illisible : AAAA-MM-JJ attendu" % type_ligne)
        if jour > self.aujourdhui:
            raise GesteRefuse("%s : date du fait dans le futur" % type_ligne)
        if source not in (schema.SOURCE_SAISIE, schema.SOURCE_REGISTRE):
            _controler_identifiant(type_ligne, "source", source)
        for nom, valeur in (("ticket_id", ticket_id), ("element_id", element_id),
                            ("import_id", import_id), ("ligne_id", ligne_id)):
            _controler_identifiant(type_ligne, nom, valeur)
        ligne_id = ligne_id or nouvel_identifiant("LG")
        self._inserer(schema.TABLE_JOURNAL, {
            "ligne_id": ligne_id, "type": type_ligne, "ticket_id": ticket_id,
            "element_id": element_id, "date_fait": jour_fait, "auteur": self.auteur,
            "source": source, "contenu": contenu_mod.serialiser(normal), "import_id": import_id,
            "ordre": self._prochain_ordre(schema.TABLE_JOURNAL), "ecrit_le": self.ecrit_le,
        })
        return ligne_id

    def lien(
        self,
        source: tuple[str, str],
        relation: str,
        cible: tuple[str, str],
        *,
        provenance: str,
        regle: str = "",
        passage_id: str = "",
        preuve: str = "",
        repond_a_lien: str = "",
        ligne_id: str = "",
    ) -> str:
        for genre, _ in (source, cible):
            if genre in schema.GENRES_RESERVES:
                raise GesteRefuse("lien : genre réservé au lot %s" % schema.GENRES_RESERVES[genre])
            if genre not in schema.GENRES:
                raise GesteRefuse("lien : genre hors liste")
        if relation in schema.RELATIONS_RESERVEES:
            raise GesteRefuse("lien : relation réservée au lot %s" % schema.RELATIONS_RESERVEES[relation])
        if relation not in schema.RELATIONS:
            raise GesteRefuse("lien : relation hors liste")
        if provenance in schema.PROVENANCES_RESERVEES:
            raise GesteRefuse("lien : provenance réservée au lot %s" % schema.PROVENANCES_RESERVEES[provenance])
        if provenance not in schema.PROVENANCES:
            raise GesteRefuse("lien : provenance hors liste")
        if provenance == "propose" and not (regle and passage_id):
            raise GesteRefuse("lien : une proposition nomme sa règle et son passage")
        if provenance in ("confirme", "refuse", "defait") and not repond_a_lien:
            raise GesteRefuse("lien : une réponse nomme le lien auquel elle répond")
        for nom, valeur in (("source", source[1]), ("cible", cible[1]), ("passage_id", passage_id),
                            ("repond_a_lien", repond_a_lien), ("ligne_id", ligne_id)):
            if nom in ("source", "cible") and not valeur:
                raise GesteRefuse("lien : %s : identifiant attendu" % nom)
            _controler_identifiant("lien", nom, valeur)
        if regle and not contenu_mod.categorie_valide(regle):
            raise GesteRefuse("lien : regle : mot en minuscules et soulignés attendu")
        preuve = " ".join(preuve.split())
        if len(preuve) > 200:
            raise GesteRefuse("lien : preuve de plus de 200 caractères")
        lien_id = nouvel_identifiant("LN")
        self._inserer(schema.TABLE_LIENS, {
            "lien_id": lien_id, "source_kind": source[0], "source_id": source[1],
            "relation": relation, "target_kind": cible[0], "target_id": cible[1],
            "provenance": provenance, "regle": regle, "passage_id": passage_id, "preuve": preuve,
            "repond_a_lien": repond_a_lien, "auteur": self.auteur, "ligne_id": ligne_id,
            "ordre": self._prochain_ordre(schema.TABLE_LIENS), "ecrit_le": self.ecrit_le,
        })
        return lien_id

    def ouvrir_ticket(
        self,
        objet: str,
        type_ticket: str,
        *,
        provenance: str = "geste",
        date_fait: str = "",
        ancien_numero: str = "",
        source: str = schema.SOURCE_SAISIE,
        import_id: str = "",
    ) -> tuple[str, str, str]:
        if provenance not in schema.PROVENANCES_TICKET:
            raise GesteRefuse("ticket : provenance hors liste")
        _controler_identifiant("ticket", "ancien_numero", ancien_numero)
        ticket_id = nouvel_identifiant("TK")
        ligne_id = self.ligne(
            "ouverture", {"objet": objet, "type_ticket": type_ticket}, ticket_id=ticket_id,
            date_fait=date_fait, source=source, import_id=import_id,
        )
        numero = self._prochain_numero()
        self._inserer(schema.TABLE_TICKETS, {
            "ticket_id": ticket_id, "numero": numero, "ancien_numero": ancien_numero,
            "provenance": provenance, "cree_par_ligne": ligne_id, "ecrit_le": self.ecrit_le,
        })
        return ticket_id, numero, ligne_id

    def creer_element(
        self,
        nature: str,
        type_ligne: str,
        contenu: Mapping[str, Any],
        *,
        ticket_id: str,
        date_fait: str = "",
        source: str = schema.SOURCE_SAISIE,
        import_id: str = "",
        element_id: str = "",
    ) -> tuple[str, str]:
        attendu = {"signalement": "signalement_ouvert", "piece": "piece_creee", "etape": "etape_ajoutee"}
        if attendu.get(nature) != type_ligne:
            raise GesteRefuse("élément : nature hors liste, ou ligne de création inattendue")
        _controler_identifiant("élément", "element_id", element_id)
        element_id = element_id or nouvel_identifiant({"signalement": "SG", "piece": "PC", "etape": "ET"}[nature])
        ligne_id = self.ligne(
            type_ligne, contenu, ticket_id=ticket_id, element_id=element_id, date_fait=date_fait,
            source=source, import_id=import_id,
        )
        self._inserer(schema.TABLE_ELEMENTS, {
            "element_id": element_id, "nature": nature, "ticket_origine": ticket_id,
            "cree_par_ligne": ligne_id, "ecrit_le": self.ecrit_le,
        })
        return element_id, ligne_id

    def creer_interlocuteur(self, contenu: Mapping[str, Any], *, interlocuteur_id: str = "") -> tuple[str, str]:
        _controler_identifiant("interlocuteur", "interlocuteur_id", interlocuteur_id)
        interlocuteur_id = interlocuteur_id or nouvel_identifiant("IN")
        ligne_id = self.ligne("interlocuteur", {**contenu, "interlocuteur": interlocuteur_id})
        self._inserer(schema.TABLE_INTERLOCUTEURS, {
            "interlocuteur_id": interlocuteur_id, "cree_par_ligne": ligne_id,
            "ecrit_le": self.ecrit_le,
        })
        return interlocuteur_id, ligne_id

    def inserer_trace(self, table: str, valeurs: Mapping[str, Any]) -> None:
        if table not in (schema.TABLE_IMPORTS, schema.TABLE_IMPORT_REFUS, schema.TABLE_IMPORT_TRACE,
                         schema.TABLE_IMPORT_OUI):
            raise GesteRefuse("trace : table hors liste")
        if "ordre" in schema.COLONNES[table]:
            valeurs = {**valeurs, "ordre": self._prochain_ordre(table)}
        self._inserer(table, valeurs)

    def _prochain_numero(self) -> str:
        numeros = [
            int(numero[2:])
            for (numero,) in self._cx.execute(
                f'SELECT numero FROM "{schema.TABLE_TICKETS}" WHERE numero LIKE ?', ("T-%",)
            )
            if numero[2:].isdigit()
        ]
        return "T-%04d" % (max(numeros, default=0) + 1)


@contextmanager
def transaction(
    instance: Any, *, maintenant: datetime, auteur: str = schema.AUTEUR_PAR_DEFAUT
) -> Iterator[Ecrivain]:
    with gouvernance_store.connexion(instance) as connection:
        schema.assurer_tables(connection)
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            yield Ecrivain(connection, auteur=auteur, maintenant=maintenant)
