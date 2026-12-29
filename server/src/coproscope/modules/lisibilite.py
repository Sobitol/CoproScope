from __future__ import annotations

import re

from . import _marqueur_page
from bisect import bisect_right
from dataclasses import dataclass


COLONNE_REFERENTIEL = "text_path"

REFERENTIEL = "staging/text/<doc_id>.native.txt (colonne `text_path`), marqueurs compris"

MARQUEUR_PAGE_RE = _marqueur_page.MARQUEUR_RE

PAGE_INCONNUE = 0

SEUIL_CAR_PAR_PAGE = 150

LISIBLE = "LISIBLE"
ILLISIBLE = "ILLISIBLE"
INDETERMINE = "INDETERMINE"


@dataclass(frozen=True)
class Projection:

    texte: str
    tranches: tuple[tuple[int, int, int], ...]
    bornes_de_page: tuple[int, ...]

    def position_referentiel(self, decalage: int) -> int:
        if not 0 <= decalage <= len(self.texte):
            raise ValueError(
                f"decalage {decalage} hors de la projection (0 a {len(self.texte)})"
            )
        if not self.tranches:
            raise ValueError(
                "projection vide: aucune position du referentiel ne lui correspond"
            )
        debuts = [tranche[0] for tranche in self.tranches]
        rang = bisect_right(debuts, decalage) - 1
        debut_projete, debut_referentiel, _ = self.tranches[rang]
        return debut_referentiel + (decalage - debut_projete)

    def page(self, decalage: int) -> int:
        return self.page_du_referentiel(self.position_referentiel(decalage))

    def page_du_referentiel(self, position: int) -> int:
        rang = bisect_right(self.bornes_de_page, position)
        return rang if rang else PAGE_INCONNUE


def projeter(brut: str) -> Projection:
    source = brut or ""
    conservees: list[tuple[int, int]] = []
    bornes_de_page: list[int] = []
    curseur = 0
    for marqueur in MARQUEUR_PAGE_RE.finditer(source):
        bornes_de_page.append(marqueur.start())
        if marqueur.start() > curseur:
            conservees.append((curseur, marqueur.start()))
        curseur = marqueur.end()
    if curseur < len(source):
        conservees.append((curseur, len(source)))

    concatene = "".join(source[debut:fin] for debut, fin in conservees)
    if not concatene.strip():
        return Projection("", (), tuple(bornes_de_page))
    a_rogner = len(concatene) - len(concatene.lstrip())
    for index, (debut, fin) in enumerate(conservees):
        if a_rogner < fin - debut:
            conservees = [(debut + a_rogner, fin), *conservees[index + 1 :]]
            break
        a_rogner -= fin - debut
    a_rogner = len(concatene) - len(concatene.rstrip())
    for index in range(len(conservees) - 1, -1, -1):
        debut, fin = conservees[index]
        if a_rogner < fin - debut:
            conservees = [*conservees[:index], (debut, fin - a_rogner)]
            break
        a_rogner -= fin - debut

    tranches: list[tuple[int, int, int]] = []
    curseur_projete = 0
    for debut, fin in conservees:
        tranches.append((curseur_projete, debut, fin - debut))
        curseur_projete += fin - debut
    return Projection(
        "".join(source[debut:fin] for debut, fin in conservees),
        tuple(tranches),
        tuple(bornes_de_page),
    )


def pages_du_referentiel(brut: str) -> list[str]:
    source = brut or ""
    if not source:
        return []
    bornes = list(MARQUEUR_PAGE_RE.finditer(source))
    if not bornes or source[: bornes[0].start()].strip():
        return [source]
    return [
        source[borne.end() : bornes[rang + 1].start() if rang + 1 < len(bornes) else len(source)]
        for rang, borne in enumerate(bornes)
    ]


def texte_utile(brut: str) -> str:
    return projeter(brut).texte


def densite(brut: str, pages: int) -> float:
    if not pages or pages < 1:
        return 0.0
    return len(texte_utile(brut)) / pages


def verdict(brut: str, pages: int) -> str:
    utile = texte_utile(brut)
    if not pages or pages < 1:
        return LISIBLE if utile else INDETERMINE
    return LISIBLE if densite(brut, pages) >= SEUIL_CAR_PAR_PAGE else ILLISIBLE


SECONDES_PAR_PAGE = 5


def _duree_estimee(pages: int) -> str:
    secondes = max(pages, 1) * SECONDES_PAR_PAGE
    if secondes < 60:
        return "moins d'une minute"
    minutes = round(secondes / 60)
    return f"environ {minutes} minute{'s' if minutes > 1 else ''}"


def demande_utilisateur(nom: str, pages: int, brut: str = "") -> dict[str, object]:
    car = len(texte_utile(brut))
    return {
        "titre": f"« {nom} » n'est pas encore lu",
        "constat": (
            f"Ce document fait {pages} page{'s' if pages > 1 else ''} et CoproScope "
            f"n'y a trouvé aucun texte exploitable ({car} caractères). "
            "Il s'agit très probablement d'un document scanné : les pages "
            "sont des images, pas du texte."
        ),
        "remede": (
            "La reconnaissance optique de caractères, ou OCR, transforme ces "
            "images en texte lisible par la machine. Le document d'origine n'est "
            "jamais modifié : le texte reconnu est écrit à côté."
        ),
        "confidentialite": (
            "Le traitement se fait entièrement sur votre ordinateur. Aucun "
            "document n'est envoyé sur internet."
        ),
        "duree": f"Cela prendra {_duree_estimee(pages)} pour ce document.",
        "question": "Voulez-vous lancer la reconnaissance de texte ?",
        "pages": pages,
        "caracteres_trouves": car,
    }


TABLE_DECISIONS = "lisibilite_decisions"
CLES_DECISIONS = ("doc_id", "origine")
CHAMPS_DECISIONS = (
    "doc_id",
    "origine",
    "decision",
    "decide_le",
    "pages",
    "caracteres_avant",
    "nom",
)

ACCEPTE = "ACCEPTE"
REFUSE = "REFUSE"


def enregistrer_decision(instance, doc_id: str, decision: str, *, nom: str = "",
                         pages: int = 0, caracteres: int = 0, horodatage: str = "") -> None:
    from datetime import datetime, timezone

    from ..vault.gouvernance_store import ORIGINE_CORRIGE, remplacer_pour_documents

    ligne = {
        "doc_id": doc_id,
        "origine": ORIGINE_CORRIGE,
        "decision": decision,
        "decide_le": horodatage or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pages": str(pages),
        "caracteres_avant": str(caracteres),
        "nom": nom,
    }
    remplacer_pour_documents(
        instance, CHAMPS_DECISIONS, [ligne], [doc_id],
        table=TABLE_DECISIONS, cles=CLES_DECISIONS,
    )


def decisions(instance) -> dict[str, str]:
    from ..vault.gouvernance_store import lire

    lignes = lire(instance, table=TABLE_DECISIONS, ordre="decide_le DESC")
    return {ligne["doc_id"]: ligne.get("decision", "") for ligne in lignes if ligne.get("doc_id")}


def refus_dates(instance) -> dict[str, str]:
    from ..vault.gouvernance_store import lire

    lignes = lire(instance, table=TABLE_DECISIONS, ordre="decide_le DESC")
    return {
        ligne["doc_id"]: ligne.get("decide_le", "")
        for ligne in lignes
        if ligne.get("doc_id") and ligne.get("decision") == REFUSE
    }
