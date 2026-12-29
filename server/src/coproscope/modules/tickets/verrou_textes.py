# -*- coding: utf-8 -*-
from __future__ import annotations

import array
import collections.abc as abc
import dis
import types
from collections import Counter, OrderedDict, deque
from dataclasses import fields, is_dataclass
from pathlib import PurePath
from typing import Any, Iterable, Mapping

PAQUET = "coproscope"
DECLARATION: dict[str, str] = {"verrou": "declaration"}
_COUPLES_PROTOCOLES = ((abc.MutableMapping, abc.Mapping), (abc.MutableSet, abc.Set), (abc.MutableSequence, abc.Sequence))
_COUPLES_CONCRETS = ((set, frozenset), (list, tuple), (bytearray, bytes), (dict, types.MappingProxyType),
                     (deque, tuple), (OrderedDict, types.MappingProxyType))
TYPES_NOMMES: dict[type, tuple[type, frozenset[str], frozenset[str]]] = {
    Counter: (dict, frozenset({"subtract"}), frozenset({"elements", "most_common", "total"})),
    array.array: (object, frozenset({"append", "byteswap", "extend", "frombytes", "fromfile", "fromlist", "fromunicode",
                                     "insert", "pop", "remove", "reverse"}),
                  frozenset({"buffer_info", "count", "index", "tobytes", "tofile", "tolist", "tounicode"})),
}


def _ajoutees(mutable: type, immuable: type) -> set[str]:
    return {nom for nom in set(dir(mutable)) - set(dir(immuable)) if callable(getattr(mutable, nom))}


_OFFERTES_PAR_UN_IMMUABLE = frozenset(nom for _, immuable in _COUPLES_CONCRETS for nom in dir(immuable))
MODIFIANTES = frozenset().union(
    *(modifiantes for _, modifiantes, _ in TYPES_NOMMES.values()),
    *(_ajoutees(mutable, immuable) for mutable, immuable in _COUPLES_PROTOCOLES),
    *({nom for nom in _ajoutees(mutable, immuable) if not nom.startswith("_") and nom not in _OFFERTES_PAR_UN_IMMUABLE
       and getattr(getattr(mutable, nom), "__self__", None) is not mutable} for mutable, immuable in _COUPLES_CONCRETS))
_ECRITURES = frozenset(nom for nom in dis.opmap if nom.startswith(("STORE_", "DELETE_"))
                       and any(cible in nom for cible in ("SUBSCR", "SLICE", "ATTR")))
_FEUILLES = (str, bytes, int, float, complex, bool, type(None), PurePath, types.ModuleType, types.FunctionType, type)


def du_paquet(nom: Any) -> bool:
    return isinstance(nom, str) and (nom == PAQUET or nom.startswith(PAQUET + "."))


def contenu_de(objet: Any) -> list[Any]:
    if isinstance(objet, (str, bytes, PurePath)):
        return []
    if isinstance(objet, type):
        return list(vars(objet).values()) if du_paquet(objet.__module__) else []
    contenu: list[Any] = []
    if is_dataclass(objet) and du_paquet(type(objet).__module__):
        contenu += [getattr(objet, f.name, None) for f in fields(objet) if f.metadata.get("verrou") != "declaration"]
    if isinstance(objet, abc.Mapping):
        contenu += [x for cle, valeur in objet.items() for x in (cle, valeur)]
    elif isinstance(objet, abc.Collection):
        contenu += list(objet)
    return contenu


def textes_des(references: Iterable[Any], etats: frozenset[int] = frozenset()) -> set[str]:
    textes: set[str] = set()
    vus: set[int] = set(etats)
    pile = list(references)
    while pile:
        objet = pile.pop()
        if isinstance(objet, str):
            textes.add(objet)
        elif isinstance(objet, PurePath):
            textes.update((str(objet), objet.name, *objet.parts))
        elif id(objet) not in vus and not isinstance(objet, (types.FunctionType, types.ModuleType)):
            vus.add(id(objet))
            pile.extend(contenu_de(objet))
    return textes


def _attribut(ins: dis.Instruction) -> bool:
    return ins.opname.startswith("LOAD_") and ("ATTR" in ins.opname or "METHOD" in ins.opname)


def _meme_debut(ins: dis.Instruction, p: Any) -> bool:
    return ins.positions is not None and (ins.positions.lineno, ins.positions.col_offset) == (p.lineno, p.col_offset)


def _proprietaire(code: types.CodeType, globales: Mapping[str, Any]) -> type | None:
    parties = code.co_qualname.split(".")[:-1]
    if not parties or "<locals>" in parties or not code.co_argcount:
        return None
    objet: Any = globales.get(parties[0])
    for partie in parties[1:]:
        objet = vars(objet).get(partie) if isinstance(objet, type) else None
    return objet if isinstance(objet, type) and du_paquet(objet.__module__) else None


