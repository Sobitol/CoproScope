def d(col, null=True):
    c = f"{col} TEXT" + ("" if null else " NOT NULL")
    return c + f" CHECK ({col} IS NULL OR date({col}) IS {col})"


TX = "tx_id INTEGER NOT NULL REFERENCES transactions(tx_id)"
TRACE = [TX, "source_id TEXT NOT NULL REFERENCES sources(source_id)",
         "origine TEXT NOT NULL CHECK (origine IN ('EXTRAIT','CORRIGE_HUMAIN','IMPORTE'))"]
MOTIF = "motif TEXT NOT NULL CHECK (motif IN ('creation','mise_a_jour','correction'))"
DEPART = [d("date_effet"), d("date_piece", null=False)]

T = {}
T["sources"] = ["source_id TEXT PRIMARY KEY", TX]
T["sources_etats"] = [
    "ligne_id INTEGER PRIMARY KEY", "source_id TEXT NOT NULL REFERENCES sources(source_id)", d("date_piece"),
    "nature TEXT NOT NULL CHECK (nature IN ('liste_syndic_art32','pv_ag','convocation','notification_art6','acte_notarie',"
    "'registre_entreprises','etat_des_soldes','releve_eau','reglement_edd','courrier','declaration','autre'))",
    "niveau TEXT NOT NULL DEFAULT 'RESTREINT'", MOTIF, TX,
]
T["fondements_juridiques"] = [
    "ligne_id INTEGER PRIMARY KEY", "cle TEXT NOT NULL", "texte TEXT NOT NULL", "article TEXT NOT NULL",
    "legiarti TEXT NOT NULL CHECK (legiarti GLOB 'LEGIARTI[0-9]*')", d("version_debut"), d("lu_le", null=False), TX,
]
T["lots"] = ["lot_id TEXT PRIMARY KEY", d("date_debut"), *TRACE]
T["lots_etats"] = ["ligne_id INTEGER PRIMARY KEY", "lot_id TEXT NOT NULL REFERENCES lots(lot_id)",
                   "bloc TEXT", "entree TEXT", "etage TEXT", "nature TEXT", MOTIF, *TRACE]
T["cles_repartition"] = ["cle_repartition TEXT PRIMARY KEY", d("date_debut"), *TRACE]
T["cles_etats"] = ["ligne_id INTEGER PRIMARY KEY",
                   "cle_repartition TEXT NOT NULL REFERENCES cles_repartition(cle_repartition)",
                   "libelle TEXT NOT NULL", "base_tantiemes INTEGER NOT NULL CHECK (base_tantiemes > 0)",
                   "base_englobante INTEGER CHECK (base_englobante IS NULL OR base_englobante > base_tantiemes)",
                   MOTIF, *DEPART, *TRACE]
T["lots_copropriete"] = [
    "ligne_id INTEGER PRIMARY KEY", "lot_id TEXT NOT NULL REFERENCES lots(lot_id)",
    "cle_repartition TEXT NOT NULL REFERENCES cles_repartition(cle_repartition)",
    "tantiemes INTEGER NOT NULL CHECK (tantiemes >= 0)", *DEPART, *TRACE,
]
T["lectures_cles"] = [
    "ligne_id INTEGER PRIMARY KEY",
    "cle_repartition TEXT NOT NULL REFERENCES cles_repartition(cle_repartition)",
    "lot_id TEXT REFERENCES lots(lot_id)",
    "nature TEXT NOT NULL CHECK (nature IN ('cellule','total'))",
    "portee TEXT CHECK (portee IN ('cle','lots'))",
    "valeur INTEGER CHECK (valeur IS NULL OR valeur >= 0)",
    "etat_lecture TEXT NOT NULL CHECK (etat_lecture IN ('lue','corrigee','incertaine','illisible'))",
    "page INTEGER CHECK (page IS NULL OR page >= 1)",
    "empreinte_feuille TEXT NOT NULL CHECK (length(empreinte_feuille) = 64)",
    "empreinte_piece TEXT NOT NULL CHECK (length(empreinte_piece) = 64)",
    *DEPART, *TRACE,
    "CHECK ((nature = 'cellule') = (lot_id IS NOT NULL))",
    "CHECK ((nature = 'total') = (portee IS NOT NULL))",
    "CHECK ((etat_lecture = 'illisible') = (valeur IS NULL))",
]
T["lectures_cles_portees"] = [
    "ligne_id INTEGER PRIMARY KEY",
    "lecture_id INTEGER NOT NULL REFERENCES lectures_cles(ligne_id)",
    "lot_id TEXT NOT NULL REFERENCES lots(lot_id)", *TRACE,
]
T["personnes"] =["personne_id TEXT PRIMARY KEY",
                  "nature TEXT CHECK (nature IN ('physique','morale','collectif'))", *TRACE,
                  "UNIQUE (personne_id, nature)"]
