from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

from coproscope.plugins.catalog import (
    KIND_DECRIT,
    SIGNATURE_NON_REQUISE,
    PluginContribution,
    PluginManifest,
    PluginPermission,
)

from .porte import (
    CHAMPS_COMMUNS,
    GENRE_FILTRES,
    GENRE_LISTE,
    GENRE_VALEUR,
    ChampDePorte,
    Porte,
)
from .refus import FICHE, Refus

PREFIXE_DE_L_IDENTIFIANT = "greffon."
ROLE_UTILISATEUR = "utilisateur"
ROLE_ASSISTANT = "ia-scope"
ROLE_PRODUIT = "coproscope"
AUTEURS = (ROLE_UTILISATEUR, ROLE_ASSISTANT, ROLE_PRODUIT)
CHAMPS_DE_LA_FICHE = ("id", "nom", "version", "auteur", "description", "contributions")

TAILLE_MAXIMALE_EN_OCTETS = 64 * 1024
IDENTIFIANT_MAX = 48
SUFFIXE_MAX = 40
NOM_MAX = 80
DESCRIPTION_MAX = 400
CONTRIBUTIONS_MAX = 20

FORME_D_UN_IDENTIFIANT = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
FORME_D_UNE_VERSION = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}")
PONCTUATION_ADMISE = ".,;:!?'’()-–—«»…%€"


class _CleEnDouble(ValueError):
    pass


def _sans_double(paires: list[tuple[str, object]]) -> dict[str, object]:
    cles = [cle for cle, _valeur in paires]
    if len(cles) != len(set(cles)):
        raise _CleEnDouble
    return dict(paires)


def _constante_refusee(_nom: str) -> object:
    raise ValueError


def lire_la_fiche(octets: bytes) -> tuple[object | None, tuple[Refus, ...]]:
    if len(octets) > TAILLE_MAXIMALE_EN_OCTETS:
        return None, (Refus(FICHE, "fiche_trop_grande"),)
    try:
        return json.loads(
            octets.decode("utf-8-sig"), object_pairs_hook=_sans_double, parse_constant=_constante_refusee), ()
    except _CleEnDouble:
        return None, (Refus(FICHE, "cle_en_double"),)
    except (ValueError, RecursionError):
        return None, (Refus(FICHE, "fiche_illisible"),)


@dataclass(frozen=True)
class ResultatDeFiche:
    manifeste: PluginManifest | None
    refus: tuple[Refus, ...]


def controler_un_texte_libre(champ: str, valeur: object, maximum: int) -> list[Refus]:
    if not isinstance(valeur, str):
        return [Refus(champ, "type_incorrect")]
    texte = valeur.strip()
    if not texte:
        return [Refus(champ, "champ_manquant")]
    if len(texte) > maximum:
        return [Refus(champ, "trop_long")]
    for rang, signe in enumerate(texte):
        if not (signe.isalpha() or signe.isdecimal() or signe == " " or signe in PONCTUATION_ADMISE):
            return [Refus(champ, "caractere_non_admis")]
        if signe == "." and 0 < rang < len(texte) - 1:
            avant, apres = texte[rang - 1], texte[rang + 1]
            if avant.isalnum() and apres.isalnum() and not (avant.isdecimal() and apres.isdecimal()):
                return [Refus(champ, "forme_d_adresse")]
    return []


def controler_une_forme(champ: str, valeur: object, forme: re.Pattern[str], maximum: int, code: str) -> list[Refus]:
    if not isinstance(valeur, str):
        return [Refus(champ, "type_incorrect")]
    if len(valeur) > maximum:
        return [Refus(champ, "trop_long")]
    return [] if forme.fullmatch(valeur) else [Refus(champ, code)]


def _valeur_fermee(champ: str, valeur: object, admises: tuple[str, ...]) -> list[Refus]:
    if not isinstance(valeur, str):
        return [Refus(champ, "type_incorrect")]
    return [] if valeur in admises else [Refus(champ, "valeur_hors_liste")]


def _champs_inconnus(chemin: str, donnees: Mapping[str, object], connus: tuple[str, ...]) -> list[Refus]:
    inconnus = [cle for cle in donnees if cle not in connus]
    return [Refus(f"{chemin}.(champ inconnu n°{rang})" if chemin else f"(champ inconnu n°{rang})", "champ_inconnu")
            for rang in range(1, len(inconnus) + 1)]


