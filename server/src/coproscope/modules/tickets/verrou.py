# -*- coding: utf-8 -*-
from __future__ import annotations

import dis
import importlib
import importlib.util
import sys
import types
from dataclasses import dataclass
from functools import cached_property, lru_cache, partial
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ...core.common import REGISTER_KEY_ALIASES
from .contenu import GesteRefuse
from .verrou_noms import noms_declares
from .verrou_textes import DECLARATION as DECLARATION
from .verrou_textes import contenu_de, du_paquet, textes_des

RACINES: tuple[str, ...] = ("coproscope.cli:main", "coproscope.executable_app:main")
CONTROLES: dict[str, str] = {
    "coproscope.cli:main": "coproscope.modules.tickets.migration_commande:executer",
    "coproscope.executable_app:main": "coproscope.web.app:create_app",
}
SANS_ECRITURE: dict[str, str] = {
    "coproscope.modules.incidentops:read_incident_register": "lit le registre",
    "coproscope.modules.requestops:read_request_register": "lit le registre",
    "coproscope.modules.coprolink:request_metrics": "compte les lignes du registre",
    "coproscope.modules.decisionops:_request_links": "lit le registre pour y chercher des liens",
    "coproscope.web.viewmodels._source_models:_incident_model": "lit le registre pour l'afficher",
    "coproscope.web.incidentops_view:lire_source": "lit le registre pour l'écran des incidents et pour son état en pause",
    "coproscope.web.requests_view:build_requests_view": "lit le registre pour l'écran des demandes",
    "coproscope.web.requests_view:_empty_state": "compose l'état vide de l'écran des demandes",
    "coproscope.web.requests_view:_read_actions": "lit le journal pour l'écran des demandes",
    "coproscope.modules._suivis_import:_magasin": "lit les suivis et leurs événements",
    "coproscope.modules._suivis_store:_prochain_numero": "lit les numéros déjà donnés",
    "coproscope.modules._suivis_store:lire_journal": "lit les suivis pour l'écran",
    "coproscope.modules._suivis_schema:assurer_tables": "crée les tables vides, sans aucune ligne",
    "coproscope.modules.tickets.migration_suivis:lignes_des_suivis": "lit les suivis pour la migration",
    "coproscope.core.doctor:run_doctor":
        "met le chemin de chaque registre dans le diagnostic, imprimé et noté au journal de la commande, sans l'ouvrir",
    "coproscope.core.doctor:_append_layout_doctrine_status":
        "vérifie, pour le diagnostic, que chaque registre est sous la racine technique, sans l'ouvrir",
    "coproscope.modules.docuscope:_protected_roots":
        "écarte les dossiers des registres du parcours de l'inventaire, sans les ouvrir",
    "coproscope.modules.instance_layout:_recommended_settings":
        "compose la configuration recommandée d'une instance, où le chemin du registre est une valeur",
    "coproscope.modules.demoops:_write_instance_config":
        "écrit la configuration de l'instance de démonstration, où le chemin du registre est une valeur",
}
RELAIS: dict[str, str] = {
    "coproscope.web.requests_view:_request_register_path": "coproscope.modules.requestops:request_register_path",
    "coproscope.web.requests_view:_action_log_path": "coproscope.modules.requestops:request_action_log_path",
}
ETATS: dict[str, str] = {
    "coproscope.core.enceinte:_DANS_LE_CROCHET":
        "la marque, propre à chaque fil, que la garde des sorties est en train de juger : ce qu'elle ouvre alors ne se juge "
        "pas ; vrai ou faux, jamais un chemin",
    "coproscope.core.enceinte:_EN_COURS":
        "les appels d'outils que la garde des sorties juge en ce moment : ajoutés à l'ouverture d'un appel, retirés à sa "
        "fermeture, vides le reste du temps",
    "coproscope.core.estampille_artefact:_CONNUS": "les artefacts connus de chaque instance, remplis à chaque écriture",
    "coproscope.core.verrou_entre_programmes:_tenus":
        "les verrous de programmes que ce fil d'exécution tient en ce moment, par leur nom ; rien quand il les rend",
    "coproscope.modules._actes_lectures:_ETAT":
        "la mémoire de lecture d'une page de contrôle (Comptes), propre au fil d'exécution qui l'ouvre : les tables lues une "
        "fois, vidées à la première écriture et à la fermeture du bloc, jamais gardées d'une requête à l'autre",
    "coproscope.modules.lecteur_etat:_EMPREINTES": "les empreintes des fichiers que le lecteur a ouverts",
    "coproscope.modules.recetteops:MEMORY_ROWS": "les annotations de recette gardées en mémoire, par instance",
    "coproscope.recherche.lectures:_VALEURS_PAR_INDEX":
        "les mots des valeurs d'un champ à courte liste, gardés par index de source (la lecture du mot de tête) : "
        "rempli à la première frappe, perdu avec l'index, qui est un autre objet pour chaque version de la source",
    "coproscope.recherche.moteur:_MAGASIN_DU_PROCESSUS":
        "le magasin d'index du module de recherche : un index par instance, public et source, rempli à la première "
        "recherche, puis refait à chaque nouvelle empreinte de la source",
    "coproscope.recherche.seuil_de_vue:_RAPPELEES":
        "les vues dont le journal a déjà dit que leur plancher l'emporte sur le choix enregistré : la liste repart de "
        "rien à chaque nouveau choix",
    "coproscope.recherche.seuil_de_vue:_RETENU":
        "le dernier choix vérifié pour la recherche, retenu tant que le magasin rend le même objet : refait quand le "
        "magasin en rend un autre",
    "coproscope.vault.cle_emballee:_REGISTRE":
        "les clés ouvertes du coffre, par coffre déverrouillé dans ce processus : jamais rendu ni lu par un parcours",
    "coproscope.web.canevas_colonnes_route:COLONNES_DES_ECRANS":
        "les colonnes que chaque écran à disposition réglable déclare à son import, dans l'ordre d'origine : déclarées une "
        "fois par écran, jamais lues d'une instance",
    "coproscope.web.docops_feedback_route:_MEMORY_FEEDBACK_ROWS":
        "les retours sur les documents gardés en mémoire, par instance",
    "coproscope.web.disposition_store:_SEUILS_LUS":
        "les derniers seuils lus, par magasin et par utilisateur, avec l'heure et la taille du fichier : relus quand "
        "l'une des deux n'est plus la même, et après chaque écriture de ce processus",
}
_IMPORT_NAME = dis.opmap["IMPORT_NAME"]
_SCALAIRES = (str, bytes, int, float, complex, bool, type(None), Path, types.ModuleType, types.CodeType)


