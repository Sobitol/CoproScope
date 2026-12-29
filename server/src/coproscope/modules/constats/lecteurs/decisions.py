from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable

from ... import actes_autorisation
from ..._actes_schema import EXIGENCES_LIEN
from ..._actes_store import lire_vue
from ..._actes_vocabulaire import (
    ETAT_CONSTATEE, PORTEE_DELEGATION_CS, PROV_CONTREDIT, REL_AUTORISE, REL_FONDE_PAR, REL_RATIFIE_PAR, REL_REND_COMPTE_A,
)
from ..._controle_liens import liens_en_vigueur
from ..forme import (
    A_REGARDER, ECART_DANS_UNE_PIECE, ECART_ENTRE_PIECES, ETABLI, INAPPLICABLE, PAS_ENCORE_LUE, REGLE_DU_PRODUIT,
    Appui, Constat, Entree, Fondement, FormeRefusee, Occurrence, Phrase, Sujet,
)
from ..genres import genre_de
from ..lecture import Tu, une_fois
from ..matiere import Besoin, inapplicable, juger
from ..registre import Controle

ACTES, CONSTATES, DEPENSES = "actes", "actes_constates", "depenses"
PERIODE, MONTANT, TVA = "periode_de_delegation", "montant_autorise", "tva_de_la_piece"
LIEN_DE = {
    REL_AUTORISE: "lien_decision_depense",
    REL_FONDE_PAR: "lien_decision_delegation",
    REL_REND_COMPTE_A: "lien_compte_rendu",
    REL_RATIFIE_PAR: "lien_ratification",
}
D, C, U = REL_AUTORISE, REL_FONDE_PAR, (REL_REND_COMPTE_A, REL_RATIFIE_PAR)
ENTRE, DANS, REGLE = ECART_ENTRE_PIECES, ECART_DANS_UNE_PIECE, REGLE_DU_PRODUIT


@dataclass(frozen=True)
class Code:
    question: str
    etat: str
    fondement: str
    relations: tuple[str, ...]
    exige: tuple[str, ...] = (CONSTATES,)
    non_lu: str = ""
    lies: bool = False
    pour_rien: tuple[str, ...] = ()
    periode_pour_etablir: bool = False
    par_nature: bool = False
    lit: str = "acte"
    nominatif: bool = False


def _aveu(question: str, non_lu: str, relations: tuple[str, ...] = ()) -> Code:
    return Code(question, INAPPLICABLE, REGLE, relations, non_lu=non_lu)


CODES: dict[str, Code] = {
    "ACTE_SANS_FONDEMENT": Code("C", A_REGARDER, REGLE, (C,)),
    "OBLIGATION_NON_TENUE": Code("C", A_REGARDER, REGLE, U, par_nature=True),
    "URGENCE_JAMAIS_PORTEE": Code("E", A_REGARDER, REGLE, (REL_RATIFIE_PAR,)),
    "DELEGATION_EXPIREE": Code("C", ETABLI, ENTRE, (C,), lies=True, pour_rien=(PERIODE,)),
    "PLAFOND_DEPASSE": Code(
        "B", ETABLI, ENTRE, (C, D), lies=True, pour_rien=(PERIODE,), periode_pour_etablir=True),
    "DELEGATION_TROP_LONGUE": Code("C", A_REGARDER, REGLE, (), pour_rien=(PERIODE,)),
    "DELEGATION_SANS_PERIODE": Code("C", A_REGARDER, REGLE, (C, D), pour_rien=(PERIODE,)),
    "ACTE_SANS_EXECUTION": Code("C", A_REGARDER, REGLE, (D,)),
    "EXECUTION_NON_CONTROLABLE": _aveu("C", "montant_autorise"),
    "ECHEANCE_INCALCULABLE": _aveu("E", "date_de_l_acte", U),
    "PORTEE_NON_LUE": _aveu("C", "portee"),
    "ISSUE_NON_LUE_A_RELIRE": _aveu("C", "issue"),
    "REDDITION_NON_VERIFIABLE": _aveu("C", "assemblee_d_approbation", (REL_REND_COMPTE_A,)),
    "PV_SANS_DATE_LUE": replace(_aveu("D", "date_d_assemblee"), lit="piece", exige=(ACTES,)),
    "ISSUE_NON_ENONCEE": Code("C", A_REGARDER, DANS, ()),
    "ISSUE_NON_TRACEE": Code("C", A_REGARDER, DANS, ()),
    "MAJORITE_NON_ENONCEE": Code("C", A_REGARDER, DANS, ()),
    "MONTANT_DIVERGENT": Code("B", ETABLI, ENTRE, (D,), lies=True, pour_rien=(MONTANT,)),
    "EURO_SANS_ACTE": Code(
        "B", A_REGARDER, ENTRE, (D,), exige=(DEPENSES, CONSTATES), lit="depense", nominatif=True),
    "IMPUTATION_A_TRANCHER": Code(
        "B", A_REGARDER, REGLE, (D,), exige=(DEPENSES,), lit="depense", nominatif=True),
    "TVA_INCOHERENTE": Code(
        "A", A_REGARDER, ENTRE, (), exige=(DEPENSES,), pour_rien=(TVA,), lit="depense", nominatif=True),
    "ACTE_REIDENTIFIE_PAR_HUMAIN": Code("C", A_REGARDER, REGLE, (), exige=(ACTES,)),
}


