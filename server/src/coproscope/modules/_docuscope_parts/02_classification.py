from __future__ import annotations


from ..core.classement_etabli import tenue_par_un_humain
from ..core.sorties_du_poste import lot_qui_sort

CLASSIFICATION_CONTENT_CHARS = 6000

CHAMPS_REGLE_DOCUMENTAIRES = frozenset({"fondement"})


def _rule_type(rule: dict) -> str:
    return str(rule.get("document_type", rule.get("type_document", "A_CLASSER")))


def _rule_lot(rules: list[dict], document_type: str) -> str:
    for rule in rules:
        if _rule_type(rule) == document_type:
            return str(rule.get("lot", ""))
    return ""


def _rule_score(
    rule: dict, content: str, file_text: str, path_text: str
) -> tuple[bool, int]:
    score = 0
    matched = False
    filename_patterns = _champ_regle(rule, "filename_patterns", [])
    path_patterns = _champ_regle(rule, "path_patterns", [])
    keywords = _champ_regle(rule, "keywords", [])
    filename_weight = int(_champ_regle(rule, "filename_weight", 50))
    path_weight = int(_champ_regle(rule, "path_weight", 80))
    keyword_weight = int(_champ_regle(rule, "keyword_weight", 5))
    for pattern in filename_patterns:
        if _pattern_matches(pattern, file_text):
            matched = True
            score += filename_weight
    for pattern in path_patterns:
        if _pattern_matches(pattern, path_text):
            matched = True
            score += path_weight
    for keyword in keywords:
        if _keyword_matches(content, str(keyword)):
            matched = True
            score += keyword_weight
    if matched:
        score += int(_champ_regle(rule, "priority", 0))
    return matched, score


def _named_types(rules: list[dict], file_text: str, path_text: str) -> set[str]:
    named: set[str] = set()
    for rule in rules:
        filename_patterns = rule.get("filename_patterns", rule.get("motifs_nom_fichier", []))
        path_patterns = rule.get("path_patterns", rule.get("motifs_chemin", []))
        if any(_pattern_matches(pattern, file_text) for pattern in filename_patterns) or any(
            _pattern_matches(pattern, path_text) for pattern in path_patterns
        ):
            named.add(_rule_type(rule))
    return named


def _content_evidence(rules: list[dict], document_type: str, content: str) -> bool:
    for rule in rules:
        if _rule_type(rule) != document_type:
            continue
        keywords = rule.get("keywords", rule.get("mots_cles", []))
        if any(_keyword_matches(content, str(keyword)) for keyword in keywords):
            return True
    return False


def _type_score(
    rules: list[dict], document_type: str, content: str, file_text: str, path_text: str
) -> int:
    total = 0
    for rule in rules:
        if _rule_type(rule) == document_type:
            total = max(total, _rule_score(rule, content, file_text, path_text)[1])
    return total


def _classify(
    content: str, file_name: str, original_path: str, rules: list[dict]
) -> tuple[str, str, int, list[str]]:
    best = ("A_CLASSER", "A_CLASSER", 0)
    tops: list[str] = []
    file_text = file_name.lower()
    path_text = original_path.lower().replace("\\", "/")
    for rule in rules:
        document_type = _rule_type(rule)
        _, score = _rule_score(rule, content, file_text, path_text)
        if score > best[2]:
            best = (str(rule["lot"]), document_type, score)
            tops = [document_type]
        elif score == best[2] and score > 0 and document_type not in tops:
            tops.append(document_type)
    return best[0], best[1], best[2], tops


def _normalized_search_text(value: str) -> str:
    return _signature_text(value or "")


def _keyword_matches(text: str, keyword: str) -> bool:
    normalized = _normalized_search_text(keyword or "")
    if not normalized:
        return False
    haystack = _normalized_search_text(text)
    parts = [re.escape(part) for part in normalized.split() if part]
    if not parts:
        return False
    pattern = r"(?<![a-z0-9])" + r"\s+".join(parts) + r"(?![a-z0-9])"
    return re.search(pattern, haystack, flags=re.IGNORECASE) is not None


_FRONTIERE_DEBUT = "(?<![a-z0-9])"
_FRONTIERE_FIN = "(?![a-z0-9])"


