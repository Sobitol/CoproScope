from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from ..core.reconnaissance_des_mots import (
    LONGUEUR_MAXIMALE_REQUETE,
    Mode,
    Nature,
    SeuilDeDebut,
    lire_la_requete,
    reconnaitre,
)
from dataclasses import replace

from . import abreviations, calcul, grammaire, lectures, ordre, positions, signes
from . import filtres as filtres_mod
from .declarations import ABSENTE, ILLISIBLE, JOURNAL, LUE, VIDE, Etat, Source, raison_de
from . import paliers
from .index_memoire import IndexDeSource, IndexIndisponible, IndexReconstruit, Magasin
from .lecteur import Lecteur
from .reponse import (
    CHAMP_NON_AFFICHE,
    INDEX_AUCUN,
    INDEX_BALAYAGE,
    INDEX_FTS5,
    EtatRendu,
    Groupe,
    Lecture,
    RaisonRendue,
    Reponse,
    Resultat,
)
from .seuil_de_vue import seuil_de_la_vue
from .sources import toutes_les_sources
from .vues import VUES, Vue, VueInconnue, verifier

ECARTEE = "ecartee"
_MAGASIN_DU_PROCESSUS: list[Magasin] = []


def magasin_du_processus() -> Magasin:
    if not _MAGASIN_DU_PROCESSUS:
        _MAGASIN_DU_PROCESSUS.append(Magasin())
    return _MAGASIN_DU_PROCESSUS[0]


