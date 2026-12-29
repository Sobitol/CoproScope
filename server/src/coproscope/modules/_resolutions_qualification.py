from __future__ import annotations

import datetime as dt
import re

from ._resolutions_periode import EXERCICE_RE, PERIODE_RE, periode_close
from ._actes_vocabulaire import (
    PORTEE_APPROBATION_COMPTES,
    PORTEE_AUTORISATION_COPROPRIETAIRE,
    PORTEE_BUDGET,
    PORTEE_DELEGATION_CS,
    PORTEE_DESIGNATION_ORGANE,
    PORTEE_DESIGNATION_SYNDIC,
    PORTEE_ENGAGEMENT_DEPENSE,
    PORTEE_FONDS_TRAVAUX,
    PORTEE_MODALITES,
    PORTEE_ORDINAIRE,
    PORTEE_SEUIL,
)

DEBUT_CLAUSE_RE = re.compile(
    r"l[’']?\s*(?:assembl[ée]e\s+g[ée]n[ée]rale|AG)\b.{0,600}?"
    r"\b(?:d[ée]cide|autorise|conf[èe]re|fixe|arr[êe]te|approuve|mandate|donne pouvoir)\b",
    re.IGNORECASE | re.DOTALL,
)

FIN_CLAUSE_RE = re.compile(
    r"(?i)ont\s+vot[ée]s?\s+(?:pour|contre)|se sont abstenus|vote aux tanti[èe]mes"
    r"|en vertu de quoi|en cons[ée]quence, cette r[ée]solution|pas de vote"
)

OBJET_CITE_RE = re.compile(r"[«\"“]([^»\"”]{15,300})[»\"”]")

QUALIFICATIONS: tuple[tuple[str, re.Pattern[str], re.Pattern[str], re.Pattern[str] | None], ...] = (
    (
        "SEUIL_CONSULTATION_CS",
        re.compile(r"(?i)consult\w*"),
        re.compile(r"(?i)conseil syndical[^.]{0,120}?obligatoire|obligatoire[^.]{0,120}?conseil syndical"),
        None,
    ),
    (
        "SEUIL_MISE_EN_CONCURRENCE",
        re.compile(r"(?i)concurrenc\w*"),
        re.compile(r"(?i)obligatoire|a partir (?:duquel|de laquelle)|montant|march[ée]s?\b"),
        re.compile(r"(?i)(?:jusqu.\s*[aà]|[aà])\s+concurrence\s+d"),
    ),
    (
        "MISE_EN_CONCURRENCE_PRODUITE",
        re.compile(r"(?i)(?:plusieurs|deux|trois|quatre|\d)\s+devis"),
        re.compile(r"(?i)devis"),
        None,
    ),
    (
        "DELEGATION_CS",
        re.compile(r"(?i)d[ée]l[ée]g\w*"),
        re.compile(r"(?i)conseil syndical"),
        re.compile(r"(?i)par d[ée]l[ée]gation les votes|d[ée]l[ée]guer\s+[aà]\s+la\s+(?:caisse|banque|soci[ée]t[ée])"),
    ),
    (
        "MANDAT_SYNDIC",
        re.compile(r"(?i)pouvoirs?|mandat\w*"),
        re.compile(r"(?i)(?:conf[èe]re|donne|mandate)[^.]{0,60}?syndic|syndic[^.]{0,60}?tout pouvoir"),
        None,
    ),
    (
        "APPROBATION_COMPTES",
        re.compile(r"(?i)approu\w*|approb\w*"),
        re.compile(r"(?i)comptes|charges|exercice clos"),
        None,
    ),
    (
        "BUDGET_PREVISIONNEL",
        re.compile(r"(?i)budget\w*"),
        re.compile(r"(?i)pr[ée]visionnel|de l.exercice"),
        None,
    ),
    (
        "FONDS_TRAVAUX",
        re.compile(r"(?i)fonds\s+(?:de\s+)?travaux"),
        re.compile(r"(?i)."),
        None,
    ),
)


DUREE_MOIS_RE = re.compile(
    r"(?i)(?:pour|durant|pendant)\s+une?\s+(?:dur[ée]e|p[ée]riode)?\s*(?:de\s+)?(\d{1,3})\s*mois"
)
DUREE_ANS_RE = re.compile(
    r"(?i)(?:pour|durant|pendant)\s+une?\s+(?:dur[ée]e|p[ée]riode)?\s*(?:de\s+)?(\d{1,2})\s*an"
)


def decision_actee(segment: str) -> str:
    cite = OBJET_CITE_RE.search(segment)
    if cite:
        return re.sub(r"\s+", " ", cite.group(1)).strip()[:400]
    debut = DEBUT_CLAUSE_RE.search(segment)
    if not debut:
        return ""
    reste = segment[debut.start():]
    fin = FIN_CLAUSE_RE.search(reste, debut.end() - debut.start())
    clause = reste[: fin.start()] if fin else reste
    return re.sub(r"\s+", " ", clause).strip()[:600]


FENETRE_CONFIRMATION = 220


