from __future__ import annotations

from typing import Any, Callable, Mapping

from ..core.common import now_iso
from ..core.privacy import load_privacy_rules
from ..modules import docuscope
from ..modules._regles_de_sensibilite import regles_de_l_instance

CLE_DE_L_ARRET = "chaine_arretee"

LECTEURS_DE_REGLES_DE_MARQUES: dict[str, Callable[[Any], Any]] = {
    "sensitivity_rules_path": regles_de_l_instance,
    "privacy_rules_path": load_privacy_rules,
    "classification_rules_path": docuscope.lire_les_regles_de_classement,
}

REGLES_QUI_NE_MARQUENT_RIEN: tuple[str, ...] = (
    "completeness_rules_path",
    "ag_rules_path",
)


def refus_des_fichiers_de_regles(instance: Any) -> list[dict[str, str]]:
    refus: list[dict[str, str]] = []
    for methode, lecteur in LECTEURS_DE_REGLES_DE_MARQUES.items():
        nom = getattr(instance, methode)().name
        try:
            lecteur(instance)
        except Exception as erreur:
            refus.append({"fichier": nom, "genre": type(erreur).__name__})
    return refus


def fichiers_de_regles_refuses(instance: Any) -> list[str]:
    return [refus["fichier"] for refus in refus_des_fichiers_de_regles(instance)]


def chaine_arretee(manifest: Mapping[str, Any]) -> Mapping[str, Any] | None:
    return manifest.get(CLE_DE_L_ARRET) or None


LIBELLES_DES_ETAPES: dict[str, str] = {
    "inventory": "inventaire des pièces",
    "extract_text": "lecture du texte des pièces",
    "classify": "classement des pièces",
    "privacy_screening": "contrôle de confidentialité",
    "redaction_queue": "file des masquages",
}


def arret_a_afficher(manifest: Mapping[str, Any] | None) -> dict[str, Any] | None:
    arret = chaine_arretee(manifest) if manifest else None
    if not arret:
        return None
    etape = str(arret.get("etape") or "")
    nom = etape.split(":", 1)[0]
    return {
        "etape": LIBELLES_DES_ETAPES.get(nom, etape),
        "fichiers": [str(fichier) for fichier in arret.get("fichiers_de_regles") or []],
    }


def remettre_a_zero(manifest: dict[str, Any]) -> None:
    manifest.pop(CLE_DE_L_ARRET, None)
    manifest.pop("error", None)
    manifest["status"] = "uploaded"


def _fichiers_refuses(noms: list[str]) -> str:
    return "fichier de règles refusé " + ", ".join(f"« {nom} »" for nom in noms)


def message_d_arret(arret: Mapping[str, Any]) -> str:
    fichiers = arret.get("fichiers_de_regles", [])
    cause = f" : {_fichiers_refuses(fichiers)}" if fichiers else ""
    return f"Chaîne arrêtée à l'étape « {arret['etape']} »{cause}. Les étapes suivantes n'ont pas été jouées."


class FichierDeReglesRefuse(Exception):
    pass


def avant_le_registre(instance: Any, runner: Callable[[], Any]) -> Callable[[], Any]:

    def jouer() -> Any:
        refuses = fichiers_de_regles_refuses(instance)
        if refuses:
            raise FichierDeReglesRefuse(_fichiers_refuses(refuses))
        return runner()

    return jouer


def arreter_si_necessaire(
    instance: Any, manifest: dict[str, Any], step: Mapping[str, Any], *, produit_le_registre: bool, piece: str
) -> None:
    if step["status"] != "error" or piece:
        return
    refus = refus_des_fichiers_de_regles(instance)
    if not (produit_le_registre or refus):
        return
    arret = {"etape": step["name"], "fichiers_de_regles": [r["fichier"] for r in refus], "refus": refus, "a": now_iso()}
    manifest[CLE_DE_L_ARRET] = arret
    manifest["error"] = message_d_arret(arret)


def etape_ignoree(nom: str, arret: Mapping[str, Any], piece: str = "") -> dict[str, Any]:
    maintenant = now_iso()
    etape: dict[str, Any] = {
        "name": nom,
        "status": "skipped",
        "started_at": maintenant,
        "finished_at": maintenant,
        "before": {},
        "after": {},
        "result": {},
        "error": "",
        "reason": message_d_arret(arret),
    }
    if piece:
        etape["piece"] = piece
    return etape


def statut_apres(manifest: Mapping[str, Any], step: Mapping[str, Any]) -> str:
    if step["status"] == "error" or manifest.get("status") == "error" or chaine_arretee(manifest):
        return "error"
    return "processed"
