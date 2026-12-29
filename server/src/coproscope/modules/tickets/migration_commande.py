# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from ...core.common import read_csv
from ...vault.gouvernance_store import GouvernanceStoreIndisponible
from .. import incidentops, requestops
from .contenu import GesteRefuse
from .contenu import jour as jour_lu
from . import lecture, schema, verrou
from .attentes import RELIRE
from .etats import calculer
from .migration import connexion_de_migration, ecrivain_sur, forme_la_plus_proche, migrer_lignes, migrer_registre
from .migration_suivis import CATEGORIES as CATEGORIES_SUIVIS
from .migration_suivis import FORME as FORME_SUIVIS
from .migration_suivis import SCHEMA_DES_TABLES as SCHEMA_DES_SUIVIS
from .migration_suivis import TABLES as TABLES_SUIVIS
from .migration_suivis import lignes_des_suivis
from .paves import a_relire as est_a_relire
from .paves import rang as pave_de
from .migration_demandes import FORMES as FORMES_DEMANDES
from .migration_incidents import FORME as FORME_INCIDENTS

REFUS = (GesteRefuse, GouvernanceStoreIndisponible)

FORMES = (FORME_INCIDENTS, *FORMES_DEMANDES)
CANDIDATS = (
    ("registre des incidents", incidentops.incident_register_path),
    ("registre des demandes (clé requests)", requestops.request_register_path),
    ("journal des demandes", requestops.request_action_log_path),
)
LOT_REGISTRES, LOT_SUIVIS = "registres", "suivis"


def portes(instance: Any = None) -> list[verrou.Porte]:
    instances = (instance,) if instance is not None else ()
    return [verrou.porte_de_fichier(LOT_REGISTRES, role, chemin_de, instances) for role, chemin_de in CANDIDATS] + [
        verrou.Porte(LOT_SUIVIS, "tables des suivis", tables=frozenset(TABLES_SUIVIS), declarant=SCHEMA_DES_SUIVIS)]


def ecrivains_declares() -> dict[str, list[tuple[str, Any]]]:
    return {LOT_REGISTRES: [(forme.nom, e) for forme in FORMES for e in forme.ecrivains],
            LOT_SUIVIS: [(FORME_SUIVIS.nom, e) for e in FORME_SUIVIS.ecrivains]}


def mesure(instance: Any = None) -> verrou.Mesure:
    return verrou.mesurer(portes(instance), ecrivains_declares())


def inventaire(instance: Any) -> frozenset[str]:
    try:
        chemin = instance.register("documents")
    except KeyError:
        return frozenset()
    _, lignes = read_csv(chemin)
    return frozenset(ligne["doc_id"] for ligne in lignes if ligne.get("doc_id"))


