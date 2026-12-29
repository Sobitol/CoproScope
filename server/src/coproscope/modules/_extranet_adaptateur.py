from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Sequence

from ._extranet_schema import (
    CLOTURE_ATTESTEE,
    CLOTURE_AUCUNE,
    CLOTURE_CONSTATEE,
    CONTENU_NON_VERIFIE,
    ORIGINE_EXTRAIT,
    RUBRIQUE_ECHEC,
    RUBRIQUE_NON_EXPLOREE,
    RUBRIQUE_PARCOURUE,
    emplacement as construire_emplacement,
)


_AUTO_FERMANTS = {"br", "hr", "img", "input", "meta", "link", "source"}


@dataclass
class Noeud:
    tag: str = ""
    attrs: dict[str, str] = field(default_factory=dict)
    enfants: list["Noeud"] = field(default_factory=list)
    texte: str = ""
    parent: "Noeud | None" = None

    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def texte_total(self) -> str:
        morceaux = [self.texte] + [e.texte_total() for e in self.enfants]
        return " ".join(m for m in " ".join(morceaux).split() if m)

    def descendants(self, tag: str = "") -> list["Noeud"]:
        trouves: list[Noeud] = []
        for enfant in self.enfants:
            if not tag or enfant.tag == tag:
                trouves.append(enfant)
            trouves.extend(enfant.descendants(tag))
        return trouves


class _Arbre(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.racine = Noeud(tag="#racine")
        self._pile = [self.racine]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        noeud = Noeud(tag=tag, attrs={k: (v or "") for k, v in attrs}, parent=self._pile[-1])
        self._pile[-1].enfants.append(noeud)
        if tag not in _AUTO_FERMANTS:
            self._pile.append(noeud)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self._pile) - 1, 0, -1):
            if self._pile[i].tag == tag:
                del self._pile[i:]
                return

    def handle_data(self, data: str) -> None:
        if data.strip():
            self._pile[-1].enfants.append(Noeud(tag="#texte", texte=data, parent=self._pile[-1]))


def analyser(html: str) -> Noeud:
    parseur = _Arbre()
    parseur.feed(html or "")
    parseur.close()
    return parseur.racine


@dataclass(frozen=True)
class ProfilEditeur:

    code: str
    rubriques: dict[str, str]
    marqueur_lien: str = "documents/"
    classe_icone: str = "pj"
    cellules_max_groupe: int = 2
    marqueurs_pagination: Sequence[str] = ("pagin", "suivant", "page-suiv")


PROFIL_PAR_DEFAUT = ProfilEditeur(
    code="standard",
    rubriques={
        "ARR": "Arrete des comptes",
        "ASS": "Assemblees generales",
        "CON": "Contrats",
        "DIV": "Documents divers",
        "JUS": "Assignations en justice",
        "REU": "Reunion du conseil syndical",
        "REG": "Reglement de copropriete",
        "DIA": "Documents techniques",
    },
)

PROFILS = {PROFIL_PAR_DEFAUT.code: PROFIL_PAR_DEFAUT}


def _liens(noeud: Noeud, profil: ProfilEditeur) -> list[Noeud]:
    return [
        a
        for a in noeud.descendants("a")
        if profil.marqueur_lien in (a.attrs.get("href") or "")
    ]


def _pagine(racine: Noeud, profil: ProfilEditeur) -> bool:
    for noeud in racine.descendants():
        classe = (noeud.attrs.get("class") or "").lower()
        if any(marqueur in classe for marqueur in profil.marqueurs_pagination):
            return True
    return False


def _total_annonce(racine: Noeud) -> bool:
    import re

    dans_les_lignes = set()
    for ligne in racine.descendants("tr"):
        dans_les_lignes.add(id(ligne))
        for enfant in ligne.descendants():
            dans_les_lignes.add(id(enfant))
    hors_liste = " ".join(
        n.texte for n in racine.descendants()
        if n.texte and id(n) not in dans_les_lignes
    )
    return bool(
        re.search(
            r"\b\d+\s*(documents?|pi[eè]ces?|r[eé]sultats?)\b",
            hors_liste,
            re.I,
        )
    )


