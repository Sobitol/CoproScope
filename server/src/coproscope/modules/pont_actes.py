from __future__ import annotations

from collections import Counter
from typing import Any

from . import _actes_store as store
from ._actes_schema import (
    MARQUE_SANS_DATE,
    TABLE_ACTES,
    TABLE_ATTRIBUTS,
    TABLE_LIENS,
)
from ._actes_vocabulaire import RELATIONS_DU_PONT
from ._pont_actes_cles import (
    Groupe,
    equivalent,
    rattacher_les_references_de_devis,
    refuser_les_actes_disputes,
    refuser_les_lignes_disputees,
)
from ._pont_actes_lignes import (
    collisions,
    ligne_acte,
    lignes_attributs,
)
from ._pont_actes_liens import liens_du_devis, liens_seuil, normes_seuil
from ._pont_actes_source import (
    candidats_devis,
    candidats_resolutions,
    registre_documents,
)
from ._resolutions_assemblees import assemblees_sans_date_lue, copies_concurrentes
from ._resolutions_recouvrement import conservation_du_total
from ._resolutions_registre import seuils_en_vigueur
from ..vault import gouvernance_store
from ..vault.gouvernance_store import GouvernanceStoreIndisponible

__all__ = ["build_actes", "verser"]


def _compter(valeurs: Any) -> dict[str, int]:
    return dict(sorted(Counter(valeurs).items()))


def _assemblees(actes: list[dict[str, str]]) -> dict[str, dict[str, int]]:
    groupes: dict[str, dict[str, set[str]]] = {}
    for acte in actes:
        ag_id = acte["ag_id"] or "sans_assemblee"
        groupe = groupes.setdefault(ag_id, {"actes": set(), "documents": set()})
        groupe["actes"].add(acte["acte_id"])
        if acte["doc_id"]:
            groupe["documents"].add(acte["doc_id"])
    return {
        ag_id: {"actes": len(g["actes"]), "documents": len(g["documents"])}
        for ag_id, g in sorted(groupes.items())
    }


def verser(instance: Any) -> dict[str, Any]:
    _, ambigus = registre_documents(instance)
    candidats = candidats_resolutions(instance) + candidats_devis(instance)
    groupes: list[Groupe] = []
    for candidat in candidats:
        acte = ligne_acte(candidat)
        groupes.append(
            Groupe(
                candidat,
                acte,
                lignes_attributs(candidat, acte),
                liens_du_devis(candidat, acte) if candidat.source == "DEVIS_CITE" else [],
            )
        )
    doc_ids = sorted({g.acte["doc_id"] for g in groupes if g.acte["doc_id"]})
    references, references_nommees, touches = rattacher_les_references_de_devis(
        instance, relus=doc_ids,
        produits={equivalent(TABLE_ACTES, g.acte) for g in groupes}
        | {equivalent(TABLE_LIENS, l) for g in groupes for l in g.liens},
        relus_ailleurs={
            c["doc_id"]
            for c in gouvernance_store.lire(instance, table="convocations", ordre="convocation_id")
            if c.get("doc_id")
        },
    )
    doc_ids = sorted(set(doc_ids) | {d for d in touches if d})
    if not candidats:
        if doc_ids:
            store.ecrire(instance, TABLE_ACTES, [], doc_ids)
            store.ecrire(instance, TABLE_ATTRIBUTS, [], doc_ids)
            store.ecrire(instance, TABLE_LIENS, [], doc_ids, relations=RELATIONS_DU_PONT)
        return {
            "registre_vide": True,
            "actes": 0,
            "attributs": 0,
            "liens": 0,
            "references_de_devis": references,
            "references_humaines_non_rattachees": references_nommees,
            "motifs_alerte": _motifs_des_cles([], references, references_nommees),
        }
    gardes, refus = refuser_les_actes_disputes(groupes)
    candidats = [g.candidat for g in gardes]
    actes = [g.acte for g in gardes]
    attributs = [a for g in gardes for a in g.attributs]
    liens = [l for g in gardes for l in g.liens]

    lignes_resolutions = gouvernance_store.lire(instance)
    dates = sorted({a["date_effet"] for a in actes if a["date_effet"]})
    etats_par_date = {
        date: seuils_en_vigueur(lignes_resolutions, date) for date in dates
    }
    liens.extend(
        liens_seuil(actes, etats_par_date, normes_seuil(candidats, actes))
    )
    attributs, refus_attributs = refuser_les_lignes_disputees(TABLE_ATTRIBUTS, attributs)
    liens, refus_liens = refuser_les_lignes_disputees(TABLE_LIENS, liens)
    refus += refus_attributs + refus_liens

    try:
        store.ecrire(instance, TABLE_ACTES, actes, doc_ids)
        store.ecrire(instance, TABLE_ATTRIBUTS, attributs, doc_ids)
        store.ecrire(instance, TABLE_LIENS, liens, doc_ids, relations=RELATIONS_DU_PONT)
    except GouvernanceStoreIndisponible as exc:
        return {"coffre_non_declare": str(exc), "actes": 0}

    doublons = collisions(actes)
    concurrents = copies_concurrentes(actes)
    conservation = conservation_du_total(actes)
    return {
        "actes": len(actes),
        "assemblees": _assemblees(actes),
        "assemblees_sans_date_lue": assemblees_sans_date_lue(actes),
        "actes_en_concurrence": len(concurrents),
        "actes_partages": conservation["actes_partages"],
        "assemblees_entierement_partagees":
            conservation["assemblees_entierement_partagees"],
        "recouvrements": conservation["recouvrements"],
        "motifs_alerte": _motifs_actes(
            assemblees_sans_date_lue(actes), concurrents, ambigus, conservation)
        + _motifs_des_cles(refus, references, references_nommees),
        "refus_par_cle": refus,
        "references_de_devis": references,
        "references_humaines_non_rattachees": references_nommees,
        "doc_ids_ambigus": ambigus,
        "actes_distincts": len({a["acte_id"] for a in actes}),
        "attributs": len(attributs),
        "liens": len(liens),
        "par_etat": _compter(a["etat"] for a in actes),
        "par_exercice": _compter(a["exercice"] or "sans_exercice" for a in actes),
        "par_portee": _compter(a["portee"] for a in actes),
        "par_resultat": _compter(a["resultat"] for a in actes),
        "liens_par_relation": _compter(l["relation"] for l in liens),
        "attributs_par_nom": _compter(a["nom"] for a in attributs),
        "actes_sans_date": sum(1 for a in actes if MARQUE_SANS_DATE in a["acte_id"]),
        "collisions": {cle: docs for cle, docs in sorted(doublons.items())},
        "documents": len(doc_ids),
    }