class PassageRefuse(GesteRefuse):
    pass


class MesureImpossible(PassageRefuse):
    pass


@dataclass(frozen=True)
class Porte:

    lot: str
    role: str
    fonction: Any = None
    cles: frozenset[str] = frozenset()
    fichiers: frozenset[str] = frozenset()
    tables: frozenset[str] = frozenset()
    declarant: str = ""


class _Sonde:

    def __init__(self, inconnue: bool) -> None:
        self.instance_root = Path("sonde")
        self.inconnue = inconnue
        self.cles: list[str] = []

    def register(self, cle: str) -> Path:
        self.cles.append(cle)
        if self.inconnue:
            raise KeyError(cle)
        return Path("sonde-cle") / cle


def porte_de_fichier(lot: str, role: str, chemin_de: Any, instances: Sequence[Any] = ()) -> Porte:
    connue, inconnue = _Sonde(False), _Sonde(True)
    chemins = []
    for sonde in (connue, inconnue):
        try:
            chemins.append(Path(chemin_de(sonde)))
        except KeyError:
            if sonde is connue:
                raise MesureImpossible("la fonction de chemin du %s refuse une clé connue" % role) from None
        except (AttributeError, TypeError, LookupError, ValueError, OSError) as exc:
            raise MesureImpossible("la fonction de chemin du %s ne se lit pas sur une sonde (%s)"
                                   % (role, type(exc).__name__)) from exc
    fichiers = frozenset(p.name for p in chemins if p.parts[:1] != ("sonde-cle",))
    cles = avec_synonymes(frozenset(connue.cles + inconnue.cles))
    resolus = set()
    for instance in instances:
        try:
            resolus.add(Path(chemin_de(instance)).name)
        except KeyError:
            continue
    return Porte(lot, role, fonction=chemin_de, cles=cles,
                 fichiers=fichiers | noms_declares(cles) | frozenset(resolus))


@dataclass(frozen=True)
class Ecrivain:

    lot: str
    nom: str
    raison: str
    appelants: tuple[str, ...]


@dataclass(frozen=True)
class Mesure:
    atteints: tuple[Ecrivain, ...] = ()
    controles: tuple[str, ...] = ()
    noeuds: int = 0

    def bloquants(self, lots: Iterable[str]) -> tuple[Ecrivain, ...]:
        lots = set(lots)
        return tuple(e for e in self.atteints if e.lot in lots)