def chercher(
    instance: Any, lecteur: Lecteur, vue: str, texte: object, filtres: Mapping[str, str] | None = None, *,
    en_cours_de_frappe: bool = False, sources: Sequence[Source] | None = None, vues: Sequence[Vue] | None = None,
    magasin: Magasin | None = None, par_paliers: bool = True, en_clair: bool = False, jour: date | None = None,
) -> Reponse:
    sources = tuple(sources) if sources is not None else toutes_les_sources()
    registre = verifier(VUES if vues is None else vues, sources)
    if vue not in registre:
        raise VueInconnue("vue inconnue")
    magasin = magasin or magasin_du_processus()
    la_vue = registre[vue]
    if not la_vue.types:
        return Reponse(vue=vue, index=INDEX_AUCUN, cas_vide="non_lu", non_lus=la_vue.non_lus)
    par_type = {source.type: source for source in sources}
    sources_de_la_vue = [par_type[type_] for type_ in la_vue.types]
    mode_d_index = INDEX_FTS5 if magasin.fts5 else INDEX_BALAYAGE

    brut = "" if texte is None else str(texte)
    coupee = len(brut) > LONGUEUR_MAXIMALE_REQUETE
    connus = filtres_mod.mots_cles_derives(sources_de_la_vue)
    tapee = brut[:LONGUEUR_MAXIMALE_REQUETE]
    sans_signe, filtres_de_signe, signes_de_type = abreviations.lire_les_signes_de_type(grammaire.masquer_les_guillemets(tapee), sources_de_la_vue)
    restant, tapes, mots_cles_inconnus = filtres_mod.lire_les_filtres(sans_signe, connus)
    restant = grammaire.rendre_les_guillemets(restant, tapee)
    actifs = [filtres_mod.Filtre(nom, valeur) for nom, valeur in la_vue.filtres_poses.items()] + filtres_de_signe + tapes
    for nom, valeur in (filtres or {}).items():
        if filtres_mod.nom_de_mot_cle(str(nom)) in connus:
            actifs.append(filtres_mod.Filtre(filtres_mod.nom_de_mot_cle(str(nom)), str(valeur)))
        else:
            mots_cles_inconnus += 1

    lus = signes.lus_pour(sources_de_la_vue)

    def champ_de_la_valeur(mot: str) -> str | None:
        indexes = [magasin.index_de(instance, lecteur, s) for s in sources_de_la_vue]
        return lectures.champ_de_la_valeur(mot, [i for i in indexes if i.etat.code == LUE], connus)

    seuil = seuil_de_la_vue(la_vue, instance)
    lecture = grammaire.lire(restant, lus=lus, valeur_de_filtre=champ_de_la_valeur)
    composee = not lecture.simple
    a_lire = lecture.texte_des_positifs if composee else restant
    lue = lire_la_requete(a_lire, seuil)
    coupee = coupee or lue.tronquee
    types_permis, valeurs_inconnues = _types_permis(actifs, sources_de_la_vue)
    dites = [Lecture("type_par_signe", positions.unites_js(tapee, s.debut), positions.unites_js(tapee, s.fin), (s.type,)) for s in signes_de_type]
    propositions: tuple[Lecture, ...] = ()
    seul_fini = en_cours_de_frappe and lue.dernier_complet and len(lue.termes) == 1
    if (len(lue.termes) > 1 or seul_fini) and (not composee or lecture.tete_libre):
        lu = lectures.lire_le_mot_de_tete(
            a_lire, tapee, lue, positions.places_des_termes(a_lire, lue), sources_de_la_vue,
            lambda: [magasin.index_de(instance, lecteur, s) for s in sources_de_la_vue if s.type in types_permis], connus,
            a_un_type=any(f.nom == filtres_mod.TYPE for f in actifs), en_clair=en_clair, seul_fini=seul_fini)
        propositions = lu.propositions
        if lu.retire:
            restant = "".join(" " if lu_c != lue_c else tapee_c for lue_c, lu_c, tapee_c in zip(a_lire, lu.texte, restant))
            actifs, dites = actifs + list(lu.filtres), dites + list(lu.lectures)
            lecture = grammaire.lire(restant, lus=lus, valeur_de_filtre=champ_de_la_valeur)
            composee = not lecture.simple
            a_lire = lecture.texte_des_positifs if composee else restant
            lue = lire_la_requete(a_lire, seuil)
            types_permis, valeurs_inconnues = _types_permis(actifs, sources_de_la_vue)
    lue_des_mots = lire_la_requete(lecture.texte_des_mots, seuil) if composee else lue
    titre_de = {s.type: s.titre for s in sources_de_la_vue}

    def titree(lecture: Lecture) -> Lecture:
        return replace(lecture, titres=tuple(titre_de.get(c, "") for c in lecture.cibles))

    entete = dict(vue=vue, index=mode_d_index, coupee=coupee, mots_cles_inconnus=mots_cles_inconnus,
                  plus_lente=mode_d_index == INDEX_BALAYAGE, lectures=tuple(titree(d) for d in dites),
                  propositions=tuple(titree(p) for p in propositions),
                  non_lus=la_vue.non_lus)
    appliques = tuple(f.nom for f in actifs)
    nombres: dict[str, int] = {}
    for nom in appliques:
        nombres[nom] = nombres.get(nom, 0) + 1
    entete.update(filtres=appliques, valeurs_inconnues=tuple(valeurs_inconnues), combinaison=tuple(nombres.items()))
    if composee:
        entete["cherche"] = lecture.en_json(lambda place: positions.unites_js(tapee, place), signes.phrases_pour(sources_de_la_vue))

    if (lecture.arbre is None) if composee else not lue.termes:
        if la_vue.liste_a_l_ouverture and not actifs:
            return _la_liste_a_l_ouverture(instance, lecteur, magasin, la_vue, sources_de_la_vue, entete)
        return Reponse(**entete, groupes=(), sources=(), cas_vide="requete_vide")
    if en_cours_de_frappe and lue_des_mots.termes and not lue_des_mots.seuil.atteint_par(lue_des_mots.termes):
        return Reponse(**entete, groupes=(), sources=(), sous_le_seuil=True, cas_vide="sous_le_seuil")
    jour = jour or date.today()

    groupes, etats, jugees, index_lus = [], [], {}, []
    for source in sources_de_la_vue:
        if source.type not in types_permis or not _porte_les_champs(source, actifs, connus) or (
                composee and calcul.a_besoin_d_un_champ(lecture.arbre, source)):
            etats.append(EtatRendu(source.cle, source.type, ECARTEE, "écartée par un filtre"))
            continue
        index = magasin.index_de(instance, lecteur, source)
        index_lus.append(index)
        etat = index.etat
        resultats, total, coupes, au_moins = (), 0, False, False
        if etat.code == LUE:
            try:
                resultats, total, coupes, au_moins, jugees[source.type] = (
                    _juger_la_requete_composee(index, magasin, lecture, en_cours_de_frappe, actifs, connus, la_vue, jour, seuil) if composee else
                    _juger(index, magasin, lue, en_cours_de_frappe, actifs, connus, la_vue, par_paliers))
            except IndexIndisponible as erreur:
                etat = Etat(ILLISIBLE, str(erreur))
        etats.append(EtatRendu(source.cle, source.type, etat.code, etat.raison))
        resultats = tuple(replace(r, surlignage=positions.surlignage(r.libelle, lue, en_cours_de_frappe)) for r in resultats)
        groupes.append(Groupe(source.type, source.titre, resultats, total, coupes, au_moins))
    cas_vide = _cas_vide(groupes, etats)
    sans = positions.mots_sans_reponse(a_lire, lue, en_cours_de_frappe, index_lus, tapee) if cas_vide == "rien_trouve" else ()
    return Reponse(**entete, groupes=ordre.ranger_les_groupes(groupes, lue), sources=tuple(etats), cas_vide=cas_vide,
                   extras={"candidats_juges": jugees}, mots_sans_reponse=sans)


