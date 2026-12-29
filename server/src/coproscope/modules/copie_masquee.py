# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import html
import json
import logging
import re
import zipfile
from pathlib import Path

from ..core.common import InstanceConfig, read_csv
from . import _personnes_store
from .fichier_coproprietaires import silences
from ._biffage_annuaire import annuaire_path, applique_annuaire, formes_seules_retenues, prepare_annuaire

_journal = logging.getLogger(__name__)

FORMAT_DE_PREUVE = "coproscope/controle-de-masquage/1"
SUFFIXE_DE_PREUVE = ".controle.json"
_TEXTES = {".txt", ".md", ".csv", ".tsv", ".json", ".yml", ".yaml"}
CONTROLES = ("noms_masques", "aucun_nom_vu")
MOYENS = ("lecture_de_la_page", "personne")
_SUIVI_DE_WORD = re.compile(r"<w:(?:ins|del|moveFrom|moveTo|delText|delInstrText)[\s/>]")

NON_DECLAREE = "copie non déclarée masquée"
INTROUVABLE = "copie introuvable"
MODIFIEE = "copie modifiée depuis"
FORMAT = "format non contrôlé"
MEDIA = "document avec média ou commentaire"
JOINT = "fichier joint"
SANS_TEXTE = "page sans texte"
IMAGE = "page avec image"
ANNOTATION = "page avec annotation ou champ"
SUIVI = "document avec suivi des modifications"
NOM_PRESENT = "nom encore présent"
NOMS_IMPOSSIBLES = "contrôle des noms impossible : aucune personne connue dans cette copropriété"
FICHIER_ILLISIBLE = "contrôle des noms impossible : fichier des copropriétaires illisible"
_NOMS_D_UNE_FICHE = (("nom", "prenoms"), ("nom_naissance", "prenoms"), ("mention_syndic", ""), ("denomination", ""),
                     ("intitule", ""))


def chemin_de_la_copie(instance: InstanceConfig, ligne: dict[str, str]) -> Path | None:
    valeur = ligne.get("redacted_path", "")
    if not valeur:
        return None
    chemin = Path(valeur)
    return chemin if chemin.is_absolute() else instance.root("workspace") / valeur


def motif_de_refus(instance: InstanceConfig, ligne: dict[str, str], *, exige_des_personnes: bool = False) -> str | None:
    if ligne.get("redaction_status") != "REDACTED":
        return NON_DECLAREE
    try:
        chemin = chemin_de_la_copie(instance, ligne)
        if chemin is None or not chemin.is_file():
            return INTROUVABLE
        empreinte = hashlib.sha256(chemin.read_bytes()).hexdigest()
        if empreinte != (ligne.get("redacted_sha256") or "").strip().lower():
            return MODIFIEE
        motif, textes = _lire_la_copie(chemin, empreinte)
        return motif or _motif_des_noms(instance, textes, exige_des_personnes)
    except Exception as exc:
        _journal.warning("copie masquee illisible : %s", type(exc).__name__)
        return FORMAT


def _noms_du_registre(registre, jour: str, cle_d_etat: int) -> list[dict[str, str]]:
    noms = []
    for ligne in registre.db.execute("SELECT * FROM personnes_etats").fetchall():
        fiche = silences.lire_fiche(registre.db, "personnes_etats", dict(ligne)) or {}
        noms += [{"nom_source": fiche[nom], "prenom_source": fiche.get(prenom, "")}
                 for nom, prenom in _NOMS_D_UNE_FICHE if fiche.get(nom)]
    return noms


def _du_fichier_des_coproprietaires(instance: InstanceConfig) -> tuple[list[dict[str, str]], bool]:
    from ..recherche.declarations import ILLISIBLE
    from ..recherche.lecteur import lecteur_du_serveur
    from ..recherche.sources import _registre_coproprietaires

    etat, noms = _registre_coproprietaires.lire_le_registre(instance, lecteur_du_serveur(), _noms_du_registre)
    if etat.code == ILLISIBLE:
        _journal.warning("fichier des copropriétaires illisible : %s", etat.raison)
    return noms, etat.code == ILLISIBLE


def _personnes_connues(instance: InstanceConfig) -> tuple[list[dict[str, str]], bool]:
    _, annuaire = read_csv(annuaire_path(instance))
    noms, illisible = _du_fichier_des_coproprietaires(instance)
    entrees = [*annuaire, *_personnes_store.personnes(instance), *noms]
    return [{**e, "alias": e.get("alias") or "PERSONNE"} for e in entrees
            if e.get("nom_source") or e.get("nom_normalise")], illisible


