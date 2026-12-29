from __future__ import annotations

import base64
import binascii
import hashlib
import json
import secrets
import unicodedata
from dataclasses import dataclass
from typing import Any

NOM_FICHIER_ETAT = "vault_local.json"
CHAMP_CLE_DONNEES = "vault_key"
CHAMP_CLE_SIGNATURE = "signing_private_key"
CHAMPS_SECRETS = (CHAMP_CLE_DONNEES, CHAMP_CLE_SIGNATURE)

FORMAT_EMBALLAGE = 1
ROLE_PHRASE = "phrase"
ROLE_SECOURS = "secours"
ROLES_CONNUS = (ROLE_PHRASE, ROLE_SECOURS)
VARIABLE_PHRASE_ESSAI = "COPROSCOPE_ESSAI_PHRASE"
PHRASE_LONGUEUR_MINIMALE = 12

PLANCHER_REEL = 2**15
PLANCHER_LECTURE_REEL = 2**14
PLANCHER_ESSAI = 2**10
PLAFOND_N = 2**20
PLAFOND_MEMOIRE = 256 * 2**20
OCTETS_SECOURS = 20
_LONGUEURS_CLE_DONNEES = (16, 24, 32)


class ErreurCle(RuntimeError):
    pass


class CoffreVerrouille(ErreurCle): ...
class DeballageRefuse(ErreurCle): ...
class VariableRefusee(ErreurCle): ...
class PhraseRequise(ErreurCle): ...
class PhraseTropCourte(ErreurCle): ...
class ReglagesInconnus(ErreurCle): ...
class EtatIncoherent(ErreurCle): ...
class AucunEmballageLisible(EtatIncoherent): ...
class CleEnClairRefusee(ErreurCle): ...
class SecoursDejaRevele(ErreurCle): ...
class SecoursMalRecopie(ErreurCle): ...
class SecoursSansDestinataire(ErreurCle): ...


@dataclass(frozen=True)
class Reglages:
    n: int
    r: int = 8
    p: int = 1

    def en_dict(self) -> dict[str, Any]:
        return {"kdf": "scrypt", "n": self.n, "r": self.r, "p": self.p, "dklen": 32}


REGLAGES_DEFAUT = Reglages(2**17)


def _crypto() -> dict[str, Any]:
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RuntimeError("Le coffre exige le paquet 'cryptography'.") from exc
    return {"AESGCM": AESGCM, "ed25519": ed25519, "serialization": serialization, "InvalidTag": InvalidTag}


