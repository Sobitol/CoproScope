from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from ..core.reconnaissance_des_mots import APPROCHANTS_AU_PLUS, Correspondance, Mode, RequeteLue, reconnaitre
from ..core.vocabulaire_des_mots import mots_admis
from .declarations import Source
from .index_memoire import JOUR, IndexDeSource, Magasin

TAILLE_DU_PREMIER_LOT = 16
CROISSANCE_DES_LOTS = 4
JUGEES_AU_P99_DECLAREES = 100


class PaliersIncoherents(RuntimeError):
    pass


@dataclass(frozen=True)
class Palier:

    mode: Mode
    expression: str
    borne: tuple[Any, ...]


@dataclass(frozen=True)
class Jugement:
    correspondances: tuple[Correspondance, ...]
    total: int
    approchants_coupes: bool
    au_moins: bool
    juges: int


def clef_de_rang(correspondance: Correspondance, source: Source) -> tuple[Any, ...]:
    raisons = correspondance.raisons
    modes = tuple(sorted((r.mode for r in raisons), reverse=True))
    return (modes[0], modes, sum(r.fautes for r in raisons), tuple(-source.champ(r.champ).poids for r in raisons))


def _clef_des_approchants(correspondance: Correspondance) -> tuple[Any, ...]:
    modes = tuple(sorted((r.mode for r in correspondance.raisons), reverse=True))
    return (modes, sum(r.fautes for r in correspondance.raisons))


def plan_progressif(index: IndexDeSource, lue: RequeteLue, en_cours_de_frappe: bool) -> Iterator[Palier]:
    yield from plan_des_paliers(index, lue, en_cours_de_frappe, False)
    for palier in plan_des_paliers(index, lue, en_cours_de_frappe, True):
        if palier.mode is Mode.APPROCHANT:
            yield palier


def plan_des_paliers(index: IndexDeSource, lue: RequeteLue, en_cours_de_frappe: bool,
                     avec_approchants: bool = True) -> tuple[Palier, ...]:
    termes = lue.termes_a_comparer(en_cours_de_frappe)
    mots: list[dict[Mode, dict[int, int]]] = []
    valeurs = index.numeros_des_valeurs(lue)
    for rang, terme, debut in termes:
        par_mode: dict[Mode, dict[int, int]] = {mode: {} for mode in Mode}
        for numero in valeurs.get(rang, ()):
            par_mode[Mode.EXACT][numero] = 0
        for nature in index.natures:
            for mot, reconnu in mots_admis(terme, index.vocabulaires[nature], nature, debut_permis=debut,
                                           approche_permise=avec_approchants, seuil=lue.seuil):
                numero = index.numero(nature.value, mot)
                fautes = par_mode[reconnu.mode].get(numero)
                par_mode[reconnu.mode][numero] = reconnu.fautes if fautes is None else min(fautes, reconnu.fautes)
        if avec_approchants and not any(par_mode.values()):
            return ()
        mots.append(par_mode)
    jours = []
    for rangs, jour in lue.dates:
        numero = index.numero(JOUR, jour.isoformat())
        if numero is None:
            return ()
        jours.append((rangs, numero))
    if not mots and not jours:
        return ()

    nombre = len(lue.termes)
    rangs_de_mots = [rang for rang, _, _ in termes]
    rangs_de_jours = sorted({rang for rangs, _ in jours for rang in rangs})
    meilleur = [Mode.EXACT] * nombre
    for rang, par_mode in zip(rangs_de_mots, mots):
        meilleur[rang] = min((mode for mode in Mode if par_mode[mode]), default=Mode.APPROCHANT)
    poids_des_jours = {rang: 0 for rang in rangs_de_jours}
    for rangs, numero in jours:
        for rang in rangs:
            poids_des_jours[rang] = min(poids_des_jours[rang], -index.poids_le_plus_fort((numero,)))

    paliers: list[Palier] = []
    cumul: list[set[int]] = [set() for _ in mots]
    derniere = None
    for mode in Mode:
        for ensemble, par_mode in zip(cumul, mots):
            ensemble.update(par_mode[mode])
        eligibles = [rang for rang, par_mode in zip(rangs_de_mots, mots) if par_mode[mode]]
        if mode is Mode.EXACT:
            eligibles += rangs_de_jours
        if not eligibles or any(not ensemble for ensemble in cumul):
            continue
        clauses = ["(" + " OR ".join(f"w{numero}" for numero in sorted(ensemble)) + ")" for ensemble in cumul]
        clauses += [f"w{numero}" for _, numero in jours]
        expression = " AND ".join(clauses)
        if expression == derniere:
            continue
        derniere = expression
        faible = max(eligibles, key=lambda rang: meilleur[rang])
        modes = (mode, *sorted((meilleur[rang] for rang in range(nombre) if rang != faible), reverse=True))
        fautes = 0
        if mode is Mode.APPROCHANT:
            fautes = sum(min(par_mode[mode].values()) for rang, par_mode in zip(rangs_de_mots, mots) if meilleur[rang] is mode)
            if not any(meilleur[rang] is mode for rang in rangs_de_mots):
                fautes += min(min(par_mode[mode].values()) for par_mode in mots if par_mode[mode])
        poids = [0] * nombre
        for rang, ensemble in zip(rangs_de_mots, cumul):
            poids[rang] = -index.poids_le_plus_fort(ensemble)
        for rang, valeur in poids_des_jours.items():
            poids[rang] = valeur
        paliers.append(Palier(mode, expression, (mode, modes, fautes, tuple(poids))))
    return tuple(paliers)


