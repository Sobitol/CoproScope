# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import Any

from . import declaration as d
from . import lecture as lec
from . import magasin as m
from . import vocabulaire as v
from .. import corbeille_des_pieces as corbeille
from .. import corbeille_lecture


def _place(instance: Any, dossier: str, attendue: str) -> lec.Place:
    lecture = lec.lire(instance)
    for dos in lecture.dossiers:
        if dos.ancre == dossier:
            for place in dos.places:
                if place.attendue.cle == attendue:
                    return place
            raise m.ChoixRefuse("Cette pièce attendue n'est pas celle de ce dossier.")
    raise m.ChoixRefuse("Ce dossier n'existe pas.")


def _autres(place: lec.Place, doc_id: str) -> list[str]:
    ids = [p.doc_id for p in place.presentes if p.doc_id != doc_id]
    if place.gardee is not None and place.gardee.doc_id != doc_id:
        ids.insert(0, place.gardee.doc_id)
    return ids


def retenir(instance: Any, dossier: str, attendue: str, doc_id: str, *, raison: str = "", auteur: str = "") -> list[dict[str, str]]:
    place = _place(instance, dossier, attendue)
    connues = {p.doc_id for p in place.presentes} | {p.doc_id for p, _ in place.ecartees}
    if doc_id not in connues:
        raise m.ChoixRefuse("Cette pièce ne se présente pas à cette place : « Changer… » la garde.")
    suggeree = place.suggestion.raison if place.suggestion and place.suggestion.doc_id == doc_id else ""
    ecartee = (raison or "").strip() or v.RAISON_ECARTEE_PAR_DEFAUT
    etapes = [m.Etape(v.GESTE_GARDE, doc_id, raison_suggeree=suggeree)]
    etapes += [m.Etape(v.GESTE_ECARTE, autre, raison=ecartee) for autre in _autres(place, doc_id)]
    return m.ecrire_les_etapes(instance, dossier, attendue, etapes, auteur=auteur)


def confirmer(instance: Any, dossier: str, attendue: str, *, auteur: str = "") -> list[dict[str, str]]:
    place = _place(instance, dossier, attendue)
    if place.etat != lec.A_VERIFIER or len(place.presentes) != 1:
        raise m.ChoixRefuse("Cette pièce attendue n'a pas une seule pièce à vérifier.")
    return retenir(instance, dossier, attendue, place.presentes[0].doc_id, auteur=auteur)


def changer(instance: Any, dossier: str, attendue: str, doc_id: str, *, auteur: str = "") -> list[dict[str, str]]:
    doc_id = (doc_id or "").strip()
    place = _place(instance, dossier, attendue)
    if place.gardee is not None and place.gardee.doc_id == doc_id:
        raise m.ChoixRefuse("Cette pièce est déjà la pièce gardée.")
    if doc_id in corbeille_lecture.pieces_a_la_corbeille(instance):
        raise m.ChoixRefuse("Cette pièce est à la corbeille : elle ne se garde pas.")
    if d.nature_filtrable(place.attendue):
        trouvee = lec.piece_du_registre(instance, doc_id)
        if trouvee is None or trouvee.type_registre != d.nature_de_piece(place.attendue.nature).type_registre:
            raise m.ChoixRefuse("Cette pièce n'est pas de la nature attendue à cette place.")
    etapes = [m.Etape(v.GESTE_GARDE, doc_id)]
    etapes += [m.Etape(v.GESTE_ECARTE, autre, raison=v.RAISON_REMPLACEE) for autre in _autres(place, doc_id)]
    return m.ecrire_les_etapes(instance, dossier, attendue, etapes, auteur=auteur, remettre=doc_id)


def defaire(instance: Any, dossier: str, attendue: str, *, auteur: str = "", retirer_a_nouveau: str = "",
            si_dernier: tuple[str, str] | None = None) -> list[dict[str, str]]:
    _place(instance, dossier, attendue)
    return m.defaire_le_geste(instance, dossier, attendue, auteur=auteur, retirer_a_nouveau=retirer_a_nouveau, si_dernier=si_dernier)


def remettre(instance: Any, dossier: str, attendue: str, doc_id: str, *, auteur: str = "",
             si_dernier: tuple[str, str] | None = None) -> dict[str, str]:
    _place(instance, dossier, attendue)
    return m.remettre_dans_le_dossier(instance, doc_id, dossier, auteur=auteur, attendue=attendue, si_dernier=si_dernier)


def retirer(instance: Any, dossier: str, attendue: str, doc_id: str, *, auteur: str = "") -> dict[str, str]:
    place = _place(instance, dossier, attendue)
    tenues = {p.doc_id for p in place.presentes} | {p.doc_id for p, _ in place.ecartees} | ({place.gardee.doc_id} if place.gardee else set())
    if doc_id not in tenues:
        raise m.ChoixRefuse("Cette pièce n'est pas à cette place : rien à retirer.")
    nature = d.nature_de_piece(place.attendue.nature) if place.attendue.nature else None
    raison = f"ce n'est pas {'une' if nature.feminin else 'un'} {nature.libelle}" if nature else f"ce n'est pas « {place.attendue.libelle} »"
    return m.retirer_du_dossier(instance, doc_id, dossier, raison=raison, auteur=auteur)


def mettre_a_la_corbeille(instance: Any, doc_id: str, *, auteur: str = "") -> dict[str, str]:
    m._exiger_document(instance, (doc_id or "").strip())
    try:
        return corbeille.mettre_a_la_corbeille(instance, doc_id, auteur=auteur)
    except corbeille.CorbeilleRefusee as refus:
        raise m.ChoixRefuse(str(refus)) from refus
