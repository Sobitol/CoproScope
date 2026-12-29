from __future__ import annotations

import json
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from .. import __version__
from ..core.common import RunContext, load_instance
from ..core.doctor import run_doctor
from ..core.enceinte import RefusDeLEnceinte, enceinte
from ..core.sorties_du_poste import (
    FICHIER_D_INSTANCE,
    IDENTIFIANT_INVALIDE,
    SORT_DU_DOSSIER,
    est_a_distance,
    est_un_identifiant_de_piece,
    motif_de_refus_pour_une_ia,
)
from ..modules import agscope, docai, docuscope


TOOLS = [
    {"name": "doctor", "description": "Diagnostiquer une instance CoproScope."},
    {"name": "diagnostic", "description": "Alias francophone de doctor."},
    {"name": "inventory", "description": "Inventorier les documents bruts d'une instance."},
    {"name": "inventaire", "description": "Alias francophone de inventory."},
    {"name": "extract-text", "description": "Extraire le texte natif d'une instance."},
    {"name": "extraire-texte", "description": "Alias francophone de extract-text."},
    {"name": "classify", "description": "Classer les documents d'une instance."},
    {"name": "classer", "description": "Alias francophone de classify."},
    {"name": "missing-docs", "description": "Produire le rapport de complétude."},
    {"name": "pieces-manquantes", "description": "Alias francophone de missing-docs."},
    {"name": "kpi", "description": "Calculer les indicateurs documentaires."},
    {"name": "indicateurs", "description": "Alias francophone de kpi."},
    {"name": "ag.analyze", "description": "Analyser les documents d'AG."},
    {"name": "ag.analyser", "description": "Alias francophone de ag.analyze."},
    {"name": "docai.status", "description": "Lister les backends Document Intelligence disponibles."},
    {"name": "docai.ocr", "description": "Executer l'OCR local Document Intelligence."},
    {"name": "docai.enrich", "description": "Enrichir un document via Qwen VL ou LayoutLMv3."},
]

TOOL_ALIASES = {
    "diagnostic": "doctor",
    "inventaire": "inventory",
    "extraire-texte": "extract-text",
    "classer": "classify",
    "pieces-manquantes": "missing-docs",
    "indicateurs": "kpi",
    "ag.analyser": "ag.analyze",
}

SANS_RESEAU = {
    "docai.ocr": ("engine", {"sidecar_ocr", "tesseract", "tesseract_ocr"}),
    "docai.enrich": ("backend", {"layoutlmv3", "layoutalm", "qwen_vl"}),
}

PHRASES = {
    "non_inventee": "Cette copropriété n'est pas marquée comme inventée : aucun outil ne s'y lance.",
    SORT_DU_DOSSIER: "Cette copropriété désigne des fichiers hors de son dossier : aucun outil ne s'y lance.",
    "demande_invalide": "La demande ne désigne pas une copropriété.",
    "deux_coproprietes": "La demande désigne deux copropriétés différentes.",
    "outil_inconnu": "Cet outil n'existe pas.",
    "methode_inconnue": "Cette méthode n'existe pas.",
    "moteur_refuse": "Ce moteur n'est pas ouvert par ce serveur : il pourrait ouvrir une connexion.",
    "demande_illisible": "La demande est illisible.",
    "arrete_par_la_garde": "Un accès hors de la copropriété, une connexion ou un programme n'a pas été permis.",
    IDENTIFIANT_INVALIDE: "Un identifiant de pièce ou un classement n'a pas la forme attendue : rien n'est fait.",
    "chemin_reseau": "Ce chemin désigne une autre machine ou un périphérique : il n'est pas ouvert.",
}
PHRASE_D_ECHEC = "L'outil n'a pas abouti."


class Refus(Exception):

    def __init__(self, genre: str) -> None:
        super().__init__(genre)
        self.genre = genre


def _dossier(valeur: str) -> Path:
    if est_a_distance(valeur):
        raise Refus("chemin_reseau")
    chemin = Path(valeur).resolve()
    if chemin.is_dir():
        return chemin
    if chemin.name == FICHIER_D_INSTANCE and chemin.is_file():
        return chemin.parent
    raise Refus("demande_invalide")


def _dossier_de_la_demande(arguments: dict) -> Path:
    donnees = [arguments[cle] for cle in ("instance", "instance_root") if arguments.get(cle)]
    if not donnees or not all(isinstance(valeur, str) for valeur in donnees):
        raise Refus("demande_invalide")
    dossiers = {_dossier(valeur) for valeur in donnees}
    if len(dossiers) != 1:
        raise Refus("deux_coproprietes")
    return dossiers.pop()


def _verifier_la_piece(arguments: dict) -> None:
    if arguments.get("doc_id") is not None and not est_un_identifiant_de_piece(arguments["doc_id"]):
        raise Refus(IDENTIFIANT_INVALIDE)


def _verifier_le_moteur(outil: str, arguments: dict) -> None:
    if outil in SANS_RESEAU:
        cle, admis = SANS_RESEAU[outil]
        choisi = arguments.get(cle)
        if not isinstance(choisi, str) or choisi.strip().lower().replace("-", "_") not in admis:
            raise Refus("moteur_refuse")


VARIABLES_DU_DIAGNOSTIC = ("COPROSCOPE_MODE_IA", "COPROSCOPE_INSTANCE_IA")


def _sans_git(instance, lines) -> int:
    lines.extend(["", "Git local instance:", "- depot_git: non inspecté par ce serveur"])
    return 0


