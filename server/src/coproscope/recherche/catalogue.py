from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..core import commandes_communes as communes
from ..core.reconnaissance_des_mots import LETTRES_MIN_POUR_UN_DEBUT, Mode, Nature, mots, reconnaitre_un_mot
from .declarations import LUE, Source
from .filtres import VALEURS_AU_PLUS, autres_noms_de_la_valeur, mots_cles_derives, phrases_du_champ
from .lecteur import CONSEIL_SYNDICAL, Lecteur
from .moteur import magasin_du_processus
from .sources import toutes_les_sources
from .vues import VUES, Vue, VueInconnue, verifier

TYPES, VALEURS, MODELE = "types", "valeurs", "modele"
ORDRE_DES_GROUPES = (TYPES, VALEURS, MODELE)
FILTRES, ACTIONS, COMMANDES, CHOIX = "filtres", "actions", "commandes", "choix"
CATALOGUES = (FILTRES, ACTIONS, COMMANDES, CHOIX)
ALIAS_MIN = 2
_LIAISON = frozenset({"du", "de", "des", "d", "la", "le", "les", "l", "a", "au", "aux", "et"})
_DEBUTS = (Mode.EXACT, Mode.PLURIEL, Mode.DEBUT_DE_MOT)


@dataclass(frozen=True)
class EnAttente:

    cle: str
    libelle: str
    raison: str
    reserve_au_conseil: bool = False


EN_ATTENTE_DU_MODELE: tuple[EnAttente, ...] = (
    EnAttente("cles", "Clés de répartition, par famille", "les clés et leurs tantièmes ne sont pas dans le modèle de la recherche"),
    EnAttente("etage", "Étage", "l'étage d'un lot n'est pas dans le modèle de la recherche"),
    EnAttente("voisinage", "Voisins d'un lot", "le voisinage d'un lot n'est pas déclaré : il viendrait des plans"),
    EnAttente("occupation", "Occupation d'un lot", "l'occupation n'est pas dans le modèle de la recherche", reserve_au_conseil=True),
    EnAttente("debiteurs", "Débiteurs et retardataires", "les retards de paiement ne sont pas dans le modèle de la recherche", reserve_au_conseil=True),
    EnAttente("fournisseurs", "Fournisseurs en retard", "les retards de fournisseurs ne sont pas dans le modèle de la recherche"),
)

ACTIONS_DE_L_ECRAN: tuple[tuple[str, str, str], ...] = (
    ("ouvrir", "Ouvrir la fiche", "la page de ce résultat s'ouvre telle quelle"),
)


class ListeInconnue(LookupError):
    pass


class EndroitInconnu(LookupError):
    pass


@dataclass(frozen=True)
class ListeFermee:

    cle: str
    valeurs: Callable[[], tuple[tuple[str, str], ...]]


MUTATIONS_OFFERTES = ("vente", "donation", "succession")


def _mutations() -> tuple[tuple[str, str], ...]:
    from ..modules.fichier_coproprietaires import ecran

    return tuple((cle, ecran.MUTATIONS[cle][:1].upper() + ecran.MUTATIONS[cle][1:]) for cle in MUTATIONS_OFFERTES)


LISTES_FERMEES: tuple[ListeFermee, ...] = (ListeFermee("mutation", _mutations),)

CHOIX_EN_ATTENTE: tuple[EnAttente, ...] = (
    EnAttente("forme", "Forme de la vente", "aucune liste du modèle ne dit les formes d'une vente : la maquette les écrit dans la page"),
    EnAttente("origine", "Origine d'un signalement", "aucune liste du modèle ne dit qui signale un changement de propriétaire : "
                                                       "la maquette l'écrit dans la page"),
)


@dataclass(frozen=True)
class Entree:
    id: str
    sorte: str
    groupe: str
    libelle: str
    nombre: int | None = None
    etat_source: str = ""
    non_renseigne: bool = False
    raison: str = ""
    envoi: Mapping[str, str] | None = None
    alias: str = ""
    alias_affiche: bool = True
    autres_noms: tuple[str, ...] = ()

    def mots_du_libelle(self) -> tuple[str, ...]:
        return mots(self.libelle) + mots(" ".join(self.autres_noms))


def _mots_significatifs(libelle: str) -> list[str]:
    ws = list(mots(libelle))
    return [w for i, w in enumerate(ws) if not (w in _LIAISON and 0 < i < len(ws) - 1)]


def _candidats(libelle: str) -> list[str]:
    ws = _mots_significatifs(libelle) or [libelle]
    longueurs = [len(w) if w.isdecimal() else 1 for w in ws]
    sorties = ["".join(w[:n] for w, n in zip(ws, longueurs))]
    avance = True
    while avance:
        avance = False
        for i in range(len(ws) - 1, -1, -1):
            if longueurs[i] < len(ws[i]):
                longueurs[i] += 1
                sorties.append("".join(w[:n] for w, n in zip(ws, longueurs)))
                avance = True
    plus_longs = [c for c in sorties if len(c) >= ALIAS_MIN]
    return plus_longs or sorties


