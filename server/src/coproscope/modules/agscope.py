from __future__ import annotations

import re
import unicodedata

from ..core.common import AG_FIELDS, FINDING_FIELDS, RunContext, detect_date, load_structured_file, read_csv, write_csv, write_text
from ..core.date_du_document import date_du_document
from ._agscope_compte import (
    ETAT_CONTRADICTOIRE,
    ETAT_LU,
    LIBELLE_SANS_COMPTE,
    NOM_DU_ROLE,
    QUANTITE_DU_COMPTE,
    ROLE_ANNONCE_PAR_LE_TYPE,
    ROLE_CONVOCATION,
    ROLE_PROCES_VERBAL,
    SOURCE_DU_COMPTE,
    SOURCE_SANS_COMPTE,
    compte_du_document,
    lire_les_comptes,
    role_lu_contredit_par_le_type,
)
from ._pieces_d_assemblee import est_une_piece_d_assemblee
from .ancres.libelle import REPLI_SUFFIXE_DU_DOC, ag_id_libelle

RANG_SANS_ROLE = "autre"
TYPE_SANS_VALEUR = "(sans type)"

MOTIF_ZERO_LU = {ROLE_CONVOCATION: "Aucun point lu.", ROLE_PROCES_VERBAL: "Aucune résolution lue."}


def _note(doc_type: str, compte) -> str:
    if compte.etat == ETAT_CONTRADICTOIRE:
        return "Deux lectures de la piece se contredisent : aucun compte n'est retenu."
    notes: list[str] = []
    if compte.etat == ETAT_LU and compte.valeur == 0:
        notes.append(MOTIF_ZERO_LU[compte.role])
    if role_lu_contredit_par_le_type(doc_type, compte):
        annonce = ROLE_ANNONCE_PAR_LE_TYPE[doc_type]
        notes.append(f"Enregistre comme {NOM_DU_ROLE[annonce]}, mais le compte lu est celui des {QUANTITE_DU_COMPTE[compte.role]}.")
    return " ".join(notes)


def _read_text(instance, row: dict[str, str]) -> str:
    text_path = row.get("text_path")
    if not text_path:
        return ""
    path = instance.root("workspace") / text_path
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", normalized.lower()).strip()


def _rule_values(rules: dict, *keys: str) -> list[str]:
    for key in keys:
        values = rules.get(key)
        if values:
            return [_normalize(str(value)) for value in values if str(value).strip()]
    return []