T["personnes_etats"] = [
    "ligne_id INTEGER PRIMARY KEY", "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)", "nature TEXT", MOTIF,
    "etat_registre TEXT CHECK (etat_registre IN ('actif','cesse','radie','inconnu'))", d("etat_constate_le"),
    "type_collectif TEXT CHECK (type_collectif IN ('indivision','hoirie','demembrement'))", *TRACE,
    "FOREIGN KEY (personne_id, nature) REFERENCES personnes(personne_id, nature)",
    "CHECK (nature <> 'collectif' OR type_collectif IS NOT NULL)",
]
T["mutations"] = ["mutation_id TEXT PRIMARY KEY", *TRACE]
T["mutations_etats"] = [
    "ligne_id INTEGER PRIMARY KEY", "mutation_id TEXT NOT NULL REFERENCES mutations(mutation_id)",
    "nature TEXT NOT NULL CHECK (nature IN ('vente','donation','succession','partage','licitation','apport',"
    "'adjudication','extinction_usufruit','cession_droits_indivis','autre'))",
    d("date_acte"), d("notifie_syndic_le"), MOTIF, *TRACE,
]
T["rattachements_lot"] = [
    "ligne_id INTEGER PRIMARY KEY", "lot_id TEXT NOT NULL REFERENCES lots(lot_id)",
    "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)",
    "droit TEXT NOT NULL CHECK (droit IN ('pleine_propriete','usufruit','nue_propriete','usage','habitation'))",
    "qp_num INTEGER NOT NULL DEFAULT 1", "qp_den INTEGER NOT NULL DEFAULT 1",
    "mutation_id TEXT REFERENCES mutations(mutation_id)", *DEPART, *TRACE,
    "CHECK (qp_den > 0 AND qp_num > 0 AND qp_num <= qp_den)",
]
T["membres_collectif"] = [
    "ligne_id INTEGER PRIMARY KEY", "collectif_id TEXT NOT NULL",
    "collectif_nature TEXT NOT NULL DEFAULT 'collectif' CHECK (collectif_nature = 'collectif')",
    "membre_id TEXT NOT NULL REFERENCES personnes(personne_id)",
    "droit TEXT NOT NULL CHECK (droit IN ('indivis','usufruit','nue_propriete'))",
    "qp_num INTEGER", "qp_den INTEGER", *DEPART, *TRACE,
    "FOREIGN KEY (collectif_id, collectif_nature) REFERENCES personnes(personne_id, nature)",
    "CHECK (collectif_id <> membre_id)",
    "CHECK ((qp_num IS NULL) = (qp_den IS NULL) AND (qp_den IS NULL OR (qp_den > 0 AND qp_num > 0 AND qp_num <= qp_den)))",
]
T["liens_personnes"] = [
    "ligne_id INTEGER PRIMARY KEY", "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)",
    "lie_id TEXT REFERENCES personnes(personne_id)",
    "type_lien TEXT NOT NULL CHECK (type_lien IN ('mandataire_commun','organe_legal','liquidateur','tuteur','curateur',"
    "'mandataire_special','mandataire_protection_future','mandataire_ad_hoc','administrateur_legal','mandataire_posthume'))",
    "lot_id TEXT REFERENCES lots(lot_id)", *DEPART, *TRACE,
    "CHECK (lie_id IS NULL OR lie_id <> personne_id)",
]
T["coordonnees"] = [
    "ligne_id INTEGER PRIMARY KEY", "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)",
    "type TEXT NOT NULL CHECK (length(type) BETWEEN 2 AND 40)",
    "accord_expres TEXT CHECK (accord_expres IN ('oui','non','inconnu'))",
    d("communique_le"), *DEPART, *TRACE,
]
LIBELLE = "TEXT NOT NULL CHECK (length({c}) BETWEEN 2 AND 40)"
T["usages_coordonnees"] = [
    "ligne_id INTEGER PRIMARY KEY", "coordonnee_id INTEGER NOT NULL REFERENCES coordonnees(ligne_id)",
    "usage " + LIBELLE.format(c="usage"),
    "declare_par_interesse TEXT NOT NULL CHECK (declare_par_interesse IN ('oui','non','inconnu'))", *DEPART, *TRACE,
]
T["preferences_etats"] = [
    "ligne_id INTEGER PRIMARY KEY", "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)",
    "telephone_principal INTEGER REFERENCES coordonnees(ligne_id)",
    "voie_postale TEXT NOT NULL CHECK (voie_postale IN ('oui','non'))",
    d("voie_postale_recue_le"), d("voie_postale_effet_le"), MOTIF, *DEPART, *TRACE,
    "CHECK (voie_postale = 'non' OR voie_postale_recue_le IS NOT NULL)",
]
T["contacts_urgence"] = [
    "ligne_id INTEGER PRIMARY KEY", "lot_id TEXT NOT NULL REFERENCES lots(lot_id)",
    "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)", "role " + LIBELLE.format(c="role"),
    "ordre INTEGER NOT NULL CHECK (ordre >= 1)", "accord TEXT NOT NULL CHECK (accord IN ('oui','non','inconnu'))",
    *DEPART, *TRACE,
]
T["occupations"] = [
    "ligne_id INTEGER PRIMARY KEY", "lot_id TEXT NOT NULL REFERENCES lots(lot_id)",
    "personne_id TEXT NOT NULL REFERENCES personnes(personne_id)", "nature " + LIBELLE.format(c="nature"),
    *DEPART, *TRACE,
]
ENSEMBLES = ["rattachements_lot", "membres_collectif", "coordonnees", "usages_coordonnees", "contacts_urgence", "occupations"]
ANCRES_DATEES = ["lots", "cles_repartition"]
FINISSABLES = ENSEMBLES + ANCRES_DATEES
FERME_PAR_DECLENCHEUR = "/* domaine fermé par déclencheur */"
CIBLE = f"table_cible TEXT NOT NULL {FERME_PAR_DECLENCHEUR}"
SILENCIEUSES = ["personnes", "personnes_etats", "mutations_etats", "membres_collectif", "lots_etats"]
ECRIVAINS_DU_SILENCE = ("import_fichier", "import_cles", "geste")
CAUSES_DU_SILENCE = ("piece_muette", "ecarte", "laisse_non_etabli", "non_notee")
NIVEAUX = ("batiment", "escalier", "etage", "emplacement")
FONDEMENT_DES_NIVEAUX = "d55.71-3"
ASSERTIONS_DES_NIVEAUX = ("lu", "saisi", "confirme", "contredit")
T["fins"] = [
    "ligne_id INTEGER PRIMARY KEY", CIBLE,
    "ligne_cible TEXT NOT NULL", d("date_fin", null=False),
    "mutation_id TEXT REFERENCES mutations(mutation_id)", d("date_piece", null=False), *TRACE,
    "CHECK (mutation_id IS NULL OR table_cible = 'rattachements_lot')",
]
REFERENCABLES = ["rattachements_lot", "membres_collectif", "liens_personnes", "coordonnees", "fins"]
DITS = {"accord_expres": "coordonnees", "communique_le": "coordonnees", "mutation_id": "rattachements_lot"}
ABSENCE = "inconnu"
T["refs"] = ["ref TEXT PRIMARY KEY", CIBLE,
             "ligne_cible TEXT NOT NULL", *DEPART, "source_id TEXT NOT NULL REFERENCES sources(source_id)",
             *(next(c for c in T[t] if c.split()[0] == nom) for nom, t in DITS.items()),
             "ecrit_la_ligne INTEGER NOT NULL DEFAULT 0 CHECK (ecrit_la_ligne IN (0, 1))", TX]
