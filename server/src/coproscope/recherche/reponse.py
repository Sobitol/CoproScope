from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CHAMP_NON_AFFICHE = "un champ non affiché"
INDEX_FTS5, INDEX_BALAYAGE, INDEX_AUCUN = "fts5", "balayage", "aucun"


@dataclass(frozen=True)
class RaisonRendue:
    champ: str
    mode: str


@dataclass(frozen=True)
class Resultat:
    type: str
    id: str
    libelle: str
    detail: str
    lien: str
    raisons: tuple[RaisonRendue, ...]
    approchant: bool
    surlignage: tuple[tuple[int, int], ...] = ()
    force: tuple[object, ...] = field(default=(), repr=False, compare=False)
    par_un_nom: bool = False
    par_une_reference: bool = False


@dataclass(frozen=True)
class Groupe:
    type: str
    titre: str
    resultats: tuple[Resultat, ...]
    total: int
    approchants_coupes: bool = False
    au_moins: bool = False


@dataclass(frozen=True)
class Lecture:

    sorte: str
    debut: int
    fin: int
    cibles: tuple[str, ...] = ()
    titres: tuple[str, ...] = ()


@dataclass(frozen=True)
class EtatRendu:
    source: str
    type: str
    etat: str
    raison: str = ""


def _lecture_en_json(lecture: Lecture) -> dict[str, Any]:
    return {"sorte": lecture.sorte, "debut": lecture.debut, "fin": lecture.fin, "cibles": list(lecture.cibles), "titres": list(lecture.titres)}


@dataclass(frozen=True)
class Reponse:
    vue: str
    index: str
    groupes: tuple[Groupe, ...] = ()
    sources: tuple[EtatRendu, ...] = ()
    coupee: bool = False
    sous_le_seuil: bool = False
    filtres: tuple[str, ...] = ()
    mots_cles_inconnus: int = 0
    valeurs_inconnues: tuple[dict[str, Any], ...] = ()
    plus_lente: bool = False
    cas_vide: str = ""
    non_lus: tuple[tuple[str, str], ...] = ()
    extras: dict[str, Any] = field(default_factory=dict)
    lectures: tuple[Lecture, ...] = ()
    propositions: tuple[Lecture, ...] = ()
    mots_sans_reponse: tuple[tuple[int, int], ...] = ()
    combinaison: tuple[tuple[str, int], ...] = ()
    cherche: dict[str, Any] | None = None

    def en_json(self) -> dict[str, Any]:
        return {
            "vue": self.vue,
            "index": self.index,
            "plus_lente": self.plus_lente,
            "coupee": self.coupee,
            "sous_le_seuil": self.sous_le_seuil,
            "cas_vide": self.cas_vide,
            "filtres": list(self.filtres),
            "mots_cles_inconnus": self.mots_cles_inconnus,
            "valeurs_inconnues": list(self.valeurs_inconnues),
            "non_lus": [{"type": type_, "titre": titre} for type_, titre in self.non_lus],
            "lectures": [_lecture_en_json(lecture) for lecture in self.lectures],
            "propositions": [_lecture_en_json(lecture) for lecture in self.propositions],
            "mots_sans_reponse": [{"debut": debut, "fin": fin} for debut, fin in self.mots_sans_reponse],
            "cherche": self.cherche,
            "combinaison": {
                "entre_valeurs": "ou", "entre_filtres": "et",
                "filtres": [{"nom": nom, "valeurs": valeurs} for nom, valeurs in self.combinaison],
            },
            "groupes": [
                {
                    "type": groupe.type, "titre": groupe.titre, "total": groupe.total,
                    "au_moins": groupe.au_moins, "approchants_coupes": groupe.approchants_coupes,
                    "resultats": [
                        {
                            "type": r.type, "id": r.id, "libelle": r.libelle, "detail": r.detail, "lien": r.lien,
                            "raisons": [{"champ": raison.champ, "mode": raison.mode} for raison in r.raisons],
                            "approchant": r.approchant,
                            "surlignage": [[debut, fin] for debut, fin in r.surlignage],
                        }
                        for r in groupe.resultats
                    ],
                }
                for groupe in self.groupes
            ],
            "sources": [
                {"source": e.source, "type": e.type, "etat": e.etat, "raison": e.raison} for e in self.sources
            ],
        }