def _assez(tenues: list, approchants: list, palier: Palier, combien: int) -> bool:
    if len(tenues) >= combien and tenues[combien - 1][0] <= palier.borne:
        return True
    return (palier.mode is Mode.APPROCHANT and len(approchants) >= APPROCHANTS_AU_PLUS
            and approchants[APPROCHANTS_AU_PLUS - 1][0] <= palier.borne[1:3])


def juger(
    index: IndexDeSource, magasin: Magasin, texte: str | RequeteLue, en_cours_de_frappe: bool, combien: int,
    plan: Iterable[Palier],
) -> Jugement:
    source = index.source
    vus: set[int] = set()
    tenues: list[tuple[Any, int, Correspondance]] = []
    approchants: list[tuple[Any, int, Correspondance]] = []
    non_approchants = approchants_vus = juges = 0
    coupe_vu = tronque = False
    for palier in plan:
        limite, depuis, fini = TAILLE_DU_PREMIER_LOT, 0, False
        while not fini:
            bruts = magasin.rangs_du_palier(index, palier.expression, depuis, limite)
            fini = len(bruts) < limite
            if bruts:
                depuis = bruts[-1] + 1
            lot = [rang for rang in bruts if rang not in vus]
            limite *= CROISSANCE_DES_LOTS
            if not lot:
                continue
            vus.update(lot)
            juges += len(lot)
            reconnues = reconnaitre(texte, [index.candidat(rang) for rang in lot], en_cours_de_frappe=en_cours_de_frappe)
            for correspondance in reconnues.correspondances:
                if correspondance.palier is not palier.mode:
                    raise PaliersIncoherents("un palier rend une fiche que R0 classe à un autre palier")
            if palier.mode is Mode.APPROCHANT:
                approchants_vus += len(reconnues.correspondances)
                coupe_vu = coupe_vu or reconnues.approchants_coupes
                approchants += [(_clef_des_approchants(c), int(c.cle), c) for c in reconnues.correspondances]
                approchants = sorted(approchants, key=lambda element: element[:2])[:APPROCHANTS_AU_PLUS]
            else:
                non_approchants += len(reconnues.correspondances)
                tenues += [(clef_de_rang(c, source), int(c.cle), c) for c in reconnues.correspondances]
                tenues = sorted(tenues, key=lambda element: element[:2])[:combien]
            if _assez(tenues, approchants, palier, combien):
                tronque = not (fini and palier.mode is Mode.APPROCHANT)
                break
        else:
            if palier.mode is not Mode.APPROCHANT and len(tenues) >= combien:
                tronque = True
                break
            continue
        break
    finales = tenues + [(clef_de_rang(c, source), rang, c) for _, rang, c in approchants]
    finales.sort(key=lambda element: element[:2])
    comptes = APPROCHANTS_AU_PLUS if coupe_vu else min(approchants_vus, APPROCHANTS_AU_PLUS)
    return Jugement(
        tuple(c for _, _, c in finales[:combien]), non_approchants + comptes,
        coupe_vu or approchants_vus > APPROCHANTS_AU_PLUS, tronque, juges,
    )
