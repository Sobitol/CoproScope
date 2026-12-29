# -*- coding: utf-8 -*-

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Any

from ..modules._montants import MontantIllisible, montant_decimal
from ._controles_identifiants_tables import (
    LONGUEUR_IBAN_MAXIMALE,
    LONGUEURS_IBAN,
    MODELES,
    NOMS_DE_CONSTAT,
    OBJETS,
    SIREN_LA_POSTE,
)


class Statut(str, Enum):
    CONFORME = "conforme"
    ECART = "ecart"
    NE_PEUT_CONCLURE = "ne_peut_conclure"


@dataclass(frozen=True)
class Constat:

    nom: str
    statut: Statut
    motif: str
    regle: str = ""
    source: str = ""
    details: tuple[tuple[str, str], ...] = ()


class _Donnees(dict):
    def __missing__(self, cle: str) -> str:
        return "?"


@dataclass(frozen=True)
class Resultat:

    controle: str
    constats: tuple[Constat, ...]

    def __bool__(self) -> bool:
        raise TypeError("lire `.statut` : un résultat n'est pas un booléen")

    @property
    def decisif(self) -> Constat | None:
        for etat in (Statut.ECART, Statut.NE_PEUT_CONCLURE):
            for constat in self.constats:
                if constat.statut is etat:
                    return constat
        return None

    @property
    def statut(self) -> Statut:
        decisif = self.decisif
        return decisif.statut if decisif else Statut.CONFORME

    @property
    def motif(self) -> str:
        decisif = self.decisif
        return decisif.motif if decisif else "conforme"

    @property
    def verifie(self) -> tuple[str, ...]:
        return tuple(c.nom for c in self.constats if c.statut is Statut.CONFORME)

    @property
    def non_verifie(self) -> tuple[str, ...]:
        return tuple(c.nom for c in self.constats if c.statut is Statut.NE_PEUT_CONCLURE)

    def _rendu(self, rang: int) -> str:
        decisif = self.decisif
        donnees = _Donnees(objet=OBJETS.get(self.controle, self.controle))
        if decisif is not None:
            donnees.update(dict(decisif.details))
        for cle in ("ecart", "tolerance"):
            if cle in donnees:
                donnees[cle] = donnees[cle].replace(".", ",")
        donnees["passes"] = ", ".join(NOMS_DE_CONSTAT.get(n, n) for n in self.verifie)
        return MODELES[self.motif][rang].format_map(donnees)

    def court(self) -> str:
        return self._rendu(0)

    def phrase(self) -> str:
        return self._rendu(1)

    def en_dict(self) -> dict[str, Any]:
        return {
            "controle": self.controle, "statut": self.statut.value, "motif": self.motif,
            "court": self.court(), "phrase": self.phrase(),
            "constats": [{"nom": c.nom, "statut": c.statut.value, "motif": c.motif, "regle": c.regle,
                          "source": c.source, "details": dict(c.details)} for c in self.constats],
        }


def _constat(nom: str, statut: Statut, motif: str, regle: str = "", source: str = "",
             **details: Any) -> Constat:
    return Constat(nom, statut, motif, regle, source, tuple((k, str(v)) for k, v in details.items()))


def _ok(nom: str, regle: str, source: str, **details: Any) -> Constat:
    return _constat(nom, Statut.CONFORME, "conforme", regle, source, **details)


def _non_evalues(*noms: str) -> tuple[Constat, ...]:
    return tuple(_constat(nom, Statut.NE_PEUT_CONCLURE, "non_evalue") for nom in noms)


_TIRETS = "-\u2010\u2011\u2012\u2013\u2212"


def _epure(valeur: object) -> tuple[str, str | None]:
    if valeur is None:
        return "", "valeur_absente"
    if not isinstance(valeur, str):
        return "", "type_inattendu"
    gardes = [c for c in valeur if c != "." and c not in _TIRETS and not c.isspace()
              and unicodedata.category(c) != "Cf"]
    if not gardes:
        return "", "valeur_absente"
    return "".join(gardes), None


def _chiffre_ascii(c: str) -> bool:
    return "0" <= c <= "9"


def _alnum_ascii(c: str) -> bool:
    return _chiffre_ascii(c) or "A" <= c <= "Z" or "a" <= c <= "z"


def _refus_de_lecture(controle: str, nom: str, motif: str) -> Resultat:
    return Resultat(controle, (_constat(nom, Statut.NE_PEUT_CONCLURE, motif),))