T["fiches_identite"] = ["ligne_id INTEGER PRIMARY KEY", "table_cible TEXT NOT NULL", "ligne_cible INTEGER NOT NULL",
                        "alea TEXT NOT NULL CHECK (length(alea) = 32)", "contenu TEXT NOT NULL CHECK (json_valid(contenu))", TX]
T["empreintes_identite"] = ["ligne_id INTEGER PRIMARY KEY", "fiche_id INTEGER NOT NULL", "table_cible TEXT NOT NULL",
                            "ligne_cible INTEGER NOT NULL", "empreinte TEXT NOT NULL CHECK (length(empreinte) = 64)", TX]
T["effacements"] = ["ligne_id INTEGER PRIMARY KEY", "fiche_id INTEGER NOT NULL", "fondement TEXT NOT NULL",
                    "motif TEXT NOT NULL CHECK (length(motif) >= 10)", TX]
ANNULABLES = ["sources", "sources_etats", "fondements_juridiques", "lots", "lots_etats", "cles_repartition",
              "cles_etats", "lots_copropriete", "personnes", "personnes_etats", "mutations", "mutations_etats",
              "rattachements_lot", "membres_collectif", "liens_personnes", "coordonnees", "fins",
              "usages_coordonnees", "preferences_etats", "contacts_urgence", "occupations",
              "lectures_cles",
              "silences",
              "mots_des_niveaux"]