def _liste(champ: str, valeur: object, maximum: int) -> tuple[list[object], list[Refus]]:
    if not isinstance(valeur, list):
        return [], [Refus(champ, "type_incorrect")]
    if len(valeur) > maximum:
        return [], [Refus(champ, "trop_long")]
    return valeur, []


def _champ_de_porte(chemin: str, declare: ChampDePorte, valeur: object) -> list[Refus]:
    champ = f"{chemin}.{declare.nom}"
    if declare.genre == GENRE_VALEUR:
        return _valeur_fermee(champ, valeur, declare.valeurs)
    elements, refus = _liste(champ, valeur, declare.maximum)
    if refus:
        return refus
    vus: set[str] = set()
    for rang, element in enumerate(elements):
        place = f"{champ}[{rang}]"
        if declare.genre == GENRE_LISTE:
            refus += _valeur_fermee(place, element, declare.valeurs)
            if isinstance(element, str) and element in vus:
                refus.append(Refus(place, "valeur_en_double"))
            if isinstance(element, str):
                vus.add(element)
        elif declare.genre == GENRE_FILTRES:
            refus += _filtre(place, element, declare, vus)
    return refus


def _filtre(place: str, element: object, declare: ChampDePorte, vus: set[str]) -> list[Refus]:
    if not isinstance(element, dict):
        return [Refus(place, "type_incorrect")]
    refus = _champs_inconnus(place, element, ("filtre", "valeur"))
    admis = declare.filtres_admis()
    for requis in ("filtre", "valeur"):
        if requis not in element:
            refus.append(Refus(f"{place}.{requis}", "champ_manquant"))
    if "filtre" not in element or "valeur" not in element:
        return refus
    nom_du_filtre = element["filtre"]
    erreurs_du_filtre = _valeur_fermee(f"{place}.filtre", nom_du_filtre, tuple(admis))
    refus += erreurs_du_filtre
    if not erreurs_du_filtre and isinstance(nom_du_filtre, str):
        if nom_du_filtre in vus:
            refus.append(Refus(f"{place}.filtre", "valeur_en_double"))
        vus.add(nom_du_filtre)
        refus += _valeur_fermee(f"{place}.valeur", element["valeur"], admis[nom_du_filtre])
    return refus


def _contribution(rang: int, brute: object, plugin_id: str | None, portes: Mapping[str, Porte],
                  noms_vus: set[str]) -> tuple[PluginContribution | None, Porte | None, list[Refus]]:
    chemin = f"contributions[{rang}]"
    if not isinstance(brute, dict):
        return None, None, [Refus(chemin, "type_incorrect")]
    refus: list[Refus] = []
    point = brute.get("point")
    porte: Porte | None = None
    if "point" not in brute:
        refus.append(Refus(f"{chemin}.point", "champ_manquant"))
    elif not isinstance(point, str):
        refus.append(Refus(f"{chemin}.point", "type_incorrect"))
    elif point not in portes:
        refus.append(Refus(f"{chemin}.point", "porte_inconnue"))
    else:
        porte = portes[point]
    try:
        refus += _nom_de_contribution(chemin, brute, plugin_id, noms_vus, porte)
        if porte is None:
            return None, None, refus
        declares = porte.champs()
        connus = (*CHAMPS_COMMUNS, *(d.nom for d in declares))
        refus += _champs_inconnus(chemin, brute, connus)
        for declare in declares:
            if declare.nom not in brute:
                if declare.obligatoire:
                    refus.append(Refus(f"{chemin}.{declare.nom}", "champ_manquant"))
                continue
            refus += _champ_de_porte(chemin, declare, brute[declare.nom])
        if not refus:
            refus += _verdict_de_la_porte(chemin, porte, brute, {d.nom for d in declares})
    except Exception as erreur:
        return None, None, [*refus, Refus(chemin, "verification_en_echec", type(erreur).__name__)]
    if refus:
        return None, None, refus
    contenu = {d.nom: brute[d.nom] for d in declares if d.nom in brute}
    return PluginContribution(
        point=porte.nom, nom=str(brute["nom"]),
        contenu=json.dumps(contenu, sort_keys=True, ensure_ascii=True, separators=(",", ":"))), porte, []