def _cible(instructions: list[dis.Instruction], i: int, debuts: Mapping[tuple[int, int], int],
           globales: Mapping[str, Any], proprietaire: type | None, de_classe: bool = False) -> tuple[str, Any, str] | None:
    ins = instructions[i]
    if ins.opname == "STORE_GLOBAL":
        return "%s:%s" % (globales.get("__name__"), ins.argval), globales.get(ins.argval), "réaffectée"
    if de_classe and proprietaire is not None and ins.opname in ("STORE_ATTR", "DELETE_ATTR") and ins.positions is not None:
        j = debuts.get((ins.positions.lineno, ins.positions.col_offset))
        if j is not None and j + 1 == i and instructions[j].opname == "LOAD_FAST":
            classe = next((c for c in proprietaire.__mro__ if ins.argval in vars(c)), proprietaire)
            chemin = classe.__qualname__.split(".") + [ins.argval]
            return "%s:%s" % (classe.__module__, ".".join(chemin)), vars(classe).get(ins.argval), "attribut réaffecté"
    if not (ins.opname in _ECRITURES or (_attribut(ins) and ins.argval in MODIFIANTES)):
        return None
    p = ins.positions
    j = debuts.get((p.lineno, p.col_offset)) if p is not None else None
    if j is None or j >= i:
        return None
    if instructions[j].opname == "LOAD_GLOBAL":
        if instructions[j].argval not in globales:
            return None
        module, chemin, objet = globales.get("__name__"), [instructions[j].argval], globales[instructions[j].argval]
    else:
        attribut = instructions[j + 1] if j + 1 < i else None
        if proprietaire is None or attribut is None or not (_attribut(attribut) and _meme_debut(attribut, p)):
            return None
        nom = instructions[j + 1].argval
        classe = next((c for c in proprietaire.__mro__ if nom in vars(c)), None)
        if classe is None:
            return None
        module, chemin, objet, j = classe.__module__, classe.__qualname__.split(".") + [nom], vars(classe)[nom], j + 1
    k = j + 1
    while k < i and _attribut(instructions[k]) and isinstance(objet, (types.ModuleType, type))             and _meme_debut(instructions[k], p):
        suivant = vars(objet).get(instructions[k].argval)
        if suivant is None:
            break
        module, chemin = (objet.__name__, []) if isinstance(objet, types.ModuleType) else (module, chemin)
        chemin, objet, k = chemin + [instructions[k].argval], suivant, k + 1
    facon = "méthode %s" % ins.argval if _attribut(ins) else ins.opname
    if ins.opname in ("STORE_ATTR", "DELETE_ATTR") and k == i and isinstance(objet, (types.ModuleType, type)):
        module, chemin = (objet.__name__, []) if isinstance(objet, types.ModuleType) else (module, chemin)
        chemin, objet, facon = chemin + [ins.argval], vars(objet).get(ins.argval), "attribut réaffecté"
    return "%s:%s" % (module, ".".join(chemin)), objet, facon


def _cibles(codes: Iterable[tuple[types.CodeType, Mapping[str, Any]]]):
    for code, globales in codes:
        instructions = list(dis.get_instructions(code))
        proprietaire = _proprietaire(code, globales)
        soi = code.co_varnames[0] if proprietaire is not None else None
        de_classe = proprietaire is not None and isinstance(vars(proprietaire).get(code.co_name), classmethod)
        debuts: dict[tuple[int, int], int] = {}
        for i, ins in enumerate(instructions):
            if ins.positions is not None and ins.positions.lineno is not None and (
                    ins.opname == "LOAD_GLOBAL" or (soi is not None and ins.opname == "LOAD_FAST" and ins.argval == soi)):
                debuts.setdefault((ins.positions.lineno, ins.positions.col_offset), i)
        for i in range(len(instructions)):
            cible = _cible(instructions, i, debuts, globales, proprietaire, de_classe)
            if cible is not None and du_paquet(cible[0].split(":")[0]):
                yield cible, code, globales


def modifies_en_place(codes: Iterable[tuple[types.CodeType, Mapping[str, Any]]]) -> dict[str, str]:
    sortie: dict[str, str] = {}
    for cible, code, globales in _cibles(codes):
        if not isinstance(cible[1], _FEUILLES):
            sortie.setdefault(cible[0], "%s, par %s:%s" % (cible[2], globales.get("__name__"), code.co_qualname))
    return sortie


def reaffectations(codes: Iterable[tuple[types.CodeType, Mapping[str, Any]]]) -> dict[str, str]:
    return {cible[0]: "%s, par %s:%s" % (cible[2], globales.get("__name__"), code.co_qualname)
            for cible, code, globales in _cibles(codes) if cible[2] in ("réaffectée", "attribut réaffecté")}