def qualifications(segment: str) -> list[str]:
    trouve: list[str] = []
    for nom, racine, contexte, exclusion in QUALIFICATIONS:
        for candidat in racine.finditer(segment):
            fenetre = segment[max(0, candidat.start() - FENETRE_CONFIRMATION):
                              candidat.end() + FENETRE_CONFIRMATION]
            if exclusion is not None and exclusion.search(fenetre):
                continue
            if contexte.search(fenetre):
                trouve.append(nom)
                break
    return trouve


def duree_mois(segment: str) -> int | None:
    mois = DUREE_MOIS_RE.search(segment)
    if mois:
        return int(mois.group(1))
    ans = DUREE_ANS_RE.search(segment)
    if ans:
        return int(ans.group(1)) * 12
    return None


def _ajoute_mois(depart: dt.date, mois: int) -> dt.date:
    total = depart.month - 1 + mois
    annee = depart.year + total // 12
    mois_final = total % 12 + 1
    jour = min(depart.day, [31, 29 if annee % 4 == 0 and (annee % 100 != 0 or annee % 400 == 0) else 28,
                            31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mois_final - 1])
    return dt.date(annee, mois_final, jour)


def fenetre_validite(date_ag: str, mois: int | None) -> tuple[str, str]:
    match = re.search(r"(\d{4})-(\d{2})-(\d{2})", date_ag or "")
    if not match:
        return "", ""
    depart = dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if mois is None:
        return depart.isoformat(), ""
    return depart.isoformat(), _ajoute_mois(depart, mois).isoformat()


def en_vigueur_le(valide_du: str, valide_au: str, date: str) -> bool | None:
    if not valide_du or not date:
        return None
    if not valide_au:
        return None
    return valide_du <= date <= valide_au


MONTANT_SEUIL_RE = re.compile(
    r"(?i)(?:fixer|fixe|montant\s+propos[ée]|seuil|montant)\s*"
    r"(?:[àa]|de|d[’'])?\s*(?:un\s+)?(?:seuil\s+de\s+)?"
    r"(\d[\d\s.]{2,9}(?:,\d{2})?)\s*(?:€|EUR|euros)"
)


def montant_seuil(segment: str) -> str:
    match = MONTANT_SEUIL_RE.search(segment)
    if not match:
        return ""
    brut = match.group(1).replace(" ", "").replace(".", "")
    return brut.replace(",", ".")


def valeurs_seuil(segment: str) -> dict[str, object]:
    corps = decision_actee(segment)
    montant_corps = montant_seuil(corps) if corps else ""
    duree_corps = duree_mois(corps) if corps else None
    montant_titre = montant_seuil(segment)
    duree_titre = duree_mois(segment)

    divergences: list[str] = []
    if montant_corps and montant_titre and _nombre_egal(montant_corps, montant_titre):
        pass
    elif montant_corps and montant_titre:
        divergences.append(f"montant: intitule {montant_titre} / corps {montant_corps}")
    if duree_corps and duree_titre and duree_corps != duree_titre:
        divergences.append(f"duree: intitule {duree_titre} mois / corps {duree_corps} mois")

    return {
        "montant": montant_corps or montant_titre,
        "montant_intitule": montant_titre,
        "duree_mois": duree_corps if duree_corps is not None else duree_titre,
        "duree_intitule": duree_titre,
        "divergences": divergences,
    }


def _nombre_egal(a: str, b: str) -> bool:
    try:
        return abs(float(a) - float(b)) < 0.005
    except ValueError:
        return a == b


VERBE_DESIGNATION_RE = re.compile(
    r"(?i)\b(?:[ée]lection|[ée]lire|[ée]lu[es]?|d[ée]signation|d[ée]signe\w*|"
    r"nomination|nomme\w*|renouvellement|candidat\w*)"
)

FONCTION_SYNDIC_RE = re.compile(r"(?i)\bsyndics?\b")

FONCTION_BUREAU_RE = re.compile(
    r"(?i)pr[ée]sident\w*\s+de\s+s[ée]ance|scrutateur|secr[ée]tai\w*|"
    r"bureau\s+de\s+(?:s[ée]ance|la\s+s[ée]ance|l[’']assembl[ée]e)"
)

FONCTION_ORGANE_RE = re.compile(
    r"(?i)conseil\s+syndical|repr[ée]sentant\w*\s+d\w*\s+(?:SDC|syndicat)"
)

AUTORISATION_RE = re.compile(r"(?i)autoris\w*|demande\s+d[’']autorisation")
TRAVAUX_PRIVATIFS_RE = re.compile(
    r"(?i)travaux\s+privatifs|installer|installation|pose\s+de|"
    r"travaux\s+affectant\s+les\s+parties\s+communes"
)
BENEFICIAIRE_COPRO_RE = re.compile(
    r"(?i)[àa]\s+ses\s+frais|[àa]\s+leurs\s+frais|[àa]\s+la\s+demande\s+de\s+"
    r"(?:M\.|Mme|Mlle|M\s)|coproprietaire|copropri[ée]taire"
)
AUTORISATION_ACCES_RE = re.compile(r"(?i)p[ée]n[ée]trer|police|gendarmerie")