def _en_frontiere_de_jeton(motif: str) -> str:
    if "\b" not in motif:
        return motif
    morceaux = motif.split("\b")
    rendu = morceaux[0]
    for i, suite in enumerate(morceaux[1:], start=1):
        avant = rendu[-1:] if rendu else ""
        ouvre = bool(suite) and (suite[0].isalnum() or suite[0] == "\\")
        rendu += (_FRONTIERE_DEBUT if ouvre and not avant.isalnum()
                  else _FRONTIERE_FIN) + suite
    return rendu


def _pattern_matches(pattern: object, text: str) -> bool:
    raw = str(pattern or "").strip()
    if not raw:
        return False
    if re.fullmatch(r"[A-Za-z0-9]{1,3}", raw):
        return _keyword_matches(text, raw)
    return re.search(_en_frontiere_de_jeton(raw), text, flags=re.IGNORECASE) is not None


def _ranger_la_piece(instance, run, row, lot, sample, copy_files, workspace_root, classified_dir) -> None:
    if lot_qui_sort(lot):
        raise ValueError("Classement refusé : un classement porte un chemin. Corrigez le registre ou le fichier de règles.")
    apply_access_policy(row, text=sample, instance=instance)
    if copy_files:
        source = workspace_root / row["original_path"]
        target_dir = classified_dir / lot
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{row['doc_id']}__{safe_name(row['file_name'])}"
        if source.exists() and not target.exists():
            shutil.copy2(source, target)
            run.log_action("write", target, f"classified copy from {source}")


