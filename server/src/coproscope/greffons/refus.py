from __future__ import annotations

import re
from dataclasses import dataclass
from types import MappingProxyType

FICHE = "fiche"

FORME_D_UN_GENRE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")

PHRASES = MappingProxyType({
    "fiche_absente": "aucune fiche greffon.json dans ce dossier.",
    "fiche_non_ordinaire": "la fiche n'est pas un fichier ordinaire (lien ou jonction), elle n'est pas lue.",
    "fiche_trop_grande": "la fiche dépasse la taille admise.",
    "fiche_illisible": "la fiche n'est pas un fichier JSON lisible.",
    "dossier_illisible": "le dossier des greffons ne peut pas être lu.",
    "trop_de_greffons": "le dossier porte plus de greffons que le poste n'en lit ; les suivants ne sont pas lus.",
    "cle_en_double": "une clé est écrite deux fois dans la fiche.",
    "champ_inconnu": "ce champ n'existe pas dans la grammaire.",
    "champ_manquant": "ce champ est obligatoire.",
    "type_incorrect": "la valeur n'a pas la forme attendue.",
    "valeur_hors_liste": "la valeur n'est pas dans la liste que la grammaire admet.",
    "valeur_en_double": "la même valeur est écrite deux fois.",
    "trop_long": "la valeur dépasse la longueur admise.",
    "identifiant_mal_forme": "l'identifiant n'a pas la forme admise (minuscules, chiffres et tirets).",
    "version_mal_formee": "la version n'a pas la forme admise (trois nombres séparés par des points).",
    "caractere_non_admis": (
        "le texte contient un signe non admis : les adresses, les chemins, les courriels et le balisage n'ont pas leur place "
        "dans un texte de greffon."),
    "forme_d_adresse": "le texte contient un mot qui a la forme d'une adresse.",
    "identifiant_different_du_dossier": "l'identifiant n'est pas celui du dossier qui porte la fiche.",
    "prefixe_reserve": "le nom doit commencer par le préfixe réservé à ce greffon, et le préfixe d'un autre est refusé.",
    "nom_deja_pris": "ce nom de contribution est déjà pris.",
    "porte_inconnue": "ce point d'accroche n'existe pas.",
    "trop_de_contributions": "la fiche porte plus de contributions que la grammaire n'en admet.",
    "empreinte_mal_formee": "l'empreinte n'a pas la forme admise (sha256 suivi de 64 chiffres hexadécimaux).",
    "greffon_revoque": "ce greffon est révoqué : son activation est bloquée.",
    "jamais_active": "ce greffon n'a jamais été activé sur cette instance : rien à désactiver.",
    "deja_desactive": "ce greffon est déjà désactivé : rien à désactiver.",
    "deja_actif": "ce greffon est déjà actif sur cette fiche : rien à activer.",
    "verification_en_echec": "la vérification n'a pas pu aboutir ; le greffon est refusé, les autres ne sont pas touchés.",
})


@dataclass(frozen=True)
class Refus:

    champ: str
    code: str
    genre: str | None = None

    def __post_init__(self) -> None:
        if self.code not in PHRASES:
            object.__setattr__(self, "code", "verification_en_echec")
        if not isinstance(self.genre, str) or not FORME_D_UN_GENRE.fullmatch(self.genre):
            object.__setattr__(self, "genre", None)

    @property
    def phrase(self) -> str:
        return PHRASES[self.code]

    def dire(self, designation: str) -> str:
        dit = f"Greffon « {designation} » refusé, champ « {self.champ} » : {self.phrase}"
        return dit if self.genre is None else f"{dit} (genre de la faute : {self.genre})"
