from __future__ import annotations

import json
import os
import secrets
import threading
from pathlib import Path
from typing import Any, Callable

from ._cle_primitives import (
    AucunEmballageLisible,
    CHAMPS_SECRETS,
    CHAMP_CLE_DONNEES,
    CHAMP_CLE_SIGNATURE,
    CleEnClairRefusee,
    CleOuverte,
    CoffreVerrouille,
    DeballageRefuse,
    ErreurCle,
    EtatIncoherent,
    FORMAT_EMBALLAGE,
    NOM_FICHIER_ETAT,
    NouvellesCles,
    OCTETS_SECOURS,
    PHRASE_LONGUEUR_MINIMALE,
    PLAFOND_MEMOIRE,
    PLAFOND_N,
    PLANCHER_ESSAI,
    PLANCHER_LECTURE_REEL,
    PLANCHER_REEL,
    PhraseRequise,
    PhraseTropCourte,
    REGLAGES_DEFAUT,
    ROLES_CONNUS,
    ROLE_PHRASE,
    ROLE_SECOURS,
    Reglages,
    ReglagesInconnus,
    Secours,
    SecoursDejaRevele,
    SecoursMalRecopie,
    SecoursSansDestinataire,
    VARIABLE_PHRASE_ESSAI,
    VariableRefusee,
    _LONGUEURS_CLE_DONNEES,
    _b64d,
    _contexte,
    _deballer,
    _fabriquer_place,
    _lire_secours,
    _normaliser_phrase,
    _ouvrir_bloc,
    _refuser_si_secret,
    _valider_reglages,
    _verifier_phrase,
    classer,
    tirer_cles,
)


def chemin_etat(local_root: Path) -> Path:
    return Path(local_root) / NOM_FICHIER_ETAT


def _lire_brut(local_root: Path) -> dict[str, Any]:
    chemin = chemin_etat(local_root)
    if not chemin.exists():
        raise RuntimeError(f"Vault local state not found: {chemin}")
    etat = json.loads(chemin.read_text(encoding="utf-8-sig"))
    if not isinstance(etat, dict):
        raise RuntimeError(f"Invalid vault local state: {chemin}")
    return etat


def marques_de(local_root: Path) -> tuple[str, bool | None]:
    if not chemin_etat(local_root).exists():
        return "absente", None
    try:
        etat = _lire_brut(local_root)
    except (OSError, ValueError, RuntimeError):
        return "inconnue", None
    forme = classer(etat)
    essai = etat.get("essai") if isinstance(etat.get("essai"), bool) else None
    return {"clair": "clair", "emballee": "emballee", "mixte": "incoherente"}.get(forme, "inconnue"), essai


def protection_de(local_root: Path) -> str:
    return marques_de(local_root)[0]


def charger_etat_public(local_root: Path) -> dict[str, Any]:
    etat = _lire_brut(local_root)
    if classer(etat) in {"mixte", "inconnu"}:
        raise EtatIncoherent("état du coffre incohérent ou méconnaissable")
    return {cle: valeur for cle, valeur in etat.items() if cle not in CHAMPS_SECRETS}


