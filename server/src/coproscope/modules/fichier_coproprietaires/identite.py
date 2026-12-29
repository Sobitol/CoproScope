import hashlib
import json
import re
import secrets
import sqlite3

from . import schema

IDENTITE = {
    "personnes_etats": ("civilite", "nom", "nom_naissance", "prenoms", "mention_syndic", "forme", "denomination",
                        "siren", "siege", "intitule", "fait_generateur"),
    "coordonnees": ("valeur", "precision"),
    "usages_coordonnees": ("precision",),
    "contacts_urgence": ("precision",),
    "mutations_etats": ("notaire",),
    "sources_etats": ("intitule", "emplacement"),
    "rattachements_lot": ("compte_syndic",),
    "lectures_cles": ("texte_lu", "designation_lue", "entete_lu", "normalisation"),
}
TEXTE_LIBRE_DE_TRACE = "a_verifier"
TYPE_A_ACCORD = "courriel"
REPLI = "autre"
LIBELLES_OUVERTS = {"coordonnees": "type", "usages_coordonnees": "usage", "contacts_urgence": "role",
                    "occupations": "nature"}
NON_DESIGNANTS = ("civilite", "forme", "entete_lu", "texte_lu", "designation_lue")
LONGUEUR_MINIMALE = 4
FONDEMENTS_D_EFFACEMENT = ()


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def empreinte(alea, contenu):
    return hashlib.sha256(bytes.fromhex(alea) + _canon(contenu).encode()).hexdigest()


def separer(table, cols):
    champs = IDENTITE.get(table, ()) + (TEXTE_LIBRE_DE_TRACE,)
    contenu = {c: cols[c] for c in champs if cols.get(c) is not None}
    return {c: v for c, v in cols.items() if c not in champs}, contenu


def _refuse(message):
    raise sqlite3.IntegrityError(message)


def valider(table, cols, contenu):
    if table == "personnes_etats":
        nature = cols.get("nature")
        if nature == "physique" and not contenu.get("nom"):
            _refuse("personnes_etats : une personne physique a un nom")
        if nature == "morale" and not all(contenu.get(c) for c in ("forme", "denomination")):
            _refuse("personnes_etats : une personne morale a une forme et une dénomination")
        if nature == "collectif" and not (cols.get("type_collectif") and contenu.get("intitule")):
            _refuse("personnes_etats : un collectif a un type et un intitulé")
        if nature is None and not contenu.get("mention_syndic"):
            _refuse("personnes_etats : une personne sans nature établie a la mention qui la désigne")
        siren = contenu.get("siren")
        if siren is not None and not (len(siren) == 9 and siren.isdigit()):
            _refuse("personnes_etats : un numéro SIREN a neuf chiffres")
    if table == "coordonnees" and cols.get("type") == TYPE_A_ACCORD and contenu.get("valeur") is not None \
            and cols.get("accord_expres") is None:
        _refuse("coordonnees : un courriel porte l'accord exprès, ou son absence")
    if table == "sources_etats" and not contenu.get("intitule"):
        _refuse("sources_etats : une pièce a un intitulé")
    libelle = LIBELLES_OUVERTS.get(table)
    if libelle and cols.get(libelle) == REPLI and not contenu.get("precision"):
        _refuse(f"{table} : « {REPLI} » exige sa précision ; une liste ouverte ne range rien en silence")


def valeurs_connues(db):
    out = set()
    for (contenu,) in db.execute("SELECT contenu FROM fiches_identite"):
        for champ, valeur in json.loads(contenu).items():
            if champ not in NON_DESIGNANTS and isinstance(valeur, str) and len(valeur.strip()) >= LONGUEUR_MINIMALE:
                out.add(valeur.strip().casefold())
    return out


def portee(tables=None):
    out = {}
    for table in schema.chainees(tables):
        defs = (schema.T if tables is None else tables)[table]
        structurees = schema.designantes(table, defs) | set(schema.PRODUITES.get(table, ()))
        texte = [nom for nom, c in schema.colonnes(defs) if c.split()[1] == "TEXT" and not schema.domaine_ferme(nom, c)]
        out[table] = ([c for c in texte if c not in structurees], [c for c in texte if c in structurees])
    return out


PORTEE = portee()


def _motif(valeurs):
    bouts = [(r"(?<!\w)" if re.match(r"\w", v[0]) else "") + re.escape(v) + (r"(?!\w)" if re.match(r"\w", v[-1]) else "")
             for v in sorted(valeurs, key=len, reverse=True)]
    return re.compile("|".join(bouts)) if bouts else None


def detecter_transaction(db, tx_id, connues_avant=frozenset()):
    connues = set(connues_avant) | valeurs_connues(db)
    tout = _motif(connues)
    if tout is None:
        return
    noms = _motif({v for v in connues if any(ch.isalpha() for ch in v)})
    auteur, motif = db.execute("SELECT auteur, motif FROM transactions WHERE tx_id = ?", (tx_id,)).fetchone()
    a_lire = [("transactions", "auteur", auteur, tout), ("transactions", "motif", motif, tout)]
    for table, (libres, structurees) in PORTEE.items():
        if libres or structurees:
            cols = libres + structurees
            for r in db.execute(f"SELECT {','.join(cols)} FROM {table} WHERE tx_id = ?", (tx_id,)):
                a_lire += [(table, c, v, tout if c in libres else noms) for c, v in zip(cols, r)]
    for table, col, valeur, cherche in a_lire:
        if isinstance(valeur, str) and cherche is not None and cherche.search(valeur.casefold()):
            _refuse(f"{table}.{col} : contient une valeur d'identité ; décrire sans nommer")