PHRASES_NEUVES = {
    "ISSUE_NON_TRACEE": "decisions.issue_non_tracee",
    "ISSUE_NON_ENONCEE": "decisions.issue_non_lue",
    "MAJORITE_NON_ENONCEE": "decisions.majorite_non_lue",
}
RESERVES = {
    "ISSUE_NON_TRACEE": "decisions.voix_peut_etre_non_lues",
    "ISSUE_NON_ENONCEE": "decisions.issue_peut_etre_non_reconnue",
    "MAJORITE_NON_ENONCEE": "decisions.majorite_peut_etre_non_reconnue",
}


class CodeSansEtatDeclare(FormeRefusee):
    pass


def cle_de(code: str) -> str:
    return "decisions." + code.lower()


def _lignes(instance: Any) -> list[dict[str, Any]]:
    return une_fois("decisions.lignes", lambda: actes_autorisation.constats(instance))


def _vue(instance: Any, nom: str) -> list[dict[str, Any]]:
    return une_fois(f"decisions.{nom}", lambda: lire_vue(instance, nom))


def _liens(instance: Any) -> list[dict[str, str]]:
    return une_fois("decisions.liens", lambda: [
        lien for relation in LIEN_DE for lien in liens_en_vigueur(instance, relation)
        if lien.get("provenance") != PROV_CONTREDIT
    ])


def _dans(lignes: list[dict[str, Any]], exercice: str | None) -> list[dict[str, Any]]:
    return [ligne for ligne in lignes if not exercice or str(ligne.get("exercice") or "") in ("", exercice)]


def _de_l_exercice(lignes: list[dict[str, Any]], exercice: str | None) -> list[dict[str, Any]]:
    return [ligne for ligne in lignes if not exercice or str(ligne.get("exercice") or "") == exercice]


def _periodes_lues(actes: list[dict[str, Any]]) -> bool:
    return all(a.get("valide_du") and a.get("valide_au") for a in actes if a.get("portee") == PORTEE_DELEGATION_CS)


def _preuve(instance: Any, nom: str, filtre: Callable = _dans) -> Callable[[str | None], bool]:
    preuves: dict[str, Callable[[str | None], bool]] = {
        ACTES: lambda e: bool(filtre(_vue(instance, "v_actes"), e)),
        CONSTATES: lambda e: any(a.get("etat") == ETAT_CONSTATEE for a in filtre(_vue(instance, "v_actes"), e)),
        DEPENSES: lambda e: bool(filtre(_vue(instance, "v_dossiers"), e)),
        PERIODE: lambda e: _periodes_lues(_vue(instance, "v_actes")),
        MONTANT: lambda e: any(a.get("montant_autorise") for a in filtre(_vue(instance, "v_actes"), e)),
        TVA: lambda e: any(
            d.get("tva_attendue") is not None and d.get("tva_comptable") is not None
            for d in filtre(_vue(instance, "v_dossiers_tva"), e)),
    }
    return preuves[nom]


def _a_un_lien(instance: Any, relation: str) -> bool:
    return any(ligne.get("relation") == relation for ligne in _liens(instance))


def _lien(instance: Any, code: Code, relation: str) -> Besoin:
    relations = code.relations if code.par_nature else (relation,)
    return Besoin(LIEN_DE[relation], lambda _: any(_a_un_lien(instance, r) for r in relations))


def _besoins(instance: Any, code: Code) -> tuple[Besoin, ...]:
    return (*(_lien(instance, code, r) for r in code.relations), *(Besoin(n, _preuve(instance, n)) for n in code.exige))


