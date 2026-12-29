# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from ..core._date_candidats import ROLE_DATE, Candidat, candidats_du_texte, normalise, role_du_candidat
from ..core.reconnaissance_des_mots import Nature, jetons, reconnaitre_un_mot_plie
from ..vault import gouvernance_store
from . import _actes_store as store
from ._actes_identifiants import lien_id
from ._actes_schema import TABLE_LIENS
from ._actes_vocabulaire import (
    FORCE_PIECE,
    KIND_ASSEMBLEE,
    KIND_DOCUMENT,
    ORIGINE_EXTRAIT,
    PROV_CALCUL,
    REL_CITE_L_ASSEMBLEE,
    RELATIONS_DES_CITATIONS,
)
from ._pieces_d_assemblee import est_une_piece_d_assemblee
from .ancres import assemblee as asm
from .ancres import magasin

ABSENT = "coffre_non_declare"

MOTS_QUI_NOMMENT_UNE_ASSEMBLEE: tuple[str, ...] = ("assemblee", "ag", "ago")
FENETRE_AVANT_LA_DATE = 120
_FIN_DE_PHRASE = re.compile(r"(?<!\b[A-Za-z])[.!?;](?:\s|$)|\n\s*\n")
_JETON = re.compile(r"\S+")

ISSUE_RATTACHEE = "rattachee"
ISSUE_AUCUNE_ANCRE = "aucune_ancre"
ISSUE_PLUSIEURS_ANCRES = "plusieurs_ancres"
ISSUE_ANCRE_DE_LA_PIECE = "ancre_de_la_piece"
ISSUE_DATE_INCOMPLETE = "date_incomplete"
ISSUES_NON_RATTACHEES = (ISSUE_AUCUNE_ANCRE, ISSUE_PLUSIEURS_ANCRES, ISSUE_DATE_INCOMPLETE, ISSUE_ANCRE_DE_LA_PIECE)

MODELE_DU_MOTIF = "la piece cite l'assemblee du {date}"
MODELE_DU_LIBELLE = "assemblee du {date}"


@dataclass(frozen=True)
class LectureDesCitations:

    jours: tuple[str, ...] = ()
    sans_jour: int = 0
    parle_d_une_assemblee: bool = False
    avant_la_mention: tuple[str, ...] = ()

    @property
    def cite(self) -> bool:
        return bool(self.jours or self.sans_jour)


def _nomme_une_assemblee(mot: str) -> bool:
    return any(
        reconnaitre_un_mot_plie(terme, mot, Nature.TEXTE, approche_permise=True, fautes_au_plus=1) is not None
        for terme in MOTS_QUI_NOMMENT_UNE_ASSEMBLEE
    )


def _jeton_nomme_une_assemblee(jeton: str) -> bool:
    return any(_nomme_une_assemblee(mot) for mot in jetons(jeton, Nature.TEXTE))


def _depuis_la_derniere_phrase(fenetre: str) -> tuple[int, str]:
    coupures = list(_FIN_DE_PHRASE.finditer(fenetre))
    rang = coupures[-1].end() if coupures else 0
    return rang, fenetre[rang:]


def lire_les_citations(texte: str) -> LectureDesCitations:
    if not (texte or "").strip():
        return LectureDesCitations()
    normal = normalise(texte)
    candidats = candidats_du_texte(normal)
    jours: set[str] = set()
    avant_la_mention: set[str] = set()
    sans_jour = 0
    precedente = 0
    for rang_du_candidat, candidat in enumerate(candidats):
        borne = max(precedente, candidat.debut - FENETRE_AVANT_LA_DATE)
        precedente = candidat.fin
        rang, phrase = _depuis_la_derniere_phrase(texte[borne:candidat.debut])
        fin_du_mot = -1
        for jeton in _JETON.finditer(phrase):
            if _jeton_nomme_une_assemblee(jeton.group()):
                fin_du_mot = borne + rang + jeton.end()
        if fin_du_mot < 0:
            suivante = candidats[rang_du_candidat + 1].debut if rang_du_candidat + 1 < len(candidats) else len(texte)
            apres = texte[candidat.fin:min(suivante, candidat.fin + FENETRE_AVANT_LA_DATE)]
            coupure = _FIN_DE_PHRASE.search(apres)
            apres = apres[:coupure.start()] if coupure else apres
            if (candidat.granularite == "jour" and role_du_candidat(normal, candidat) == ROLE_DATE
                    and any(_jeton_nomme_une_assemblee(jeton.group()) for jeton in _JETON.finditer(apres))):
                avant_la_mention.add(candidat.valeur)
            continue
        entre = Candidat(candidat.debut - fin_du_mot, candidat.fin - fin_du_mot, candidat.chaine, candidat.champs, candidat.ordre_possible)
        if role_du_candidat(normal[fin_du_mot:candidat.fin + 8], entre) != ROLE_DATE:
            continue
        if candidat.granularite == "jour":
            jours.add(candidat.valeur)
        else:
            sans_jour += 1
    parle = any(_nomme_une_assemblee(mot) for mot in set(jetons(texte, Nature.TEXTE)))
    return LectureDesCitations(tuple(sorted(jours)), sans_jour, parle, tuple(sorted(avant_la_mention - jours)))


