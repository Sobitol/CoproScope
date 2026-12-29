import json

CHAMPS_REGLE: dict[str, tuple[str, ...]] = {
    "lot": ("lot",),
    "document_type": ("document_type", "type_document"),
    "priority": ("priority", "priorite"),
    "filename_patterns": ("filename_patterns", "motifs_nom_fichier"),
    "path_patterns": ("path_patterns", "motifs_chemin"),
    "keywords": ("keywords", "mots_cles"),
    "filename_weight": ("filename_weight", "poids_nom_fichier"),
    "path_weight": ("path_weight", "poids_chemin"),
    "keyword_weight": ("keyword_weight", "poids_mot_cle"),
}

CHAMPS_DOCUMENTAIRES = frozenset({"fondement"})

NOMS_CHAMPS_REGLE = frozenset(
    nom for alias in CHAMPS_REGLE.values() for nom in alias
) | CHAMPS_DOCUMENTAIRES

CHAMPS_TAXONOMIE = frozenset(
    {"rules", "regles", "title_signature", "signature_titre", "signature_modificatif", "version"}
)


def _champ_regle(rule: dict, champ: str, defaut):
    for alias in CHAMPS_REGLE[champ]:
        if alias in rule:
            return rule[alias]
    return defaut


def _verifier_taxonomie(taxonomy: dict, journal=None) -> list[str]:
    inconnues = sorted(set(taxonomy) - CHAMPS_TAXONOMIE)
    if not inconnues:
        return []
    message = (
        f"fichier de taxonomie: cles de tete non lues par le classement "
        f"{inconnues}. Attendu l'une de {sorted(CHAMPS_TAXONOMIE)}. Si l'une "
        "d'elles doit regler le classement, il faut la declarer dans "
        "CHAMPS_TAXONOMIE; sinon elle appartient a une autre voie."
    )
    if journal is not None:
        journal(message)
    return [message]


CHAMPS_REQUIS = ("lot", "document_type")


def _nom_regle(rule: dict) -> str:
    return str(_champ_regle(rule, "document_type", "") or "?")


def _verifier_regles(rules: list[dict], journal=None) -> list[str]:
    signalements: list[str] = []
    for numero, rule in enumerate(rules, start=1):
        manquants = [c for c in CHAMPS_REQUIS if _champ_regle(rule, c, None) is None]
        if manquants:
            raise ValueError(
                f"regle de classement n°{numero} ({_nom_regle(rule)}): champs "
                f"requis absents {manquants}. Une regle qui gagne le score sans "
                "eux fait ranger une piece dans un lot que personne n'a ecrit."
            )
        inconnues = sorted(set(rule) - NOMS_CHAMPS_REGLE)
        if inconnues:
            signalements.append(
                f"regle de classement n°{numero} ({_nom_regle(rule)}): champs "
                f"non lus par le classifieur {inconnues}. Attendu l'un de "
                f"{sorted(NOMS_CHAMPS_REGLE)}. Le classement ignore ces champs: "
                "s'ils doivent peser, il faut les declarer dans CHAMPS_REGLE."
            )
    if journal is not None:
        for message in signalements:
            journal(message)
    return signalements


def _regles_de_classement(instance, journal=None) -> tuple[dict, list[dict], list[str]]:
    taxonomy = _load_taxonomy(instance)
    signalements = list(_verifier_taxonomie(taxonomy, journal=journal))
    rules = taxonomy.get("rules", taxonomy.get("regles", []))
    signalements.extend(_verifier_regles(rules, journal=journal))
    return taxonomy, rules, signalements


def lire_les_regles_de_classement(instance) -> dict:
    taxonomy, _, signalements = _regles_de_classement(instance)
    if signalements:
        raise ValueError(f"fichier de classement: {len(signalements)} signalement(s)")
    return taxonomy


CHAMPS_TAXONOMIE_SANS_EFFET = frozenset({"version"})

CHAMP_ABSENT = "(absent)"


def empreinte_bareme(taxonomy: dict) -> str:
    lignes: list[str] = []
    tete = (set(taxonomy) & CHAMPS_TAXONOMIE) - CHAMPS_TAXONOMIE_SANS_EFFET
    for cle in sorted(tete - {"rules", "regles"}):
        lignes.append(f"tete/{cle}={_valeur_stable(taxonomy[cle])}")
    lignes.sort()
    regles = list(taxonomy.get("rules", taxonomy.get("regles", [])))
    lignes.append(
        "ordre/types=" + _valeur_stable([_rule_type_empreinte(r) for r in regles])
    )
    for rang, rule in enumerate(regles):
        champs = ";".join(
            f"{champ}={_valeur_stable(_champ_regle(rule, champ, CHAMP_ABSENT))}"
            for champ in sorted(CHAMPS_REGLE)
        )
        lignes.append(f"regle[{rang:03d}]/" + champs)
    return "\n".join(lignes)


def _rule_type_empreinte(rule: dict) -> str:
    return str(_champ_regle(rule, "document_type", CHAMP_ABSENT))


def _valeur_stable(valeur) -> str:
    return json.dumps(valeur, ensure_ascii=False, sort_keys=True, default=str)