def _attribuer(entrees: Sequence[Entree]) -> list[Entree]:
    pris: set[str] = set()
    rendues = []
    for entree in entrees:
        candidats = _candidats(entree.libelle)
        alias = next((c for c in candidats if c not in pris), "")
        n = 2
        while not alias:
            essai = f"{candidats[-1]}{n}"
            alias = essai if essai not in pris else ""
            n += 1
        pris.add(alias)
        rendues.append(Entree(**{**entree.__dict__, "alias": alias}))
    return rendues


def _valeurs_lues(sources: Sequence[Source], instance: Any, lecteur: Lecteur, magasin: Any, champ: str) -> tuple[list[str], str]:
    vues: list[str] = []
    etat = ""
    for source in sources:
        if champ not in {c.nom for c in source.champs_filtrables()}:
            continue
        index = magasin.index_de(instance, lecteur, source)
        etat = etat or index.etat.code
        if index.etat.code != LUE:
            continue
        for fiche in index.fiches:
            valeur = str(fiche.valeurs.get(champ) or "").strip()
            if valeur and valeur not in vues:
                vues.append(valeur)
    return vues, etat


def champs_a_deux_valeurs_sans_phrases(instance: Any, lecteur: Lecteur, sources: Sequence[Source], magasin: Any) -> list[str]:
    sans: list[str] = []
    for mot_cle in mots_cles_derives(sources).values():
        if mot_cle.champ is None or phrases_du_champ(sources, mot_cle.champ):
            continue
        valeurs, _ = _valeurs_lues(sources, instance, lecteur, magasin, mot_cle.champ)
        if len(valeurs) == 2:
            sans.append(mot_cle.champ)
    return sans


def entrees_du_catalogue(instance: Any, lecteur: Lecteur, la_vue: Vue, sources: Sequence[Source], magasin: Any) -> list[Entree]:
    par_type = {source.type: source for source in sources}
    de_la_vue = [par_type[t] for t in la_vue.types]
    brutes: list[Entree] = []
    for source in de_la_vue:
        index = magasin.index_de(instance, lecteur, source)
        compte = len(index.fiches) if index.etat.code == LUE else None
        brutes.append(Entree(
            id=f"type:{source.type}", sorte="type", groupe=TYPES, libelle=source.titre, nombre=compte,
            etat_source=index.etat.code, envoi={"nom": "type", "valeur": source.type},
        ))
    for nom, mot_cle in mots_cles_derives(de_la_vue).items():
        if mot_cle.champ is None:
            continue
        valeurs, etat = _valeurs_lues(de_la_vue, instance, lecteur, magasin, mot_cle.champ)
        entete = mot_cle.champ[:1].upper() + mot_cle.champ[1:]
        phrases = phrases_du_champ(de_la_vue, mot_cle.champ)
        if not valeurs or len(valeurs) > VALEURS_AU_PLUS or any(len(v.split()) != 1 for v in valeurs):
            brutes.append(Entree(
                id=f"valeur:{nom}", sorte="valeur", groupe=VALEURS, libelle=entete, etat_source=etat, non_renseigne=True,
                raison="aucune valeur connue à proposer : la source n'en rend pas, ou elle en rend trop", alias_affiche=not phrases,
            ))
            continue
        for valeur in valeurs:
            brutes.append(Entree(
                id=f"valeur:{nom}:{valeur}", sorte="valeur", groupe=VALEURS, libelle=phrases.get(valeur) or f"{entete} {valeur}",
                etat_source=etat, envoi={"nom": nom, "valeur": valeur}, alias_affiche=not phrases,
                autres_noms=autres_noms_de_la_valeur(de_la_vue, mot_cle.champ, valeur),
            ))
    for attente in EN_ATTENTE_DU_MODELE:
        if attente.reserve_au_conseil and lecteur.public != CONSEIL_SYNDICAL:
            continue
        brutes.append(Entree(id=f"modele:{attente.cle}", sorte="modele", groupe=MODELE, libelle=attente.libelle,
                             non_renseigne=True, raison=attente.raison))
    return _attribuer(brutes)


def _rang(mots_tapes: Sequence[str], mots_du_libelle: Sequence[str], alias: str = "") -> int:
    if not mots_tapes:
        return 2
    joint = "".join(mots_tapes)
    if alias and alias == joint:
        return 1
    if alias and alias.startswith(joint):
        return 2
    pire = 2
    for terme in mots_tapes:
        meilleur = 0
        for mot in mots_du_libelle:
            reconnu = reconnaitre_un_mot(terme, mot, Nature.TEXTE, debut_permis=True)
            if reconnu is not None and reconnu.mode in _DEBUTS:
                meilleur = 2
                break
            approche = reconnaitre_un_mot(terme, mot, Nature.TEXTE, approche_permise=True)
            if approche is not None:
                meilleur = 3
        if not meilleur:
            return 0
        pire = max(pire, meilleur)
    return pire


