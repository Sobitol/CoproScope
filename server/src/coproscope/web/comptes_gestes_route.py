# -*- coding: utf-8 -*-

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from ..modules import _actes_vocabulaire as vocabulaire
from ..modules import _controle_liens as liens
from ..modules import _operations as operations
from ._chemin_local import chemin_local
from ._controle_gouvernance_acces_piece import acces_aux_pieces
from ._controle_gouvernance_vocabulaire import euros
from .comptes_controle_structure import MOTS_DES_NATURES, MOTS_DES_SENS
from .comptes_montant_lu import MOTIF as MOTIF_DU_MONTANT_LU
from .comptes_montant_lu import montant_lu_sur_la_facture

GESTES = ("ajouter", "corriger", "detacher", "deplacer")
MOTIF_DU_DEPLACEMENT = "déplacée vers une autre opération"
_IDENTIFIANT = re.compile(r"[A-Za-z0-9_.:\-]{1,120}")
_MONTANT = re.compile(r"\d{1,12}([.,]\d{1,2})?")


class GesteRefuse(ValueError):
    pass


def centimes_de(texte: str) -> str:
    brut = re.sub(r"[\s  ]|€", "", texte or "")
    if not brut:
        return ""
    if not _MONTANT.fullmatch(brut):
        raise GesteRefuse("Le montant s'écrit en euros, avec une virgule pour les centimes (par exemple 1 234,56).")
    try:
        return str(int((Decimal(brut.replace(",", ".")) * 100).to_integral_value()))
    except InvalidOperation:
        raise GesteRefuse("Le montant n'a pas pu être lu.") from None


def _lu(form: Any, cle: str, valeurs: tuple[str, ...] | None = None, *, mot: str) -> str:
    valeur = str(form.get(cle) or "").strip()
    if not valeur or (valeurs is not None and valeur not in valeurs) or (valeurs is None and not _IDENTIFIANT.fullmatch(valeur)):
        raise GesteRefuse(f"{mot} : à préciser.")
    return valeur


def _dire(lien: dict[str, str]) -> str:
    morceaux = [MOTS_DES_NATURES.get(lien.get("nature_preuve", ""), ""), MOTS_DES_SENS.get(lien.get("sens", ""), "")]
    cents = lien.get("montant_centimes", "")
    if cents.lstrip("-").isdigit():
        morceaux.append(euros(int(cents) / 100))
    return ", ".join(m for m in morceaux if m) or "sans précision"


def _deplacer(instance: Any, form: Any, source: tuple[str, str], cible: tuple[str, str], actuel: dict[str, str] | None) -> str:
    vers = _lu(form, "vers", mot="L'opération où la pièce va")
    if vers == cible[1]:
        raise GesteRefuse("La pièce est déjà sur cette opération : rien à déplacer.")
    if not any(o["operation_id"] == vers for o in operations.operations(instance)):
        raise GesteRefuse("L'opération où la pièce va n'existe pas dans le dossier : rien n'a été déplacé.")
    if actuel is None:
        raise GesteRefuse("Cette pièce n'est plus rattachée à cette opération : rien à déplacer.")
    nouvelle_cible = (vocabulaire.KIND_OPERATION, vers)
    if liens.lien_en_vigueur(instance, vocabulaire.REL_RATTACHE, source, nouvelle_cible) is not None:
        raise GesteRefuse("Cette pièce est déjà rattachée à l'opération où elle devait aller : rien n'a été déplacé.")
    ligne = liens.poser(instance, vocabulaire.REL_RATTACHE, source, nouvelle_cible, provenance=vocabulaire.PROV_POSE,
                        sens=actuel.get("sens", ""), nature_preuve=actuel.get("nature_preuve", ""),
                        montant_centimes=actuel.get("montant_centimes", ""), motif=MOTIF_DU_DEPLACEMENT)
    liens.defaire(instance, vocabulaire.REL_RATTACHE, source, cible, motif=MOTIF_DU_DEPLACEMENT)
    return ligne["lien_id"]


def appliquer(instance: Any, form: Any) -> str:
    geste = str(form.get("geste") or "")
    if geste not in GESTES:
        raise GesteRefuse(f"Geste {geste!r} inconnu. Gestes : {', '.join(GESTES)}.")
    operation_id = _lu(form, "operation_id", mot="L'opération")
    if not any(o["operation_id"] == operation_id for o in operations.operations(instance)):
        raise GesteRefuse("Cette opération n'existe pas dans le dossier : rien n'a été écrit.")
    doc = _lu(form, "doc", mot="La pièce")
    if doc not in acces_aux_pieces(instance):
        raise GesteRefuse("Cette pièce n'est pas au registre documentaire : rien n'a été rattaché.")
    source, cible = (vocabulaire.KIND_DOCUMENT, doc), (vocabulaire.KIND_OPERATION, operation_id)
    actuel = liens.lien_en_vigueur(instance, vocabulaire.REL_RATTACHE, source, cible)
    if geste == "detacher":
        return liens.defaire(instance, vocabulaire.REL_RATTACHE, source, cible, motif=str(form.get("motif") or ""))["lien_id"]
    if geste == "deplacer":
        return _deplacer(instance, form, source, cible, actuel)
    sens = _lu(form, "sens", vocabulaire.SENS, mot="Le sens (dépense ou recette)")
    nature = _lu(form, "nature", vocabulaire.NATURES_DE_PREUVE, mot="La nature de la pièce")
    if geste == "corriger" and actuel is None:
        raise GesteRefuse("Cette pièce n'est plus rattachée à cette opération : rien à corriger.")
    if geste == "ajouter" and actuel is not None:
        raise GesteRefuse(f"Cette pièce est déjà rattachée à cette opération ({_dire(actuel)}) : rien n'a été changé. "
                          "Pour la mettre sur une autre opération, utilisez « Corriger un rattachement ».")
    montant, motif = centimes_de(str(form.get("montant") or "")), str(form.get("motif") or "")
    if not montant and actuel is not None:
        montant = actuel.get("montant_centimes", "")
    if not montant and nature == vocabulaire.PREUVE_FACTURE:
        lu = montant_lu_sur_la_facture(instance, doc)
        if lu is not None:
            montant, motif = str(lu), (motif + " · " if motif else "") + MOTIF_DU_MONTANT_LU
    ligne = liens.poser(instance, vocabulaire.REL_RATTACHE, source, cible, provenance=vocabulaire.PROV_POSE, sens=sens,
                        nature_preuve=nature, montant_centimes=montant, motif=motif)
    return ligne["lien_id"]


def register_comptes_gestes_routes(app: Any, instance: Any, require_token: Any) -> None:
    @app.post("/comptes/preuve")
    async def geste_de_preuve(request: Request):
        require_token(request)
        form = await request.form()
        retour = chemin_local(form.get("retour"), "/comptes")
        params: dict[str, str] = {}
        try:
            appliquer(instance, form)
        except (GesteRefuse, liens.LienRefuse) as refus:
            params["cellule_refus"] = str(refus)
        else:
            params["cellule_ecrite"] = str(form.get("operation_id") or "")
        return RedirectResponse(retour + ("&" if "?" in retour else "?") + urlencode(params), status_code=303)