HORS_ANNULATION = {
    "transactions": "le journal : une transaction ne s'annule pas, une autre la suit",
    "racine": "posée à la naissance, avant toute transaction, et jamais modifiée",
    "racine_alea": "posée à la naissance, avant toute transaction, et jamais modifiée",
    "lectures_cles_portees": "une ligne de portée vaut ce que vaut son total ; elle ne s'annule pas seule",
    "refs": "une attestation ne s'annule pas : une ligne annulée garde la sienne (R10)",
    "fiches_identite": "hors chaîne : une fiche s'efface par une ligne d'effacement, qui nomme son fondement",
    "empreintes_identite": "l'empreinte salée d'une fiche suit sa fiche",
    "effacements": "un effacement ne se défait pas",
    "annulations": "une annulation se lève par un rétablissement, le dernier effet fait foi",
    "calculs": "un calcul se corrige par un autre calcul qui le cite",
    "calculs_lignes": "les lignes d'un calcul suivent leur calcul",
    "migrations_schema": "une migration ne s'annule pas",
}
T["annulations"] = [
    "annulation_id INTEGER PRIMARY KEY", CIBLE,
    "ligne_cible TEXT NOT NULL", "effet TEXT NOT NULL CHECK (effet IN ('annule','retablit'))",
    "motif TEXT NOT NULL CHECK (length(motif) >= 10)",
    TX, "source_id TEXT NOT NULL REFERENCES sources(source_id)",
]
CIBLES = {"annulations": ANNULABLES, "fins": FINISSABLES, "refs": REFERENCABLES, "silences": SILENCIEUSES}
T["calculs"] = [
    "calcul_id INTEGER PRIMARY KEY",
    "nature TEXT NOT NULL CHECK (nature IN ('appel_de_fonds','repartition_charges','repartition_travaux',"
    "'feuille_presence','liste_art32','autre'))",
    "version_calcul TEXT NOT NULL", "code_empreinte TEXT NOT NULL",
    d("date_monde", null=False),
    "etat_base_tx INTEGER NOT NULL REFERENCES transactions(tx_id)",
    "parametres TEXT NOT NULL CHECK (json_valid(parametres))",
    "empreinte_resultat TEXT NOT NULL",
    "corrige_calcul_id INTEGER REFERENCES calculs(calcul_id)", "motif TEXT",
    "version_sqlite TEXT",
    TX, "CHECK (etat_base_tx < tx_id)",
]
T["calculs_lignes"] = [
    "ligne_id INTEGER PRIMARY KEY", "calcul_id INTEGER NOT NULL REFERENCES calculs(calcul_id)",
    "lot_id TEXT REFERENCES lots(lot_id)", "personne_id TEXT REFERENCES personnes(personne_id)",
    "votant TEXT", "montant_centimes INTEGER", "voix INTEGER", "detail TEXT", TX,
]
T["silences"] = [
    "ligne_id INTEGER PRIMARY KEY", CIBLE, "ligne_cible TEXT NOT NULL", "champ TEXT NOT NULL",
    "ecrivain TEXT CHECK (ecrivain IN (" + ",".join(f"'{e}'" for e in ECRIVAINS_DU_SILENCE) + "))",
    "cause TEXT CHECK (cause IN (" + ",".join(f"'{c}'" for c in CAUSES_DU_SILENCE) + "))", *TRACE,
    "CHECK (ecrivain IS NOT NULL OR cause IS 'non_notee')",
]
T["migrations_schema"] = [
    "ligne_id INTEGER PRIMARY KEY",
    "version_avant INTEGER NOT NULL CHECK (version_avant >= 1)",
    "empreinte_avant TEXT NOT NULL CHECK (length(empreinte_avant) = 64)",
    "version_apres INTEGER NOT NULL CHECK (version_apres > version_avant)",
    "empreinte_apres TEXT NOT NULL CHECK (length(empreinte_apres) = 64)",
    TX,
]
T["mots_des_niveaux"] = [
    "ligne_id INTEGER PRIMARY KEY",
    "role TEXT NOT NULL CHECK (role IN (" + ",".join(f"'{n}'" for n in NIVEAUX) + "))",
    "assertion TEXT NOT NULL CHECK (assertion IN (" + ",".join(f"'{a}'" for a in ASSERTIONS_DES_NIVEAUX) + "))",
    "mot TEXT CHECK (mot IS NULL OR length(mot) BETWEEN 2 AND 40)",
    "page INTEGER CHECK (page IS NULL OR page >= 1)",
    "cible INTEGER REFERENCES mots_des_niveaux(ligne_id)",
    *TRACE,
    "CHECK ((assertion IN ('lu','saisi')) = (mot IS NOT NULL))",
    "CHECK ((assertion IN ('lu','saisi')) = (page IS NOT NULL))",
    "CHECK ((assertion IN ('confirme','contredit')) = (cible IS NOT NULL))",
    "CHECK ((assertion = 'lu') = (origine = 'EXTRAIT'))",
]

