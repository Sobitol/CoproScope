from __future__ import annotations

import json
import sqlite3

from . import schema

TABLE = {
    "personnes": {"nature": ("nature",)},
    "personnes_etats": {"siege": None},
    "mutations_etats": {"date_acte": ("date_acte",), "notifie_syndic_le": ("notifie_syndic_le",)},
    "membres_collectif": {"part": ("qp_num", "qp_den")},
    "lots_etats": {"bloc": ("bloc",), "entree": ("entree",), "etage": ("etage",), "nature": ("nature",)},
}
TAISABLES_DE_LA_FICHE = tuple(c for c, colonnes in TABLE["personnes_etats"].items() if colonnes is None)
CAUSES_DONNEES = tuple(c for c in schema.CAUSES_DU_SILENCE if c != "non_notee")
_EFFET = "la date de la pièce fait foi"
A_UN_SENS = {
    **{(t, "date_effet"): _EFFET for t in ("cles_etats", "lots_copropriete", "lectures_cles", "rattachements_lot",
                                           "membres_collectif", "liens_personnes", "coordonnees", "usages_coordonnees",
                                           "preferences_etats", "contacts_urgence", "occupations", "refs")},
    ("sources_etats", "date_piece"): "pièce sans date lue : son intitulé la désigne",
    ("fondements_juridiques", "version_debut"): "version sans date de début relevée",
    ("lots", "date_debut"): "depuis le règlement",
    ("cles_repartition", "date_debut"): "depuis le règlement",
    ("cles_etats", "base_englobante"): "la clé ne déborde pas le syndicat",
    ("lectures_cles", "lot_id"): "un total : il ne vise pas un lot",
    ("lectures_cles", "portee"): "une cellule : elle n'a pas de portée",
    ("lectures_cles", "valeur"): "illisible : l'état de la lecture le dit",
    ("lectures_cles", "page"): "page non relevée",
    ("personnes_etats", "nature"): "recopie la nature de sa personne : le silence se garde sur la personne",
    ("personnes_etats", "etat_registre"): "état au registre des entreprises non relevé",
    ("personnes_etats", "etat_constate_le"): "suit l'état au registre des entreprises",
    ("personnes_etats", "type_collectif"): "pas un collectif",
    ("rattachements_lot", "mutation_id"): "aucune mutation citée",
    ("liens_personnes", "lie_id"): "le lien est dit, son lié n'est pas désigné",
    ("liens_personnes", "lot_id"): "le lien vaut pour tous les lots",
    ("coordonnees", "accord_expres"): "sans objet : seul un courriel porte l'accord exprès",
    ("coordonnees", "communique_le"): "date de communication non relevée : la date de la pièce fait foi",
    ("preferences_etats", "telephone_principal"): "aucun téléphone principal choisi",
    ("preferences_etats", "voie_postale_recue_le"): "aucun choix de voie postale",
    ("preferences_etats", "voie_postale_effet_le"): "aucun choix de voie postale",
    ("fins", "mutation_id"): "fin sans mutation citée",
    **{("refs", c): "comme dans la table de la ligne attestée" for c in ("accord_expres", "communique_le", "mutation_id")},
    ("calculs", "corrige_calcul_id"): "le calcul n'en corrige pas d'autre",
    ("calculs", "motif"): "sans motif écrit",
    ("calculs", "version_sqlite"): "version du moteur non relevée",
    **{("calculs_lignes", c): "produit par le calcul" for c in ("lot_id", "personne_id", "votant", "montant_centimes",
                                                               "voix", "detail")},
    ("silences", "ecrivain"): "raison non notée : l'écrivain d'une absence d'avant la table n'a pas été relevé",
    ("silences", "cause"): "cause en amont non connue : l'écrivain tient lieu de raison",
    ("mots_des_niveaux", "mot"): "une confirmation ou une contradiction reprend le mot de la proposition qu'elle désigne",
    ("mots_des_niveaux", "page"): "une confirmation ou une contradiction reprend la page de la proposition qu'elle désigne",
    ("mots_des_niveaux", "cible"): "une proposition ou une saisie ne désigne aucune ligne",
}
INCONNU_A_UN_SENS = {("coordonnees", "accord_expres"): "non recueilli", ("refs", "accord_expres"): "non recueilli",
                     ("contacts_urgence", "accord"): "non recueilli",
                     ("usages_coordonnees", "declare_par_interesse"): "on ne sait pas si l'intéressé l'a déclaré",
                     ("personnes_etats", "etat_registre"): "inconnu au registre des entreprises"}