def trier_les_citations(
    jours: Sequence[str], ancres_par_date: Mapping[str, Sequence[str]], ancre_propre: str = ""
) -> dict[str, tuple[str, str]]:
    issues: dict[str, tuple[str, str]] = {}
    for jour in jours:
        ancres = tuple(ancres_par_date.get(jour, ()))
        if not ancres:
            issues[jour] = (ISSUE_AUCUNE_ANCRE, "")
        elif len(ancres) > 1:
            issues[jour] = (ISSUE_PLUSIEURS_ANCRES, "")
        elif ancres[0] == ancre_propre:
            issues[jour] = (ISSUE_ANCRE_DE_LA_PIECE, "")
        else:
            issues[jour] = (ISSUE_RATTACHEE, ancres[0])
    return issues


def _jour_ecrit(jour: str) -> str:
    return dt.date.fromisoformat(jour).strftime("%d/%m/%Y")


def liens_des_citations(
    doc_id: str, jours: Sequence[str], ancres_par_date: Mapping[str, Sequence[str]], ancre_propre: str = ""
) -> list[dict[str, str]]:
    lignes = []
    for jour, (issue, ancre) in trier_les_citations(jours, ancres_par_date, ancre_propre).items():
        if issue != ISSUE_RATTACHEE:
            continue
        ecrit = _jour_ecrit(jour)
        lignes.append({
            "lien_id": lien_id(KIND_DOCUMENT, doc_id, REL_CITE_L_ASSEMBLEE, KIND_ASSEMBLEE, ancre, PROV_CALCUL),
            "source_kind": KIND_DOCUMENT,
            "source_id": doc_id,
            "relation": REL_CITE_L_ASSEMBLEE,
            "target_kind": KIND_ASSEMBLEE,
            "target_id": ancre,
            "provenance": PROV_CALCUL,
            "force_probatoire": FORCE_PIECE,
            "motif": MODELE_DU_MOTIF.format(date=ecrit),
            "doute": "",
            "montant_impute": "",
            "libelle_cible": MODELE_DU_LIBELLE.format(date=ecrit),
            "echeance": "",
            "constate_le": "",
            "auteur": "",
            "page": "",
            "ancre": "",
            "doc_id": doc_id,
            "origine": ORIGINE_EXTRAIT,
        })
    return lignes


def concerne_les_citations(instance: Any, doc_ids: Iterable[str]) -> bool:
    from ..core.common import read_csv
    from ._resolutions_registre import _text_of

    voulus = {(doc_id or "").strip() for doc_id in doc_ids} - {""}
    if not voulus:
        return False
    _, docs = read_csv(instance.register("documents"))
    return any(
        (doc.get("doc_id") or "").strip() in voulus
        and not est_une_piece_d_assemblee(doc.get("document_type"))
        and lire_les_citations(_text_of(instance, doc)).cite
        for doc in docs
    )


def passage(instance: Any, run: Any = None) -> dict[str, Any]:
    from ..core.common import read_csv
    from ._resolutions_registre import _text_of

    try:
        gouvernance_store.store_path(instance)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return {ABSENT: True, "motifs_alerte": []}
    _, docs = read_csv(instance.register("documents"))
    lignes: list[dict[str, str]] = []
    examinees: list[str] = []
    non_rattachees = {raison: 0 for raison in ISSUES_NON_RATTACHEES}
    pieces_qui_citent = pieces_sans_date_rattachee = pieces_d_assemblee = rattachees = dates_avant_la_mention = 0
    vus: set[str] = set()
    with magasin.ouvrir(instance, ecrire=False) as cx:
        ancres_par_date = asm.assemblees_par_date(cx)
        for doc in docs:
            doc_id = (doc.get("doc_id") or "").strip()
            if not doc_id or doc_id in vus:
                continue
            vus.add(doc_id)
            if est_une_piece_d_assemblee(doc.get("document_type")):
                pieces_d_assemblee += 1
                continue
            examinees.append(doc_id)
            lecture = lire_les_citations(_text_of(instance, doc))
            dates_avant_la_mention += len(lecture.avant_la_mention)
            if lecture.parle_d_une_assemblee and not lecture.cite:
                pieces_sans_date_rattachee += 1
            if not lecture.cite:
                continue
            pieces_qui_citent += 1
            non_rattachees[ISSUE_DATE_INCOMPLETE] += lecture.sans_jour
            propre = asm.ancre_du_document(cx, doc_id).get("ancre", "")
            for _jour, (issue, _ancre) in trier_les_citations(lecture.jours, ancres_par_date, propre).items():
                if issue == ISSUE_RATTACHEE:
                    rattachees += 1
                else:
                    non_rattachees[issue] += 1
            lignes.extend(liens_des_citations(doc_id, lecture.jours, ancres_par_date, propre))
    try:
        ecrites = store.ecrire(instance, TABLE_LIENS, lignes, sorted(vus), relations=RELATIONS_DES_CITATIONS)
    except gouvernance_store.GouvernanceStoreIndisponible:
        return {ABSENT: True, "motifs_alerte": []}
    return {
        "pieces_lues": len(examinees),
        "pieces_d_assemblee_non_lues_ici": pieces_d_assemblee,
        "pieces_qui_citent": pieces_qui_citent,
        "citations_rattachees": rattachees,
        "citations_non_rattachees": non_rattachees,
        "parlent_d_une_assemblee_sans_date_rattachee": pieces_sans_date_rattachee,
        "dates_suivies_d_une_assemblee_non_lues": dates_avant_la_mention,
        "liens_ecrits": ecrites,
        "ancres_lues": sum(len(ancres) for ancres in ancres_par_date.values()),
        "motifs_alerte": [],
    }