PK = {"sources": "source_id", "lots": "lot_id", "cles_repartition": "cle_repartition",
      "personnes": "personne_id", "mutations": "mutation_id"}

HORS_CHAINE = ["fiches_identite"]
CLES_DE_LIGNE = {"annulations": ("ligne_cible",), "fins": ("ligne_cible",), "refs": ("ligne_cible",),
                 "silences": ("ligne_cible",)}
PRODUITES = {"empreintes_identite": ("table_cible", "empreinte"), "calculs_lignes": ("votant", "detail"),
             "calculs": ("code_empreinte", "parametres", "empreinte_resultat", "version_sqlite"),
             "lectures_cles": ("empreinte_feuille", "empreinte_piece"),
             "silences": ("champ",), "migrations_schema": ("empreinte_avant", "empreinte_apres")}
CONTRAINTES = ("CHECK", "FOREIGN KEY", "UNIQUE", "PRIMARY KEY")


def chainees(tables=None):
    return [t for t in (T if tables is None else tables) if t not in HORS_CHAINE]


def colonnes(defs):
    return [(c.split()[0], c) for c in defs if not c.startswith(CONTRAINTES)]


def designantes(table, defs):
    out = {nom for nom, c in colonnes(defs) if "PRIMARY KEY" in c or "REFERENCES" in c} | set(CLES_DE_LIGNE.get(table, ()))
    for c in defs:
        if c.startswith("FOREIGN KEY ("):
            out |= {x.strip() for x in c[len("FOREIGN KEY ("):c.index(")")].split(",")}
    return out


def domaine_ferme(nom, definition):
    return any(f in definition for f in (f"CHECK ({nom} IN (", f"CHECK ({nom} = '", f"date({nom}) IS {nom}",
                                         FERME_PAR_DECLENCHEUR))


UNIQUES = {"cles_etats": ["cle_repartition"], "lots_copropriete": ["lot_id", "cle_repartition"],
           "liens_personnes": ["personne_id", "type_lien", "lot_id"], "preferences_etats": ["personne_id"]}