def _nom_de_contribution(chemin: str, brute: Mapping[str, object], plugin_id: str | None, noms_vus: set[str],
                         porte: Porte | None) -> list[Refus]:
    champ = f"{chemin}.nom"
    if "nom" not in brute:
        return [Refus(champ, "champ_manquant")]
    nom = brute["nom"]
    if not isinstance(nom, str):
        return [Refus(champ, "type_incorrect")]
    if plugin_id is None:
        return []
    prefixe = plugin_id + "."
    if not nom.startswith(prefixe):
        return [Refus(champ, "prefixe_reserve")]
    refus = controler_une_forme(champ, nom[len(prefixe):], FORME_D_UN_IDENTIFIANT, SUFFIXE_MAX, "identifiant_mal_forme")
    if refus:
        return refus
    if nom in noms_vus or (porte is not None and nom in porte.noms_pris()):
        return [Refus(champ, "nom_deja_pris")]
    noms_vus.add(nom)
    return []


def _verdict_de_la_porte(chemin: str, porte: Porte, brute: Mapping[str, object], declares: set[str]) -> list[Refus]:
    refus: list[Refus] = []
    for rendu in porte.verifier(dict(brute)):
        if not isinstance(rendu, Refus):
            refus.append(Refus(chemin, "verification_en_echec"))
            continue
        champ = f"{chemin}.{rendu.champ}" if rendu.champ in declares else chemin
        refus.append(Refus(champ, rendu.code))
    return refus


def valider_fiche(fiche: object, portes: Mapping[str, Porte]) -> ResultatDeFiche:
    if not isinstance(fiche, dict):
        return ResultatDeFiche(None, (Refus(FICHE, "type_incorrect"),))
    refus = _champs_inconnus("", fiche, CHAMPS_DE_LA_FICHE)
    refus += [Refus(nom, "champ_manquant") for nom in CHAMPS_DE_LA_FICHE if nom not in fiche]

    identifiant: str | None = None
    if "id" in fiche:
        erreurs = controler_une_forme("id", fiche["id"], FORME_D_UN_IDENTIFIANT, IDENTIFIANT_MAX, "identifiant_mal_forme")
        refus += erreurs
        identifiant = None if erreurs else str(fiche["id"])
    plugin_id = None if identifiant is None else PREFIXE_DE_L_IDENTIFIANT + identifiant

    if "version" in fiche:
        refus += controler_une_forme("version", fiche["version"], FORME_D_UNE_VERSION, 14, "version_mal_formee")
    if "auteur" in fiche:
        refus += _valeur_fermee("auteur", fiche["auteur"], AUTEURS)
    if "nom" in fiche:
        refus += controler_un_texte_libre("nom", fiche["nom"], NOM_MAX)
    if "description" in fiche:
        refus += controler_un_texte_libre("description", fiche["description"], DESCRIPTION_MAX)

    contributions: list[PluginContribution] = []
    portes_employees: list[Porte] = []
    if "contributions" in fiche:
        brutes, erreurs = _liste("contributions", fiche["contributions"], CONTRIBUTIONS_MAX)
        refus += [Refus("contributions", "trop_de_contributions") if e.code == "trop_long" else e for e in erreurs]
        noms_vus: set[str] = set()
        for rang, brute in enumerate(brutes):
            contribution, porte, erreurs_de_la_contribution = _contribution(rang, brute, plugin_id, portes, noms_vus)
            refus += erreurs_de_la_contribution
            if contribution is not None and porte is not None:
                contributions.append(contribution)
                if porte not in portes_employees:
                    portes_employees.append(porte)

    if refus or plugin_id is None:
        return ResultatDeFiche(None, tuple(refus))
    return ResultatDeFiche(PluginManifest(
        plugin_id=plugin_id, name=str(fiche["nom"]).strip(), version=str(fiche["version"]),
        summary=str(fiche["description"]).strip(), modules=(),
        permissions=tuple(PluginPermission(code=p.nom, scope=p.nom, reason=p.libelle) for p in portes_employees),
        event_types_produced=(), input_contracts=(), output_contracts=(), required_by_vault=False,
        recommended_by_vault=False, signature=SIGNATURE_NON_REQUISE, official=False,
        activation_requires_signature=False, kind=KIND_DECRIT, author=str(fiche["auteur"]),
        contributions=tuple(contributions)), ())
