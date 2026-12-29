from __future__ import annotations

import re
from dataclasses import dataclass, field

from ._convocation_calibrage import Signature, calibrer
from ._convocation_motifs import (
    ANALYSE_OFFRES_RE,
    ANNEXE_NUMEROTEE_RE,
    AVIS_CS_AFFIRME_RE,
    CHOIX_ENTREPRISE_RE,
    CLE_REPARTITION_RE,
    CONTESTATION_RE,
    INTRODUCTEUR_QUESTIONS_RE,
    CORPS_DELIBERE_RE,
    CORPS_RESOLUTION_RE,
    DATE_AG_RE,
    ENTREPRISE_AVEC_PRIX_RE,
    ENTREPRISE_SANS_PRIX_RE,
    MAJORITE_RE,
    MONTANT_INTITULE_RE,
    NATURE_CONTESTATION,
    NATURE_REJEU,
    ORDRE_DU_JOUR_RE,
    POINT_RE,
    PORTEE_PARTIELLE,
    PORTEE_TOTALE,
    PRIX_NON_LU,
    PRIX_NON_QUANTIFIE,
    PRIX_QUANTIFIE,
    PRIX_UNITAIRE_RE,
    QUESTIONS_VISEES_RE,
    RESOLUTION_PREFIXE_RE,
    REJEU_RE,
    REJEU_TOTAL_RE,
    SOUS_POINT_RE,
    TOTAL_ANNEXE_RE,
)


@dataclass(frozen=True)
class Point:

    numero: int
    sous_numero: int | None
    objet: str
    page: int

    @property
    def reference(self) -> str:
        return f"{self.numero}-{self.sous_numero}" if self.sous_numero else str(self.numero)


@dataclass
class DevisCite:

    numero: int
    sous_numero: int
    objet: str
    entreprise: str
    montant_ttc: str
    etat_prix: str
    montant_intitule: str
    discordance_intitule_corps: bool
    majorite_annoncee: str
    cle_repartition: str
    avis_cs_affirme: bool
    analyse_offres_affirmee: bool
    page: int

    @property
    def reference(self) -> str:
        return f"{self.numero}-{self.sous_numero}"


@dataclass(frozen=True)
class DeclarationSurAG:

    nature: str
    ag_visee: str
    questions_visees: tuple[str, ...]
    portee: str
    page: int


@dataclass(frozen=True)
class TotalAnnonce:

    annexe: int
    montant: str
    page: int


@dataclass
class Convocation:
    ag_date: str = ""
    points: list[Point] = field(default_factory=list)
    devis: list[DevisCite] = field(default_factory=list)
    declarations: list[DeclarationSurAG] = field(default_factory=list)
    annexes_citees: tuple[int, ...] = ()
    totaux_annonces: list[TotalAnnonce] = field(default_factory=list)
    points_ordre_du_jour: int = 0
    sous_points_ordre_du_jour: int = 0
    projets_delimites: bool = True
    signature: str = ""

    @property
    def sous_points(self) -> list[Point]:
        return [p for p in self.points if p.sous_numero]


def _normalise(valeur: str) -> str:
    return re.sub(r"\s+", " ", valeur or "").strip()


def _montant(brut: str) -> str:
    compact = re.sub(r"[\s\xa0]", "", brut or "")
    decimal = re.search(r"[.,](\d{2})$", compact)
    if not decimal:
        return re.sub(r"[.,]", "", compact)
    entier = re.sub(r"[.,]", "", compact[: decimal.start()])
    return f"{entier}.{decimal.group(1)}"


def _numeros_de(texte: str, signature: Signature | None = None) -> list[int]:
    if signature is not None:
        return [int(m.group(1)) for m in signature.motif.finditer(texte)]
    prefixes = [int(m.group(1)) for m in RESOLUTION_PREFIXE_RE.finditer(texte)]
    if prefixes:
        return prefixes
    return [int(m.group(1)) for m in POINT_RE.finditer(texte)]


def _pages_ordre_du_jour(pages: list[str], signature: Signature | None = None) -> list[int]:
    debut = None
    for index, texte in enumerate(pages):
        if ORDRE_DU_JOUR_RE.search(texte) and 1 in _numeros_de(texte, signature):
            debut = index
            break
    if debut is None:
        return []
    suite = [debut]
    sommet = max(_numeros_de(pages[debut], signature) or [0])
    for index in range(debut + 1, len(pages)):
        numeros = _numeros_de(pages[index], signature)
        if not numeros:
            break
        prolongent = [n for n in numeros if n >= sommet - 2]
        if max(numeros) > sommet and len(prolongent) * 2 >= len(numeros):
            suite.append(index)
            sommet = max(numeros)
        else:
            break
    return suite