def _canon(valeur: Any) -> bytes:
    return json.dumps(valeur, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _b64(donnees: bytes) -> str:
    return base64.b64encode(donnees).decode("ascii")


def _b64d(valeur: Any, longueurs: tuple[int, ...] | None = None) -> bytes:
    try:
        octets = base64.b64decode(valeur.encode("ascii"), validate=True)
    except (binascii.Error, ValueError, AttributeError):
        raise EtatIncoherent("valeur en base 64 illisible dans l'état du coffre") from None
    if longueurs is not None and len(octets) not in longueurs:
        raise EtatIncoherent("longueur inattendue dans l'état du coffre")
    return octets


class CleOuverte:

    __slots__ = ("_donnees", "_signature", "author_key_id", "vault_id", "origine", "_aes", "_ed")

    def __init__(self, donnees: bytes, signature: bytes, *, author_key_id: str, vault_id: str, origine: str) -> None:
        self._donnees, self._signature = donnees, signature
        self.author_key_id, self.vault_id, self.origine = author_key_id, vault_id, origine
        self._aes = self._ed = None

    def aesgcm(self) -> Any:
        if self._aes is None:
            self._aes = _crypto()["AESGCM"](self._donnees)
        return self._aes

    def signer(self, message: bytes) -> bytes:
        if self._ed is None:
            self._ed = _crypto()["ed25519"].Ed25519PrivateKey.from_private_bytes(self._signature)
        return self._ed.sign(message)

    def cle_publique_brute(self) -> bytes:
        c = _crypto()
        privee = c["ed25519"].Ed25519PrivateKey.from_private_bytes(self._signature)
        return privee.public_key().public_bytes(c["serialization"].Encoding.Raw, c["serialization"].PublicFormat.Raw)

    def _octets(self) -> tuple[bytes, bytes]:
        return self._donnees, self._signature

    def __repr__(self) -> str:
        return f"CleOuverte(origine={self.origine}, masquee)"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return repr(self)

    def __reduce_ex__(self, protocol: int) -> Any:
        raise TypeError("une clé ouverte ne se sérialise pas")


class Secours:

    __slots__ = ("_donnees", "_revele")

    def __init__(self, donnees: bytes) -> None:
        self._donnees, self._revele = donnees, False

    def _secret(self) -> bytes:
        return _donnees_en_texte(self._donnees).encode("ascii")

    def reveler(self) -> str:
        if self._revele:
            raise SecoursDejaRevele("la clé de secours n'a été montrée qu'une fois")
        self._revele = True
        texte = _encoder_secours(self._donnees)
        self._donnees = b""
        return texte

    def __repr__(self) -> str:
        return "Secours(masquee)"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return repr(self)

    def __reduce_ex__(self, protocol: int) -> Any:
        raise TypeError("la clé de secours ne se sérialise pas")


def _donnees_en_texte(donnees: bytes) -> str:
    return base64.b32encode(donnees).decode("ascii")


def _controle(texte: str) -> str:
    condense = hashlib.sha256(b"coproscope-secours-v1:" + texte.encode("ascii")).digest()
    return base64.b32encode(condense[:3]).decode("ascii")[:4]


def _encoder_secours(donnees: bytes) -> str:
    texte = _donnees_en_texte(donnees)
    return "-".join([texte[i : i + 4] for i in range(0, len(texte), 4)] + [_controle(texte)])


def _lire_secours(saisie: Any) -> bytes:
    brut = "".join(str(saisie or "").split()).replace("-", "").upper().replace("0", "O").replace("1", "I")
    if len(brut) != 36 or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567" for c in brut) or brut[32:] != _controle(brut[:32]):
        raise SecoursMalRecopie("clé de secours mal recopiée")
    return brut[:32].encode("ascii")


def _normaliser_phrase(phrase: Any) -> str:
    if not isinstance(phrase, str):
        raise PhraseRequise("une phrase de passe est exigée")
    return unicodedata.normalize("NFC", phrase)


def _verifier_phrase(phrase: Any) -> bytes:
    texte = _normaliser_phrase(phrase)
    if len(texte) < PHRASE_LONGUEUR_MINIMALE:
        raise PhraseTropCourte(f"la phrase de passe compte au moins {PHRASE_LONGUEUR_MINIMALE} caractères")
    return texte.encode("utf-8")


def _valider_reglages(g: dict[str, Any], *, essai: bool, creation: bool) -> Reglages:
    if g.get("kdf") != "scrypt" or g.get("dklen") != 32:
        raise ReglagesInconnus("fonction de dérivation inconnue")
    n, r, p = g.get("n"), g.get("r"), g.get("p")
    if not all(type(x) is int for x in (n, r, p)) or n < 2 or n & (n - 1):
        raise ReglagesInconnus("réglages de dérivation illisibles")
    plancher = (PLANCHER_ESSAI if essai else PLANCHER_REEL) if creation else (PLANCHER_ESSAI if essai else PLANCHER_LECTURE_REEL)
    if not plancher <= n <= PLAFOND_N or not 8 <= r <= 16 or not 1 <= p <= 4 or 128 * n * r > PLAFOND_MEMOIRE:
        raise ReglagesInconnus("réglages de dérivation hors des bornes")
    return Reglages(n, r, p)


def _deriver(secret: bytes, sel: bytes, g: Reglages) -> bytes:
    maxmem = 128 * g.r * (g.n + g.p + 2) + 2**20
    return hashlib.scrypt(secret, salt=sel, n=g.n, r=g.r, p=g.p, maxmem=maxmem, dklen=32)


def _contexte(etat: dict[str, Any]) -> dict[str, Any]:
    vault_id, auteur, essai = etat.get("vault_id"), etat.get("author_key_id"), etat.get("essai")
    if not (isinstance(vault_id, str) and vault_id and isinstance(auteur, str) and auteur and isinstance(essai, bool)):
        raise EtatIncoherent("identité du coffre ou marque d'essai illisible")
    return {"vault_id": vault_id, "author_key_id": auteur, "essai": essai}


def _aad(contexte: dict[str, Any], role: str, g: Reglages) -> bytes:
    return _canon({"format": FORMAT_EMBALLAGE, **contexte, "role": role, "reglages": g.en_dict()})


def _fabriquer_place(role: str, secret: bytes, cles: tuple[bytes, bytes], contexte: dict[str, Any], g: Reglages) -> tuple[dict[str, Any], bytes]:
    sel, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    kek = _deriver(secret, sel, g)
    contenu = _canon({CHAMP_CLE_DONNEES: _b64(cles[0]), CHAMP_CLE_SIGNATURE: _b64(cles[1])})
    bloc = _crypto()["AESGCM"](kek).encrypt(nonce, contenu, _aad(contexte, role, g))
    return {"role": role, **g.en_dict(), "sel": _b64(sel), "nonce": _b64(nonce), "bloc": _b64(bloc)}, kek


def _ouvrir_bloc(place: dict[str, Any], kek: bytes, contexte: dict[str, Any], g: Reglages) -> tuple[bytes, bytes]:
    c = _crypto()
    try:
        contenu = c["AESGCM"](kek).decrypt(_b64d(place.get("nonce"), (12,)), _b64d(place.get("bloc")), _aad(contexte, str(place.get("role")), g))
    except c["InvalidTag"]:
        raise DeballageRefuse("phrase incorrecte, ou état du coffre altéré") from None
    try:
        champs = json.loads(contenu.decode("utf-8"))
        return _b64d(champs[CHAMP_CLE_DONNEES], _LONGUEURS_CLE_DONNEES), _b64d(champs[CHAMP_CLE_SIGNATURE], (32,))
    except (ValueError, KeyError, TypeError):
        raise EtatIncoherent("contenu emballé illisible") from None


def _deballer(place: dict[str, Any], secret: bytes, contexte: dict[str, Any]) -> tuple[bytes, bytes]:
    g = _valider_reglages(place, essai=contexte["essai"], creation=False)
    kek = _deriver(secret, _b64d(place.get("sel"), (16,)), g)
    return _ouvrir_bloc(place, kek, contexte, g)


def classer(etat: Any) -> str:
    if not isinstance(etat, dict):
        return "inconnu"
    porte = [champ in etat for champ in CHAMPS_SECRETS]
    if "protection" in etat:
        return "mixte" if any(porte) else "emballee"
    return "clair" if all(porte) else "inconnu"


def _refuser_si_secret(valeur: Any) -> None:
    if isinstance(valeur, (CleOuverte, Secours)):
        raise CleEnClairRefusee("une clé n'est jamais écrite dans l'état")
    if isinstance(valeur, dict):
        if any(cle in CHAMPS_SECRETS for cle in valeur):
            raise CleEnClairRefusee("une clé n'est jamais écrite en clair dans l'état")
        for sous in valeur.values():
            _refuser_si_secret(sous)
    elif isinstance(valeur, list):
        for sous in valeur:
            _refuser_si_secret(sous)


class NouvellesCles:
    __slots__ = ("donnees", "signature", "public_brute")

    def __init__(self) -> None:
        c = _crypto()
        privee = c["ed25519"].Ed25519PrivateKey.generate()
        self.donnees = c["AESGCM"].generate_key(bit_length=256)
        self.signature = privee.private_bytes(c["serialization"].Encoding.Raw, c["serialization"].PrivateFormat.Raw, c["serialization"].NoEncryption())
        self.public_brute = privee.public_key().public_bytes(c["serialization"].Encoding.Raw, c["serialization"].PublicFormat.Raw)

    def __repr__(self) -> str:
        return "NouvellesCles(masquees)"

    def __reduce_ex__(self, protocol: int) -> Any:
        raise TypeError("des clés neuves ne se sérialisent pas")


def tirer_cles() -> NouvellesCles:
    return NouvellesCles()