def _places(etat: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    protection = etat.get("protection")
    if not isinstance(protection, dict) or protection.get("format") != FORMAT_EMBALLAGE or not isinstance(protection.get("emballages"), list):
        raise EtatIncoherent("format d'emballage inconnu ou absent")
    connues: list[dict[str, Any]] = []
    ignores: list[str] = []
    for place in protection["emballages"]:
        if not isinstance(place, dict) or not isinstance(place.get("role"), str):
            raise EtatIncoherent("emballage sans rôle")
        if place["role"] in ROLES_CONNUS:
            connues.append(place)
        else:
            ignores.append(place["role"])
    if not connues:
        raise AucunEmballageLisible("aucun emballage lisible")
    return connues, ignores


def ecrire_etat(local_root: Path, etat: dict[str, Any]) -> None:
    _refuser_si_secret(etat)
    forme = classer(etat)
    if forme in {"clair", "mixte"}:
        raise CleEnClairRefusee("un état à clés en clair n'est jamais écrit")
    if forme != "emballee":
        raise EtatIncoherent("état du coffre méconnaissable")
    contexte = _contexte(etat)
    for place in _places(etat)[0]:
        _valider_reglages(place, essai=contexte["essai"], creation=False)
        _b64d(place.get("sel"), (16,))
        _b64d(place.get("nonce"), (12,))
        _b64d(place.get("bloc"))
    chemin = chemin_etat(local_root)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(etat, indent=2, ensure_ascii=True) + "\n"
    temporaire = chemin.with_name(f"{chemin.name}.{secrets.token_hex(4)}.tmp")
    try:
        with open(temporaire, "w", encoding="utf-8", newline="\n") as sortie:
            sortie.write(texte)
            sortie.flush()
            os.fsync(sortie.fileno())
        if json.loads(temporaire.read_text(encoding="utf-8")) != etat:
            raise EtatIncoherent("l'état relu diffère de l'état écrit")
        os.replace(temporaire, chemin)
    finally:
        temporaire.unlink(missing_ok=True)


def _reglages_defaut(essai: bool) -> Reglages:
    return Reglages(PLANCHER_ESSAI) if essai else REGLAGES_DEFAUT


def _reglages_secours(essai: bool) -> Reglages:
    return Reglages(PLANCHER_ESSAI if essai else PLANCHER_REEL)


def verifier_avant_creation(phrase: Any, essai: bool, reglages_phrase: Reglages | None = None) -> tuple[bytes, Reglages]:
    secret = _verifier_phrase(phrase)
    g_phrase = reglages_phrase or _reglages_defaut(essai)
    _valider_reglages(g_phrase.en_dict(), essai=essai, creation=True)
    return secret, g_phrase


def exiger_un_destinataire_du_secours(essai: bool, recevoir_secours: Callable[[Secours], None] | None) -> None:
    if not essai and recevoir_secours is None:
        raise SecoursSansDestinataire("la clé de secours doit avoir un destinataire, qui la montre une seule fois")


def emballer_etat(
    public: dict[str, Any], nouvelles: NouvellesCles, *, phrase: Any, essai: bool, reglages_phrase: Reglages | None = None
) -> tuple[dict[str, Any], Secours, CleOuverte]:
    if "protection" in public or "essai" in public:
        raise EtatIncoherent("la partie publique porte déjà une protection")
    _refuser_si_secret(public)
    secret, g_phrase = verifier_avant_creation(phrase, essai, reglages_phrase)
    etat = {**public, "essai": bool(essai)}
    contexte = _contexte(etat)
    cles = (nouvelles.donnees, nouvelles.signature)
    secours = Secours(secrets.token_bytes(OCTETS_SECOURS))
    place_p, kek_p = _fabriquer_place(ROLE_PHRASE, secret, cles, contexte, g_phrase)
    place_s, kek_s = _fabriquer_place(ROLE_SECOURS, secours._secret(), cles, contexte, _reglages_secours(essai))
    etat["protection"] = {"format": FORMAT_EMBALLAGE, "emballages": [place_p, place_s]}
    _verifier_ecriture(etat, [(kek_p, ROLE_PHRASE), (kek_s, ROLE_SECOURS)], cles, contexte)
    ouvertes = CleOuverte(*cles, author_key_id=contexte["author_key_id"], vault_id=contexte["vault_id"], origine="emballee")
    return etat, secours, ouvertes


def _verifier_ecriture(etat: dict[str, Any], keks: list[tuple[bytes, str]], cles: tuple[bytes, bytes], contexte: dict[str, Any]) -> None:
    relu = json.loads(json.dumps(etat))
    for kek, role in keks:
        place = next((p for p in _places(relu)[0] if p["role"] == role), None)
        if place is None:
            raise AucunEmballageLisible("aucun emballage lisible")
        g = _valider_reglages(place, essai=contexte["essai"], creation=False)
        if _ouvrir_bloc(place, kek, contexte, g) != cles:
            raise EtatIncoherent("l'emballage relu ne redonne pas les clés")


_REGISTRE: dict[str, CleOuverte] = {}
_VERROU_REGISTRE = threading.Lock()
_VERROU_ETAT = threading.RLock()


def _index(local_root: Path) -> str:
    return os.path.normcase(str(Path(local_root).expanduser().resolve()))


def enregistrer(local_root: Path, cles: CleOuverte) -> None:
    with _VERROU_REGISTRE:
        _REGISTRE[_index(local_root)] = cles


def verrouiller(local_root: Path | None = None) -> None:
    with _VERROU_REGISTRE:
        if local_root is None:
            _REGISTRE.clear()
        else:
            _REGISTRE.pop(_index(local_root), None)


def registre_vide() -> bool:
    with _VERROU_REGISTRE:
        return not _REGISTRE


def cles_ouvertes(local_root: Path) -> CleOuverte:
    etat = _lire_brut(local_root)
    forme = classer(etat)
    if forme == "clair":
        return CleOuverte(
            _b64d(etat[CHAMP_CLE_DONNEES], _LONGUEURS_CLE_DONNEES), _b64d(etat[CHAMP_CLE_SIGNATURE], (32,)),
            author_key_id=str(etat.get("author_key_id", "")), vault_id=str(etat.get("vault_id", "")), origine="clair",
        )
    if forme != "emballee":
        raise EtatIncoherent("état du coffre incohérent ou méconnaissable")
    with _VERROU_REGISTRE:
        ouvert = _REGISTRE.get(_index(local_root))
    if ouvert is not None and ouvert.vault_id == etat.get("vault_id") and ouvert.author_key_id == etat.get("author_key_id"):
        return ouvert
    raise CoffreVerrouille("coffre verrouillé : la phrase n'a pas été saisie dans ce processus")


def _ouvrir_par(local_root: Path, role: str, secret: bytes) -> tuple[dict[str, Any], dict[str, Any], CleOuverte, list[str]]:
    etat = _lire_brut(local_root)
    if classer(etat) != "emballee":
        raise EtatIncoherent("rien à déverrouiller : l'état n'est pas emballé")
    contexte = _contexte(etat)
    connues, ignores = _places(etat)
    cibles = [p for p in connues if p["role"] == role]
    if not cibles:
        raise AucunEmballageLisible("aucun emballage lisible pour ce rôle")
    erreur: ErreurCle | None = None
    for place in cibles:
        try:
            donnees, signature = _deballer(place, secret, contexte)
            break
        except DeballageRefuse as exc:
            erreur = exc
    else:
        raise erreur
    cles = CleOuverte(donnees, signature, author_key_id=contexte["author_key_id"], vault_id=contexte["vault_id"], origine="emballee")
    if cles.cle_publique_brute() != _b64d(etat.get("signing_public_key"), (32,)):
        raise EtatIncoherent("la clé de signature déballée ne correspond pas à la clé publique")
    return etat, contexte, cles, ignores


def _compte_rendu(ignores: list[str], *, nouvelle_phrase_exigee: bool) -> dict[str, Any]:
    return {"ok": True, "roles_ignores": sorted(set(ignores)), "nouvelle_phrase_exigee": nouvelle_phrase_exigee}


def deverrouiller(local_root: Path, phrase: Any) -> dict[str, Any]:
    _, _, cles, ignores = _ouvrir_par(local_root, ROLE_PHRASE, _normaliser_phrase(phrase).encode("utf-8"))
    enregistrer(local_root, cles)
    return _compte_rendu(ignores, nouvelle_phrase_exigee=False)


def deverrouiller_par_secours(local_root: Path, secours: Any) -> dict[str, Any]:
    _, _, cles, ignores = _ouvrir_par(local_root, ROLE_SECOURS, _lire_secours(secours))
    enregistrer(local_root, cles)
    return _compte_rendu(ignores, nouvelle_phrase_exigee=True)


def deverrouiller_pour_essai(local_root: Path) -> dict[str, Any]:
    valeur = os.environ.get(VARIABLE_PHRASE_ESSAI)
    if marques_de(local_root)[1] is not True:
        if valeur is not None:
            raise VariableRefusee("la variable de phrase d'essai est présente, mais ce coffre n'est pas un coffre d'essai")
        raise CoffreVerrouille("coffre verrouillé : ce coffre n'est pas un coffre d'essai")
    if valeur is None:
        raise CoffreVerrouille("coffre verrouillé : la variable de phrase d'essai est absente")
    return deverrouiller(local_root, valeur)


def ouvrir_si_variable_posee(local_root: Path) -> dict[str, Any] | None:
    if os.environ.get(VARIABLE_PHRASE_ESSAI) is None or protection_de(local_root) != "emballee":
        return None
    return deverrouiller_pour_essai(local_root)


def phrase_d_essai_de_l_environnement() -> str | None:
    return os.environ.get(VARIABLE_PHRASE_ESSAI)


def _remplacer_place(etat: dict[str, Any], role: str, place: dict[str, Any]) -> dict[str, Any]:
    neuf = json.loads(json.dumps(etat))
    liste = neuf["protection"]["emballages"]
    place_de_role = [i for i, p in enumerate(liste) if isinstance(p, dict) and p.get("role") == role]
    if place_de_role:
        liste[place_de_role[0]] = place
        for i in reversed(place_de_role[1:]):
            del liste[i]
    else:
        liste.append(place)
    return neuf


def _reemballer(local_root: Path, etat: dict[str, Any], contexte: dict[str, Any], cles: CleOuverte, role: str, secret: bytes, g: Reglages) -> None:
    _valider_reglages(g.en_dict(), essai=contexte["essai"], creation=True)
    place, kek = _fabriquer_place(role, secret, cles._octets(), contexte, g)
    neuf = _remplacer_place(etat, role, place)
    _verifier_ecriture(neuf, [(kek, role)], cles._octets(), contexte)
    ecrire_etat(local_root, neuf)
    enregistrer(local_root, cles)


def changer_phrase(local_root: Path, ancienne: Any, nouvelle: Any, *, reglages_phrase: Reglages | None = None) -> None:
    with _VERROU_ETAT:
        etat, contexte, cles, _ = _ouvrir_par(local_root, ROLE_PHRASE, _normaliser_phrase(ancienne).encode("utf-8"))
        secret = _verifier_phrase(nouvelle)
        _reemballer(local_root, etat, contexte, cles, ROLE_PHRASE, secret, reglages_phrase or _reglages_defaut(contexte["essai"]))


def reinitialiser_phrase(local_root: Path, secours: Any, nouvelle: Any, *, reglages_phrase: Reglages | None = None) -> None:
    with _VERROU_ETAT:
        etat, contexte, cles, _ = _ouvrir_par(local_root, ROLE_SECOURS, _lire_secours(secours))
        secret = _verifier_phrase(nouvelle)
        _reemballer(local_root, etat, contexte, cles, ROLE_PHRASE, secret, reglages_phrase or _reglages_defaut(contexte["essai"]))


def renouveler_secours(local_root: Path, phrase: Any) -> Secours:
    with _VERROU_ETAT:
        etat, contexte, cles, _ = _ouvrir_par(local_root, ROLE_PHRASE, _normaliser_phrase(phrase).encode("utf-8"))
        nouveau = Secours(secrets.token_bytes(OCTETS_SECOURS))
        _reemballer(local_root, etat, contexte, cles, ROLE_SECOURS, nouveau._secret(), _reglages_secours(contexte["essai"]))
        return nouveau


def creer_et_enregistrer(local_root: Path, public: dict[str, Any], nouvelles: NouvellesCles, *, phrase: Any, essai: bool,
                         reglages_phrase: Reglages | None = None, recevoir_secours: Callable[[Secours], None] | None = None) -> dict[str, Any]:
    exiger_un_destinataire_du_secours(essai, recevoir_secours)
    etat, secours, cles = emballer_etat(public, nouvelles, phrase=phrase, essai=essai, reglages_phrase=reglages_phrase)
    with _VERROU_ETAT:
        ecrire_etat(local_root, etat)
        enregistrer(local_root, cles)
    if recevoir_secours is not None:
        recevoir_secours(secours)
    return etat