def _la_liste_a_l_ouverture(instance: Any, lecteur: Lecteur, magasin: Magasin, vue: Vue, sources: Sequence[Source],
                           entete: Mapping[str, Any]) -> Reponse:
    groupes, etats = [], []
    for source in sources:
        index = magasin.index_de(instance, lecteur, source)
        resultats, total = (), 0
        if index.etat.code == LUE:
            total = len(index.fiches)
            resultats = tuple(
                Resultat(type=source.type, id=f"{source.type}:{f.cle}", libelle=f.libelle, detail=f.detail, lien=f.lien,
                         raisons=(), approchant=False)
                for f in index.fiches[: vue.suggestions_par_type])
        etats.append(EtatRendu(source.cle, source.type, index.etat.code, index.etat.raison))
        groupes.append(Groupe(source.type, source.titre, resultats, total, False, False))
    return Reponse(**entete, groupes=tuple(groupes), sources=tuple(etats), cas_vide=_cas_vide(groupes, etats))


def _juger_la_requete_composee(index: IndexDeSource, magasin: Magasin, lecture: grammaire.Lecture, en_cours_de_frappe: bool,
                               actifs: Sequence[filtres_mod.Filtre], connus: Mapping[str, filtres_mod.MotCle], vue: Vue, jour: date,
                               seuil: SeuilDeDebut):
    gardes = filtres_mod.garder_les_rangs(index, range(len(index.fiches)), filtres_mod.valeurs_par_champ(actifs, connus))
    correspondances, total, coupes, juges = calcul.juger(
        index, magasin, lecture, en_cours_de_frappe, frozenset(gardes), jour, vue.suggestions_par_type, seuil)
    return tuple(_resultat(index, c) for c in correspondances), total, coupes, False, juges


def _types_permis(actifs: Sequence[filtres_mod.Filtre], sources: Sequence[Source]) -> tuple[set[str], list[dict[str, Any]]]:
    types = {source.type for source in sources}
    inconnues: list[dict[str, Any]] = []
    demandes: set[str] = set()
    a_filtre = False
    for filtre in actifs:
        if filtre.nom != filtres_mod.TYPE:
            continue
        designes = filtres_mod.types_demandes(filtre.valeur, sources)
        if designes:
            a_filtre, demandes = True, demandes | designes
        else:
            inconnues.append({"filtre": filtres_mod.TYPE, "valeurs_connues": sorted(source.nom_du_type for source in sources)})
    return (types & demandes if a_filtre else types), inconnues


