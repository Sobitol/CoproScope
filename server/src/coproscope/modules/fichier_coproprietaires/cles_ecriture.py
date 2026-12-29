from __future__ import annotations

import contextlib
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import identite
from .cles import LISIBLES
from .cles_feuille import Refus, lire
from .cles_plan import ORIGINE, planifier
from .registre import Registre

MOTIF = "import_feuille_tantiemes"
MOTIF_ANNULATION = "reextraction_feuille_tantiemes"


class _Defaire(Exception):
    pass


@dataclass
class CompteRendu:
    essai: bool
    lisible: bool = True
    raison: str | None = None
    refus: list = field(default_factory=list)
    deja: int | None = None
    ecrites: Counter = field(default_factory=Counter)
    annulees: Counter = field(default_factory=Counter)
    deja_connus: Counter = field(default_factory=Counter)
    confirmations: Counter = field(default_factory=Counter)
    contradictions: list = field(default_factory=list)
    non_retenues: Counter = field(default_factory=Counter)
    temoins_sans_valeur: Counter = field(default_factory=Counter)
    definissante: bool | None = None
    non_importees: list = field(default_factory=list)
    ancres_sans_date: list = field(default_factory=list)
    etats_de_temoin_differents: list = field(default_factory=list)
    controles: dict = field(default_factory=dict)
    anomalies_de_chaine: int | None = None
    tx: int | None = None
    tete: str | None = None

    @property
    def ecrit(self):
        return self.tx is not None

    @property
    def code(self):
        return 1 if not self.lisible else 3 if self.refus else 0


def depart(piece):
    return piece["valent_depuis"] or piece["date_piece"]


def _ecrire(tx, plan, feuille, cr, ou):
    p = feuille.piece
    sid, trace = p["source_id"], {"source_id": p["source_id"], "origine": ORIGINE}
    dates = {"date_effet": p["valent_depuis"], "date_piece": p["date_piece"]}

    def ajouter(position, table, **cols):
        ou[0] = position
        rowid = tx.ajouter(table, **cols)
        cr.ecrites[table] += 1
        return rowid

    for table, ligne in plan.annuler:
        ou[0] = "piece"
        tx.annuler(table, ligne, MOTIF_ANNULATION, sid)
        cr.annulees[table] += 1
    if plan.source:
        ajouter("piece", "sources", source_id=sid)
        ajouter("piece", "sources_etats", source_id=sid, date_piece=p["date_piece"], nature=p["nature"],
                motif="creation", intitule=p["intitule"])
    for k in plan.cles_a_creer:
        ajouter(k.position, "cles_repartition", cle_repartition=k.cle, date_debut=p["valent_depuis"], **trace)
    for k, libelle in [(k, k.libelle) for k in plan.cles_a_creer] + plan.etats_a_etendre:
        ajouter(k.position, "cles_etats", cle_repartition=k.cle, libelle=libelle, base_tantiemes=k.base,
                base_englobante=k.base_englobante, motif="creation", **dates, **trace)
    for lot, attributs in plan.lots_a_creer:
        position = feuille.lots_a_creer[lot]["position"]
        ajouter(position, "lots", lot_id=lot, date_debut=p["valent_depuis"], **trace)
        if attributs:
            ajouter(position, "lots_etats", lot_id=lot, motif="creation", silence="import_cles", **attributs, **trace)
    for lu in feuille.lectures:
        rowid = ajouter(lu.position, "lectures_cles", cle_repartition=lu.cle, lot_id=lu.lot, nature=lu.nature,
                        portee=lu.portee, valeur=lu.valeur, etat_lecture=lu.etat, page=lu.page,
                        empreinte_feuille=plan.empreinte, empreinte_piece=p["empreinte_piece"], **dates, **trace,
                        **lu.textes)
        for lot in lu.lots:
            ajouter(lu.position, "lectures_cles_portees", lecture_id=rowid, lot_id=lot, **trace)
    for lu, _etendue in plan.retenues:
        ajouter(lu.position, "lots_copropriete", lot_id=lu.lot, cle_repartition=lu.cle, tantiemes=lu.valeur,
                **dates, **trace)


