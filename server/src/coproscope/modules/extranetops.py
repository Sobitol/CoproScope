from __future__ import annotations

import base64
import binascii
import hmac
from typing import Any, Sequence

from . import _extranet_conformite as conformite_mod
from . import _extranet_depenses as depenses
from . import _extranet_echange as echange
from . import _extranet_journal as journal
from . import _extranet_releve as releve
from . import _extranet_store as store
from ._extranet_adaptateur import PROFILS, ProfilEditeur, lire_index
from . import _extranet_referentiel as referentiel_mod
from ._extranet_schema import ORIGINE_EXTRAIT

__all__ = [
    "SelInterdit",
    "profils",
    "referentiel",
    "conformite",
    "depenses_sans_justificatif",
    "enregistrer_releve",
    "exporter_passage",
    "recouper",
    "enregistrer_index",
    "comparer_passages",
    "dernier_ecart",
    "etat",
]


def profils() -> dict[str, ProfilEditeur]:
    return dict(PROFILS)


def enregistrer_index(
    instance: Any,
    html: str,
    passage_id: str,
    *,
    profil: str = "standard",
    espace: str = "",
    debut: str = "",
    fin: str = "",
    rubriques_visitees: Sequence[str] | None = None,
    remplacer: bool = False,
) -> dict[str, int]:
    if profil not in PROFILS:
        raise ValueError(
            f"Profil d'editeur inconnu: {profil!r}. Connus: {sorted(PROFILS)}. "
            "Un editeur s'ajoute par un profil, pas par une exception dans le code."
        )
    lu = lire_index(
        html, PROFILS[profil], passage_id, rubriques_visitees=rubriques_visitees
    )
    entete = {
        "passage_id": passage_id,
        "editeur": profil,
        "espace": espace,
        "debut": debut,
        "fin": fin,
        "profil": profil,
        "doc_id": "",
        "origine": ORIGINE_EXTRAIT,
    }
    return store.ecrire_passage(
        instance, entete, lu["rubriques"], lu["pieces"], remplacer=remplacer
    )


def enregistrer_releve(
    instance: Any,
    charge: Any,
    passage_id: str,
    *,
    profil: str = "standard",
    remplacer: bool = False,
) -> dict[str, int]:
    if profil not in PROFILS:
        raise ValueError(f"Profil d'editeur inconnu: {profil!r}.")
    converti = releve.convertir(charge, PROFILS[profil], passage_id)
    return store.ecrire_passage(
        instance,
        converti["passage"],
        converti["rubriques"],
        converti["pieces"],
        remplacer=remplacer,
    )


class SelInterdit(ValueError):
    pass


def _refuser_sel_d_instance(instance: Any, sel: str) -> None:
    if not sel:
        return
    try:
        from . import biffageops
    except Exception:
        return
    try:
        alias = biffageops.load_corpus_salt(instance, create=False)
    except FileNotFoundError:
        return
    except Exception:
        return
    nu = sel.strip()
    candidats = [sel.encode("utf-8"), nu.encode("utf-8")]
    for forme in (nu, nu.replace(" ", "").replace("\n", "")):
        try:
            candidats.append(base64.b64decode(forme, validate=True))
        except (ValueError, binascii.Error):
            pass
        try:
            candidats.append(bytes.fromhex(forme))
        except ValueError:
            pass
    for candidat in candidats:
        if len(candidat) == len(alias) and hmac.compare_digest(candidat, alias):
            raise SelInterdit(
                "Ce secret est celui des alias de cette instance. Il ne peut pas "
                "servir a l'echange entre voisins: il est propre a votre coffre, "
                "et son role est justement que deux coffres ne produisent jamais "
                "la meme valeur pour la meme personne. Le secret d'echange est "
                "l'inverse: il se partage entre voisins pour que vos empreintes "
                "coincident. Choisissez-en un autre, decide par le conseil "
                "syndical."
            )
    if nu.lower() == biffageops.corpus_salt_fingerprint(alias).lower():
        raise SelInterdit(
            "Ce secret est l'empreinte du sel d'alias de cette instance, publiee "
            "dans les rapports de pseudonymisation. Un secret d'echange ne doit "
            "figurer dans aucun fichier."
        )

def exporter_passage(
    instance: Any, passage_id: str, *, sel: str, observateur: str
) -> dict[str, Any]:
    _refuser_sel_d_instance(instance, sel)
    lu = store.lire_passage(instance, passage_id)
    return echange.exporter(
        lu["passage"], lu["rubriques"], lu["pieces"], sel=sel, observateur=observateur
    )


def referentiel() -> tuple[Any, ...]:
    return referentiel_mod.LISTE_MINIMALE


def conformite(
    instance: Any,
    passage_id: str,
    *,
    rattachements: Any = None,
    attendus: Any = None,
    sans_objet: Any = (),
) -> dict[str, Any]:
    lu = store.lire_passage(instance, passage_id)
    etats = conformite_mod.etat_par_obligation(
        {"rubriques": lu["rubriques"]},
        rattachements=rattachements,
        attendus=attendus,
        sans_objet=sans_objet,
    )
    return {
        "passage": lu["passage"],
        "etats": etats,
        "manques": conformite_mod.manques(etats),
        "resume": conformite_mod.resume(etats),
    }

def depenses_sans_justificatif(html: str) -> dict[str, Any]:
    lu = depenses.lire_depenses(html, PROFILS["standard"], "P0")
    liens = lu.get("liens", [])
    sans = depenses.lignes_sans_facture(liens)
    return {
        "lignes_lues": len(liens),
        "sans_justificatif": len(sans),
        "cles_de_charges": sorted(
            {l.get("cle_charge", "") for l in sans if l.get("cle_charge")}
        ),
        "lignes": sans,
    }

def recouper(mien: dict[str, Any], sien: dict[str, Any]) -> dict[str, Any]:
    return echange.recouper(mien, sien)


def comparer_passages(instance: Any, avant: str, apres: str) -> dict[str, Any]:
    resultat = journal.comparer(
        store.lire_passage(instance, avant), store.lire_passage(instance, apres)
    )
    resultat["constats"] = journal.trier(resultat["constats"])
    return resultat


def dernier_ecart(instance: Any) -> dict[str, Any]:
    avant, apres = store.deux_derniers(instance)
    if not apres:
        return {"aucun_passage": True, "constats": [], "comptes": {}}
    if not avant:
        return {
            "reference_seule": True,
            "passage_apres": apres,
            "constats": [],
            "comptes": {},
        }
    return comparer_passages(instance, avant, apres)


def etat(instance: Any) -> dict[str, Any]:
    try:
        passages = store.lister_passages(instance)
    except store.GouvernanceStoreIndisponible:
        return {
            "disponible": False,
            "motif": "Le coffre local n'est pas declare pour cette instance.",
            "passages": [],
        }
    return {
        "disponible": True,
        "motif": "",
        "passages": passages,
        "nb_passages": len(passages),
    }