def _inattendus(texte: str, admis) -> int:
    return sum(1 for c in texte if not admis(c))


def _somme_de_luhn(chiffres: str) -> int:
    total = 0
    for rang, c in enumerate(reversed(chiffres)):
        d = ord(c) - 48
        if rang % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total


def _forme_en_chiffres(texte: str, attendu: int, motif_longueur: str, objet: str,
                       source: str) -> Constat:
    autres = _inattendus(texte, _chiffre_ascii)
    if autres:
        return _constat("forme", Statut.NE_PEUT_CONCLURE, "caracteres_inattendus",
                        "chiffres_seuls", source, nombre=autres, objet=objet)
    if len(texte) != attendu:
        return _constat("forme", Statut.ECART, motif_longueur, "nombre_de_chiffres",
                        source, lus=len(texte), attendus=attendu)
    return _ok("forme", "nombre_de_chiffres", source, chiffres=attendu)


def _cle_siren(siren: str, nom: str, motif_faux: str, **details: Any) -> Constat:
    if set(siren) == {"0"}:
        return _constat(nom, Statut.ECART, "numero_nul", "numero_nul", "coproscope.numero_nul", **details)
    if _somme_de_luhn(siren) % 10 == 0:
        return _ok(nom, "luhn", "insee.cle_luhn", **details)
    return _constat(nom, Statut.ECART, motif_faux, "luhn", "insee.cle_luhn", **details)


def _cle_siret(siret: str) -> Constat:
    if _somme_de_luhn(siret) % 10 == 0:
        return _ok("cle_siret", "luhn", "insee.cle_luhn")
    if not siret.startswith(SIREN_LA_POSTE):
        return _constat("cle_siret", Statut.ECART, "cle_fausse", "luhn", "insee.cle_luhn",
                        objet="SIRET")
    if sum(ord(c) - 48 for c in siret) % 5 == 0:
        return _ok("cle_siret", "somme_multiple_de_5", "stdnum.siret_la_poste")
    return _constat("cle_siret", Statut.ECART, "cle_fausse", "luhn_ou_somme_multiple_de_5",
                    "stdnum.siret_la_poste", objet="SIRET")


def controle_siren(valeur: object) -> Resultat:
    texte, refus = _epure(valeur)
    if refus:
        return _refus_de_lecture("siren", "forme", refus)
    forme = _forme_en_chiffres(texte, 9, "pas_un_siren", "SIREN", "insee.siren_definition")
    if forme.statut is not Statut.CONFORME:
        return Resultat("siren", (forme, *_non_evalues("cle")))
    return Resultat("siren", (forme, _cle_siren(texte, "cle", "cle_fausse")))


def controle_siret(valeur: object) -> Resultat:
    texte, refus = _epure(valeur)
    if refus:
        return _refus_de_lecture("siret", "forme", refus)
    forme = _forme_en_chiffres(texte, 14, "pas_un_siret", "SIRET", "insee.cle_luhn")
    if forme.statut is not Statut.CONFORME:
        return Resultat("siret", (forme, *_non_evalues("cle_siren", "cle_siret")))
    siren = _cle_siren(texte[:9], "cle_siren", "cle_fausse", objet="SIREN contenu dans ce SIRET")
    return Resultat("siret", (forme, siren, _cle_siret(texte)))


def controle_siren_ou_siret(valeur: object) -> Resultat:
    texte, refus = _epure(valeur)
    if refus:
        return _refus_de_lecture("siren_ou_siret", "forme", refus)
    if all(_chiffre_ascii(c) for c in texte) and len(texte) not in (9, 14):
        constat = _constat("forme", Statut.ECART, "ni_siren_ni_siret", "nombre_de_chiffres",
                           "insee.siren_definition", lus=len(texte))
        return Resultat("siren_ou_siret", (constat,))
    return controle_siret(texte) if len(texte) == 14 else controle_siren(texte)


def cle_tva_attendue(siren: object) -> str | None:
    texte, refus = _epure(siren)
    if refus or len(texte) != 9 or _inattendus(texte, _chiffre_ascii):
        return None
    return "%02d" % ((12 + 3 * (int(texte) % 97)) % 97)


def _siren_a_comparer(valeur: object) -> str | None:
    texte, refus = _epure(valeur)
    if refus or _inattendus(texte, _chiffre_ascii) or len(texte) not in (9, 14):
        return None
    return texte[:9]