def verifier(mesure: Mesure, lots: Iterable[str]) -> None:
    if mesure.controles:
        raise MesureImpossible("mesure du verrou impossible : " + " ; ".join(mesure.controles))
    bloquants = mesure.bloquants(lots)
    if bloquants:
        raise PassageRefuse("passage réel refusé : %d ancien(s) écrivain(s) encore atteignable(s) (%s)" % (
            len(bloquants), " ; ".join("lot %s, %s, appelé par %s" % (e.lot, e.nom, ", ".join(e.appelants) or "une racine")
                                       for e in bloquants)))


def nom_de_fonction(fonction: Any) -> str:
    return "%s:%s" % (fonction.__module__, fonction.__qualname__)


def _nom_de(code: types.CodeType, globales: Mapping[str, Any]) -> str:
    return "%s:%s" % (globales.get("__name__", "?"), code.co_qualname)


class _Noeud:
    __slots__ = ("code", "globales", "objets")

    def __init__(self, code: types.CodeType, globales: dict[str, Any], objets: tuple[Any, ...] = ()) -> None:
        self.code, self.globales, self.objets = code, globales, objets

    @property
    def nom(self) -> str:
        return _nom_de(self.code, self.globales)


def charger(chemin: str) -> Any:
    module, nom = chemin.split(":")
    objet: Any = importlib.import_module(module)
    for partie in nom.split("."):
        objet = getattr(objet, partie)
    return objet


