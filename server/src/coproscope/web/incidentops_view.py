import csv
from collections import Counter
from pathlib import Path
from typing import Any

from ..core.common import read_csv
from ..modules import incidentops
from ..modules.tickets.migration_incidents import DETECTION
from ._identite_coque import identite_coque
from .etat_des_ecrans import ABSENTE, ILLISIBLE, INCONNU, PRESENTE, VIDE, Source

CHAMPS_DE_LA_REGLE = ("priority", "expected_closure_proof", "next_action", "action_due_date")


STATUS_LABELS = {
    "NOUVEAU": "nouveau",
    "A_QUALIFIER": "à compléter",
    "EN_COURS": "en cours",
    "EN_RELANCE": "en relance",
    "EN_ATTENTE_PREUVE": "preuve attendue",
    "A_CLOTURER": "à clôturer",
    "CLOTURE": "clôturé",
    "SANS_SUITE": "sans suite",
}

PRIORITY_LABELS = {"P0": "urgence", "P1": "à traiter vite", "P2": "à suivre", "P3": "veille"}


def register_incidentops_routes(
    app: Any,
    templates: Any,
    context: Any,
    year: int,
    require_token: Any,
    html_response: Any,
) -> None:
    from fastapi import Request as FastAPIRequest

    @app.get("/incidents", response_class=html_response)
    def incidents(request: FastAPIRequest):
        require_token(request)
        view = build_incidentops_view(instance=getattr(app.state, "instance", None), year=year)
        return templates.TemplateResponse(
            request=request,
            name="incidents.html",
            context=context(request, "incidentops", model=view["shell_model"], incidents=view),
        )


def build_incidentops_view(instance: Any | None = None, year: int = 2025) -> dict[str, Any]:
    if isinstance(instance, int) and year == 2025:
        year = instance
        instance = None
    rows = _incident_rows(instance, year)
    open_rows = [row for row in rows if row["is_open"]]
    status_counts = Counter(row["status"] for row in rows)
    priority_counts = Counter(row["priority"] for row in open_rows if row["priority"])
    guardrails = [
        _entry("Donnees minimales", "La page n'affiche pas les chemins ni les sources brutes."),
        _entry("Documents originaux non affiches", "Les pieces restent des rattachements a verifier, pas des fichiers servis."),
        _entry("Validation humaine", "Aucune declaration, relance ou diffusion n'est envoyee depuis cette page."),
    ]
    return {
        "title": "Incidents et sinistres",
        "headline": "Signalements et preuves de cloture",
        "notice": _notice(instance, rows),
        "status": {
            "label": "Suites a preparer",
            "summary": "CoproScope prepare les informations. Il n'envoie pas de declaration assurance ou syndic.",
            "cta": "Completer un signalement",
        },
        "summary": [
            _metric("A faire maintenant", _compte(priority_counts.get("P0", 0) + priority_counts.get("P1", 0),
                                                  any(row["priority"] for row in open_rows)),
                    _non_renseigne("Urgence ou assurance a traiter.", "Urgence",
                                   sum(1 for row in open_rows if not row["priority"]))),
            _metric("Infos a completer", _compte(status_counts.get("A_QUALIFIER", 0), any(row["status"] for row in rows)),
                    "Lieu, assurance, preuve ou diffusion a preciser."),
            _metric("Preuves attendues", _compte(sum(1 for row in open_rows if row["expected_proof"] != INCONNU),
                                                 any(row["expected_proof"] != INCONNU for row in open_rows)),
                    _non_renseigne("Photo ou document masque a verifier avant cloture.", "Preuve attendue",
                                   sum(1 for row in open_rows if row["expected_proof"] == INCONNU))),
            _metric("Preuve recue", _compte(status_counts.get("CLOTURE", 0), any(row["status"] for row in rows)),
                    "Signalements clos avec preuve ou verification rattachee."),
        ],
        "definitions": [
            _entry("Signalement", "Fait remonte localement: lieu, date, dommage ou risque."),
            _entry("Sinistre", "Incident pouvant demander une assurance ou une expertise."),
            _entry("Assurance", "Dossier a verifier avec le syndic ou le contrat concerne."),
            _entry("Preuve de cloture", "Trace qui montre que le probleme est traite ou classe."),
            _entry("Photo ou document masque", "Copie relue avec les informations sensibles cachees avant partage."),
            _entry("Synthese neutre", "Texte court sans nom, chemin local ni piece sensible."),
            _entry("Diffusion", "Decision sur qui peut voir la synthese et la copie masquee."),
        ],
        "incidents": rows,
        "empty_message": "Aucun incident enregistré dans CoproScope.",
        "unknown_legend": ("— : non renseigné dans le registre des incidents"
                           if any(INCONNU in row.values() for row in rows) else ""),
        "status_counts": _count_rows(status_counts, STATUS_LABELS),
        "priority_counts": _count_rows(priority_counts, PRIORITY_LABELS),
        "decision_gates": [
            _entry("Choisir le niveau d'urgence", "Distinguer securite, assurance, confort et simple suivi."),
            _entry("Nommer la preuve attendue", "Cloture impossible sans photo ou document masque lisible."),
            _entry("Choisir la diffusion", "Conseil syndical seulement par defaut; partage large a revoir."),
            _entry("Agir hors CoproScope", "Declaration, appel ou envoi restent humains et externes."),
        ],
        "actions": [
            _action("Voir les actions a faire", "Disponible", "Ouvrir la liste des actions liees aux incidents.", "/actions?scope=incidents"),
            _action("Joindre photo ou document masque", "Disponible", "Deposer une copie relue avec les informations sensibles cachees, jamais le fichier brut.", "/depot?intent=document&return=incidents"),
            _action("Voir les preuves attendues", "Disponible", "Retrouver les preuves a demander ou verifier.", "/pieces?proof=missing&group=sinistres"),
            _action("Declaration assurance externe", "Bloquee", "A faire hors CoproScope apres validation humaine.", ""),
            _action("Partager largement", "Bloquee", "Synthese et diffusion a confirmer avant partage.", ""),
            _action("Cloturer le dossier", "Bloquee", "Preuve de cloture et diffusion doivent etre confirmees.", ""),
        ],
        "boundaries": guardrails,
        "guardrails": guardrails,
        "version_log": [
            "Declaration, relance, partage et cloture restent hors CoproScope.",
            "Photos et documents bruts restent hors affichage.",
        ],
        "shell_model": _shell_model(year, instance),
    }


