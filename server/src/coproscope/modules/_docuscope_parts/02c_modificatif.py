from __future__ import annotations

import re
from dataclasses import dataclass

from ..core._date_candidats import candidats_du_texte, normalise as _normalise_une_date
from ..core.reconnaissance_des_mots import Nature, mots as _mots_de_r0, reconnaitre_un_mot_plie


TYPE_MODIFICATIF = "Modificatif_Reglement_EDD"

VERDICT_MODIFICATIF = "modificatif"
VERDICT_DOUTE = "doute"
VERDICT_RIEN = "rien"

_ETRANGERS_AVANT_LE_TERME_DEFAUT = 0
_ECART_DEFAUT = 4
_FENETRE_DESIGNATION_DEFAUT = 600
_FENETRE_INSTRUCTIONS_DEFAUT = 20_000


@dataclass(frozen=True)
class LectureModificatif:

    verdict: str
    raison: str = ""
    titre: str = ""
    actes: tuple[str, ...] = ()
    implicites: tuple[str, ...] = ()
    dates: tuple[tuple[str, tuple[str, ...]], ...] = ()
    instructions: int = 0
    titre_tardif: bool = False
    rang_tardif: int = -1


def _signature_modificatif(taxonomie: dict) -> dict:
    brute = taxonomie.get("signature_modificatif")
    return brute if isinstance(brute, dict) else {}


def _radicaux(valeurs) -> tuple[str, ...]:
    return tuple(mot for valeur in (valeurs or []) for mot in _mots_de_r0(str(valeur)))


def _actes_declares(signature: dict) -> dict[str, dict]:
    declares: dict[str, dict] = {}
    brut = signature.get("actes_designes")
    for acte, description in (brut.items() if isinstance(brut, dict) else ()):
        if not isinstance(description, dict):
            continue
        formes = tuple(
            tuple(_radicaux(forme)) for forme in description.get("formes") or [] if _radicaux(forme)
        )
        declares[str(acte)] = {
            "type": str(description.get("type_document") or ""),
            "formes": formes,
            "elements": _radicaux(description.get("elements")),
        }
    return declares


def types_des_actes_modifiables(taxonomie: dict) -> dict[str, str]:
    return {
        acte: declare["type"]
        for acte, declare in _actes_declares(_signature_modificatif(taxonomie)).items()
        if declare["type"]
    }


def taxonomie_de(instance) -> dict:
    return _load_taxonomy(instance)


def texte_extrait_de(instance, ligne: dict[str, str]) -> str:
    return _extracted_text(instance, ligne)


def _meme_mot(terme: str, mot: str) -> bool:
    return reconnaitre_un_mot_plie(terme, mot, Nature.TEXTE) is not None


def _commence_par(radical: str, mot: str) -> bool:
    return reconnaitre_un_mot_plie(radical, mot, Nature.TEXTE, debut_permis=True) is not None


def _porte_un_radical(jetons: tuple[str, ...], radicaux: tuple[str, ...]) -> bool:
    return any(_commence_par(r, j) for r in radicaux for j in jetons)


def _forme_presente(jetons: tuple[str, ...], forme: tuple[str, ...], ecart: int) -> bool:
    for debut, jeton in enumerate(jetons):
        if not _meme_mot(forme[0], jeton):
            continue
        position = debut
        for suivant in forme[1:]:
            fenetre = jetons[position + 1 : position + 1 + ecart]
            trouve = next((k for k, j in enumerate(fenetre) if _meme_mot(suivant, j)), None)
            if trouve is None:
                break
            position += 1 + trouve
        else:
            return True
    return False


def _enonces(texte: str, limite: int) -> list[str]:
    return [e for e in _texte_borne(texte[:limite]).split("\n") if e.strip()]


def _reglage(signature: dict, nom: str, defaut: int) -> int:
    return _positive_int(signature.get(nom), defaut)


