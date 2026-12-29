# -*- coding: utf-8 -*-

from __future__ import annotations

from typing import Any

from ..modules import _actes_vocabulaire as vocabulaire
from ..modules import _controle_notes as notes
from ..modules import _controle_verdicts as verdicts
from ..modules.tickets.historique import AUTEURS_DITS
from ..modules.tickets.schema import AUTEUR_PAR_DEFAUT
from ._controle_gouvernance_vocabulaire import CONCLUSIONS

MOTS_DES_VERDICTS: dict[str, str] = {
    vocabulaire.STATUT_VALIDE: "Validé",
    vocabulaire.STATUT_EN_ATTENTE_DE_PIECE: "En attente de pièce",
    vocabulaire.STATUT_NON_CONFORME: "Non conforme",
}
MOT_PAS_ENCORE_EXAMINE = "Pas encore examiné"
SIGNES_DES_VERDICTS: dict[str, tuple[str, str]] = {
    vocabulaire.STATUT_VALIDE: ("✅", "sg-valide"),
    vocabulaire.STATUT_EN_ATTENTE_DE_PIECE: ("📎", "sg-attente"),
    vocabulaire.STATUT_NON_CONFORME: ("❌", "sg-non-conforme"),
}

MARQUES: dict[str, tuple[str, str, str]] = {
    "manque": ("●", "cc-manque", "Une pièce manque"),
    "declenche": ("⚑", "cc-declenche", "Déclenché"),
    "vide": ("◌", "cc-vide", MOT_PAS_ENCORE_EXAMINE),
    "non_compare": ("⊘", "cc-non-compare", "Non comparé"),
    "alerte": ("!", "cc-alerte", "Anomalie"),
    "incertain": ("?", "cc-incertain", "Contrôle impossible"),
}

ETAT_PROPOSE = "propose"
ETAT_VALIDE = "valide"
ETAT_MODIFIE = "modifie"


def _jour_et_heure(ecrit_a: str) -> tuple[str, str]:
    jour, _, reste = (ecrit_a or "").partition("T")
    if len(jour) != 10 or jour[4] != "-" or jour[7] != "-":
        return "", ""
    return f"{jour[8:10]}/{jour[5:7]}/{jour[0:4]}", reste[:5] if len(reste) >= 5 and reste[2] == ":" else ""


def qui(auteur: str) -> str:
    return AUTEURS_DITS.get(auteur or AUTEUR_PAR_DEFAUT, auteur or AUTEURS_DITS[AUTEUR_PAR_DEFAUT])


def signature(glyphe: str, auteur: str, ecrit_a: str, *, verbe: str) -> dict[str, str]:
    jour, heure = _jour_et_heure(ecrit_a)
    court = f"{jour[:5]} {heure}".strip() if jour else ""
    quand = f" le {jour}" + (f" à {heure}" if heure else "") if jour else ""
    return {"glyphe": glyphe, "court": court, "phrase": f"{verbe} par {qui(auteur)}{quand}", "qui": qui(auteur), "jour": jour}


def marque(genre: str, phrase: str = "") -> dict[str, str]:
    if genre not in MARQUES:
        raise ValueError(f"Marque {genre!r} inconnue. Marques déclarées : {', '.join(MARQUES)}.")
    signe, classe, lecteur = MARQUES[genre]
    return {"genre": genre, "signe": signe, "classe": classe, "lecteur": lecteur, "phrase": phrase or lecteur}


MOT_CONCLUSION_RETIREE = "Conclusion retirée"


def _d_avant_les_statuts(
    instance: Any, niveau: str, sujet_id: str, controle: str, lues: list[dict[str, str]] | None = None
) -> list[dict[str, str]]:
    if niveau != vocabulaire.NIVEAU_ACTE or controle:
        return []
    sortie = []
    for ligne in verdicts.conclusions_sans_statut(instance, niveau, sujet_id) if lues is None else lues:
        if not (ligne.get("verdict") or ligne.get("texte")):
            continue
        jour, _ = _jour_et_heure(ligne.get("constate_le", ""))
        auteur = ligne.get("auteur", "")
        dit = (f" par {qui(auteur)}" if auteur else "") + (f" le {jour}" if jour else "")
        code = ligne.get("verdict", "")
        sortie.append({"mot": CONCLUSIONS.get(code, code), "signe": "", "phrase": f"Conclu{dit}" if dit else "",
                       "texte": ligne.get("texte", "")})
    return sortie