def lire_source(instance: Any | None) -> Source:
    if instance is None:
        return Source(ABSENTE)
    try:
        chemin = Path(incidentops.incident_register_path(instance))
    except (AttributeError, KeyError, TypeError, ValueError):
        return Source(ABSENTE)
    if not chemin.is_file():
        return Source(ABSENTE)
    try:
        _, lignes = read_csv(chemin)
    except (OSError, UnicodeDecodeError, ValueError, csv.Error):
        return Source(ILLISIBLE)
    return Source(PRESENTE, tuple(lignes)) if lignes else Source(VIDE)


def _incident_rows(instance: Any | None, year: int) -> list[dict[str, Any]]:
    return [_row_view(row) for row in lire_source(instance).lignes]


def saisie(brute: dict[str, str], champ: str) -> str:
    valeur = " ".join(str(brute.get(champ) or "").split())
    if not valeur:
        return ""
    regle = incidentops.normalize_incident({**brute, champ: ""}).get(champ, "")
    return "" if valeur == " ".join(str(regle or "").split()) else valeur


IDENTITE = frozenset({"id", "date", "location", "subject", "summary", "source_label", "is_open"})


def est_detection(row: dict[str, str]) -> bool:
    return " ".join(str(row.get("description") or "").split()).startswith(DETECTION)


CHAMPS_DE_TEXTE_DE_LA_REGLE = ("next_action", "expected_closure_proof", "action_due_date")


def ligne_telle_que_saisie(brute: dict[str, str]) -> dict[str, str]:
    ligne = incidentops.normalize_incident(brute)
    detectee = est_detection(brute)
    for champ in CHAMPS_DE_TEXTE_DE_LA_REGLE:
        ligne[champ] = "" if detectee else saisie(brute, champ)
    return ligne


def _row_view(row: dict[str, str]) -> dict[str, Any]:
    vue = _row_view_lue(row)
    if est_detection(row):
        vue.update({cle: ("" if cle in ("status", "priority") else INCONNU) for cle in vue if cle not in IDENTITE})
    return vue


