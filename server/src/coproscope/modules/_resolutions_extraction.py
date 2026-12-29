from __future__ import annotations

import re
from dataclasses import dataclass, field

from ._resolutions_calibrage import _marqueurs, _marqueurs_par_cloture
from ._resolutions_cloture import ANNEAU_LARGE, locution_de_cloture, porte_un_temoin
from ._resolutions_qualification import decision_actee, qualifications, valeurs_seuil
from ._resolutions_motifs import (
    ABSTENTION_RE,
    CLOTURE_RE,
    CONTRE_RE,
    ISSUE_ENONCEE_NON_LUE,
    ISSUE_NON_RECONNUE,
    ISSUE_LOCUTIONS,
    ISSUE_PREFIXES,
    MAJORITE_RE,
    article_lu,
    NUMERO_RE,
    PASSERELLE_CITEE_RE,
    PASSERELLE_UTILISEE_RE,
    PAS_DE_VOTE,
    PAS_DE_VOTE_RE,
    POUR_RE,
    REPORTEE,
    SANS_ISSUE,
    SANS_OBJET,
    SOUS_NUMERO_RE,
    VOIX_RE,
    VOTE_SANS_FORMULE,
)

@dataclass
class Resolution:
    numero: int
    objet: str
    sous_numero: str = ""
    majorite_annoncee: str = ""
    passerelle_citee: bool = False
    passerelle_utilisee: bool = False
    majorite_appliquee: str = ""
    resultat: str = SANS_ISSUE
    voix_relevees: list[str] = field(default_factory=list)
    voix_pour: str = ""
    voix_contre: str = ""
    voix_abstention: str = ""
    base_voix: str = ""
    position: int = 0
    numerotation: str = "lue"
    decision_actee: str = ""
    qualifications: list[str] = field(default_factory=list)
    duree_mois: int | None = None
    montant_seuil: str = ""
    montant_intitule: str = ""
    duree_intitule: int | None = None
    divergences: list[str] = field(default_factory=list)
    valide_du: str = ""
    valide_au: str = ""
    confiance: str = "moyenne"


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


_TETE_SEGMENT = 120


def _sous_numero(segment: str) -> str:
    trouve = SOUS_NUMERO_RE.search(segment[:_TETE_SEGMENT])
    return trouve.group(1) if trouve else ""


def _objet(segment: str) -> str:
    body = NUMERO_RE.sub("", segment, count=1)
    sentence = re.split(r"(?<=[.;])\s", _normalise(body), maxsplit=1)[0]
    return sentence[:300]


def _locution_reconnue(mots: list[str], rang: int, prefixes: tuple[str, ...]) -> bool:
    if rang + len(prefixes) > len(mots):
        return False
    return all(
        mots[rang + ecart].startswith(prefixe)
        for ecart, prefixe in enumerate(prefixes)
    )


_NEGATION_DE_VOTE = re.compile(r"pas\s+de\s+vote", re.IGNORECASE)

_DEMONSTRATIF = re.compile(r"\b(?:cette|ladite|la\s+pr[ée]sente)\s+r[ée]solution", re.I)


def issue_designe_une_autre_resolution(segment: str, brute: str) -> bool:
    negation = _NEGATION_DE_VOTE.search(segment)
    if negation is None:
        return False
    debut = segment.find(brute)
    if debut < 0 or negation.start() > debut:
        return False
    phrase = segment[negation.start():debut + len(brute)]
    return _DEMONSTRATIF.search(phrase) is None


def _issue(segment: str, a_des_voix: bool) -> str:
    brute, anneau = locution_de_cloture(segment)

    if brute and issue_designe_une_autre_resolution(segment, brute):
        return PAS_DE_VOTE

    if brute:
        locution = (
            brute.lower().replace("é", "e").replace("è", "e").replace("ê", "e")
        )
        mots = locution.split()
        for rang, mot in enumerate(mots):
            for prefixes, issue in ISSUE_LOCUTIONS:
                if _locution_reconnue(mots, rang, prefixes):
                    return issue
            for prefixe, issue in ISSUE_PREFIXES:
                if mot.startswith(prefixe):
                    return issue
        return ISSUE_NON_RECONNUE if anneau != ANNEAU_LARGE else ISSUE_ENONCEE_NON_LUE
    if PAS_DE_VOTE_RE.search(segment):
        return PAS_DE_VOTE
    if porte_un_temoin(segment):
        return ISSUE_ENONCEE_NON_LUE
    if a_des_voix:
        return VOTE_SANS_FORMULE
    return SANS_ISSUE