def _empreinte(objet: Any) -> str:
    return hashlib.sha256(json.dumps(objet, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _comparer(empreintes: dict[str, str], oui_registres: str, oui_suivis: str) -> None:
    bouges = [lot for lot, attendue in ((LOT_REGISTRES, oui_registres), (LOT_SUIVIS, oui_suivis))
              if attendue and empreintes.get(lot) != attendue]
    if bouges:
        raise verrou.PassageRefuse("passage réel refusé : %s bougé depuis le compte rendu lu (empreinte différente)"
                                   % " et ".join("le lot %s a" % lot for lot in bouges))


def migrer(
    instance: Any, auteur: str, *, maintenant: datetime, essai: bool = False, oui_registres: str = "",
    oui_suivis: str = "", oui_le: str = "",
) -> dict[str, Any]:
    if auteur not in schema.CATEGORIES_CONNUES and auteur != schema.AUTEUR_PAR_DEFAUT:
        raise GesteRefuse("auteur : un rôle est attendu (une catégorie d'interlocuteur), jamais un nom")
    if essai:
        return _passer(instance, auteur, maintenant=maintenant, essai=True, suivis=True)
    verrou.verifier(mesure(instance), [LOT_REGISTRES] + ([LOT_SUIVIS] if oui_suivis else []))
    if not oui_registres:
        raise verrou.PassageRefuse("passage réel refusé : il faut l'empreinte du compte rendu de l'essai lu "
                                   "par le porteur du projet, pour les registres")
    jour_du_oui = jour_lu(oui_le) if oui_le else None
    if oui_le and (jour_du_oui is None or jour_du_oui > maintenant.date()):
        raise verrou.PassageRefuse("passage réel refusé : la date du oui se lit AAAA-MM-JJ, et ne vient pas après "
                                   "le passage")
    relu = _passer(instance, auteur, maintenant=maintenant, essai=True, suivis=bool(oui_suivis))
    _comparer(relu["empreintes"], oui_registres, oui_suivis)
    return _passer(instance, auteur, maintenant=maintenant, essai=False, suivis=bool(oui_suivis),
                   attendues=(oui_registres, oui_suivis), oui_le=oui_le)


def _tracer_le_oui(ecrivain: Any, attendues: tuple[str, str], oui_le: str, lance_par: str) -> list[dict[str, str]]:
    traces = []
    for lot, empreinte in zip((LOT_REGISTRES, LOT_SUIVIS), attendues):
        if empreinte:
            trace = {"lot": lot, "empreinte": empreinte, "oui_le": oui_le, "passe_le": ecrivain.ecrit_le,
                     "auteur": lance_par}
            ecrivain.inserer_trace(schema.TABLE_IMPORT_OUI, trace)
            traces.append(trace)
    return traces


def _passer(
    instance: Any, auteur: str, *, maintenant: datetime, essai: bool, suivis: bool,
    attendues: tuple[str, str] | None = None, oui_le: str = "",
) -> dict[str, Any]:
    traces_du_oui: list[dict[str, str]] = []
    refuses: list[dict[str, Any]] = []
    vides: list[dict[str, str]] = []
    reconnus = []
    sources = []
    vus = set()
    for role, chemin_de in CANDIDATS:
        chemin = chemin_de(instance)
        if not chemin.exists() or chemin.resolve() in vus:
            continue
        vus.add(chemin.resolve())
        sources.append((role, chemin))
        entete, lignes = read_csv(chemin)
        forme, raison = forme_la_plus_proche(entete, list(FORMES))
        if not lignes:
            vides.append({"fichier": role, "en_tete": ("forme %s" % forme.nom) if forme is not None else raison})
        elif forme is None:
            refuses.append({"fichier": role, "lignes_non_examinees": len(lignes), "raison": raison})
        else:
            reconnus.append((forme, chemin))
    rang = {forme.nom: n for n, forme in enumerate(FORMES)}
    rapports = []
    rapport_suivis = None
    with connexion_de_migration(instance, essai=essai) as connection:
        with connection:
            ecrivain = ecrivain_sur(connection, auteur=schema.AUTEUR_DE_LA_REPRISE, maintenant=maintenant)
            magasin = lecture.lire_connexion(connection)
            interlocuteurs: dict[str, str] = {}
            for ligne in magasin.journal:
                if ligne.type == "interlocuteur" and not ligne.contenu.get("groupe"):
                    interlocuteurs.setdefault(str(ligne.contenu["categorie"]), str(ligne.contenu["interlocuteur"]))
            if any(forme.nom == "demandes_syndic" for forme, _ in reconnus):
                for categorie in ("conseil_syndical", "syndic"):
                    if categorie not in interlocuteurs:
                        interlocuteurs[categorie] = ecrivain.creer_interlocuteur({"categorie": categorie})[0]
            tickets_par_source = {
                (row["registre"], row["identifiant_source"]): row["objet_id"]
                for row in connection.execute(
                    f'SELECT * FROM "{schema.TABLE_IMPORT_TRACE}" WHERE objet_kind = ?', ("ticket",)
                )
            }
            documents = inventaire(instance)
            lignes_suivis = lignes_des_suivis(connection)
            pris = lignes_suivis if suivis else []
            roles = {CATEGORIES_SUIVIS[ev["acteur"]] for s in pris for ev in json.loads(s["evenements"])
                     if ev.get("acteur") in CATEGORIES_SUIVIS}
            for categorie in sorted(roles | ({"conseil_syndical", "syndic", "coproprietaire"} if pris else set())):
                if categorie not in interlocuteurs:
                    interlocuteurs[categorie] = ecrivain.creer_interlocuteur({"categorie": categorie})[0]
            for forme, chemin in sorted(reconnus, key=lambda r: rang[r[0].nom]):
                rapports.append(migrer_registre(
                    ecrivain, forme, chemin, inventaire=documents, tickets_par_source=tickets_par_source,
                    interlocuteurs=interlocuteurs,
                ).en_table())
            empreinte_suivis = hashlib.sha256(json.dumps(lignes_suivis, sort_keys=True).encode("utf-8")).hexdigest() \
                if lignes_suivis else ""
            if pris:
                rapport_suivis = migrer_lignes(
                    ecrivain, FORME_SUIVIS, pris, empreinte_suivis, inventaire=documents,
                    tickets_par_source=tickets_par_source, interlocuteurs=interlocuteurs,
                ).en_table()
            empreintes = {
                LOT_REGISTRES: _empreinte({
                    "sources": [{"fichier": role, "empreinte": hashlib.sha256(chemin.read_bytes()).hexdigest()}
                                for role, chemin in sources],
                    "registres": rapports, "fichiers_refuses": refuses, "registres_vides": vides}),
                LOT_SUIVIS: _empreinte({"suivis": empreinte_suivis, "compte": rapport_suivis}) if suivis else "",
            }
            if attendues is not None:
                _comparer(empreintes, *attendues)
                traces_du_oui = _tracer_le_oui(ecrivain, attendues, oui_le, auteur)
            repartition: dict[str, int] = {}
            a_relire: list[str] = []
            pour_relire_seul = 0
            for ticket in calculer(lecture.lire_connexion(connection), maintenant.date()).tickets:
                if ticket.provenance == "migration":
                    repartition[pave_de(ticket)] = repartition.get(pave_de(ticket), 0) + 1
                    if est_a_relire(ticket):
                        a_relire.append(ticket.ticket_id)
                    pour_relire_seul += ticket.principale is not None and ticket.principale.attendu == RELIRE
    return {"essai": essai, "fichiers_refuses": refuses, "registres_vides": vides,
            "registres": rapports + ([rapport_suivis] if rapport_suivis is not None else []),
            "repartition_par_pave": dict(sorted(repartition.items())), "tickets_a_relire": len(a_relire),
            "conseil_pour_relire_seul": pour_relire_seul, "empreintes": empreintes,
            **({"suivis_hors_du_passage": len(lignes_suivis)} if lignes_suivis and not suivis else {}),
            **({"oui": traces_du_oui} if attendues is not None else {})}


def executer(
    instance: Any, auteur: str, *, maintenant: datetime | None = None, essai: bool = False,
    oui_registres: str = "", oui_suivis: str = "", oui_le: str = "",
) -> tuple[int, dict[str, Any]]:
    rapport = migrer(instance, auteur, maintenant=maintenant or datetime.now().replace(microsecond=0), essai=essai,
                     oui_registres=oui_registres, oui_suivis=oui_suivis, oui_le=oui_le)
    if not rapport["registres"] and not rapport["fichiers_refuses"] and not rapport["registres_vides"]:
        return 1, {**rapport, "raison": "aucun registre à migrer"}
    refus = rapport["fichiers_refuses"] or any(r["refusees"] for r in rapport["registres"])
    return (3 if refus else 0), rapport