def _reglage_non_negatif(signature: dict, nom: str, defaut: int) -> int:
    try:
        valeur = int(signature.get(nom))
    except (TypeError, ValueError):
        return defaut
    return valeur if valeur >= 0 else defaut


def lire_un_modificatif(texte: str, taxonomie: dict) -> LectureModificatif:
    rien = LectureModificatif(VERDICT_RIEN)
    signature = _signature_modificatif(taxonomie)
    if not signature:
        return rien
    termes = _radicaux(signature.get("termes_de_modification"))
    verbes = _radicaux(signature.get("verbes_d_instruction"))
    actes = _actes_declares(signature)
    if not (termes and verbes and actes):
        return rien
    ecart = _reglage(signature, "ecart_maximal_entre_mots", _ECART_DEFAUT)
    etrangers_permis = _reglage_non_negatif(
        signature, "mots_etrangers_avant_le_terme", _ETRANGERS_AVANT_LE_TERME_DEFAUT)
    neutres = _radicaux(signature.get("mots_neutres_avant_le_terme"))
    tete = _enonces(texte, _reglage(signature, "fenetre_designation", _FENETRE_DESIGNATION_DEFAUT))
    if not tete:
        return rien

    def _etrangers_avant_le_terme(jetons: tuple[str, ...]) -> int | None:
        rang = next(
            (i for i, jeton in enumerate(jetons) if any(_commence_par(t, jeton) for t in termes)),
            None,
        )
        if rang is None:
            return None
        return sum(
            1 for jeton in jetons[:rang]
            if not (jeton[:1].isdigit() or any(_meme_mot(n, jeton) for n in neutres))
        )

    def _designe(jetons: tuple[str, ...], enonce: str) -> tuple[dict[str, set[str]], set[str]]:
        nommes = {
            acte: {
                c.valeur
                for c in candidats_du_texte(_normalise_une_date(enonce))
                if c.granularite == "jour"
            }
            for acte, declare in actes.items()
            if any(_forme_presente(jetons, forme, ecart) for forme in declare["formes"])
        }
        deduits = {
            acte
            for acte, declare in actes.items()
            if acte not in nommes and any(_meme_mot(e, j) for e in declare["elements"] for j in jetons)
        }
        return nommes, deduits

    titre = _mots_de_r0(tete[0])
    etrangers_du_titre = _etrangers_avant_le_terme(titre)
    a_un_terme = etrangers_du_titre is not None
    ouvrant = a_un_terme and etrangers_du_titre <= etrangers_permis

    explicites, implicites = _designe(titre, tete[0])
    dans_le_titre = set(explicites)
    continuation = a_un_terme and not explicites and not implicites and len(tete) > 1
    tardif: set[str] = set()
    rang_tardif = -1
    for rang, enonce in enumerate(tete[1:], start=1):
        jetons = _mots_de_r0(enonce)
        a_terme_ou_verbe = _porte_un_radical(jetons, termes) or _porte_un_radical(jetons, verbes)
        nommes, deduits = _designe(jetons, enonce)
        etrangers = _etrangers_avant_le_terme(jetons)
        if etrangers is not None and etrangers <= etrangers_permis and (nommes or deduits):
            tardif.update(nommes, deduits)
            if rang_tardif < 0:
                rang_tardif = rang
        if a_terme_ou_verbe or (continuation and rang == 1):
            for acte, dates in nommes.items():
                explicites.setdefault(acte, set()).update(dates)
            if continuation and rang == 1:
                implicites |= deduits
    implicites -= set(explicites)
    designes = sorted(set(explicites) | implicites)
    if not (a_un_terme or dans_le_titre or tardif) or len(_useful_text(texte)) < _useful_text_floor(taxonomie):
        return rien

    tous_elements = tuple(e for declare in actes.values() for e in declare["elements"])
    toutes_formes = tuple(f for declare in actes.values() for f in declare["formes"])

    def _instructions(enonces: list[str]) -> int:
        compte = 0
        for enonce in enonces:
            jetons = _mots_de_r0(enonce)
            if not _porte_un_radical(jetons, verbes):
                continue
            if any(_meme_mot(e, j) for e in tous_elements for j in jetons) or any(
                _forme_presente(jetons, forme, ecart) for forme in toutes_formes
            ):
                compte += 1
        return compte

    corps = _enonces(texte, _reglage(signature, "fenetre_instructions", _FENETRE_INSTRUCTIONS_DEFAUT))
    instructions = _instructions(corps)

    def _lecture(
        verdict: str, raison: str = "", *, actes_vises: list[str] | None = None, titre_tardif: bool = False
    ) -> LectureModificatif:
        return LectureModificatif(
            verdict, raison, " ".join(titre),
            tuple(designes if actes_vises is None else actes_vises), tuple(sorted(implicites)),
            tuple((a, tuple(sorted(d))) for a, d in sorted(explicites.items())), instructions,
            titre_tardif, rang_tardif if titre_tardif else -1,
        )

    if ouvrant and designes:
        if instructions:
            return _lecture(VERDICT_MODIFICATIF)
        return _lecture(
            VERDICT_DOUTE,
            "titre de modification et acte designe, mais aucune instruction de modification reconnue",
        )
    if a_un_terme and designes and instructions:
        return _lecture(VERDICT_DOUTE, "le terme de modification n'ouvre pas le titre")
    if not a_un_terme and dans_le_titre and _instructions(tete):
        return _lecture(
            VERDICT_DOUTE,
            "le titre designe un acte sans terme de modification, et la tete porte une instruction",
        )
    if tardif and instructions and not ouvrant:
        return _lecture(
            VERDICT_DOUTE,
            "le terme de modification ouvre un enonce de la tete, mais pas la premiere ligne",
            actes_vises=sorted(tardif), titre_tardif=True,
        )
    return rien