def _objet_valide(objet: str) -> bool:
    return len(objet) >= 3 and any(caractere.isalpha() for caractere in objet)


def _objet_suivant(lignes: list[str], depart: int) -> str:
    for ligne in lignes[depart + 1: depart + 3]:
        candidat = _normalise(ligne)
        if len(candidat) < 3:
            continue
        if POINT_RE.match(ligne) or SOUS_POINT_RE.match(ligne):
            break
        return candidat
    return ""


def points_annonces(pages: list[str], signature: Signature | None = None) -> list[Point]:
    trouves: dict[tuple[int, int | None], Point] = {}
    motif_point = signature.motif if signature is not None else POINT_RE
    for index in _pages_ordre_du_jour(pages, signature):
        lignes = pages[index].splitlines()
        for rang, ligne in enumerate(lignes):
            sous_point = SOUS_POINT_RE.match(ligne)
            if sous_point:
                numero = int(sous_point.group(1))
                sous = int(sous_point.group(2))
                objet = _normalise(sous_point.group(3)) or _objet_suivant(lignes, rang)
                if not _objet_valide(objet):
                    continue
                cle = (numero, sous)
                if cle not in trouves or len(objet) > len(trouves[cle].objet):
                    trouves[cle] = Point(numero, sous, objet, index + 1)
                continue
            point = motif_point.match(ligne) or RESOLUTION_PREFIXE_RE.match(ligne)
            if not point:
                continue
            numero = int(point.group(1))
            objet = _normalise(point.group(2)) or _objet_suivant(lignes, rang)
            if not _objet_valide(objet):
                continue
            if re.match(r"^\d{1,2}\s*[-–)]", objet):
                continue
            cle = (numero, None)
            if cle not in trouves or len(objet) > len(trouves[cle].objet):
                trouves[cle] = Point(numero, None, objet, index + 1)
    return sorted(trouves.values(), key=lambda p: (p.numero, p.sous_numero or 0))


def _page_de(pages: list[str], position: int) -> int:
    curseur = 0
    for index, texte in enumerate(pages):
        curseur += len(texte) + 1
        if position < curseur:
            return index + 1
    return len(pages)


def debut_des_projets(pages: list[str]) -> int:
    plein = "\n".join(pages)
    marqueur = CORPS_RESOLUTION_RE.search(plein)
    if marqueur:
        return marqueur.start()
    pages_odj = _pages_ordre_du_jour(pages)
    if pages_odj and pages_odj[-1] + 1 < len(pages):
        return sum(len(texte) + 1 for texte in pages[: pages_odj[-1] + 1])
    return 0


def devis_cites(pages: list[str], depuis: int = 0) -> list[DevisCite]:
    plein = "\n".join(pages)
    debut_projets = depuis
    clotures = [
        (int(m.group(1)), int(m.group(2)), _normalise(m.group(3)), m.start(), m.end())
        for m in SOUS_POINT_RE.finditer(plein)
        if m.start() >= debut_projets and _objet_valide(_normalise(m.group(3)))
    ]
    vus: dict[tuple[int, int], DevisCite] = {}
    lus_dans_un_corps: set[tuple[int, int]] = set()
    for rang, (numero, sous, objet, position, _fin) in enumerate(clotures):
        debut = clotures[rang - 1][4] if rang else 0
        bloc = plein[debut:position + 200]
        entreprise, montant, etat = _lire_prix(bloc, objet)
        cle = (numero, sous)
        corps_lu = CORPS_DELIBERE_RE.search(plein[max(debut, debut_projets):position]) is not None
        if cle in lus_dans_un_corps:
            continue
        if cle in vus and not corps_lu and vus[cle].etat_prix != PRIX_NON_LU:
            continue
        if corps_lu:
            lus_dans_un_corps.add(cle)
        majorite = MAJORITE_RE.search(plein[position:position + 300])
        repartition = CLE_REPARTITION_RE.search(bloc)
        annonce = MONTANT_INTITULE_RE.search(objet)
        montant_intitule = _montant(annonce.group("montant")) if annonce else ""
        vus[cle] = DevisCite(
            numero=numero,
            sous_numero=sous,
            objet=objet,
            entreprise=entreprise,
            montant_ttc=montant,
            etat_prix=etat,
            montant_intitule=montant_intitule,
            discordance_intitule_corps=bool(
                montant and montant_intitule and montant != montant_intitule
            ),
            majorite_annoncee=majorite.group(1) if majorite else "",
            cle_repartition=repartition.group(1) if repartition else "",
            avis_cs_affirme=bool(AVIS_CS_AFFIRME_RE.search(bloc)),
            analyse_offres_affirmee=bool(ANALYSE_OFFRES_RE.search(bloc)),
            page=_page_de(pages, position),
        )
    return sorted(vus.values(), key=lambda d: (d.numero, d.sous_numero))