def analyze(instance, run: RunContext) -> dict[str, object]:
    _, docs = read_csv(instance.register("documents"))
    ag_rules = load_structured_file(instance.ag_rules_path())
    majority_terms = _rule_values(ag_rules, "majority_terms", "termes_majorite")
    annex_keywords = _rule_values(ag_rules, "annex_keywords", "mots_cles_annexes")
    lectures = lire_les_comptes(instance)
    rows: list[dict[str, str]] = []
    pour_le_rapport: list[tuple[str, str]] = []
    findings: list[dict[str, str]] = []
    comptes_lus: dict[str, int] = {role: 0 for role in SOURCE_DU_COMPTE}
    comptes_lus_a_zero: dict[str, int] = {role: 0 for role in SOURCE_DU_COMPTE}
    comptes_non_lus: dict[str, int] = {role: 0 for role in SOURCE_DU_COMPTE} | {RANG_SANS_ROLE: 0}
    contradictoires: list[str] = []
    roles_contredits: list[str] = []
    pv_non_lus: list[str] = []
    lues_hors_registre: list[str] = []
    types_hors_registre: dict[str, int] = {}
    hors_registre_lus_a_zero = 0

    for doc in docs:
        doc_type = doc.get("document_type", "")
        if not est_une_piece_d_assemblee(doc_type):
            lu = compte_du_document(lectures, doc.get("doc_id", ""))
            if lu.etat == ETAT_CONTRADICTOIRE or (lu.etat == ETAT_LU and lu.valeur):
                lues_hors_registre.append(doc.get("doc_id", ""))
                types_hors_registre[doc_type or TYPE_SANS_VALEUR] = types_hors_registre.get(doc_type or TYPE_SANS_VALEUR, 0) + 1
            elif lu.etat == ETAT_LU:
                hors_registre_lus_a_zero += 1
            continue
        text = _read_text(instance, doc)
        haystack = _normalize(f"{doc.get('file_name', '')}\n{text}")
        compte = compte_du_document(lectures, doc.get("doc_id", ""))
        if compte.etat == ETAT_LU:
            comptes_lus[compte.role] += 1
            if compte.valeur == 0:
                comptes_lus_a_zero[compte.role] += 1
            if role_lu_contredit_par_le_type(doc_type, compte):
                roles_contredits.append(doc.get("doc_id", ""))
        elif compte.etat == ETAT_CONTRADICTOIRE:
            contradictoires.append(doc.get("doc_id", ""))
        else:
            annonce = ROLE_ANNONCE_PAR_LE_TYPE.get(doc_type, RANG_SANS_ROLE)
            comptes_non_lus[annonce] += 1
            if annonce == ROLE_PROCES_VERBAL:
                pv_non_lus.append(doc.get("doc_id", ""))
        annex_hits = sum(1 for token in annex_keywords if token in haystack)
        matched_majorities = sorted({term for term in majority_terms if term in haystack})
        detected_date, _source_date = date_du_document(text, doc.get("file_name", ""))
        ag_id = ag_id_libelle(detected_date, doc.get("doc_id", ""), repli=REPLI_SUFFIXE_DU_DOC)
        missing_annex = "YES" if doc_type == "Convocation_AG" and annex_hits == 0 else ""
        notes = _note(doc_type, compte)
        rows.append(
            {
                "ag_id": ag_id,
                "doc_id": doc.get("doc_id", ""),
                "file_name": doc.get("file_name", ""),
                "document_type": doc_type,
                "detected_date": detected_date,
                "resolution_count": "" if compte.valeur is None else str(compte.valeur),
                "annex_hits": str(annex_hits),
                "majority_terms": "; ".join(matched_majorities),
                "missing_annex_signals": missing_annex,
                "notes": notes,
            }
        )
        pour_le_rapport.append(
            (LIBELLE_SANS_COMPTE.get(compte.etat, ""), SOURCE_DU_COMPTE.get(compte.role) or SOURCE_SANS_COMPTE[compte.etat])
        )
        if missing_annex:
            findings.append(
                {
                    "finding_id": f"FDG-AG-{doc.get('doc_id', '')[-6:]}",
                    "category": "ag",
                    "severity": "P1",
                    "source_ref": doc.get("doc_id", ""),
                    "fact": "Convocation AG detectee sans signal d'annexes jointes.",
                    "diligence": "Verifier les annexes, devis, budgets et resolutions jointes avant preparation AG.",
                    "status": "OPEN",
                }
            )

    ag_path = instance.register("ag")
    write_csv(ag_path, AG_FIELDS, rows)
    run.log_action("write", ag_path, f"ag rows={len(rows)}")

    report_path = instance.artifact("reports_dir") / "rapport_ag_preparation.md"
    report_lines = [
        "# Rapport AG",
        "",
        f"- Documents AG analyses: {len(rows)}",
        "",
        "| AG | Document | Type | Date | Compte | Compte lu dans | Annexes | Majorites |",
        "|---|---|---|---|---:|---|---:|---|",
    ]
    for row, (si_vide, source) in zip(rows, pour_le_rapport):
        report_lines.append(
            f"| {row['ag_id']} | {row['doc_id']} | {row['document_type']} | {row['detected_date']} | "
            f"{row['resolution_count'] or si_vide} | {source} | {row['annex_hits']} | {row['majority_terms']} |"
        )
    if not rows:
        report_lines.append("| - | - | - | - | - | - | 0 | - |")
    write_text(report_path, "\n".join(report_lines) + "\n")
    run.log_action("write", report_path, "ag report")

    findings_path = instance.register("findings")
    _, existing_findings = read_csv(findings_path)
    merged = [row for row in existing_findings if row.get("category") != "ag"] + findings
    write_csv(findings_path, FINDING_FIELDS, merged)
    run.log_action("write", findings_path, f"ag findings merged={len(merged)}")

    sans_date = [row["doc_id"] for row in rows if not row["detected_date"]]
    motifs: list[str] = []
    if sans_date:
        motifs.append(
            f"{len(sans_date)} documents d'assemblee sans date lisible: "
            "leur assemblee sera identifiee par le document, donc indiscernable d'une autre"
        )
    if pv_non_lus:
        motifs.append(
            f"{len(pv_non_lus)} proces-verbaux dont aucune resolution n'est lue par l'etape des resolutions: leur case reste vide"
        )
    if contradictoires:
        motifs.append(
            f"{len(contradictoires)} documents d'assemblee que deux lectures se disputent (l'etape des convocations et celle des "
            "resolutions, ou deux valeurs d'une meme etape): leur case reste vide"
        )
    if lues_hors_registre:
        motifs.append(
            f"{len(lues_hors_registre)} documents ou une etape de lecture a trouve des points d'ordre du jour ou des resolutions "
            "ne sont pas au registre des assemblees : leur type ne les dit pas pieces d'assemblee"
        )
    if rows and not lectures.coffre_declare:
        motifs.append("coffre local non declare: aucune etape n'a pu ecrire de compte, toutes les cases du compte restent vides")
    return {
        "documents_ag": len(rows),
        "constats": len(findings),
        "sans_date_lisible": len(sans_date),
        "coffre_declare": lectures.coffre_declare,
        "compte_lu": comptes_lus,
        "compte_lu_a_zero": comptes_lus_a_zero,
        "compte_non_lu": comptes_non_lus,
        "compte_contradictoire": contradictoires,
        "compte_lu_sous_un_autre_role_que_le_type": roles_contredits,
        "hors_registre_lus_comme_seance": lues_hors_registre,
        "hors_registre_lus_comme_seance_par_type": dict(sorted(types_hors_registre.items())),
        "hors_registre_lus_a_zero": hors_registre_lus_a_zero,
        "motifs_alerte": motifs,
    }