ENTETE = """CREATE TABLE transactions (
  tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
  horodatage TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  auteur TEXT NOT NULL,
  motif TEXT NOT NULL CHECK (length(motif) >= 5),
  empreinte_precedente TEXT NOT NULL,
  empreinte TEXT
) STRICT;
CREATE TABLE racine (
  racine_id INTEGER PRIMARY KEY CHECK (racine_id = 1),
  instance_id TEXT NOT NULL,
  lieu_empreinte TEXT NOT NULL CHECK (length(lieu_empreinte) = 64),
  immatriculation TEXT,
  empreinte TEXT NOT NULL CHECK (length(empreinte) = 64)
) STRICT;
CREATE TABLE racine_alea (
  alea_id INTEGER PRIMARY KEY CHECK (alea_id = 1),
  alea TEXT NOT NULL CHECK (length(alea) = 32)
) STRICT;
CREATE TRIGGER racine_avant_toute_transaction BEFORE INSERT ON racine
  WHEN EXISTS (SELECT 1 FROM transactions)
BEGIN SELECT RAISE(ABORT, 'racine : elle se pose à la naissance, avant toute transaction'); END;
CREATE TRIGGER racine_alea_avant_toute_transaction BEFORE INSERT ON racine_alea
  WHEN EXISTS (SELECT 1 FROM transactions)
BEGIN SELECT RAISE(ABORT, 'racine : elle se pose à la naissance, avant toute transaction'); END;
CREATE TRIGGER racine_sans_modification BEFORE UPDATE ON racine
BEGIN SELECT RAISE(ABORT, 'racine : elle ne se modifie pas'); END;
CREATE TRIGGER racine_sans_suppression BEFORE DELETE ON racine
BEGIN SELECT RAISE(ABORT, 'racine : elle ne s''efface pas'); END;
CREATE TRIGGER racine_alea_sans_modification BEFORE UPDATE ON racine_alea
BEGIN SELECT RAISE(ABORT, 'racine : elle ne se modifie pas'); END;
CREATE TRIGGER racine_alea_sans_suppression BEFORE DELETE ON racine_alea
BEGIN SELECT RAISE(ABORT, 'racine : elle ne s''efface pas'); END;
CREATE TRIGGER transactions_ouverture BEFORE INSERT ON transactions BEGIN
  SELECT RAISE(ABORT, 'transactions : une transaction est déjà ouverte')
    WHERE EXISTS (SELECT 1 FROM transactions WHERE empreinte IS NULL);
  SELECT RAISE(ABORT, 'transactions : horodatage imposé par le moteur, pas de date fournie à la main')
    WHERE abs(julianday(NEW.horodatage) - julianday('now')) * 86400 > 2;
  SELECT RAISE(ABORT, 'transactions : horodatage antérieur à la transaction précédente')
    WHERE NEW.horodatage < (SELECT max(horodatage) FROM transactions);
  SELECT RAISE(ABORT, 'transactions : empreinte précédente qui ne suit pas la chaîne')
    WHERE NEW.empreinte_precedente IS NOT COALESCE((SELECT empreinte FROM transactions ORDER BY tx_id DESC LIMIT 1),
                                                    (SELECT empreinte FROM racine), 'GENESE');
  SELECT RAISE(ABORT, 'transactions : une transaction naît ouverte') WHERE NEW.empreinte IS NOT NULL;
END;
CREATE TRIGGER transactions_fermeture BEFORE UPDATE ON transactions
  WHEN OLD.empreinte IS NOT NULL OR NEW.empreinte IS NULL
    OR NEW.tx_id IS NOT OLD.tx_id OR NEW.horodatage IS NOT OLD.horodatage OR NEW.auteur IS NOT OLD.auteur
    OR NEW.motif IS NOT OLD.motif OR NEW.empreinte_precedente IS NOT OLD.empreinte_precedente
BEGIN SELECT RAISE(ABORT, 'transactions : seule la fermeture (pose de l''empreinte) est permise'); END;
CREATE TRIGGER transactions_sans_suppression BEFORE DELETE ON transactions
BEGIN SELECT RAISE(ABORT, 'transactions : le journal ne s''efface pas'); END;
"""


def _valide_maintenant(t, a):
    return (f"COALESCE((SELECT e.effet FROM annulations e WHERE e.table_cible = '{t}' AND e.ligne_cible = CAST({a}.ligne_id AS TEXT) "
            f"ORDER BY e.annulation_id DESC LIMIT 1), 'retablit') <> 'annule'")