def _lire_prix(bloc: str, objet: str = "") -> tuple[str, str, str]:
    avec = ENTREPRISE_AVEC_PRIX_RE.search(bloc)
    if avec:
        return _normalise(avec.group("entreprise")), _montant(avec.group("montant")), PRIX_QUANTIFIE
    sans = ENTREPRISE_SANS_PRIX_RE.search(bloc)
    if sans:
        return _normalise(sans.group("entreprise")), "", PRIX_NON_QUANTIFIE
    choix = CHOIX_ENTREPRISE_RE.search(objet)
    if choix:
        return _normalise(choix.group("entreprise")), "", PRIX_NON_QUANTIFIE
    return "", "", PRIX_NON_LU


def declarations_sur_ag(pages: list[str]) -> list[DeclarationSurAG]:
    trouvees: list[DeclarationSurAG] = []
    for index, texte in enumerate(pages):
        aplati = re.sub(r"\s+", " ", texte)
        for correspondance in CONTESTATION_RE.finditer(aplati):
            suite = correspondance.group("suite")
            questions = _questions_visees(suite)
            if not questions:
                continue
            trouvees.append(
                DeclarationSurAG(
                    nature=NATURE_CONTESTATION,
                    ag_visee=_date_visee(suite),
                    questions_visees=questions,
                    portee=PORTEE_PARTIELLE,
                    page=index + 1,
                )
            )
        for correspondance in REJEU_RE.finditer(aplati):
            suite = correspondance.group("suite")
            totale = bool(REJEU_TOTAL_RE.search(suite))
            questions = () if totale else _questions_visees(suite)
            if not totale and not questions:
                continue
            trouvees.append(
                DeclarationSurAG(
                    nature=NATURE_REJEU,
                    ag_visee=_date_visee(suite),
                    questions_visees=questions,
                    portee=PORTEE_TOTALE if totale else PORTEE_PARTIELLE,
                    page=index + 1,
                )
            )
    return trouvees


def _questions_visees(fragment: str) -> tuple[str, ...]:
    annonce = INTRODUCTEUR_QUESTIONS_RE.search(fragment)
    if not annonce:
        return ()
    apres = fragment[annonce.end():]
    avant_date = DATE_AG_RE.split(apres)[0]
    brut = QUESTIONS_VISEES_RE.findall(avant_date)
    return tuple(dict.fromkeys(n for n in brut if len(n.split("-")[0]) <= 3))


def _date_visee(fragment: str) -> str:
    correspondance = DATE_AG_RE.search(fragment)
    if not correspondance:
        return ""
    jour, mois, annee = correspondance.groups()
    return f"{annee}-{mois}-{jour}"


def annexes_citees(pages: list[str]) -> tuple[int, ...]:
    vus: set[int] = set()
    for texte in pages:
        for correspondance in ANNEXE_NUMEROTEE_RE.finditer(texte):
            numero = int(correspondance.group(1))
            if 1 <= numero <= 20:
                vus.add(numero)
    return tuple(sorted(vus))


def totaux_annonces(pages: list[str]) -> list[TotalAnnonce]:
    trouves: list[TotalAnnonce] = []
    for index, texte in enumerate(pages):
        aplati = re.sub(r"\s+", " ", texte)
        for correspondance in TOTAL_ANNEXE_RE.finditer(aplati):
            trouves.append(
                TotalAnnonce(
                    annexe=int(correspondance.group("annexe")),
                    montant=_montant(correspondance.group("montant")),
                    page=index + 1,
                )
            )
    return trouves


def parse_convocation(pages: list[str], ag_date: str = "") -> Convocation:
    signature = calibrer(pages)
    annonces = points_annonces(pages, signature)
    frontiere = debut_des_projets(pages)
    return Convocation(
        ag_date=ag_date,
        points=annonces,
        devis=devis_cites(pages, depuis=frontiere) if frontiere > 0 else [],
        declarations=declarations_sur_ag(pages),
        annexes_citees=annexes_citees(pages),
        totaux_annonces=totaux_annonces(pages),
        points_ordre_du_jour=len([p for p in annonces if not p.sous_numero]),
        sous_points_ordre_du_jour=len([p for p in annonces if p.sous_numero]),
        projets_delimites=frontiere > 0,
        signature=str(signature) if signature else "",
    )