def _pour_rien(instance: Any, code: Code) -> tuple[Besoin, ...]:
    return tuple(Besoin(n, _preuve(instance, n, _de_l_exercice)) for n in (*code.exige, *code.pour_rien))


def _aucune_delegation(instance: Any) -> bool:
    return not any(a.get("portee") == PORTEE_DELEGATION_CS for a in _vue(instance, "v_actes"))


def _silence(instance: Any, code: Code) -> Tu | None:
    if code.non_lu:
        return Tu(Phrase.de("decisions.aucune_lecture_en_defaut"))
    if PERIODE in code.pour_rien and _aucune_delegation(instance):
        return Tu(Phrase.de("decisions.aucune_delegation_lue"))
    return None


def _relation_de_la_nature(code: Code) -> dict[str, str]:
    return {nature: relation for nature, relation, _, _ in EXIGENCES_LIEN if relation in code.relations}


def _regles_lues(instance: Any, code: Code, retenues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    natures = {a["acte_id"]: a.get("nature") for a in _vue(instance, "v_actes")}
    relations = _relation_de_la_nature(code)
    return [ligne for ligne in retenues
            if _a_un_lien(instance, relations.get(natures.get(ligne["sujet_id"]), ""))]


def _regles_sans_lien(instance: Any, code: Code, exercice: str | None) -> tuple[Entree, ...]:
    natures = {a.get("nature") for a in _dans(_vue(instance, "v_actes"), exercice)}
    return tuple(
        Entree(LIEN_DE[relation], PAS_ENCORE_LUE) for nature, relation in _relation_de_la_nature(code).items()
        if nature in natures and not _a_un_lien(instance, relation))


def _pieces_des_actes(instance: Any) -> dict[str, list[Appui]]:
    def fabriquer() -> dict[str, list[Appui]]:
        lignes: dict[str, list[dict[str, Any]]] = {}
        for acte in _vue(instance, "v_actes"):
            lignes.setdefault(acte["acte_id"], []).append(acte)
        rendu = {}
        for acte_id, actes in lignes.items():
            constatees = [a for a in actes if a.get("etat") == "CONSTATEE"] or actes
            rendu[acte_id] = [Appui(a["doc_id"], a.get("page") or "") for a in constatees if a.get("doc_id")]
        return rendu

    return une_fois("decisions.pieces_actes", fabriquer)


def _pieces_des_depenses(instance: Any) -> dict[str, list[Appui]]:
    def fabriquer() -> dict[str, list[Appui]]:
        return {
            d["dossier_id"]: [Appui(piece, d.get("page") or "")]
            for d in _vue(instance, "v_dossiers")
            if (piece := d.get("facture_doc_id") or d.get("doc_id"))
        }

    return une_fois("decisions.pieces_depenses", fabriquer)


def _pieces_liees(instance: Any, acte_id: str) -> list[Appui]:
    liens = _liens(instance)
    actes = {acte_id}
    actes |= {ligne["target_id"] for ligne in liens if ligne.get("relation") == REL_FONDE_PAR and ligne.get("source_id") == acte_id}
    actes |= {ligne["source_id"] for ligne in liens if ligne.get("relation") == REL_FONDE_PAR and ligne.get("target_id") == acte_id}
    appuis = [a for i in actes for a in _pieces_des_actes(instance).get(i, [])]
    for lien in liens:
        if lien.get("relation") == REL_AUTORISE and lien.get("source_id") in actes:
            appuis += _pieces_des_depenses(instance).get(lien.get("target_id", ""), [])
    return appuis


def _appuis(instance: Any, sujet: str, identifiant: str, code: Code) -> list[Appui]:
    if sujet == "depense":
        return _pieces_des_depenses(instance).get(identifiant, [])
    if sujet == "piece":
        return [Appui(identifiant)]
    if code.lies:
        return _pieces_liees(instance, identifiant)
    return _pieces_des_actes(instance).get(identifiant, [])


def _etat(code: Code, appuis: list[Appui], periode_lue: bool = True) -> str:
    pieces = {a.piece for a in appuis}
    sans_periode = code.periode_pour_etablir and not periode_lue
    if code.etat == ETABLI and (sans_periode or not pieces or (code.fondement == ENTRE and len(pieces) < 2)):
        return A_REGARDER
    return code.etat


def _phrase(nom: str, ligne: dict[str, Any], faits: dict[str, dict[str, Any]]) -> Phrase:
    if nom not in PHRASES_NEUVES:
        return Phrase.heritee_de(ligne.get("motif") or "", nominative=CODES[nom].nominatif)
    donnees = {"numero": faits.get(ligne["sujet_id"], {}).get("numero"), "date": ligne.get("date_fait")}
    return Phrase.de(PHRASES_NEUVES[nom], **{cle: str(valeur) for cle, valeur in donnees.items() if valeur})


def _periode_de(instance: Any, acte_id: str) -> bool:
    return _periodes_lues([a for a in _vue(instance, "v_actes") if a.get("acte_id") == acte_id])


def _exercice(ligne: dict[str, Any]) -> str:
    return str(ligne.get("exercice") or "")


def _constats(nom: str, instance: Any, lignes: list[dict[str, Any]]) -> list[Constat]:
    code, controle = CODES[nom], cle_de(nom)
    fondement = (Fondement(code.fondement),)
    faits = {a["acte_id"]: a for a in _vue(instance, "v_actes")} if nom in PHRASES_NEUVES else {}
    groupes: dict[Sujet, list[dict[str, Any]]] = {}
    for ligne in lignes:
        groupes.setdefault(Sujet(genre_de(ligne["sujet_kind"]), str(ligne["sujet_id"])), []).append(ligne)
    constats = []
    for sujet, du_sujet in groupes.items():
        appuis = _appuis(instance, sujet.genre, sujet.identifiant, code)
        occurrences = [
            Occurrence(_phrase(nom, ligne, faits), (), ligne.get("montant_en_jeu"), str(ligne.get("date_echeance") or ""))
            for ligne in du_sujet
        ]
        seule = occurrences[0] if len(occurrences) == 1 else None
        montants = [o.montant_en_jeu for o in occurrences if o.montant_en_jeu is not None]
        echeances = [o.echeance for o in occurrences if o.echeance]
        constats.append(Constat(
            controle, sujet, _etat(code, appuis, _periode_de(instance, sujet.identifiant)),
            seule.phrase if seule else Phrase.de("constats.plusieurs_lignes", nombre=len(occurrences)),
            fondement,
            exercices=tuple(_exercice(ligne) for ligne in du_sujet),
            appuis=tuple(appuis),
            montant_en_jeu=max(montants) if montants else None,
            echeance=min(echeances) if echeances else "",
            entrees_manquantes=(Entree(code.non_lu, PAS_ENCORE_LUE),) if code.non_lu else (),
            ne_prouve_pas=(Phrase.de(RESERVES[nom]),) if nom in RESERVES else (),
            occurrences=() if seule else tuple(occurrences),
        ))
    return constats


def _lire(nom: str, instance: Any, exercice: str | None):
    code, controle = CODES[nom], cle_de(nom)

    def lignes() -> list[Constat]:
        retenues = [ligne for ligne in _dans(_lignes(instance), exercice) if ligne["code"] == nom]
        if not code.par_nature:
            return _constats(nom, instance, retenues) if retenues else []
        lues = _regles_lues(instance, code, retenues)
        manquantes = _regles_sans_lien(instance, code, exercice)
        aveu = [inapplicable(controle, (Fondement(code.fondement),), exercice, manquantes)] if manquantes else []
        return (_constats(nom, instance, lues) if lues else []) + aveu

    return juger(
        controle, (Fondement(code.fondement),), exercice, lignes, _besoins(instance, code),
        pour_rien=_pour_rien(instance, code), sinon=_silence(instance, code))


def _lire_les_codes_inconnus(instance: Any, exercice: str | None):
    inconnus = sorted({ligne["code"] for ligne in _lignes(instance)} - set(CODES))
    if inconnus:
        raise CodeSansEtatDeclare(f"code(s) sans état déclaré : {', '.join(inconnus)}")
    return Tu(Phrase.de("decisions.aucun_code_inconnu"))


def _controle(nom: str) -> Controle:
    code = CODES[nom]
    entrees = tuple(dict.fromkeys((
        *(LIEN_DE[r] for r in code.relations), *code.exige, *code.pour_rien, *((code.non_lu,) if code.non_lu else ()))))
    return Controle(
        cle_de(nom), code.question, (code.lit,), entrees, (Fondement(code.fondement),),
        lambda instance, exercice, nom=nom: _lire(nom, instance, exercice),
    )


CONTROLES = (
    *(_controle(nom) for nom in CODES),
    Controle(
        "decisions.codes_inconnus", "C", ("acte",), (ACTES,), (Fondement(REGLE),), _lire_les_codes_inconnus,
        toute_question=True),
)