def controle_tva_fr(valeur: object, siren: object = None) -> Resultat:
    texte, refus = _epure(valeur)
    if refus:
        return _refus_de_lecture("tva_fr", "forme", refus)
    autres = _inattendus(texte, _alnum_ascii)
    if autres:
        constat = _constat("forme", Statut.NE_PEUT_CONCLURE, "caracteres_inattendus", "forme_fr",
                           "ue.tva_structure", nombre=autres, objet="numéro de TVA")
        return Resultat("tva_fr", (constat,))
    texte = texte.upper()
    if texte[:2].isalpha() and texte[:2] != "FR":
        constat = _constat("forme", Statut.NE_PEUT_CONCLURE, "tva_hors_france", "forme_fr",
                           "ue.tva_structure", pays=texte[:2])
        return Resultat("tva_fr", (constat,))
    if texte[:2] != "FR":
        return _refus_de_lecture("tva_fr", "forme", "prefixe_absent")
    corps = texte[2:]
    suite = corps[2:]
    if not suite or _inattendus(suite, _chiffre_ascii):
        return _refus_de_lecture("tva_fr", "forme", "tva_forme_inconnue")
    if len(texte) != 13:
        constat = _constat("forme", Statut.ECART, "tva_longueur_inattendue", "forme_fr",
                           "ue.tva_structure", lus=len(texte), attendus=13)
        return Resultat("tva_fr", (constat, *_non_evalues("siren_contenu", "cle_tva")))
    forme = _ok("forme", "forme_fr", "ue.tva_structure")
    cle, siren_contenu = corps[:2], suite
    constats = [forme, _cle_siren(siren_contenu, "siren_contenu", "siren_contenu_faux")]
    if _inattendus(cle, _chiffre_ascii):
        constats.append(_constat("cle_tva", Statut.NE_PEUT_CONCLURE, "cle_non_numerique",
                                 "tva_fr_modulo_97", "tva.cle_formule"))
    elif cle == cle_tva_attendue(siren_contenu):
        constats.append(_ok("cle_tva", "tva_fr_modulo_97", "tva.cle_formule"))
    else:
        constats.append(_constat("cle_tva", Statut.ECART, "cle_tva_fausse", "tva_fr_modulo_97",
                                 "tva.cle_formule"))
    if siren is not None:
        a_comparer = _siren_a_comparer(siren)
        if a_comparer is None:
            constats.append(_constat("correspondance_siren", Statut.NE_PEUT_CONCLURE,
                                     "siren_de_comparaison_illisible", "egalite_des_neuf_chiffres"))
        elif a_comparer == siren_contenu:
            constats.append(_ok("correspondance_siren", "egalite_des_neuf_chiffres", "dgfip.tva_composition"))
        else:
            constats.append(_constat("correspondance_siren", Statut.ECART, "siren_different",
                                     "egalite_des_neuf_chiffres", "dgfip.tva_composition"))
    return Resultat("tva_fr", tuple(constats))


def _reste_modulo_97(iban: str) -> int:
    reste = 0
    for c in iban[4:] + iban[:4]:
        v = int(c, 36)
        reste = (reste * (100 if v > 9 else 10) + v) % 97
    return reste


def controle_iban(valeur: object) -> Resultat:
    texte, refus = _epure(valeur)
    if refus:
        return _refus_de_lecture("iban", "forme", refus)
    autres = _inattendus(texte, _alnum_ascii)
    if autres:
        return Resultat("iban", (_constat("forme", Statut.NE_PEUT_CONCLURE, "caracteres_inattendus",
                                          "alphanumerique", "swift.registre_iban_r94",
                                          nombre=autres, objet="IBAN"),))
    iban = texte.upper()
    if not (len(iban) >= 5 and iban[:2].isalpha() and iban[2:4].isdigit()):
        return _refus_de_lecture("iban", "forme", "pas_un_iban")
    forme = _ok("forme", "deux_lettres_deux_chiffres", "swift.registre_iban_r94")
    pays, lus = iban[:2], len(iban)
    attendu = LONGUEURS_IBAN.get(pays)
    if attendu is not None:
        if lus == attendu:
            longueur = _ok("longueur", "registre_release_94", "swift.registre_iban_r94", pays=pays, lus=lus)
        else:
            longueur = _constat("longueur", Statut.ECART, "longueur_inattendue_pour_ce_pays",
                                "registre_release_94", "swift.registre_iban_r94",
                                pays=pays, lus=lus, attendus=attendu)
    elif lus > LONGUEUR_IBAN_MAXIMALE:
        longueur = _constat("longueur", Statut.ECART, "iban_trop_long", "longueur_maximale",
                            "swift.registre_iban_r94", lus=lus, maximum=LONGUEUR_IBAN_MAXIMALE)
    else:
        longueur = _constat("longueur", Statut.NE_PEUT_CONCLURE, "pays_hors_table",
                            "registre_release_94", "swift.registre_iban_r94", pays=pays)
    if lus > LONGUEUR_IBAN_MAXIMALE:
        return Resultat("iban", (forme, longueur, *_non_evalues("cle")))
    if _reste_modulo_97(iban) == 1:
        cle = _ok("cle", "mod_97_10", "iso.13616_7064")
    else:
        cle = _constat("cle", Statut.ECART, "cle_fausse", "mod_97_10", "iso.13616_7064", objet="IBAN")
    return Resultat("iban", (forme, longueur, cle))