def jugement_du_modificatif(
    taxonomie: dict, regles: list[dict], texte: str, type_actuel: str,
    noms: set[str], signatures_titre: dict[str, str],
) -> tuple[str, str]:
    if not _rule_lot(regles, TYPE_MODIFICATIF) or type_actuel == TYPE_MODIFICATIF:
        return "", ""
    lecture = lire_un_modificatif(texte, taxonomie)
    if lecture.verdict == VERDICT_RIEN:
        return "", ""
    if lecture.titre_tardif and type_actuel not in types_des_actes_modifiables(taxonomie).values():
        motif = str(signatures_titre.get(type_actuel, "")).strip()
        fenetre = _reglage(_signature_modificatif(taxonomie), "fenetre_designation", _FENETRE_DESIGNATION_DEFAUT)
        rang_du_titre = next(
            (i for i, e in enumerate(_enonces(texte, fenetre)) if motif and re.search(motif, e)), None)
        if rang_du_titre is None or lecture.rang_tardif > rang_du_titre:
            return "", ""
    vises = ", ".join(lecture.actes)
    if lecture.verdict == VERDICT_DOUTE:
        return "douter", (
            f"Modificatif possible ({lecture.raison}; acte vise: {vises}):"
            f" type {type_actuel} conserve, a confirmer."
        )
    if type_actuel in noms:
        return "douter", (
            f"Titre de modificatif lu en tete, mais le nom du fichier designe {type_actuel}:"
            f" denominations en conflit, {type_actuel} conserve sans preuve qui tranche."
        )
    concurrents = sorted(
        t for t, motif in signatures_titre.items()
        if str(motif).strip() and re.search(str(motif), lecture.titre)
    )
    if concurrents:
        return "douter", (
            f"Titre de modificatif lu en tete, mais ce titre porte aussi {', '.join(concurrents)}:"
            f" denominations en conflit, {type_actuel} conserve."
        )
    return "promouvoir", (
        f"Titre de modificatif lu en tete du texte extrait (acte vise: {vises}):"
        f" type retenu contre {type_actuel}."
    )