def _majorites(segment: str) -> list[str]:
    seen: list[str] = []
    for match in MAJORITE_RE.finditer(segment):
        article = article_lu(match.group(1))
        if article not in seen:
            seen.append(article)
    return seen


def _majorite_appliquee(segment: str, annoncee: str, passerelle: bool) -> str:
    if passerelle and annoncee == "25":
        return "24"
    return annoncee


def divergence_passerelle(annoncee: str, passerelle: bool) -> str:
    if not passerelle or annoncee == "25":
        return ""
    if not annoncee:
        return (
            "la formule de passage a l'article 25-1 est lue alors qu'aucune "
            "majorite n'est annoncee: la majorite appliquee reste non enoncee"
        )
    return (
        f"la formule de passage a l'article 25-1 est lue sous une majorite "
        f"annoncee a l'article {annoncee}: la passerelle ne s'ouvre que sur "
        "l'article 25, la majorite appliquee reste celle qui est annoncee"
    )


def _nombre(match: re.Match[str] | None) -> str:
    return re.sub(r"[\s.]", "", match.group(1)) if match else ""


def _voix(segment: str) -> tuple[list[str], str, str, str, str]:
    releves: list[str] = []
    base = ""
    for match in VOIX_RE.finditer(segment):
        valeur = re.sub(r"[\s.]", "", match.group(1))
        if valeur:
            releves.append(valeur)
        if not base:
            base = re.sub(r"[\s.]", "", match.group(2))
    pour_match = POUR_RE.search(segment)
    if pour_match and pour_match.group(2):
        base = re.sub(r"[\s.]", "", pour_match.group(2))
    return (
        releves,
        _nombre(pour_match),
        _nombre(CONTRE_RE.search(segment)),
        _nombre(ABSTENTION_RE.search(segment)),
        base,
    )


def _confiance(res: Resolution) -> str:
    if res.resultat == SANS_ISSUE:
        return "faible"
    if res.resultat in (ISSUE_NON_RECONNUE, ISSUE_ENONCEE_NON_LUE):
        return "faible"
    if not res.majorite_appliquee:
        return "faible"
    if res.resultat in (PAS_DE_VOTE, VOTE_SANS_FORMULE):
        return "moyenne"
    if res.passerelle_utilisee and len(res.voix_relevees) < 2:
        return "faible"
    if not res.voix_pour:
        return "moyenne"
    return "forte"


def parse_resolutions(text: str) -> list[Resolution]:
    marks = _marqueurs(text)
    deduite = marks == _marqueurs_par_cloture(text) and bool(marks)
    resolutions: list[Resolution] = []
    for index, (numero, start) in enumerate(marks):
        end = marks[index + 1][1] if index + 1 < len(marks) else len(text)
        segment = text[start:end]
        majorites = _majorites(segment)
        annoncee = next((m for m in majorites if m != "25-1"), "")
        utilisee = bool(PASSERELLE_UTILISEE_RE.search(segment))
        voix, pour, contre, abstention, base = _voix(segment)
        res = Resolution(
            numero=numero,
            sous_numero=_sous_numero(segment),
            objet=_objet(segment),
            majorite_annoncee=annoncee,
            passerelle_citee=bool(PASSERELLE_CITEE_RE.search(segment)),
            passerelle_utilisee=utilisee,
            majorite_appliquee=_majorite_appliquee(segment, annoncee, utilisee),
            resultat=_issue(segment, bool(voix)),
            voix_relevees=voix,
            voix_pour=pour,
            voix_contre=contre,
            voix_abstention=abstention,
            base_voix=base,
            position=index + 1,
        )
        res.decision_actee = decision_actee(segment)
        res.qualifications = qualifications(segment)
        valeurs = valeurs_seuil(segment)
        res.montant_seuil = str(valeurs["montant"] or "")
        res.montant_intitule = str(valeurs["montant_intitule"] or "")
        res.duree_mois = valeurs["duree_mois"]
        res.duree_intitule = valeurs["duree_intitule"]
        res.divergences = list(valeurs["divergences"])
        ecart_passerelle = divergence_passerelle(annoncee, utilisee)
        if ecart_passerelle:
            res.divergences.append(ecart_passerelle)
        res.numerotation = "deduite" if deduite else "lue"
        res.confiance = "moyenne" if deduite else _confiance(res)
        resolutions.append(res)
    return resolutions


def sequence_gaps(resolutions: list[Resolution]) -> list[int]:
    if not resolutions:
        return []
    numeros = sorted({r.numero for r in resolutions})
    return [n for n in range(numeros[0], numeros[-1] + 1) if n not in numeros]
