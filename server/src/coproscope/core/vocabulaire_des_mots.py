from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable

from .reconnaissance_des_mots import (
    FAUTES_AU_PLUS,
    LETTRES_MIN_POUR_UNE_FAUTE,
    PALIERS_DE_FAUTES,
    SEUIL_DE_R0,
    Nature,
    Reconnu,
    SeuilDeDebut,
    permissions_de,
    reconnaitre_un_mot_plie,
)
from ._mots_plies import plier, porte_un_chiffre, singulier

__all__ = ["Vocabulaire", "mots_admis"]


def _masque(mot: str) -> int:
    masque = 0
    for lettre in mot:
        masque |= 1 << (ord(lettre) & 63)
    return masque


class Vocabulaire:

    def __init__(self, mots: Iterable[str]) -> None:
        self.mots = frozenset(mots)
        self._tries = sorted(self.mots)
        self._par_singulier: dict[str, list[str]] = defaultdict(list)
        self._par_longueur: dict[int, list[tuple[str, int]]] = defaultdict(list)
        for mot in self._tries:
            self._par_singulier[singulier(mot)].append(mot)
            self._par_longueur[len(mot)].append((mot, _masque(mot)))

    def __len__(self) -> int:
        return len(self.mots)

    def commencant_par(self, debut: str) -> list[str]:
        return self._tries[bisect_left(self._tries, debut):bisect_left(self._tries, debut + "􏿿")]

    def au_singulier(self, forme: str) -> list[str]:
        return self._par_singulier.get(forme, [])

    def proches(self, terme: str, fautes: int) -> list[str]:
        masque_du_terme = _masque(terme)
        proches: list[str] = []
        for longueur in range(max(LETTRES_MIN_POUR_UNE_FAUTE, len(terme) - fautes), len(terme) + fautes + 1):
            for mot, masque in self._par_longueur.get(longueur, ()):
                if (masque_du_terme & ~masque).bit_count() <= fautes:
                    proches.append(mot)
        return proches


def mots_admis(
    terme: str, vocabulaire: Vocabulaire | Iterable[str], nature: Nature, *,
    debut_permis: bool = False, approche_permise: bool = False, fautes_au_plus: int = FAUTES_AU_PLUS,
    seuil: SeuilDeDebut = SEUIL_DE_R0,
) -> list[tuple[str, Reconnu]]:
    permissions = permissions_de(nature)
    if permissions.valeur_entiere:
        raise ValueError(f"la nature « {nature.value} » se compare entière, pas mot à mot : passer par reconnaitre()")
    if not isinstance(vocabulaire, Vocabulaire):
        vocabulaire = Vocabulaire(vocabulaire)
    pli = plier(terme)
    if not pli:
        return []
    formes = {pli}
    if nature is Nature.NOMBRE and pli.isdecimal():
        formes.add(str(int(pli)))
    candidats: set[str] = {forme for forme in formes if forme in vocabulaire.mots}
    if permissions.pluriel:
        candidats.update(vocabulaire.au_singulier(singulier(pli)))
    if debut_permis and permissions.debut_de_mot:
        for forme in formes:
            if len(forme) >= seuil.plancher:
                candidats.update(vocabulaire.commencant_par(forme))
    if approche_permise and permissions.fautes and not porte_un_chiffre(pli):
        plafond = min(fautes_au_plus, max(fautes for _, fautes in PALIERS_DE_FAUTES))
        if plafond > 0 and len(pli) >= LETTRES_MIN_POUR_UNE_FAUTE:
            candidats.update(vocabulaire.proches(pli, plafond))
    admis = []
    for mot in candidats:
        reconnu = reconnaitre_un_mot_plie(
            pli, mot, nature, debut_permis=debut_permis, approche_permise=approche_permise, fautes_au_plus=fautes_au_plus,
            seuil=seuil,
        )
        if reconnu is not None:
            admis.append((mot, reconnu))
    return sorted(admis, key=lambda paire: (paire[1].mode, paire[1].fautes, paire[0]))