def _motifs_actes(sans_date, concurrents, ambigus, conservation=None) -> list[str]:
    motifs: list[str] = []
    if sans_date:
        motifs.append(
            f"{len(sans_date)} assemblees identifiees par un document faute de date lue: "
            "rien ne les distingue d'une autre assemblee portant les memes rangs"
        )
    if concurrents:
        motifs.append(
            f"{len(concurrents)} actes partagent leur rang avec un autre acte"
        )
    if ambigus:
        motifs.append(f"{len(ambigus)} documents portent un identifiant ambigu")
    if conservation and conservation.get("actes_partages"):
        incluses = conservation.get("assemblees_entierement_partagees") or []
        motif = (
            f'{conservation["actes_partages"]} actes sur {conservation["actes"]} '
            "portent un objet qui existe aussi sous une autre assemblee: "
            "un total obtenu par sommation les compte plusieurs fois"
        )
        if incluses:
            motif += (
                f", et {len(incluses)} assemblees n'apportent aucun objet "
                "qui leur soit propre"
            )
        motifs.append(motif)
    return motifs


def _motifs_des_cles(refus, references, nommees) -> list[str]:
    motifs: list[str] = []
    actes = [r for r in refus if r["table"] == TABLE_ACTES]
    if actes:
        motifs.append(
            f"{len(actes)} cles d'acte revendiquees par plusieurs documents: aucun des "
            "actes en cause n'est verse, l'assemblee n'etant identifiee que par sa date"
        )
    if len(refus) > len(actes):
        motifs.append(
            f"{len(refus) - len(actes)} cles d'attribut ou de lien revendiquees deux "
            "fois: ces lignes ne sont pas versees"
        )
    tables = list((references or {}).values())
    relues = sum(t.get("dont_apres_relecture", 0) for t in tables)
    if relues:
        motifs.append(
            f"{relues} lignes derivees visaient un devis que la relecture de leur document "
            "ne donne plus: jetees apres relecture"
        )
    perdues = sum(t.get("dont_sans_relecture", 0) for t in tables)
    if perdues:
        motifs.append(
            f"{perdues} lignes derivees visaient un devis cite que le registre ne porte "
            "plus: jetees sans relecture de leur document"
        )
    if nommees:
        motifs.append(
            f"{len(nommees)} lignes humaines visent un devis cite que le registre ne "
            "porte plus: gardees telles quelles, a rattacher"
        )
    return motifs


def build_actes(instance: Any, run: Any = None) -> dict[str, Any]:
    resume = verser(instance)
    if run is not None:
        niveau = "OK"
        if (
            resume.get("collisions")
            or resume.get("coffre_non_declare")
            or resume.get("doc_ids_ambigus")
            or resume.get("assemblees_sans_date_lue")
            or resume.get("refus_par_cle")
            or resume.get("references_humaines_non_rattachees")
            or any(
                t.get("dont_sans_relecture") or t.get("dont_apres_relecture")
                for t in (resume.get("references_de_devis") or {}).values()
            )
        ):
            niveau = "WARN"
        run.log_run(niveau, f"pont actes: {resume}")
    return resume