class _Graphe:

    def __init__(self) -> None:
        self.noeuds: dict[types.CodeType, _Noeud] = {}
        self.appelants: dict[types.CodeType, set[types.CodeType]] = {}
        self.defauts: list[str] = []
        self._memo: dict[int, tuple[_Noeud, ...]] = {}
        self._tenus: list[Any] = []
        self._essayes: set[tuple[str, str]] = set()
        self._directs: dict[types.CodeType, list[Any]] = {}
        self._etats: frozenset[int] | None = None
        self._textes: dict[int, frozenset[str]] = {}

    def etats(self) -> frozenset[int]:
        if self._etats is None:
            ids = []
            for nom in ETATS:
                if nom.split(":")[0] not in sys.modules:
                    continue
                try:
                    objet = charger(nom)
                except (ImportError, AttributeError) as exc:
                    self.defauts.append("l'état déclaré %s ne se charge pas (%s)" % (nom, type(exc).__name__))
                    continue
                self._tenus.append(objet)
                ids.append(id(objet))
            self._etats = frozenset(ids)
        return self._etats

    def textes(self, noeud: _Noeud, references: Iterable[Any]) -> set[str]:
        etats = self.etats()
        sortie = textes_des(noeud.code.co_consts, etats)
        for reference in references:
            if id(reference) not in self._textes:
                self._tenus.append(reference)
                self._textes[id(reference)] = frozenset(textes_des((reference,), etats))
            sortie |= self._textes[id(reference)]
        return sortie

    def noeuds_de(self, objet: Any, profondeur: int = 0) -> tuple[_Noeud, ...]:
        if profondeur > 6 or isinstance(objet, _SCALAIRES):
            return ()
        if isinstance(objet, types.FunctionType):
            sortie = []
            if du_paquet(objet.__globals__.get("__name__")):
                objets: list[Any] = []
                for cellule in objet.__closure__ or ():
                    try:
                        objets.append(cellule.cell_contents)
                    except ValueError:
                        pass
                objets.extend(objet.__defaults__ or ())
                objets.extend((objet.__kwdefaults__ or {}).values())
                sortie.append(_Noeud(objet.__code__, objet.__globals__, tuple(objets)))
            if "__wrapped__" in objet.__dict__:
                sortie.extend(self.noeuds_de(objet.__dict__["__wrapped__"], profondeur + 1))
            return tuple(sortie)
        if isinstance(objet, (types.MethodType, staticmethod, classmethod)):
            return self.noeuds_de(objet.__func__, profondeur + 1)
        if isinstance(objet, property):
            return tuple(n for f in (objet.fget, objet.fset, objet.fdel) for n in self.noeuds_de(f, profondeur + 1))
        if isinstance(objet, partial):
            return tuple(n for o in (objet.func, *objet.args) for n in self.noeuds_de(o, profondeur + 1))
        if isinstance(objet, cached_property):
            return self.noeuds_de(objet.func, profondeur + 1)
        enveloppe = getattr(objet, "__dict__", None)
        if isinstance(enveloppe, dict) and "__wrapped__" in enveloppe and not isinstance(objet, type):
            return self.noeuds_de(enveloppe["__wrapped__"], profondeur + 1)
        cle = id(objet)
        if cle in self._memo:
            return self._memo[cle]
        self._memo[cle] = ()
        self._tenus.append(objet)
        contenu = contenu_de(objet)
        self._memo[cle] = tuple(n for o in contenu for n in self.noeuds_de(o, profondeur + 1))
        return self._memo[cle]

    def directs(self, noeud: _Noeud) -> list[Any]:
        if noeud.code in self._directs and not noeud.objets:
            return self._directs[noeud.code]
        code, globales = noeud.code, noeud.globales
        noms = code.co_names
        sortie = [globales[n] for n in noms if n in globales]
        if _IMPORT_NAME in code.co_code[::2]:
            sortie.extend(self._imports(noeud))
        modules = [m for m in sortie if isinstance(m, types.ModuleType) and du_paquet(m.__name__)]
        vus: set[str] = set()
        while modules:
            module = modules.pop()
            if module.__name__ in vus:
                continue
            vus.add(module.__name__)
            for n in noms:
                valeur = module.__dict__.get(n)
                if valeur is None and hasattr(module, "__path__") and (module.__name__, n) not in self._essayes:
                    self._essayes.add((module.__name__, n))
                    try:
                        valeur = importlib.import_module(module.__name__ + "." + n)
                    except ImportError:
                        valeur = None
                if valeur is not None:
                    sortie.append(valeur)
                    if isinstance(valeur, types.ModuleType) and du_paquet(valeur.__name__):
                        modules.append(valeur)
        for valeur in list(sortie):
            if isinstance(valeur, type) and du_paquet(valeur.__module__):
                sortie.extend(valeur.__dict__[n] for n in noms if n in valeur.__dict__)
        sortie.extend(noeud.objets)
        self._directs[code] = sortie
        return sortie

    def _imports(self, noeud: _Noeud) -> list[Any]:
        sortie, constantes = [], []
        paquet = noeud.globales.get("__package__") or ""
        for instruction in dis.get_instructions(noeud.code):
            if instruction.opname == "LOAD_CONST":
                constantes.append(instruction.argval)
            elif instruction.opname == "IMPORT_NAME":
                niveau = constantes[-2] if len(constantes) >= 2 and isinstance(constantes[-2], int) else 0
                nom = str(instruction.argval or "")
                try:
                    absolu = importlib.util.resolve_name("." * niveau + nom, paquet) if niveau else nom
                    if du_paquet(absolu):
                        sortie.append(importlib.import_module(absolu))
                except (ImportError, ValueError) as exc:
                    if niveau or du_paquet(nom):
                        self.defauts.append("%s : un import du paquet échoue (%s)" % (noeud.nom, type(exc).__name__))
        return sortie

    def parcourir(self, racines: Sequence[str]) -> None:
        file: list[_Noeud] = []
        for racine in racines:
            for noeud in self.noeuds_de(charger(racine)):
                self._ajouter(noeud, None, file)
        while file:
            noeud = file.pop()
            cibles = [n for objet in self.directs(noeud) for n in self.noeuds_de(objet)]
            cibles += [_Noeud(c, noeud.globales) for c in noeud.code.co_consts if isinstance(c, types.CodeType)]
            for cible in cibles:
                self._ajouter(cible, noeud.code, file)

    def _ajouter(self, noeud: _Noeud, appelant: types.CodeType | None, file: list[_Noeud]) -> None:
        if appelant is not None and appelant != noeud.code:
            self.appelants.setdefault(noeud.code, set()).add(appelant)
        connu = self.noeuds.get(noeud.code)
        if connu is None:
            self.noeuds[noeud.code] = noeud
            file.append(noeud)
        elif noeud.objets and not {id(o) for o in noeud.objets} <= {id(o) for o in connu.objets}:
            connu.objets = connu.objets + noeud.objets
            self._directs.pop(connu.code, None)
            file.append(connu)


def portes_nommees(graphe: _Graphe, noeud: _Noeud, portes: Sequence[Porte]) -> list[tuple[Porte, str]]:
    code = noeud.code
    references = graphe.directs(noeud)
    relais = {nom_de_fonction(r) for r in references if isinstance(r, types.FunctionType)} & set(RELAIS)
    textes = graphe.textes(noeud, references)
    sortie = []
    for porte in portes:
        if porte.fonction is not None and any(r is porte.fonction for r in references):
            sortie.append((porte, "fonction de chemin"))
        elif porte.fonction is not None and any(RELAIS[n] == nom_de_fonction(porte.fonction) for n in relais):
            sortie.append((porte, "relais du chemin"))
        elif "register" in code.co_names and textes & porte.cles:
            sortie.append((porte, "instance.register"))
        elif any(any(c == f or c.endswith(("/" + f, "\\" + f)) for f in porte.fichiers) for c in textes):
            sortie.append((porte, "nom de fichier écrit en dur"))
        elif porte.tables and (
                any(_constantes_de(porte.declarant).get(n) in porte.tables for n in code.co_names)
                or any(isinstance(c, str) and any('"%s"' % t in c for t in porte.tables) for c in code.co_consts)):
            sortie.append((porte, "table du magasin"))
    return sortie