def _reporter(cr, plan):
    cr.deja_connus, cr.confirmations, cr.non_retenues = plan.deja_connus, plan.confirmations, plan.non_retenues
    cr.temoins_sans_valeur, cr.definissante = plan.temoins_sans_valeur, plan.definissante
    cr.contradictions, cr.ancres_sans_date = plan.contradictions, plan.ancres_sans_date
    cr.etats_de_temoin_differents = plan.etats_de_temoin_differents


def controler(R, K, feuille):
    out = {}
    for e in R.etat_des_cles(depart(feuille.piece), K):
        if e["cle"] in feuille.cles:
            ecarts = [t for t in e["totaux_lus"] if t["compare"] and t["ecart"]]
            retenues = [c["lectures"] for c in e["lectures_contredites"] if c["valeur_retenue"] is not None]
            des_temoins = [{l["valeur"] for l in t["lectures"] if l["etat_lecture"] in LISIBLES} - {None}
                           for t in e["lots_lus_par_les_seuls_temoins"]]
            out[e["cle"]] = {
                "etat": e["etat"], "motifs": e["motifs"], "base_declaree": e["base_declaree"],
                "somme_retenue": e["somme_retenue"], "lots_retenus": e["lots_retenus"],
                "lots_inconnus": len(e["lots_inconnus"]),
                "lectures_contredites": sum(any(l["definissante"] for l in c) for c in retenues),
                "lectures_ecarts_de_temoins": sum(not all(l["definissante"] for l in c) for c in retenues),
                "lots_sans_valeur_aux_lectures_en_desaccord": len(e["lectures_contredites"]) - len(retenues),
                "lots_lus_par_les_seuls_temoins": {"avec_un_poids": sum(bool(v - {0}) for v in des_temoins),
                                                   "a_zero": sum(v == {0} for v in des_temoins),
                                                   "sans_valeur_lisible": sum(not v for v in des_temoins)},
                "totaux_compares": sum(t["compare"] for t in e["totaux_lus"]),
                "totaux_ecarts": sum(t["definissante"] for t in ecarts),
                "totaux_ecarts_de_temoins": sum(not t["definissante"] for t in ecarts),
                "totaux_non_compares": sum(not t["compare"] for t in e["totaux_lus"])}
    return out


def importer_dans(R, contenu, auteur, essai=False):
    tete = R.tete()
    K = tete["tx_id"] if tete else 0
    lu = lire(contenu)
    cr = CompteRendu(essai=essai, lisible=lu.lisible, raison=lu.raison, refus=list(lu.refus))
    if not lu.lisible or cr.refus:
        return cr
    feuille = lu.feuille
    cr.non_importees = feuille.non_importees
    plan = planifier(R, K, feuille)
    if plan.deja is not None:
        cr.deja = plan.deja
        return cr
    cr.refus = list(plan.refus)
    _reporter(cr, plan)
    if cr.refus:
        return cr
    connues = identite.valeurs_connues(R.db)
    with contextlib.suppress(_Defaire), R.transaction(auteur, f"{MOTIF} {plan.empreinte}") as tx:
        ou = ["feuille"]
        try:
            _ecrire(tx, plan, feuille, cr, ou)
            ou[0] = "feuille"
            identite.detecter_transaction(R.db, tx.id, connues)
        except sqlite3.IntegrityError as erreur:
            cr.refus.append(Refus("REGISTRE", ou[0], texte=str(erreur)))
            cr.ecrites, cr.annulees = Counter(), Counter()
        if not cr.refus:
            cr.controles = controler(R, tx.id, feuille)
        if cr.refus or essai or not cr.ecrites:
            raise _Defaire
        cr.tx = tx.id
    if cr.ecrit:
        cr.tete = R.tete()["empreinte"]
    cr.anomalies_de_chaine = len(R.verifier())
    return cr


def importer(chemin, contenu, auteur, *, instance_id, lieu, essai=False):
    chemin = Path(chemin)
    if chemin.exists():
        R = Registre(chemin)
        try:
            return importer_dans(R, contenu, auteur, essai)
        finally:
            R.db.close()
    cr = None
    with contextlib.suppress(_Defaire), Registre.naissance(chemin) as R:
        R.poser_racine(instance_id, lieu)
        cr = importer_dans(R, contenu, auteur, essai)
        if not cr.ecrit:
            raise _Defaire
    return cr