def tolerance_d_arrondi(montants_arrondis: int = 3) -> Decimal:
    if not isinstance(montants_arrondis, int) or isinstance(montants_arrondis, bool) or montants_arrondis < 1:
        raise ValueError("le nombre de montants arrondis est un entier d'au moins 1")
    return Decimal("0.005") * montants_arrondis


TOLERANCE_ARRONDI = tolerance_d_arrondi(3)


def _lire_montant(valeur: object) -> tuple[Decimal | None, str | None]:
    if valeur is None:
        return None, "montant_absent"
    try:
        if isinstance(valeur, (int, Decimal)) and not isinstance(valeur, bool):
            montant = Decimal(valeur)
        else:
            montant = montant_decimal(valeur)
    except (MontantIllisible, ArithmeticError, ValueError, TypeError):
        return None, "montant_illisible"
    if montant is None:
        return None, "montant_absent"
    return (montant, None) if montant.is_finite() else (None, "montant_illisible")


def _en_decimales(montant: Decimal) -> str:
    texte = format(montant.normalize(), "f")
    entier, _, decimales = texte.partition(".")
    return entier + "." + (decimales + "00")[:max(2, len(decimales))]


def controle_ht_tva_ttc(ht: object, tva: object, ttc: object, *, tolerance: object = None) -> Resultat:
    seuil, refus_du_seuil = (TOLERANCE_ARRONDI, None) if tolerance is None else _lire_montant(tolerance)
    if refus_du_seuil is None and seuil < 0:
        refus_du_seuil = "tolerance_invalide"
    if refus_du_seuil:
        constat = _constat("tolerance", Statut.NE_PEUT_CONCLURE, "tolerance_invalide", "", "coproscope.arrondi")
        return Resultat("ht_tva_ttc", (constat, *_non_evalues("ttc")))
    lus: dict[str, Decimal] = {}
    absents: list[str] = []
    illisibles: list[str] = []
    for nom, valeur in (("HT", ht), ("TVA", tva), ("TTC", ttc)):
        montant, motif = _lire_montant(valeur)
        if montant is not None:
            lus[nom] = montant
        elif motif == "montant_absent":
            absents.append(nom)
        else:
            illisibles.append(nom)
    if illisibles or absents:
        motif = "montant_illisible" if illisibles else "montant_absent"
        constat = _constat("montants", Statut.NE_PEUT_CONCLURE, motif, "", "coproscope.arrondi",
                           lequel=", ".join(illisibles or absents))
        return Resultat("ht_tva_ttc", (constat, *_non_evalues("ttc")))
    ecart = lus["HT"] + lus["TVA"] - lus["TTC"]
    details = {"ecart": _en_decimales(abs(ecart)), "tolerance": _en_decimales(seuil)}
    if abs(ecart) <= seuil:
        return Resultat("ht_tva_ttc", (_ok("montants", "lecture", "coproscope.arrondi"),
                                       _ok("ttc", "ht_plus_tva_egal_ttc", "coproscope.arrondi", **details)))
    sens = "dépasse" if ecart > 0 else "reste sous"
    erreur = _constat("ttc", Statut.ECART, "somme_differente_du_ttc", "ht_plus_tva_egal_ttc",
                      "coproscope.arrondi", sens=sens, **details)
    return Resultat("ht_tva_ttc", (_ok("montants", "lecture", "coproscope.arrondi"), erreur))