def _poser(classees: Sequence[tuple[int, Entree]], valide: bool) -> str | None:
    posables = [(rang, e) for rang, e in classees if not e.non_renseigne]
    exacts = [e for rang, e in posables if rang == 1]
    if len(exacts) == 1:
        return exacts[0].id
    debuts = [e for rang, e in posables if rang <= 2]
    if len(debuts) == 1:
        return debuts[0].id
    if valide and posables:
        meilleur = min(rang for rang, _ in posables)
        gagnantes = [e for rang, e in posables if rang == meilleur]
        if len(gagnantes) == 1:
            return gagnantes[0].id
    return None


def _en_json(entree: Entree) -> dict[str, Any]:
    return {
        "id": entree.id, "sorte": entree.sorte, "groupe": entree.groupe, "libelle": entree.libelle, "alias": entree.alias,
        "alias_affiche": entree.alias_affiche,
        "nombre": entree.nombre, "etat_source": entree.etat_source, "non_renseigne": entree.non_renseigne,
        "raison": entree.raison, "envoi": dict(entree.envoi) if entree.envoi else None,
    }


def _commandes(endroit: str, tapes: Sequence[str]) -> dict[str, Any]:
    if endroit not in communes.ENDROITS:
        raise EndroitInconnu("endroit inconnu")
    seuil = _sous_le_seuil(tapes)
    classees = [((2 if seuil or not tapes else _rang(tapes, mots(c.nom_ici(endroit)))), c) for c in communes.pour(endroit)]
    entrees = [{**c.en_json(endroit), "libelle": c.nom_ici(endroit)} for rang, c in sorted((x for x in classees if x[0]), key=lambda x: x[0])]
    return {"catalogue": COMMANDES, "pose": None, "endroit": endroit, "sous_le_seuil": seuil, "entrees": entrees}


def _sous_le_seuil(tapes: Sequence[str]) -> bool:
    return bool(tapes) and len("".join(tapes)) < LETTRES_MIN_POUR_UN_DEBUT


def _choix(tapes: Sequence[str], liste: str | None) -> dict[str, Any]:
    choisies = LISTES_FERMEES if liste is None else tuple(une for une in LISTES_FERMEES if une.cle == liste)
    if liste is not None and not choisies and not any(a.cle == liste for a in CHOIX_EN_ATTENTE):
        raise ListeInconnue("liste fermée inconnue")
    sous_le_seuil = _sous_le_seuil(tapes)
    entrees: list[dict[str, Any]] = []
    for une in choisies:
        classees = [((2 if sous_le_seuil or not tapes else _rang(tapes, mots(libelle))), cle, libelle) for cle, libelle in une.valeurs()]
        entrees += [{"id": f"choix:{une.cle}:{cle}", "liste": une.cle, "cle": cle, "libelle": libelle}
                    for rang, cle, libelle in sorted((x for x in classees if x[0]), key=lambda x: x[0])]
    return {"catalogue": CHOIX, "pose": None, "sous_le_seuil": sous_le_seuil, "entrees": entrees,
            "en_attente": [{"liste": a.cle, "libelle": a.libelle, "raison": a.raison} for a in CHOIX_EN_ATTENTE if liste in (None, a.cle)]}


def repondre(
    instance: Any, lecteur: Lecteur, vue: str, catalogue: str, tape: object = "", *, valide: bool = False,
    sources: Sequence[Source] | None = None, vues: Sequence[Vue] | None = None, magasin: Any = None,
    endroit: str = communes.BARRE, liste: str | None = None,
) -> dict[str, Any]:
    sources = tuple(sources) if sources is not None else toutes_les_sources()
    registre = verifier(VUES if vues is None else vues, sources)
    if vue not in registre:
        raise VueInconnue("vue inconnue")
    tapes = mots(str(tape or "")[:80])
    if catalogue == COMMANDES:
        return _commandes(endroit, tapes)
    if catalogue == CHOIX:
        return _choix(tapes, liste)
    if catalogue == ACTIONS:
        classees = [(_rang(tapes, mots(libelle)), (cle, libelle, aide)) for cle, libelle, aide in ACTIONS_DE_L_ECRAN]
        gardees = sorted((c for c in classees if c[0]), key=lambda c: c[0])
        return {"catalogue": ACTIONS, "pose": None, "entrees": [
            {"id": cle, "libelle": libelle, "aide": aide} for _, (cle, libelle, aide) in gardees]}
    magasin = magasin or magasin_du_processus()
    toutes = entrees_du_catalogue(instance, lecteur, registre[vue], sources, magasin)
    classees = [(_rang(tapes, e.mots_du_libelle(), e.alias), e) for e in toutes]
    gardees = sorted((c for c in classees if c[0]), key=lambda c: (ORDRE_DES_GROUPES.index(c[1].groupe), c[0]))
    pose = _poser(gardees, valide) if len("".join(tapes)) >= 2 or valide else None
    return {"catalogue": FILTRES, "pose": pose, "entrees": [_en_json(e) for _, e in gardees]}