def lire_index(
    html: str,
    profil: ProfilEditeur,
    passage_id: str,
    *,
    rubriques_visitees: Sequence[str] | None = None,
) -> dict[str, Any]:
    racine = analyser(html)
    pagine = _pagine(racine, profil)
    if _total_annonce(racine):
        cloture = CLOTURE_ATTESTEE
    elif pagine:
        cloture = CLOTURE_AUCUNE
    else:
        cloture = CLOTURE_CONSTATEE

    blocs: dict[str, Noeud] = {}
    for noeud in racine.descendants():
        for code in profil.rubriques:
            if code in noeud.classes() and code not in blocs:
                blocs[code] = noeud

    rubriques: list[dict[str, str]] = []
    pieces: list[dict[str, str]] = []
    rang = 0

    for code, libelle_rubrique in profil.rubriques.items():
        bloc = blocs.get(code)
        visitee = rubriques_visitees is None or code in rubriques_visitees
        if bloc is None or not visitee:
            rubriques.append(
                {
                    "passage_id": passage_id,
                    "rubrique_code": code,
                    "rubrique_libelle": libelle_rubrique,
                    "etat": RUBRIQUE_NON_EXPLOREE,
                    "cloture": CLOTURE_AUCUNE,
                    "nb_pieces": "0",
                    "motif": "bloc absent de la page" if bloc is None else "non visitee",
                    "doc_id": "",
                    "origine": ORIGINE_EXTRAIT,
                }
            )
            continue

        vues = _lire_bloc(bloc, profil, code, passage_id, depart=rang)
        rang += len(vues)
        pieces.extend(vues)
        etat, motif = _etat_du_bloc(bloc, vues, profil.marqueur_lien)
        rubriques.append(
            {
                "passage_id": passage_id,
                "rubrique_code": code,
                "rubrique_libelle": libelle_rubrique,
                "etat": etat,
                "cloture": cloture if etat == RUBRIQUE_PARCOURUE else CLOTURE_AUCUNE,
                "nb_pieces": str(len(vues)),
                "motif": motif,
                "doc_id": "",
                "origine": ORIGINE_EXTRAIT,
            }
        )

    return {"rubriques": rubriques, "pieces": pieces}


def _etat_du_bloc(
    bloc: Noeud, vues: list[dict[str, str]], marqueur_lien: str = "documents/"
) -> tuple[str, str]:
    if vues:
        return RUBRIQUE_PARCOURUE, ""
    lignes = bloc.descendants("tr")
    texte = bloc.texte_total()
    if not lignes and any(
        marqueur_lien in (a.attrs.get("href") or "")
        for a in bloc.descendants("a")
    ):
        return (
            RUBRIQUE_ECHEC,
            "des liens de document sont presents mais aucune ligne n'a ete lue: "
            "la rubrique sert des pieces sous une forme inconnue, aucune "
            "absence n'est affirmable ici",
        )
    if not lignes and not texte:
        return (
            RUBRIQUE_ECHEC,
            "bloc present mais ni ligne ni texte: rubrique non lue, "
            "aucune absence n'est affirmable ici",
        )
    if not lignes:
        return RUBRIQUE_PARCOURUE, "aucune ligne, texte present"
    return RUBRIQUE_PARCOURUE, "lignes presentes, aucune piece reconnue"


def _lire_bloc(
    bloc: Noeud,
    profil: ProfilEditeur,
    code: str,
    passage_id: str,
    *,
    depart: int,
) -> list[dict[str, str]]:
    groupe = ""
    vues: dict[str, dict[str, str]] = {}
    ordre: list[str] = []
    sans_libelle = 0

    for ligne in bloc.descendants("tr"):
        liens = _liens(ligne, profil)
        cellules = [e for e in ligne.enfants if e.tag in ("td", "th")]
        if not liens:
            if len(cellules) <= profil.cellules_max_groupe:
                texte = ligne.texte_total()
                if texte:
                    groupe = texte
            continue

        nommes = [a for a in liens if profil.classe_icone not in a.classes()]
        libelle = ""
        for a in nommes:
            texte = a.texte_total()
            if texte:
                libelle = texte
                break

        cle, qualite = construire_emplacement(code, groupe, libelle)
        if not libelle:
            sans_libelle += 1
            cle = f"{code}#{depart + len(ordre)}"

        if cle in vues:
            continue
        vues[cle] = {
            "passage_id": passage_id,
            "rubrique_code": code,
            "rang": str(depart + len(ordre)),
            "groupe": groupe,
            "libelle": libelle,
            "emplacement": cle if qualite != "INDETERMINE" else "",
            "emplacement_qualite": qualite,
            "nom_serveur": "",
            "empreinte": "",
            "contenu_etat": CONTENU_NON_VERIFIE,
            "doc_id": "",
            "origine": ORIGINE_EXTRAIT,
        }
        ordre.append(cle)

    return [vues[cle] for cle in ordre]