def schema_sql():
    out = ["-- Registre des copropriétaires. Produit par schema.py : ne pas éditer à la main.",
           "PRAGMA foreign_keys = ON;", "", ENTETE]
    for t, cols in T.items():
        out.append(f"CREATE TABLE {t} (\n  " + ",\n  ".join(cols) + "\n) STRICT;")
        out.append(f"CREATE TRIGGER {t}_dans_transaction_ouverte BEFORE INSERT ON {t} "
                   f"WHEN (SELECT empreinte IS NULL FROM transactions WHERE tx_id = NEW.tx_id) IS NOT 1 BEGIN "
                   f"SELECT RAISE(ABORT, '{t} : écriture hors d''une transaction ouverte'); END;")
        out.append(f"CREATE TRIGGER {t}_ajout_seul_u BEFORE UPDATE ON {t} BEGIN "
                   f"SELECT RAISE(ABORT, '{t} : ajout seul, une ligne ne se modifie pas (annuler puis ressaisir)'); END;")
        efface = " WHEN NOT EXISTS (SELECT 1 FROM effacements e WHERE e.fiche_id = OLD.ligne_id)" if t == "fiches_identite" else ""
        out.append(f"CREATE TRIGGER {t}_ajout_seul_d BEFORE DELETE ON {t}{efface} BEGIN "
                   f"SELECT RAISE(ABORT, '{t} : ajout seul, une ligne ne s''efface pas (annuler)'); END;")
        out.append("")

    out += _domaines_des_cibles()
    out.append(_coherence_des_annulations())
    for t, cles in UNIQUES.items():
        meme = " AND ".join(f"y.{c} IS NEW.{c}" for c in cles)
        out.append(f"""CREATE TRIGGER {t}_une_valeur_par_date BEFORE INSERT ON {t} BEGIN
  SELECT RAISE(ABORT, '{t} : une valeur existe déjà à cette date ; annuler la ligne fausse, puis saisir')
    WHERE EXISTS (SELECT 1 FROM {t} y WHERE {meme}
      AND COALESCE(y.date_effet, y.date_piece) = COALESCE(NEW.date_effet, NEW.date_piece) AND {_valide_maintenant(t, 'y')});
END;""")
        meme_xy = " AND ".join(f"y.{c} IS x.{c}" for c in cles)
        out.append(f"""CREATE TRIGGER annulations_retablit_{t} BEFORE INSERT ON annulations
  WHEN NEW.effet = 'retablit' AND NEW.table_cible = '{t}' BEGIN
  SELECT RAISE(ABORT, '{t} : rétablir créerait deux valeurs à la même date ; annuler d''abord celle qui l''a remplacée')
    WHERE EXISTS (SELECT 1 FROM {t} x, {t} y WHERE x.ligne_id = CAST(NEW.ligne_cible AS INTEGER) AND y.ligne_id <> x.ligne_id
      AND {meme_xy} AND COALESCE(y.date_effet, y.date_piece) = COALESCE(x.date_effet, x.date_piece) AND {_valide_maintenant(t, 'y')});
END;""")
    out.append(_gardes_des_fins())
    out.append(_gardes_des_lectures())
    out.append(GARDE_DES_NATURES)
    out.append(_gardes_des_mots())
    return "\n".join(out)


GARDE_DES_NATURES = """CREATE TRIGGER personnes_etats_nature_de_sa_personne BEFORE INSERT ON personnes_etats
  WHEN EXISTS (SELECT 1 FROM personnes p WHERE p.personne_id = NEW.personne_id AND p.nature IS NOT NEW.nature) BEGIN
  SELECT RAISE(ABORT, 'personnes_etats : la nature d''un état est celle de sa personne'); END;"""


def _domaines_des_cibles(cibles=None):
    out = []
    for t, liste in (CIBLES if cibles is None else cibles).items():
        dans = ",".join(f"'{x}'" for x in liste)
        out.append(f"CREATE TRIGGER {t}_table_cible BEFORE INSERT ON {t} WHEN NEW.table_cible NOT IN ({dans}) BEGIN "
                   f"SELECT RAISE(ABORT, '{t}.table_cible : table hors de la liste du schéma'); END;")
    return out


def _coherence_des_annulations(annulables=None):
    cases = "\n".join(f"    WHEN '{t}' THEN (SELECT count(*) FROM {t} WHERE CAST({PK.get(t, 'ligne_id')} AS TEXT) = NEW.ligne_cible)"
                      for t in (ANNULABLES if annulables is None else annulables))
    return f"""CREATE TRIGGER annulations_coherence BEFORE INSERT ON annulations BEGIN
  SELECT RAISE(ABORT, 'annulations : la ligne visée n''existe pas')
    WHERE (CASE NEW.table_cible
{cases}
      END) = 0;
  SELECT RAISE(ABORT, 'annulations : ligne déjà annulée')
    WHERE NEW.effet = 'annule' AND (SELECT effet FROM annulations WHERE table_cible = NEW.table_cible
          AND ligne_cible = NEW.ligne_cible ORDER BY annulation_id DESC LIMIT 1) IS 'annule';
  SELECT RAISE(ABORT, 'annulations : rien à rétablir, la ligne n''est pas annulée')
    WHERE NEW.effet = 'retablit' AND (SELECT effet FROM annulations WHERE table_cible = NEW.table_cible
          AND ligne_cible = NEW.ligne_cible ORDER BY annulation_id DESC LIMIT 1) IS NOT 'annule';
END;
"""