def classify(instance, run: RunContext, copy_files: bool = True) -> Path:
    registry_path = instance.register("documents")
    fields, rows = _read_rows(registry_path)
    taxonomy, rules, _ = _regles_de_classement(instance, journal=run.log_error)
    classified_dir = instance.artifact("classified_dir")
    workspace_root = instance.root("workspace")
    title_signatures = _title_signatures(taxonomy)
    head_chars = _title_head_chars(taxonomy)
    useful_floor = _useful_text_floor(taxonomy)

    processed = 0
    doubts = 0
    without_text = 0
    promotions = 0
    conflicts = 0
    ties = 0
    modificatifs = 0
    modificatifs_en_doute = 0
    human_kept = 0
    for row in rows:
        sample = _text_sample(instance, row)
        if tenue_par_un_humain(row):
            lot_de_la_personne = row.get("lot", "")
            _ranger_la_piece(
                instance, run, row, lot_de_la_personne, sample, copy_files and bool(lot_de_la_personne),
                workspace_root, classified_dir,
            )
            human_kept += 1
            continue
        extracted = _extracted_text(instance, row)
        titled, useful = title_signature_matches(
            extracted, title_signatures, head_chars, useful_floor
        )
        content = extracted[:CLASSIFICATION_CONTENT_CHARS]
        file_text = row.get("file_name", "").lower()
        path_text = row.get("original_path", "").lower().replace("\\", "/")
        lot, doc_type, score, tops = _classify(
            content, row.get("file_name", ""), row.get("original_path", ""), rules
        )

        titre_en_conflit = False
        if len(titled) == 1 and titled[0] != doc_type:
            promu = titled[0]
            named = _named_types(rules, file_text, path_text)
            if doc_type in named and promu not in named:
                titre_en_conflit = True
                conflicts += 1
                row["notes"] = append_note(
                    row.get("notes", ""),
                    f"Titre {promu} lu en tete, mais le nom du fichier designe {doc_type}:"
                    f" denominations en conflit, {doc_type} conserve sans preuve qui tranche.",
                )
            else:
                ancien = doc_type
                doc_type = promu
                lot = _rule_lot(rules, doc_type) or lot
                score = max(_type_score(rules, doc_type, content, file_text, path_text), 1)
                tops = [doc_type]
                row["notes"] = append_note(
                    row.get("notes", ""),
                    f"Titre {doc_type} lu en tete du texte extrait: type retenu contre {ancien}.",
                )
                promotions += 1

        action_modificatif, note_modificatif = jugement_du_modificatif(
            taxonomy, rules, extracted, doc_type,
            _named_types(rules, file_text, path_text), title_signatures,
        )
        doute_modificatif = action_modificatif == "douter"
        if action_modificatif:
            row["notes"] = append_note(row.get("notes", ""), note_modificatif)
        if action_modificatif == "promouvoir":
            doc_type = TYPE_MODIFICATIF
            lot = _rule_lot(rules, doc_type) or lot
            score = max(_type_score(rules, doc_type, content, file_text, path_text), 1)
            tops = [doc_type]
            modificatifs += 1
        elif doute_modificatif:
            modificatifs_en_doute += 1

        row["lot"] = lot
        row["document_type"] = doc_type
        if not row.get("suspected_date"):
            date_lue, source_date = date_du_document(extracted, row.get("file_name", ""))
            row["suspected_date"] = date_lue
            precision = note_de_date(date_lue, source_date, row.get("original_path", ""))
            if precision:
                row["notes"] = append_note(row.get("notes", ""), precision)
        row["classification_status"] = "AUTO_CLASSIFIED" if score else "A_CLASSER"

        if not useful:
            row["classification_status"] = CLASSIFICATION_NO_TEXT_STATUS
            row["notes"] = append_note(
                row.get("notes", ""),
                "Aucun texte utile extrait: le type ne repose sur aucune lecture du contenu.",
            )
            without_text += 1
        elif len(useful) < useful_floor and not _content_evidence(rules, doc_type, content):
            row["classification_status"] = CLASSIFICATION_NO_TEXT_STATUS
            row["notes"] = append_note(
                row.get("notes", ""),
                f"Texte utile trop court pour juger ({len(useful)} caracteres,"
                f" plancher {useful_floor}) et aucun mot du contenu ne soutient"
                f" {doc_type}: le type ne repose que sur le nom du fichier.",
            )
            without_text += 1
        elif titre_en_conflit or doute_modificatif:
            row["classification_status"] = CLASSIFICATION_DOUBT_STATUS
            doubts += 1
        elif len(titled) > 1:
            row["classification_status"] = CLASSIFICATION_DOUBT_STATUS
            row["notes"] = append_note(
                row.get("notes", ""),
                "Plusieurs titres reconnus en tete (" + ", ".join(sorted(titled)) + "): type a confirmer.",
            )
            doubts += 1
        elif title_signatures.get(doc_type, "") and not titled:
            verdict = title_signature_verdict(
                extracted, title_signatures[doc_type], head_chars, useful_floor
            )
            if verdict == CLASSIFICATION_NO_TEXT_STATUS:
                row["classification_status"] = verdict
                row["notes"] = append_note(
                    row.get("notes", ""),
                    "Texte extrait insuffisant pour juger le type: ni confirme, ni infirme.",
                )
                without_text += 1
            elif verdict == CLASSIFICATION_DOUBT_STATUS:
                row["classification_status"] = verdict
                row["notes"] = append_note(
                    row.get("notes", ""),
                    f"Titre {doc_type} absent de la tete du texte extrait: type a confirmer.",
                )
                doubts += 1

        if len(tops) > 1:
            row["notes"] = append_note(
                row.get("notes", ""),
                "Egalite de score entre " + ", ".join(sorted(tops))
                + f": {doc_type} retenu par l'ordre des regles, pas par une preuve.",
            )
            ties += 1

        _ranger_la_piece(instance, run, row, lot, sample, copy_files, workspace_root, classified_dir)
        processed += 1

    empreintes = reconcilier_par_empreinte(rows)
    if empreintes["lignes_sans_empreinte"]:
        run.log_error(
            f"reconciliation par empreinte impossible sur"
            f" {empreintes['lignes_sans_empreinte']} ligne(s) sans sha256"
        )

    write_csv(registry_path, fields, rows)
    run.log_action(
        "write",
        registry_path,
        f"classification processed={processed} doubt={doubts} no_text={without_text}"
        f" title_promoted={promotions} title_conflict={conflicts} ties={ties} human_kept={human_kept}"
        f" modificatifs={modificatifs} modificatifs_en_doute={modificatifs_en_doute}"
        f" empreintes_partagees={empreintes['groupes']}"
        f" desaccords_empreinte={empreintes['desaccords']}"
        f" champs_en_desaccord={empreintes['champs_en_desaccord'] or '-'}"
        f" lectures_partielles={empreintes['lectures_partielles']}"
        f" sans_empreinte={empreintes['lignes_sans_empreinte']}",
    )
    return registry_path