def _porte_les_champs(source: Source, actifs: Sequence[filtres_mod.Filtre], connus: Mapping[str, filtres_mod.MotCle]) -> bool:
    noms = {champ.nom for champ in (*source.champs, *source.facettes)}
    return all(connus[f.nom].champ in noms for f in actifs if connus[f.nom].champ is not None)


def _a_un_filtre_de_champ(actifs: Sequence[filtres_mod.Filtre], connus: Mapping[str, filtres_mod.MotCle]) -> bool:
    return any(connus[f.nom].champ is not None for f in actifs)


def _juger(index: IndexDeSource, magasin: Magasin, lue: Any, en_cours_de_frappe: bool,
           actifs: Sequence[filtres_mod.Filtre], connus: Mapping[str, filtres_mod.MotCle], vue: Vue, par_paliers: bool):
    if par_paliers and index.table is not None and not _a_un_filtre_de_champ(actifs, connus):
        try:
            jugement = paliers.juger(index, magasin, lue, en_cours_de_frappe, vue.suggestions_par_type,
                                     paliers.plan_progressif(index, lue, en_cours_de_frappe))
        except (paliers.PaliersIncoherents, IndexReconstruit) as erreur:
            JOURNAL.warning("recherche par paliers abandonnée pour la source %s (%s) : toutes les fiches sont jugées",
                            index.source.cle, type(erreur).__name__)
        else:
            resultats = tuple(_resultat(index, c) for c in jugement.correspondances)
            return resultats, jugement.total, jugement.approchants_coupes, jugement.au_moins, jugement.juges
    rangs = magasin.rangs_candidats(index, lue, en_cours_de_frappe)
    gardes = filtres_mod.garder_les_rangs(index, rangs, filtres_mod.valeurs_par_champ(actifs, connus))
    candidats = [index.candidat(rang) for rang in gardes]
    reconnues = reconnaitre(lue, candidats, en_cours_de_frappe=en_cours_de_frappe)
    source = index.source
    rangees = sorted(reconnues.correspondances, key=lambda c: paliers.clef_de_rang(c, source))
    resultats = tuple(_resultat(index, correspondance) for correspondance in rangees[: vue.suggestions_par_type])
    return resultats, len(rangees), reconnues.approchants_coupes, False, len(rangs)


def _resultat(index: IndexDeSource, correspondance: Any) -> Resultat:
    fiche = index.fiches[int(correspondance.cle)]
    source = index.source
    raisons: list[RaisonRendue] = []
    for raison in correspondance.raisons:
        champ = source.champ(raison.champ)
        rendue = RaisonRendue(champ.nom if champ.rendu else CHAMP_NON_AFFICHE, raison.mode.name.lower())
        if rendue not in raisons:
            raisons.append(rendue)
    champs = [source.champ(raison.champ) for raison in correspondance.raisons]
    modes = tuple(sorted((int(raison.mode) for raison in correspondance.raisons), reverse=True))
    return Resultat(
        type=source.type, id=f"{source.type}:{fiche.cle}", libelle=fiche.libelle, detail=fiche.detail, lien=fiche.lien,
        raisons=tuple(raisons), approchant=correspondance.palier is Mode.APPROCHANT,
        force=(int(correspondance.palier), modes, sum(raison.fautes for raison in correspondance.raisons)),
        par_un_nom=bool(champs) and all(champ.est_un_nom for champ in champs),
        par_une_reference=any(champ.nature is Nature.REFERENCE for champ in champs),
    )


def _cas_vide(groupes: Sequence[Groupe], etats: Sequence[EtatRendu]) -> str:
    cherchees = [e for e in etats if e.etat != ECARTEE]
    if any(g.resultats for g in groupes):
        tout = [r for g in groupes for r in g.resultats]
        return "approchants_seulement" if all(r.approchant for r in tout) else ""
    if cherchees and all(e.etat == VIDE for e in cherchees):
        return "base_vide"
    return "rien_trouve"