def _gardes_des_lectures():
    return """CREATE TRIGGER lectures_cles_portees_avec_leur_total BEFORE INSERT ON lectures_cles_portees BEGIN
  SELECT RAISE(ABORT, 'lectures_cles_portees : la portée s''écrit avec son total, dans la même transaction')
    WHERE (SELECT tx_id FROM lectures_cles WHERE ligne_id = NEW.lecture_id) IS NOT NEW.tx_id;
  SELECT RAISE(ABORT, 'lectures_cles_portees : seul un total de portée lots a des lots')
    WHERE (SELECT portee FROM lectures_cles WHERE ligne_id = NEW.lecture_id) IS NOT 'lots';
END;"""


def _gardes_des_mots():
    return f"""CREATE TRIGGER mots_des_niveaux_cible_une_proposition BEFORE INSERT ON mots_des_niveaux
  WHEN NEW.cible IS NOT NULL BEGIN
  SELECT RAISE(ABORT, 'mots_des_niveaux : une confirmation ou une contradiction désigne une proposition lue')
    WHERE NOT EXISTS (SELECT 1 FROM mots_des_niveaux d WHERE d.ligne_id = NEW.cible AND d.assertion = 'lu');
  SELECT RAISE(ABORT, 'mots_des_niveaux : la proposition désignée est celle d''un autre niveau')
    WHERE NOT EXISTS (SELECT 1 FROM mots_des_niveaux d WHERE d.ligne_id = NEW.cible AND d.role = NEW.role);
  SELECT RAISE(ABORT, 'mots_des_niveaux : une proposition annulée ne se confirme ni ne se contredit')
    WHERE EXISTS (SELECT 1 FROM mots_des_niveaux d WHERE d.ligne_id = NEW.cible
      AND NOT ({_valide_maintenant('mots_des_niveaux', 'd')}));
END;"""


def _gardes_des_fins(finissables=None):
    def selon(expr, debut=False):
        return "(CASE NEW.table_cible " + " ".join(
            f"WHEN '{t}' THEN (SELECT {(('date_debut' if t in ANCRES_DATEES else 'COALESCE(date_effet, date_piece)') if debut else expr)} "
            f"FROM {t} WHERE CAST({PK.get(t, 'ligne_id')} AS TEXT) = NEW.ligne_cible)"
            for t in (FINISSABLES if finissables is None else finissables)) + " END)"
    return f"""CREATE TRIGGER fins_coherence BEFORE INSERT ON fins BEGIN
  SELECT RAISE(ABORT, 'fins : la ligne visée n''existe pas') WHERE {selon('count(*)')} = 0;
  SELECT RAISE(ABORT, 'fins : une fin ne vise jamais une ligne annulée')
    WHERE (SELECT effet FROM annulations WHERE table_cible = NEW.table_cible AND ligne_cible = NEW.ligne_cible
           ORDER BY annulation_id DESC LIMIT 1) IS 'annule';
  SELECT RAISE(ABORT, 'fins : cette ligne a déjà une fin ; annuler la fin fausse, puis saisir')
    WHERE EXISTS (SELECT 1 FROM fins f WHERE f.table_cible = NEW.table_cible AND f.ligne_cible = NEW.ligne_cible
      AND {_valide_maintenant('fins', 'f')});
  SELECT RAISE(ABORT, 'fins : une fin ne précède pas le début de sa ligne')
    WHERE NEW.date_fin < {selon('', debut=True)};
END;
CREATE TRIGGER annulations_retablit_fins BEFORE INSERT ON annulations
  WHEN NEW.effet = 'retablit' AND NEW.table_cible = 'fins' BEGIN
  SELECT RAISE(ABORT, 'fins : rétablir donnerait deux fins à la même ligne ; annuler d''abord celle qui l''a remplacée')
    WHERE EXISTS (SELECT 1 FROM fins x, fins y WHERE x.ligne_id = CAST(NEW.ligne_cible AS INTEGER) AND y.ligne_id <> x.ligne_id
      AND y.table_cible = x.table_cible AND y.ligne_cible = x.ligne_cible AND {_valide_maintenant('fins', 'y')});
END;"""