def _row_view_lue(row: dict[str, str]) -> dict[str, Any]:
    normalized = incidentops.normalize_incident(row)
    saisies = {champ: saisie(row, champ) for champ in CHAMPS_DE_LA_REGLE}
    from .accueil_alertes import statut_lu

    status, status_label = statut_lu(normalized)
    priority = saisies["priority"]
    is_open = incidentops.is_open_incident(normalized)
    is_closed = not is_open and status == "CLOTURE"
    return {
        "id": normalized.get("incident_id") or INCONNU,
        "date": normalized.get("date_signalement") or INCONNU,
        "location": normalized.get("lieu") or INCONNU,
        "subject": _clip(normalized.get("description", ""), 56) or INCONNU,
        "summary": _summary_text(normalized),
        "status": status,
        "status_label": status_label,
        "priority": priority,
        "priority_label": PRIORITY_LABELS.get(priority, priority) if priority else INCONNU,
        "urgency": PRIORITY_LABELS.get(priority, priority) if priority else INCONNU,
        "is_open": is_open,
        "assurance": _assurance_label(normalized),
        "insurance": _assurance_label(normalized),
        "proof_state": _proof_state(normalized),
        "expected_proof": saisies["expected_closure_proof"] or INCONNU,
        "next_action": saisies["next_action"] or INCONNU,
        "due_at": saisies["action_due_date"] or ("clos" if is_closed else INCONNU),
        "diffusion": INCONNU,
        "link": _attachment_label(normalized),
        "source_label": "Registre local",
    }


def _summary_text(row: dict[str, str]) -> str:
    description = _clip(row.get("description", ""), 96)
    return f"{description} (synthese locale)" if description else INCONNU


def _assurance_label(row: dict[str, str]) -> str:
    return "Assurance ou contrat a verifier" if row.get("contract_or_insurance_ref") else INCONNU


def _proof_state(row: dict[str, str]) -> str:
    if row.get("closure_proof_ref"):
        return "Preuve recue ou verification faite"
    if row.get("doc_ids") or row.get("piece_ref"):
        return "Piece candidate a verifier"
    return INCONNU


def _attachment_label(row: dict[str, str]) -> str:
    if row.get("contract_or_insurance_ref"):
        return "Contrat ou assurance a verifier"
    if row.get("piece_ref") or row.get("doc_ids"):
        return "Piece candidate a verifier"
    return INCONNU


def _metric(label: str, value: str, detail: str) -> dict[str, str]:
    return {"label": label, "value": value, "detail": detail}


def _compte(nombre: int, connu: bool) -> str:
    return str(nombre) if connu else INCONNU


def _non_renseigne(detail: str, quoi: str, inconnus: int) -> str:
    if not inconnus:
        return detail
    return "%s non renseignée pour %d signalement%s." % (quoi, inconnus, "s" if inconnus > 1 else "")


def _entry(label: str, detail: str) -> dict[str, str]:
    return {"label": label, "detail": detail}


def _notice(instance: Any | None, rows: list[dict[str, Any]]) -> str:
    return "Registre local: copies masquees seulement, documents originaux non affiches."


def _action(label: str, state: str, reason: str, href: str) -> dict[str, str]:
    return {"label": label, "state": state, "reason": reason, "href": href, "enabled": "true" if href else "false"}


def _count_rows(counts: Counter[str], labels: dict[str, str]) -> list[dict[str, Any]]:
    return [{"key": key, "label": labels.get(key, key), "count": count} for key, count in counts.items() if count]


def _clip(value: str, limit: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return f"{text[: limit - 1].rstrip()}..."


def _shell_model(year: int, instance: Any | None = None) -> dict[str, Any]:
    return {
        "instance": identite_coque(instance, year),
        "ux": {
            "shell": {
                "app_title": "CoproScope",
                "page_title": "Incidents et sinistres",
                "active_page": "incidents",
                "search_placeholder": "Rechercher un document rattache ou une preuve...",
                "notification_count": 0,
                "sharing_mode_label": "Suivi local",
                "sharing_mode_status": "Aucune déclaration assurance ou syndic envoyée",
            }
        },
        "action_summary": {"total": "", "accounting": "", "scope_counts": {}},
        "kpis": {"actions": "", "doc_requests": "", "decisions": "", "privacy_reviews": ""},
    }