def _motif_des_noms(instance: InstanceConfig, textes: list[tuple[str, str]], exige: bool) -> str | None:
    personnes, illisible = _personnes_connues(instance)
    preparees = prepare_annuaire(personnes)
    for lieu, texte in textes:
        if applique_annuaire(texte, personnes, preparees=preparees)[1] or formes_seules_retenues(texte, personnes):
            return f"{NOM_PRESENT} ({lieu})"
    if exige and illisible:
        return FICHIER_ILLISIBLE
    return NOMS_IMPOSSIBLES if exige and not personnes else None


def _lire_la_copie(chemin: Path, empreinte: str) -> tuple[str | None, list[tuple[str, str]]]:
    suffixe = chemin.suffix.lower()
    if suffixe == ".pdf":
        return _lire_le_pdf(chemin, _pages_controlees(chemin, empreinte))
    if suffixe == ".docx":
        return _lire_le_docx(chemin)
    if suffixe not in _TEXTES:
        return FORMAT, []
    texte = chemin.read_bytes().decode("utf-8")
    if "\x00" in texte or "data:image" in texte:
        return FORMAT, []
    return None, [("texte", texte)]


def _lire_le_docx(chemin: Path) -> tuple[str | None, list[tuple[str, str]]]:
    with zipfile.ZipFile(chemin) as archive:
        noms = archive.namelist()
        xml = {n: archive.read(n).decode("utf-8", errors="replace") for n in noms if n.endswith((".xml", ".rels"))}
    motif = _motif_du_docx([n.lower() for n in noms], xml)
    if motif:
        return motif, []
    return None, [("contenu du document", _texte_du_xml(contenu)) for n, contenu in xml.items()
                  if n.startswith(("word/", "docProps/", "customXml/"))]


def _motif_du_docx(noms: list[str], xml: dict[str, str]) -> str | None:
    if _porte_un_media(noms, xml):
        return MEDIA
    if any(_SUIVI_DE_WORD.search(contenu) for contenu in xml.values()):
        return SUIVI
    return None if "<w:t" in xml.get("word/document.xml", "") else SANS_TEXTE


def _porte_un_media(noms: list[str], xml: dict[str, str]) -> bool:
    liens = "".join(contenu for nom, contenu in xml.items() if nom.endswith(".rels")).lower()
    return (any(mot in nom for nom in noms for mot in ("/media/", "/embeddings/", "comments", "afchunk"))
            or any(mot in liens for mot in ("/image", "/oleobject", "/afchunk"))
            or any("<w:altChunk" in contenu for contenu in xml.values()))


def _texte_du_xml(xml: str) -> str:
    attributs = re.findall(r'(?:author|descr|title|instr)="([^"]*)"', xml)
    lignes = re.sub(r"</(?:w:p|w:tr|dc:\w+|cp:\w+|vt:\w+)>", "\n", xml)
    return html.unescape("\n".join((re.sub(r"<[^>]+>", "", lignes), *attributs)))


def _lire_le_pdf(chemin: Path, controlees: set[int]) -> tuple[str | None, list[tuple[str, str]]]:
    import pymupdf

    with pymupdf.open(str(chemin)) as document:
        if document.needs_pass or document.page_count == 0:
            return FORMAT, []
        if document.embfile_count():
            return JOINT, []
        textes = [("propriétés du document", "\n".join(str(v) for v in (document.metadata or {}).values() if v)),
                  ("propriétés du document", _texte_du_xml(document.get_xml_metadata())),
                  ("signets", "\n".join(titre for _, titre, *_ in document.get_toc()))]
        for numero, page in enumerate(document, start=1):
            motif = _motif_de_la_page(document, page, numero in controlees)
            if motif:
                return f"{motif} (page {numero})", []
            page.set_cropbox(page.mediabox)
            textes.append((f"page {numero}", page.get_text("text", flags=0)))
    return None, textes


def _motif_de_la_page(document, page, controlee: bool) -> str | None:
    if not page.get_text().strip():
        return SANS_TEXTE
    if page.first_annot is not None or page.first_widget is not None:
        return ANNOTATION
    if document.xref_get_key(page.xref, "Thumb")[0] != "null":
        return IMAGE
    if not controlee and (page.get_images(full=True) or page.get_image_info()):
        return IMAGE
    return None


def _pages_controlees(chemin: Path, empreinte: str) -> set[int]:
    try:
        preuve = json.loads(Path(str(chemin) + SUFFIXE_DE_PREUVE).read_text(encoding="utf-8"))
        if preuve["format"] != FORMAT_DE_PREUVE or preuve["sha256"] != empreinte:
            return set()
        return {p["page"] for p in preuve["pages"]
                if type(p.get("page")) is int and p.get("controle") in CONTROLES and p.get("avec") in MOYENS}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()