def _avant(
    instance: Any, niveau: str, sujet_id: str, controle: str, lues: list[dict[str, str]] | None = None
) -> list[dict[str, str]]:
    sortie = []
    for ligne in verdicts.historique(instance, niveau, sujet_id, controle)[1:]:
        statut = ligne["statut"]
        sortie.append({
            "mot": MOTS_DES_VERDICTS.get(statut, MOT_CONCLUSION_RETIREE), "signe": SIGNES_DES_VERDICTS.get(statut, ("", ""))[0],
            "phrase": signature("✓", ligne.get("auteur", ""), ligne.get("ecrit_a", ""), verbe="Conclu")["phrase"],
            "texte": ligne.get("texte", ""),
        })
    return sortie + _d_avant_les_statuts(instance, niveau, sujet_id, controle, lues)


def marge_de_conclusion(
    instance: Any, niveau: str, sujet_id: str, controle: str = "", *, empreinte: str = "",
    lignes_d_avant: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    verdict = verdicts.en_vigueur(instance, niveau, sujet_id, controle)
    choix = [{"statut": s, "mot": MOTS_DES_VERDICTS[s], "signe": SIGNES_DES_VERDICTS.get(s, ("", ""))[0]}
             for s in vocabulaire.STATUTS_VERDICT if s in MOTS_DES_VERDICTS]
    if verdict is None:
        anciennes = [] if verdicts.historique(instance, niveau, sujet_id, controle) else _d_avant_les_statuts(
            instance, niveau, sujet_id, controle, lignes_d_avant)
        if anciennes and anciennes[0]["mot"]:
            return {"statut": "", "mot": anciennes[0]["mot"], "d_avant": True, "marque": None, "signature": None,
                    "phrase": anciennes[0]["phrase"], "a_revoir": False, "texte": anciennes[0]["texte"], "choix": choix, "avant": anciennes}
        return {"statut": "", "mot": MOT_PAS_ENCORE_EXAMINE, "marque": marque("vide"), "signature": None,
                "a_revoir": False, "texte": "", "choix": choix,
                "avant": _avant(instance, niveau, sujet_id, controle, lignes_d_avant)}
    return {
        "statut": verdict["statut"],
        "mot": MOTS_DES_VERDICTS.get(verdict["statut"], MOT_PAS_ENCORE_EXAMINE),
        "signe": SIGNES_DES_VERDICTS.get(verdict["statut"], ("", ""))[0],
        "classe": SIGNES_DES_VERDICTS.get(verdict["statut"], ("", ""))[1],
        "marque": None,
        "signature": signature("✓", verdict.get("auteur", ""), verdict.get("ecrit_a", ""), verbe="Conclu"),
        "a_revoir": verdicts.est_a_revoir(verdict, empreinte),
        "texte": verdict.get("texte", ""),
        "choix": choix,
        "avant": _avant(instance, niveau, sujet_id, controle, lignes_d_avant),
    }


def _lignes_lues(instance: Any, niveau: str, sujet_id: str, controle: str) -> list[dict[str, Any]]:
    sortie = []
    for ligne in notes.historique(instance, niveau, sujet_id, controle):
        if ligne["par"] != vocabulaire.PAR_PERSONNE:
            continue
        retiree = ligne["etat"] == vocabulaire.ETAT_NOTE_RETIREE
        sortie.append({"texte": ligne["texte"], "retiree": retiree, "signature": signature(
            "✎", ligne["auteur"], ligne["ecrit_a"], verbe="Retirée" if retiree else "Écrite")})
    return sortie


def cellule(
    instance: Any,
    niveau: str,
    sujet_id: str,
    controle: str,
    texte_machine: str,
    *,
    version_regle: str = "",
    marques: tuple[dict[str, str], ...] = (),
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "niveau": niveau, "sujet_id": sujet_id, "controle": controle, "marques": list(marques),
        "rattachable": bool(sujet_id), "texte_machine": texte_machine, "version_regle": version_regle,
        "machine_a_change": False, "a_revoir": "", "signature": None, "lignes": [],
    }
    if not sujet_id:
        return {**base, "etat": ETAT_PROPOSE, "texte": texte_machine, "origine": "machine"}
    base["lignes"] = _lignes_lues(instance, niveau, sujet_id, controle)
    note = notes.note_en_vigueur(instance, niveau, sujet_id, controle, texte_machine_actuel=texte_machine)
    if note and note["par"] == vocabulaire.PAR_PERSONNE:
        return {**base, "etat": ETAT_MODIFIE, "texte": note["texte"], "origine": "personne",
                "texte_machine": note["texte_machine"] or texte_machine, "machine_a_change": note["machine_a_change"],
                "signature": signature("✎", note["auteur"], note["ecrit_a"], verbe="Modifié")}
    verdict = verdicts.en_vigueur(instance, niveau, sujet_id, controle)
    if verdict and verdict["statut"] == vocabulaire.STATUT_VALIDE:
        vue = verdict.get("empreinte") or ""
        if vue and vue != verdicts.empreinte_du_texte(texte_machine):
            avant = signature("✓", verdict["auteur"], verdict["ecrit_a"], verbe="Validé")
            return {**base, "etat": ETAT_PROPOSE, "texte": texte_machine, "origine": "machine",
                    "a_revoir": f"À revoir : le texte de CoproScope a changé depuis la validation ({avant['phrase']})"}
        return {**base, "etat": ETAT_VALIDE, "texte": texte_machine, "origine": "machine",
                "signature": signature("✓", verdict["auteur"], verdict["ecrit_a"], verbe="Validé")}
    return {**base, "etat": ETAT_PROPOSE, "texte": texte_machine, "origine": "machine"}


def valider(instance: Any, niveau: str, sujet_id: str, controle: str, texte_machine: str, **suite: Any) -> dict[str, Any]:
    verdicts.ecrire_verdict(
        instance, niveau, sujet_id, vocabulaire.STATUT_VALIDE, controle=controle,
        empreinte=verdicts.empreinte_du_texte(texte_machine), controle_version=str(suite.get("version_regle") or ""),
    )
    return cellule(instance, niveau, sujet_id, controle, texte_machine, **suite)


def modifier(
    instance: Any, niveau: str, sujet_id: str, controle: str, texte_machine: str, texte: str, **suite: Any
) -> dict[str, Any]:
    notes.ecrire_note(instance, niveau, sujet_id, texte, controle=controle, texte_machine=texte_machine,
                      version_regle=suite.get("version_regle", ""))
    return cellule(instance, niveau, sujet_id, controle, texte_machine, **suite)


def annuler(instance: Any, niveau: str, sujet_id: str, controle: str, texte_machine: str, **suite: Any) -> dict[str, Any]:
    etat = cellule(instance, niveau, sujet_id, controle, texte_machine)["etat"]
    if etat == ETAT_MODIFIE:
        notes.retirer_la_note(instance, niveau, sujet_id, controle=controle)
    elif etat == ETAT_VALIDE:
        verdicts.ecrire_verdict(instance, niveau, sujet_id, vocabulaire.STATUT_RETIRE, controle=controle)
    return cellule(instance, niveau, sujet_id, controle, texte_machine, **suite)


def conclure(
    instance: Any, niveau: str, sujet_id: str, statut: str, *, texte: str = "", empreinte: str = "", exercice: str = ""
) -> dict[str, Any]:
    verdicts.ecrire_verdict(instance, niveau, sujet_id, statut, texte=texte, empreinte=empreinte, exercice=exercice)
    return marge_de_conclusion(instance, niveau, sujet_id, empreinte=empreinte)