def avec_synonymes(cles: frozenset[str]) -> frozenset[str]:
    etendues = set(cles)
    for canonique, synonymes in REGISTER_KEY_ALIASES.items():
        groupe = {canonique, *synonymes}
        if groupe & cles:
            etendues |= groupe
    return frozenset(etendues)


@lru_cache(maxsize=None)
def _constantes_de(module: str) -> dict[str, str]:
    valeurs = vars(importlib.import_module(module)) if module else {}
    return {nom: valeur for nom, valeur in valeurs.items() if isinstance(valeur, str)}


def classer(nom: str, nommees: list[tuple[Porte, str]], declares: Mapping[str, tuple[str, str]],
            portes_fonctions: set[str]) -> list[tuple[str, str]]:
    if nom in declares:
        return [declares[nom]]
    if nom in portes_fonctions or nom in RELAIS or nom in SANS_ECRITURE:
        return []
    lots: dict[str, str] = {}
    for porte, facon in nommees:
        lots.setdefault(porte.lot, "nomme le %s (%s) sans être déclarée sans écriture" % (porte.role, facon))
    return sorted(lots.items())


def declares_par_nom(ecrivains: Mapping[str, Sequence[tuple[str, Any]]]) -> dict[str, tuple[str, str]]:
    return {nom_de_fonction(f): (lot, "déclaré par la forme %s" % forme) for lot, liste in ecrivains.items()
            for forme, f in liste}


def _classeur(portes: Sequence[Porte], ecrivains: Mapping[str, Sequence[tuple[str, Any]]]) -> Any:
    declares = declares_par_nom(ecrivains)
    portes_fonctions = {nom_de_fonction(p.fonction) for p in portes if p.fonction is not None}
    return lambda graphe, noeud: classer(noeud.nom, portes_nommees(graphe, noeud, portes), declares, portes_fonctions)


def mesurer(portes: Sequence[Porte], ecrivains: Mapping[str, Sequence[tuple[str, Any]]], *,
            racines: Sequence[str] = RACINES, controles: Mapping[str, str] = CONTROLES) -> Mesure:
    graphe = _Graphe()
    try:
        graphe.parcourir(racines)
    except (ImportError, AttributeError) as exc:
        return Mesure(controles=("une racine ne se charge pas (%s)" % type(exc).__name__,))
    noms = {code: noeud.nom for code, noeud in graphe.noeuds.items()}
    vus = set(noms.values())
    graphe.etats()
    defauts = list(graphe.defauts)
    defauts += ["%s n'atteint pas %s" % (r, c) for r, c in controles.items() if r in racines and c not in vus]
    classe = _classeur(portes, ecrivains)
    atteints = []
    for code, noeud in list(graphe.noeuds.items()):
        for lot, raison in classe(graphe, noeud):
            appelants = tuple(sorted(noms[a] for a in graphe.appelants.get(code, ()) if a in noms))
            atteints.append(Ecrivain(lot, noms[code], raison, appelants))
    return Mesure(atteints=tuple(sorted(atteints, key=lambda e: (e.lot, e.nom))), controles=tuple(defauts),
                  noeuds=len(noms))


def portes_du_code(codes: Iterable[tuple[types.CodeType, dict[str, Any]]],
                   portes: Sequence[Porte]) -> dict[str, tuple[str, ...]]:
    graphe = _Graphe()
    sortie: dict[str, tuple[str, ...]] = {}
    for code, globales in codes:
        noeud = _Noeud(code, globales)
        sortie[noeud.nom] = tuple(porte.role for porte, _ in portes_nommees(graphe, noeud, portes))
    return sortie


def ecrivains_du_code(codes: Iterable[tuple[types.CodeType, dict[str, Any]]], portes: Sequence[Porte],
                      ecrivains: Mapping[str, Sequence[tuple[str, Any]]]) -> tuple[Ecrivain, ...]:
    graphe, classe = _Graphe(), _classeur(portes, ecrivains)
    sortie = []
    for code, globales in codes:
        noeud = _Noeud(code, globales)
        sortie.extend(Ecrivain(lot, noeud.nom, raison, ()) for lot, raison in classe(graphe, noeud))
    return tuple(sorted(sortie, key=lambda e: (e.lot, e.nom)))