ECRIVAINS = {"import_fichier": "le fichier importé ne le portait pas",
             "import_cles": "la feuille des clés ne le portait pas",
             "geste": "la saisie ne le portait pas"}
CAUSES = {"piece_muette": "la pièce ne le dit pas", "ecarte": "écarté par une décision",
          "laisse_non_etabli": "laissé non établi par décision", "non_notee": "raison non notée"}


def _refuse(message):
    raise sqlite3.IntegrityError(message)


def cle_de_ligne(table, ligne):
    return str(ligne[schema.PK[table]] if table in schema.PK else ligne["ligne_id"])


def absents(table, cols, contenu):
    from .import_lecture import PAR_NATURE
    out = []
    for champ, colonnes in TABLE.get(table, {}).items():
        if colonnes is None:
            if contenu is not None and champ in PAR_NATURE.get(cols.get("nature"), ((), ()))[0] \
                    and not contenu.get(champ):
                out.append(champ)
        elif all(cols.get(c) is None for c in colonnes):
            out.append(champ)
    return out


def ecrire(tx, table, cols, contenu, rowid, ecrivain, causes):
    taits = absents(table, cols, contenu)
    for champ in causes:
        if champ not in taits:
            _refuse(f"silences : une raison vise {table}.{champ}, qui porte une valeur")
    cle = cle_de_ligne(table, {**cols, "ligne_id": rowid})
    for champ in taits:
        tx.ajouter("silences", table_cible=table, ligne_cible=cle, champ=champ, ecrivain=ecrivain,
                   cause=causes.get(champ), source_id=cols["source_id"], origine=cols["origine"])


def lire_fiche(db, table, ligne):
    if "ligne_id" not in ligne:
        return {}
    f = db.execute("SELECT contenu FROM fiches_identite WHERE table_cible = ? AND ligne_cible = ?",
                   (table, ligne["ligne_id"])).fetchone()
    if f:
        return json.loads(f[0])
    efface = db.execute("SELECT 1 FROM empreintes_identite WHERE table_cible = ? AND ligne_cible = ?",
                        (table, ligne["ligne_id"])).fetchone()
    return None if efface else {}


def controler(db, tx_id):
    poses = {(r[0], r[1], r[2]) for r in
             db.execute("SELECT table_cible, ligne_cible, champ FROM silences WHERE tx_id = ?", (tx_id,))}
    for table in TABLE:
        for r in db.execute(f"SELECT * FROM {table} WHERE tx_id = ?", (tx_id,)).fetchall():
            ligne = dict(r)
            for champ in absents(table, ligne, lire_fiche(db, table, ligne)):
                if (table, cle_de_ligne(table, ligne), champ) not in poses:
                    _refuse(f"{table}.{champ} : une absence s'écrit avec sa raison, dans la table des silences")
    for s in db.execute("SELECT table_cible, ligne_cible, champ FROM silences WHERE tx_id = ?", (tx_id,)).fetchall():
        table, champ = s[0], s[2]
        if champ not in TABLE.get(table, {}):
            _refuse(f"silences.champ : la table des silences ne garde pas ce champ de {table}")
        k = schema.PK.get(table, "ligne_id")
        r = db.execute(f"SELECT * FROM {table} WHERE CAST({k} AS TEXT) = ?", (s[1],)).fetchone()
        if r is None or champ not in absents(table, dict(r), lire_fiche(db, table, dict(r))):
            _refuse(f"silences : une raison vise {table}.{champ}, qui porte une valeur")


def texte(silence):
    return CAUSES[silence["cause"]] if silence["cause"] else ECRIVAINS[silence["ecrivain"]]


def raison(R, table, cible, champ, K):
    s = R.db.execute(f"SELECT x.ecrivain, x.cause FROM silences x WHERE x.table_cible = :t AND x.ligne_cible = :l "
                     f"AND x.champ = :c AND {R._valide('silences')} ORDER BY x.ligne_id DESC LIMIT 1",
                     {"t": table, "l": str(cible), "c": champ, "K": K}).fetchone()
    return texte({"ecrivain": s[0], "cause": s[1]}) if s else None