def _doctor(instance, run, arguments):
    run_doctor(instance, run, etat_git=_sans_git, variables=((), VARIABLES_DU_DIAGNOSTIC))


def _ag(instance, run, arguments):
    agscope.analyze(instance, run)
    return "ok"


def _status(instance, run, arguments):
    return docai.docai_status(instance, mode=arguments.get("mode"))


def _ocr(instance, run, arguments):
    mode = arguments.get("mode", "local_basic")
    return docai.run_ocr(instance, run, doc_id=arguments.get("doc_id"), mode=mode, engine=arguments["engine"])


def _enrich(instance, run, arguments):
    mode = arguments.get("mode", "local_basic")
    return docai.enrich(instance, run, backend=arguments["backend"], doc_id=arguments.get("doc_id"), mode=mode)


OUTILS = {
    "doctor": (_doctor, "mcp diagnostic"),
    "inventory": (lambda i, r, a: docuscope.inventory(i, r), "mcp inventaire"),
    "extract-text": (lambda i, r, a: docuscope.extract_text(i, r, doc_id=a.get("doc_id")), "mcp extraire-texte"),
    "classify": (lambda i, r, a: docuscope.classify(i, r, copy_files=not bool(a.get("no_copy"))), "mcp classer"),
    "missing-docs": (lambda i, r, a: docuscope.missing_docs(i, r), "mcp pieces-manquantes"),
    "kpi": (lambda i, r, a: docuscope.compute_kpis(i, r), "mcp indicateurs"),
    "ag.analyze": (_ag, "mcp ag.analyser"),
    "docai.status": (_status, "mcp docai.status"),
    "docai.ocr": (_ocr, "mcp docai.ocr"),
    "docai.enrich": (_enrich, "mcp docai.enrich"),
}


def _sans_chemin_du_poste(texte: str, dossier: Path) -> str:
    for chemin, signe in ((dossier, "."), (Path.home(), "~")):
        natif = str(chemin)
        for forme in (natif.replace("\\", "\\\\"), natif, chemin.as_posix()):
            texte = re.sub(re.escape(forme), lambda _: signe, texte, flags=re.IGNORECASE)
    return texte


def _masquer(valeur: object, dossier: Path) -> object:
    if isinstance(valeur, str):
        return _sans_chemin_du_poste(valeur, dossier)
    if isinstance(valeur, dict):
        return {_masquer(cle, dossier): _masquer(element, dossier) for cle, element in valeur.items()}
    if isinstance(valeur, list):
        return [_masquer(element, dossier) for element in valeur]
    return valeur


def _call_tool(name: str, arguments: dict) -> dict:
    name = TOOL_ALIASES.get(name, name)
    if name not in OUTILS:
        raise Refus("outil_inconnu")
    dossier = _dossier_de_la_demande(arguments)
    motif = motif_de_refus_pour_une_ia(dossier)
    if motif:
        raise Refus(motif)
    _verifier_la_piece(arguments)
    _verifier_le_moteur(name, arguments)
    faire, note = OUTILS[name]
    imprime = StringIO()
    with redirect_stdout(imprime), redirect_stderr(StringIO()), enceinte(dossier):
        instance = load_instance(None, str(dossier))
        run = RunContext(instance, command=f"mcp:{name}")
        resultat = faire(instance, run, arguments)
        run.finish("OK", note)
    if isinstance(resultat, Path):
        contenu = resultat.resolve().relative_to(dossier).as_posix()
    else:
        contenu = imprime.getvalue().strip() if resultat is None else resultat
    masque = _masquer(contenu, dossier)
    return {"content": masque if isinstance(masque, str) else json.dumps(masque, ensure_ascii=True)}


def _erreur(genre: str, phrase: str, code: int = -32000) -> dict:
    return {"code": code, "message": phrase, "data": {"genre": genre}}


def _repondre(ligne: str | bytes) -> dict | None:
    request_id = None
    try:
        try:
            texte = ligne.decode("utf-8") if isinstance(ligne, bytes) else ligne
            if not texte.strip():
                return None
            request = json.loads(texte)
            request_id = request.get("id")
            method = request.get("method")
        except (ValueError, AttributeError, RecursionError):
            erreur = _erreur("demande_illisible", PHRASES["demande_illisible"], -32700)
            return {"jsonrpc": "2.0", "id": None, "error": erreur}
        if method == "initialize":
            result = {
                "protocolVersion": "2025-03-26",
                "serverInfo": {"name": "coproscope", "version": __version__},
                "capabilities": {"tools": {}},
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            params = request.get("params", {})
            result = _call_tool(params.get("name", ""), params.get("arguments", {}))
        else:
            raise Refus("methode_inconnue")
    except RefusDeLEnceinte:
        erreur = _erreur("arrete_par_la_garde", PHRASES["arrete_par_la_garde"])
        return {"jsonrpc": "2.0", "id": request_id, "error": erreur}
    except Refus as refus:
        return {"jsonrpc": "2.0", "id": request_id, "error": _erreur(refus.genre, PHRASES[refus.genre])}
    except (Exception, SystemExit) as exc:
        return {"jsonrpc": "2.0", "id": request_id, "error": _erreur(type(exc).__name__, PHRASE_D_ECHEC)}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve_stdio() -> None:
    for ligne in getattr(sys.stdin, "buffer", sys.stdin):
        response = _repondre(ligne)
        if response is None:
            continue
        sys.stdout.write(json.dumps(response) + "\n")
        sys.stdout.flush()
