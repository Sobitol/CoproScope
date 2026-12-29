from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from ..core.reconnaissance_des_mots import Candidat, Champ, Mode, Nature, mots, reconnaitre, reconnaitre_un_mot
from .declarations import Source, SourceInvalide

TYPE = "type"
VALEURS_AU_PLUS = 6
_MOT_CLE = re.compile(r"(?<!\S)([^\W\d_]+(?:-[^\W\d_]+)*)\s*:\s*(\S+)")
_MOT_CLE_TAPABLE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


@dataclass(frozen=True)
class MotCle:

    nom: str
    champ: str | None = None


def nom_de_mot_cle(libelle: str) -> str:
    return "-".join(mots(libelle))


def verifier_les_mots_cles(sources: Iterable[Source]) -> None:
    pris: dict[str, tuple[str, str]] = {}
    signes_pris: dict[str, tuple[str, str]] = {}
    phrases_prises: dict[str, tuple[str, tuple[tuple[str, str], ...]]] = {}
    for source in sources:
        for champ in source.champs_filtrables():
            if champ.phrases:
                autre = phrases_prises.get(champ.nom)
                if autre is not None and autre[1] != champ.phrases:
                    raise SourceInvalide(
                        f"sources « {autre[0]} » et « {source.cle} » : le champ « {champ.nom} » déclare deux fois des phrases différentes ; "
                        f"un champ n'a qu'une phrase par valeur")
                phrases_prises.setdefault(champ.nom, (source.cle, champ.phrases))
            if champ.signe:
                autre = signes_pris.get(champ.signe)
                if autre is not None and autre[1] != champ.nom:
                    raise SourceInvalide(
                        f"sources « {autre[0]} » et « {source.cle} » : les champs « {autre[1]} » et « {champ.nom} » déclarent le même signe "
                        f"« {champ.signe} » ; un signe désigne un seul filtre")
                signes_pris.setdefault(champ.signe, (source.cle, champ.nom))
            nom = nom_de_mot_cle(champ.nom)
            if not _MOT_CLE_TAPABLE.fullmatch(nom):
                raise SourceInvalide(
                    f"source « {source.cle} » : le champ filtrable « {champ.nom} » donne le mot-clé « {nom} », qui ne peut pas se taper "
                    f"(des lettres et des traits d'union seulement)")
            if nom == TYPE:
                raise SourceInvalide(
                    f"source « {source.cle} » : le champ filtrable « {champ.nom} » prend le mot-clé « {TYPE} », déjà pris par le type "
                    f"des fiches ; il disparaîtrait derrière lui. Nommez le champ autrement (« nature de la pièce »).")
            deja = pris.get(nom)
            if deja is not None and deja[1] != champ.nom:
                raise SourceInvalide(
                    f"sources « {deja[0]} » et « {source.cle} » : les champs filtrables « {deja[1]} » et « {champ.nom} » prennent le même "
                    f"mot-clé « {nom} » ; le second disparaîtrait en silence")
            pris.setdefault(nom, (source.cle, champ.nom))


def phrases_du_champ(sources: Iterable[Source], nom: str) -> dict[str, str]:
    for source in sources:
        for champ in source.champs_filtrables():
            if champ.nom == nom and champ.phrases:
                return dict(champ.phrases)
    return {}


def autres_noms_de_la_valeur(sources: Iterable[Source], nom: str, valeur: str) -> tuple[str, ...]:
    noms: list[str] = []
    for source in sources:
        for champ in source.champs_filtrables():
            if champ.nom == nom:
                noms.extend(autre for v, autre in champ.autres_noms if v == valeur and autre not in noms)
    return tuple(noms)


def mots_cles_derives(sources: Iterable[Source]) -> dict[str, MotCle]:
    sources = tuple(sources)
    verifier_les_mots_cles(sources)
    derives = {TYPE: MotCle(TYPE)}
    for source in sources:
        for champ in source.champs_filtrables():
            nom = nom_de_mot_cle(champ.nom)
            derives.setdefault(nom, MotCle(nom, champ.nom))
    return derives


@dataclass(frozen=True)
class Filtre:
    nom: str
    valeur: str


def lire_les_filtres(texte: str, connus: dict[str, MotCle]) -> tuple[str, list[Filtre], int]:
    filtres: list[Filtre] = []
    inconnus = 0

    def retirer(trouve: re.Match[str]) -> str:
        nonlocal inconnus
        nom = nom_de_mot_cle(trouve.group(1))
        if nom in connus:
            filtres.append(Filtre(nom, trouve.group(2)))
            return " " * len(trouve.group(0))
        inconnus += 1
        return trouve.group(0)

    restant = _MOT_CLE.sub(retirer, texte)
    return restant, filtres, inconnus


def types_demandes(valeur: str, sources: Sequence[Source]) -> set[str]:
    demandes: set[str] = set()
    for source in sources:
        formes = {" ".join(mots(source.nom_du_type)), " ".join(mots(source.type))}
        for forme in formes:
            reconnu = reconnaitre_un_mot(" ".join(mots(valeur)), forme, Nature.TEXTE)
            if reconnu is not None and reconnu.mode in (Mode.EXACT, Mode.PLURIEL):
                demandes.add(source.type)
    return demandes


def valeurs_par_champ(actifs: Sequence[Filtre], connus: dict[str, MotCle]) -> dict[str, list[str]]:
    par_champ: dict[str, list[str]] = {}
    for filtre in actifs:
        champ = connus[filtre.nom].champ
        if champ is not None:
            par_champ.setdefault(champ, []).append(filtre.valeur)
    return par_champ


def garder_les_rangs(index, rangs: Sequence[int], par_champ: dict[str, list[str]], *, strict: bool = False) -> list[int]:
    facettes = {facette.nom: facette for facette in index.source.facettes}
    gardes = list(rangs)
    for nom, valeurs in par_champ.items():
        if not gardes:
            break
        if nom in facettes:
            facette = facettes[nom]
            candidats = [Candidat(str(rang), (Champ(nom, facette.nature, index.fiches[rang].valeurs.get(nom)),)) for rang in gardes]
        else:
            candidats = [Candidat(str(rang), tuple(champ for champ in index.candidat(rang).champs if champ.nom == nom)) for rang in gardes]
        retenus: set[str] = set()
        for valeur in valeurs:
            retenus |= {m.cle for m in reconnaitre(valeur, candidats).correspondances if not strict or m.palier is not Mode.APPROCHANT}
        gardes = [rang for rang in gardes if str(rang) in retenus]
    return gardes