COMPTES_RE = re.compile(r"(?i)\bcomptes?\b")
APPROBATION_RE = re.compile(r"(?i)approb\w*|approuv\w*|arr[êe]t[ée]\s+des\s+comptes")
BUDGET_RE = re.compile(r"(?i)\bbudget\w*")
FONDS_TRAVAUX_RE = re.compile(
    r"(?i)fonds\s+(?:de\s+)?travaux|plan\s+pluriannuel|cotisation\s+annuelle"
)
MODALITES_RE = re.compile(
    r"(?i)appels?\s+de\s+fonds|exigib\w*|provisions?|[ée]ch[ée]ancier|"
    r"recouvrement|pi[èe]ces\s+justificatives|clause\s+d[’']aggravation|"
    r"agir\s+en\s+justice|habilit\w*|autorisation\s+permanente|"
    r"tout\s+pouvoir|pleins?\s+pouvoirs?"
)
ENGAGEMENT_RE = re.compile(
    r"(?i)\btravaux\b|march[ée]s?\b|\bcontrat\w*|\bdevis\b|"
    r"[ée]tudes?\s+techniques?|diagnostic\w*"
)
MONTANT_RE = re.compile(r"\d[\d\s.]*(?:,\d{2})?\s*(?:€|EUR\b|euros)")

def _proche(segment: str, gauche: re.Pattern[str], droite: re.Pattern[str],
            fenetre: int = FENETRE_CONFIRMATION) -> bool:
    for candidat in gauche.finditer(segment):
        voisinage = segment[max(0, candidat.start() - fenetre):
                            candidat.end() + fenetre]
        if droite.search(voisinage):
            return True
    return False


def portee_resolution(segment: str, date_ag: str = "") -> tuple[str, list[str]]:
    indices: list[str] = []
    quals = qualifications(segment)

    if "DELEGATION_CS" in quals:
        return PORTEE_DELEGATION_CS, ["delegation au conseil syndical (art. 21-1)"]

    if "SEUIL_CONSULTATION_CS" in quals or "SEUIL_MISE_EN_CONCURRENCE" in quals:
        return PORTEE_SEUIL, [
            "montant des marches et contrats arrete par l'assemblee (art. 21 al. 2)"
        ]

    if (AUTORISATION_RE.search(segment)
            and TRAVAUX_PRIVATIFS_RE.search(segment)
            and BENEFICIAIRE_COPRO_RE.search(segment)
            and not AUTORISATION_ACCES_RE.search(segment)):
        return PORTEE_AUTORISATION_COPROPRIETAIRE, [
            "autorisation de travaux affectant les parties communes, au profit "
            "d'un coproprietaire et a ses frais (art. 25 b)"
        ]

    if _proche(segment, VERBE_DESIGNATION_RE, FONCTION_BUREAU_RE):
        return PORTEE_DESIGNATION_ORGANE, [
            "bureau de l'assemblee, fonction nommee par le decret art. 15"
        ]

    if _proche(segment, VERBE_DESIGNATION_RE, FONCTION_SYNDIC_RE):
        return PORTEE_DESIGNATION_SYNDIC, [
            "designation du syndic, fonction nommee par l'art. 25 c"
        ]

    if _proche(segment, VERBE_DESIGNATION_RE, FONCTION_ORGANE_RE):
        return PORTEE_DESIGNATION_ORGANE, [
            "designation a une fonction nommee par la loi ou le decret "
            "(art. 21; decret art. 15 et 24)"
        ]

    close = periode_close(segment, date_ag)
    if COMPTES_RE.search(segment) and APPROBATION_RE.search(segment) and close:
        indices.append("comptes d'un exercice clos avant l'assemblee (art. 24 I)")
        return PORTEE_APPROBATION_COMPTES, indices

    if BUDGET_RE.search(segment) and close is False:
        return PORTEE_BUDGET, [
            "budget d'un exercice qui court apres l'assemblee (art. 14-1 I)"
        ]

    if FONDS_TRAVAUX_RE.search(segment):
        return PORTEE_FONDS_TRAVAUX, ["fonds de travaux (art. 14-2)"]

    if MODALITES_RE.search(segment):
        return PORTEE_MODALITES, [
            "modalite d'exigibilite, de recouvrement ou d'organisation, sans "
            "engagement propre (art. 14-1 I al. 2 et 3; decret art. 35 et 55)"
        ]

    if ENGAGEMENT_RE.search(segment) and MONTANT_RE.search(segment):
        return PORTEE_ENGAGEMENT_DEPENSE, [
            "travaux, marche ou contrat portant un montant (decret art. 44)"
        ]

    if BUDGET_RE.search(segment) or COMPTES_RE.search(segment):
        indices.append("periode de l'exercice non lisible: comptes ou budget indecidable")
    elif ENGAGEMENT_RE.search(segment):
        indices.append("objet de type marche ou travaux, mais aucun montant lu")
    return PORTEE_ORDINAIRE, indices
