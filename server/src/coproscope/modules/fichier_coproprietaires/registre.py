import contextlib, hashlib, json, os, pathlib, secrets, sqlite3
from types import MappingProxyType

from . import identite, schema, silences, version_schema
from .calculs import Calculs
from .cles import Cles
from .joindre import Joindre
from .memoire import Memoire
from .niveaux import Niveaux
from .schema import PK, schema_sql

ICI = pathlib.Path(__file__)
TABLES = schema.chainees()
AVEC_ORIGINE = {t for t, defs in schema.T.items() if any(c.startswith("origine ") for c in defs)}
VOTANTS = {"physique": ("tuteur", "mandataire_special", "mandataire_protection_future", "mandataire_ad_hoc"),
           "morale": ("organe_legal", "liquidateur", "mandataire_ad_hoc")}
VOTANT_NON_ETABLI = "VOTANT NON ÉTABLI : NATURE NON ÉTABLIE"


def _empreinte_racine(alea, instance_id, lieu_empreinte, immatriculation):
    return identite.empreinte(alea, {"instance_id": instance_id, "lieu_empreinte": lieu_empreinte,
                                     "immatriculation": immatriculation})


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def empreinte_code(db=None, racine=None):
    h, racine = hashlib.sha256(), racine or ICI.parent
    for f in sorted(racine.rglob("*.py")):
        h.update(f.relative_to(racine).as_posix().encode() + b"\n" + f.read_bytes().replace(b"\r\n", b"\n"))
    if db is not None:
        for (sql,) in db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type, name"):
            h.update(b"\n" + " ".join(sql.split()).encode())
    return h.hexdigest()[:16]


class Registre(Joindre, Calculs, Memoire, Cles, Niveaux):
    def __init__(self, chemin=":memory:", creer=False, lecture_seule=False):
        if chemin == ":memory:":
            self.db = sqlite3.connect(chemin, isolation_level=None)
        else:
            mode = "ro" if lecture_seule else ("rwc" if creer else "rw")
            self.db = sqlite3.connect(f"{pathlib.Path(chemin).resolve().as_uri()}?mode={mode}", uri=True, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        if creer:
            self.db.executescript(f"BEGIN;\n{schema_sql()}\nCOMMIT;")
        elif chemin != ":memory:":
            accepte = False
            try:
                version_schema.controler_a_l_ouverture(self.db)
                accepte = True
            finally:
                if not accepte:
                    self.db.close()

    @classmethod
    @contextlib.contextmanager
    def naissance(cls, chemin):
        chemin = pathlib.Path(chemin)
        temp = chemin.with_name(f".{chemin.name}.{secrets.token_hex(8)}.naissance")
        reg = cls(temp, creer=True)
        try:
            yield reg
            reg.db.close()
            os.link(temp, chemin)
        finally:
            reg.db.close()
            temp.unlink(missing_ok=True)

    def poser_racine(self, instance_id, lieu, immatriculation=None):
        alea = secrets.token_hex(16)
        lieu_empreinte = identite.empreinte(alea, {"lieu": str(lieu)})
        empreinte = _empreinte_racine(alea, instance_id, lieu_empreinte, immatriculation)
        self.db.execute("BEGIN IMMEDIATE")
        posee = False
        try:
            self.db.execute("INSERT INTO racine_alea (alea_id, alea) VALUES (1, ?)", (alea,))
            self.db.execute("INSERT INTO racine (racine_id, instance_id, lieu_empreinte, immatriculation, empreinte) "
                            "VALUES (1, ?, ?, ?, ?)", (instance_id, lieu_empreinte, immatriculation, empreinte))
            self.db.execute("COMMIT")
            posee = True
        finally:
            if not posee:
                self.db.execute("ROLLBACK")
        return empreinte

    def debut_de_chaine(self):
        r = self.db.execute("SELECT empreinte FROM racine").fetchone()
        return r[0] if r else "GENESE"

    def alea_racine(self):
        r = self.db.execute("SELECT alea FROM racine_alea").fetchone()
        return r[0] if r else None

    @contextlib.contextmanager
    def transaction(self, auteur, motif):
        self.db.execute("BEGIN IMMEDIATE")
        close = False
        try:
            connues = identite.valeurs_connues(self.db)
            prec = self.db.execute("SELECT empreinte FROM transactions ORDER BY tx_id DESC LIMIT 1").fetchone()
            cur = self.db.execute("INSERT INTO transactions (auteur, motif, empreinte_precedente) VALUES (?,?,?)",
                                  (auteur, motif, prec[0] if prec else self.debut_de_chaine()))
            tx = _Tx(self, cur.lastrowid)
            yield tx
            silences.controler(self.db, tx.id)
            identite.detecter_transaction(self.db, tx.id, connues)
            self.db.execute("UPDATE transactions SET empreinte = ? WHERE tx_id = ?", (self.empreinte(tx.id), tx.id))
            self.db.execute("COMMIT")
            close = True
        finally:
            if not close:
                self.db.execute("ROLLBACK")

    def empreinte(self, tx_id):
        t = self.db.execute("SELECT tx_id, horodatage, auteur, motif, empreinte_precedente FROM transactions WHERE tx_id=?",
                            (tx_id,)).fetchone()
        lignes = {}
        for tb in TABLES:
            rows = [{k: v for k, v in dict(r).items() if v is not None}
                    for r in self.db.execute(f"SELECT * FROM {tb} WHERE tx_id=? ORDER BY rowid", (tx_id,))]
            if rows:
                lignes[tb] = rows
        return hashlib.sha256((t["empreinte_precedente"] + _canon({"tx": list(t), "lignes": lignes})).encode()).hexdigest()

    def verifier(self):
        anomalies, prec = [], self.debut_de_chaine()
        r = self.db.execute("SELECT * FROM racine").fetchone()
        if r is not None:
            alea = self.alea_racine()
            if alea is None:
                anomalies.append("racine : aléa absent (rupture)")
            elif _empreinte_racine(alea, r["instance_id"], r["lieu_empreinte"], r["immatriculation"]) != r["empreinte"]:
                anomalies.append("racine : contenu modifié")
        for t in self.db.execute("SELECT * FROM transactions ORDER BY tx_id").fetchall():
            if t["empreinte_precedente"] != prec:
                anomalies.append(f"tx {t['tx_id']} : chaînage rompu")
            if t["empreinte"] is None:
                anomalies.append(f"tx {t['tx_id']} : restée ouverte")
            elif t["empreinte"] != self.empreinte(t["tx_id"]):
                anomalies.append(f"tx {t['tx_id']} ({t['horodatage']}, {t['motif']}) : contenu modifié après fermeture")
            prec = t["empreinte"]
        for e in self.db.execute("SELECT * FROM empreintes_identite ORDER BY ligne_id").fetchall():
            f = self.db.execute("SELECT * FROM fiches_identite WHERE ligne_id = ?", (e["fiche_id"],)).fetchone()
            if f is None:
                if not self.db.execute("SELECT 1 FROM effacements WHERE fiche_id = ?", (e["fiche_id"],)).fetchone():
                    anomalies.append(f"fiche {e['fiche_id']} : absente sans effacement écrit (rupture)")
            elif (f["table_cible"], f["ligne_cible"]) != (e["table_cible"], e["ligne_cible"]) \
                    or identite.empreinte(f["alea"], json.loads(f["contenu"])) != e["empreinte"]:
                anomalies.append(f"fiche {e['fiche_id']} : contenu modifié")
        return anomalies

    def tete(self):
        return self.db.execute("SELECT tx_id, empreinte FROM transactions WHERE empreinte IS NOT NULL "
                               "ORDER BY tx_id DESC LIMIT 1").fetchone()

    @staticmethod
    def _valide(table, alias="x"):
        k = PK.get(table, "ligne_id")
        return (f"{alias}.tx_id <= :K AND COALESCE((SELECT a.effet FROM annulations a WHERE a.table_cible = '{table}' "
                f"AND a.ligne_cible = CAST({alias}.{k} AS TEXT) AND a.tx_id <= :K "
                f"ORDER BY a.annulation_id DESC LIMIT 1), 'retablit') <> 'annule'")

    def _courant(self, table, col, val, K):
        def lire():
            lignes = self.db.execute(f"SELECT * FROM {table} x WHERE x.{col} = :v AND {self._valide(table)} "
                                     f"ORDER BY x.tx_id DESC, x.ligne_id DESC", {"v": val, "K": K}).fetchall()
            if not lignes:
                return None
            courant = self._avec_identite(table, dict(lignes[0]))
            return self._par_champ(table, courant, lignes[1:]) if table in silences.TABLE else courant
        r = self._garde(("courant", table, col, val, K), lire)
        return dict(r) if r else None

    def _par_champ(self, table, courant, anciens):
        if courant.get("identite_effacee"):
            return courant
        for champ in silences.absents(table, courant, courant):
            for r in anciens:
                ancien = self._avec_identite(table, dict(r))
                if ancien.get("identite_effacee"):
                    break
                if champ not in silences.absents(table, ancien, ancien):
                    for c in silences.TABLE[table][champ] or (champ,):
                        courant[c] = ancien[c]
                    break
        return courant

    def _avec_identite(self, table, ligne):
        for champ in identite.IDENTITE.get(table, ()) + (identite.TEXTE_LIBRE_DE_TRACE,):
            ligne.setdefault(champ, None)
        f = silences.lire_fiche(self.db, table, ligne)
        if f is None:
            ligne["identite_effacee"] = True
        else:
            ligne.update(f)
        return ligne

    def effacer_fiche(self, fiche_id, fondement, motif, auteur):
        if fondement not in identite.FONDEMENTS_D_EFFACEMENT:
            raise PermissionError(f"effacement fermé : « {fondement} » ne fixe aucun terme d'archivage relu")
        with self.transaction(auteur, "effacement d'une fiche d'identité au terme de son archivage") as tx:
            tx.ajouter("effacements", fiche_id=fiche_id, fondement=fondement, motif=motif)
            self.db.execute("DELETE FROM fiches_identite WHERE ligne_id = ?", (fiche_id,))

    def _ancres(self, table, K):
        k = PK[table]
        return list(self._garde(("ancres", table, K), lambda: tuple(
            r[0] for r in self.db.execute(f"SELECT {k} FROM {table} x WHERE {self._valide(table)} ORDER BY {k}", {"K": K}))))

    def _ancres_ensemble(self, table, K):
        return self._garde(("ensemble", table, K), lambda: frozenset(self._ancres(table, K)))

    def _dernier_etat(self, table, filtre, params, depart="COALESCE(x.date_effet, x.date_piece)"):
        D, sans_d = params["D"], {c: v for c, v in params.items() if c != "D"}
        lignes = self._garde(("etats", table, filtre, depart, tuple(sorted(sans_d.items()))), lambda: tuple(
            dict(x) for x in self.db.execute(f"SELECT x.*, {depart} AS depart FROM {table} x WHERE {self._valide(table)} "
                                             f"AND {filtre} ORDER BY x.ligne_id", sans_d)))
        avant = [x for x in lignes if x["depart"] is not None and D is not None and x["depart"] <= D]
        dernier = max((x["depart"] for x in avant), default=None)
        return [dict(x) for x in avant if x["depart"] == dernier]

    def lots(self, K):
        return self._ancres("lots", K)

    def _ancres_a(self, table, D, K):
        k, fins = PK[table], self._fins(table, K)
        rows = self._garde(("debuts", table, K), lambda: tuple(tuple(r) for r in self.db.execute(
            f"SELECT x.{k}, x.date_debut FROM {table} x WHERE {self._valide(table)} ORDER BY x.{k}", {"K": K})))
        return [r[0] for r in rows if (r[1] is None or r[1] <= D) and (r[0] not in fins or fins[r[0]]["date_fin"] > D)]

    def lots_a(self, D, K):
        return self._ancres_a("lots", D, K)

    def cles_a(self, D, K):
        return self._ancres_a("cles_repartition", D, K)

    def personnes(self, K):
        return self._ancres("personnes", K)

    def _ancre_valide(self, table, alias, col):
        k = PK[table]
        return f"EXISTS (SELECT 1 FROM {table} z WHERE z.{k} = {alias}.{col} AND {self._valide(table, 'z')})"

    def lot(self, lot, K):
        return self._courant("lots_etats", "lot_id", lot, K) if lot in self._ancres_ensemble("lots", K) else None

    def personne(self, pid, K):
        return self._courant("personnes_etats", "personne_id", pid, K) if pid in self._ancres_ensemble("personnes", K) else None

    def mutation(self, mid, K):
        return self._courant("mutations_etats", "mutation_id", mid, K) if mid in self._ancres_ensemble("mutations", K) else None

    def _cles_etrangeres(self):
        out = []
        for (tb,) in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall():
            groupes = {}
            for r in self.db.execute(f"PRAGMA foreign_key_list({tb})").fetchall():
                groupes.setdefault(r["id"], []).append(r)
            for g in groupes.values():
                g.sort(key=lambda r: r["seq"])
                out.append((tb, tuple(r["from"] for r in g), g[0]["table"], tuple(r["to"] for r in g)))
        return out

    def orphelins(self, K):
        out, vus = [], set()
        for tb, cols, cible, cles in self._cles_etrangeres():
            if tb not in schema.ANNULABLES or cible not in schema.ANNULABLES:
                continue
            vise = " AND ".join(f"z.{c} = x.{f}" for f, c in zip(cols, cles))
            q = (f"SELECT x.{PK.get(tb, 'ligne_id')} FROM {tb} x WHERE {self._valide(tb)} "
                 + "".join(f"AND x.{f} IS NOT NULL " for f in cols)
                 + f"AND NOT EXISTS (SELECT 1 FROM {cible} z WHERE {vise} AND {self._valide(cible, 'z')}) ORDER BY 1")
            for r in self.db.execute(q, {"K": K}):
                if (tb, r[0], cible) not in vus:
                    vus.add((tb, r[0], cible))
                    out.append(f"{tb} {r[0]} ({', '.join(cols)}) -> {cible} annulée")
        for tb in schema.FINISSABLES:
            q = (f"SELECT x.ligne_id FROM fins x WHERE {self._valide('fins')} AND x.table_cible = '{tb}' AND NOT EXISTS "
                 f"(SELECT 1 FROM {tb} z WHERE CAST(z.{PK.get(tb, 'ligne_id')} AS TEXT) = x.ligne_cible "
                 f"AND {self._valide(tb, 'z')}) ORDER BY 1")
            out += [f"fins {r[0]} -> {tb} annulée" for r in self.db.execute(q, {"K": K})]
        return out

    def base_cle(self, cle, D, K):
        if cle not in self._ancres_a("cles_repartition", D, K):
            return None
        r = self._etat_retenu(cle, D, K)
        return r["base_tantiemes"] if r else None

    def tantiemes(self, lot, cle, D, K):
        r = self._valeur_retenue(lot, cle, D, K)
        return r["tantiemes"] if r else None

    def _lignes_valides(self, table, filtre, params):
        q = f"SELECT x.* FROM {table} x WHERE {self._valide(table)} AND {filtre} ORDER BY x.ligne_id"
        lignes = self._garde(("lignes", table, filtre, tuple(sorted(params.items()))),
                             lambda: tuple(dict(r) for r in self.db.execute(q, params)))
        return [dict(r) for r in lignes]

    def _fins(self, table, K):
        q = f"SELECT x.* FROM fins x WHERE {self._valide('fins')} AND x.table_cible = :t"
        return self._garde(("fins", table, K), lambda: MappingProxyType(
            {r["ligne_cible"]: MappingProxyType(dict(r)) for r in self.db.execute(q, {"K": K, "t": table})}))

    def ce_que_dit(self, table, ligne_id, K):
        ligne = self.db.execute(f"SELECT * FROM {table} WHERE ligne_id = ?", (ligne_id,)).fetchone()
        fusionnees = self.db.execute("SELECT * FROM refs WHERE table_cible = ? AND ligne_cible = ? AND ecrit_la_ligne = 0 "
                                     "AND tx_id <= ? ORDER BY tx_id, ref", (table, str(ligne_id), K)).fetchall()
        out = {}
        for c in (c for c in schema.DITS if c in ligne.keys()):
            dites = [{"valeur": a[c], "source_id": a["source_id"], "date_piece": a["date_piece"]}
                     for a in (ligne, *fusionnees) if a[c] not in (None, schema.ABSENCE)]
            valeurs = {d["valeur"] for d in dites}
            out[c] = {"valeur": min(valeurs) if len(valeurs) == 1 else None, "a_verifier": len(valeurs) > 1, "dites": dites}
        return out

    def _notification(self, mid, K):
        m = self.mutation(mid, K)
        return m["notifie_syndic_le"] if m else None

    @staticmethod
    def _aval(mid, lignes, fins):
        vues, pile = set(), [mid]
        while pile:
            m = pile.pop()
            if m in vues:
                continue
            vues.add(m)
            pile += [fins[str(l["ligne_id"])]["mutation_id"] for l in lignes
                     if l["mutation_id"] == m and str(l["ligne_id"]) in fins and fins[str(l["ligne_id"])]["mutation_id"]]
        return vues

    def detenteurs(self, lot, D, K, regle="date_effet"):
        if regle not in ("date_effet", "notification"):
            raise ValueError(regle)
        toutes = self._lignes_valides("rattachements_lot", "x.lot_id = :lot", {"lot": lot, "K": K})
        personnes = self._ancres_ensemble("personnes", K)
        fins = self._fins("rattachements_lot", K)
        out = []
        for l in toutes:
            debut, fin = l["date_effet"] or l["date_piece"], fins.get(str(l["ligne_id"]))
            fin_le = fin["date_fin"] if fin else None
            if regle == "notification":
                if l["mutation_id"]:
                    notifiee = self._notification(l["mutation_id"], K)
                    debut = max(debut, notifiee) if notifiee else None
                if fin and fin["mutation_id"]:
                    notes = [n for n in (self._notification(m, K) for m in self._aval(fin["mutation_id"], toutes, fins)) if n]
                    fin_le = max(fin_le, min(notes)) if notes else None
            if l["personne_id"] in personnes and debut is not None and debut <= D and (fin_le is None or fin_le > D):
                out.append(l)
        return out

    def composition(self, collectif, D, K):
        membres = self._lignes_valides("membres_collectif", "x.collectif_id = :c AND " + self._ancre_valide("personnes", "x", "membre_id"),
                                       {"c": collectif, "K": K})
        fins = self._fins("membres_collectif", K)
        return [m for m in membres if (m["date_effet"] or m["date_piece"]) <= D
                and (str(m["ligne_id"]) not in fins or fins[str(m["ligne_id"])]["date_fin"] > D)]

    def ecarts_de_cles(self, D, K):
        out = []
        for cle in self._ancres_a("cles_repartition", D, K):
            base = self.base_cle(cle, D, K)
            somme = sum(t for t in (self.tantiemes(lot, cle, D, K) for lot in self.lots_a(D, K)) if t is not None)
            if base is not None and somme != base:
                out.append(f"clé {cle} : les lots totalisent {somme} tantièmes pour une base de {base}")
        return out

    def representant(self, pid, D, K, types, lot=None):
        filtre = (f"x.personne_id = :p AND x.type_lien IN ({','.join(repr(t) for t in types)}) "
                  f"AND (x.lie_id IS NULL OR {self._ancre_valide('personnes', 'x', 'lie_id')})")
        for borne in ([" AND x.lot_id = :lot", " AND x.lot_id IS NULL"] if lot is not None else [""]):
            r = self._dernier_etat("liens_personnes", filtre + borne, {"p": pid, "lot": lot, "D": D, "K": K})
            if r:
                return r[0]
        return None

    def coordonnee(self, pid, typ, D, K):
        vivantes = [c for c in self.coordonnees(pid, D, K) if c["type"] == typ]
        return max(vivantes, key=lambda c: (c["date_effet"] or c["date_piece"], c["ligne_id"]))["valeur"] if vivantes else None

    def votant(self, pid, D, K, lot=None):
        p = self.personne(pid, K)
        if p is None:
            return "PERSONNE INCONNUE À CET ÉTAT"
        if p["nature"] is None:
            return VOTANT_NON_ETABLI
        if p["nature"] == "physique":
            r = self.representant(pid, D, K, VOTANTS["physique"])
            return f"{r['lie_id']} ({r['type_lien']})" if r and r["lie_id"] else pid
        if p["nature"] == "morale":
            r = self.representant(pid, D, K, VOTANTS["morale"])
            return f"{r['lie_id']} ({r['type_lien']})" if r and r["lie_id"] else "SANS REPRÉSENTANT CONNU"
        r = self.representant(pid, D, K, ("mandataire_commun",), lot)
        if r and r["lie_id"]:
            return f"{r['lie_id']} (mandataire_commun)"
        if p["type_collectif"] == "demembrement":
            np = [m["membre_id"] for m in self.composition(pid, D, K) if m["droit"] == "nue_propriete"]
            if len(np) == 1:
                return f"{np[0]} (nu-propriétaire, art. 23)"
        return "SANS REPRÉSENTANT CONNU"

    def calculer(self, nature, version, D, K, parametres, auteur, motif, corrige=None):
        lignes = self.executer(nature, version, D, K, parametres)
        emp = hashlib.sha256(_canon(lignes).encode()).hexdigest()
        with self.transaction(auteur, motif) as tx:
            cid = tx.ajouter("calculs", nature=nature, version_calcul=version, code_empreinte=empreinte_code(self.db),
                             date_monde=D, etat_base_tx=K, parametres=_canon(parametres),
                             empreinte_resultat=emp, corrige_calcul_id=corrige, motif=motif,
                             version_sqlite=sqlite3.sqlite_version)
            for l in lignes:
                tx.ajouter("calculs_lignes", calcul_id=cid, **l)
        return cid

    def rejouer(self, cid):
        c = self.db.execute("SELECT * FROM calculs WHERE calcul_id=?", (cid,)).fetchone()
        if c["code_empreinte"] != empreinte_code(self.db):
            return False, "code ou schéma modifié depuis le calcul : rejouer avec la version archivée du module"
        lignes = self.executer(c["nature"], c["version_calcul"], c["date_monde"], c["etat_base_tx"], json.loads(c["parametres"]))
        ok = hashlib.sha256(_canon(lignes).encode()).hexdigest() == c["empreinte_resultat"]
        return ok, "" if ok else "résultat différent à code et état identiques"

    def ecart(self, c1, c2):
        q = ("SELECT lot_id, group_concat(coalesce(personne_id,'?') || '=' || coalesce(montant_centimes, voix, '?') "
             "|| coalesce(' par ' || votant, ''), ' + ') AS v FROM calculs_lignes WHERE calcul_id=? GROUP BY lot_id")
        a = {r[0]: r[1] for r in self.db.execute(q, (c1,))}
        b = {r[0]: r[1] for r in self.db.execute(q, (c2,))}
        return {lot: (a.get(lot), b.get(lot)) for lot in sorted(set(a) | set(b)) if a.get(lot) != b.get(lot)}

    def expliquer(self, c1, c2):
        k1 = self.db.execute("SELECT etat_base_tx FROM calculs WHERE calcul_id=?", (c1,)).fetchone()[0]
        k2 = self.db.execute("SELECT etat_base_tx FROM calculs WHERE calcul_id=?", (c2,)).fetchone()[0]
        out = []
        for tb in TABLES:
            if tb in ("calculs", "calculs_lignes"):
                continue
            for r in self.db.execute(f"SELECT x.*, t.horodatage, t.auteur, t.motif AS motif_tx FROM {tb} x "
                                     f"JOIN transactions t USING (tx_id) WHERE x.tx_id > ? AND x.tx_id <= ?", (k1, k2)):
                r = dict(r)
                cle = {k: r[k] for k in ("lot_id", "personne_id", "mutation_id", "table_cible", "ligne_cible", "effet",
                                          "date_effet", "notifie_syndic_le") if r.get(k) is not None}
                out.append(f"{tb} {cle} — tx {r['tx_id']} le {r['horodatage']} par {r['auteur']} (« {r['motif_tx']} »)")
        return out


class _Tx:
    def __init__(self, reg, tx_id):
        self.reg, self.id = reg, tx_id

    def ajouter(self, table, silence=None, causes=None, **cols):
        db = self.reg.db
        cols, contenu = identite.separer(table, cols)
        identite.valider(table, cols, contenu)
        cols["tx_id"] = self.id
        if table in AVEC_ORIGINE:
            cols.setdefault("origine", "EXTRAIT")
        q = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
        rowid = db.execute(q, list(cols.values())).lastrowid
        if contenu:
            alea = secrets.token_hex(16)
            fiche = db.execute("INSERT INTO fiches_identite (table_cible, ligne_cible, alea, contenu, tx_id) VALUES (?,?,?,?,?)",
                               (table, rowid, alea, _canon(contenu), self.id)).lastrowid
            db.execute("INSERT INTO empreintes_identite (fiche_id, table_cible, ligne_cible, empreinte, tx_id) VALUES (?,?,?,?,?)",
                       (fiche, table, rowid, identite.empreinte(alea, contenu), self.id))
        if silence is not None:
            silences.ecrire(self, table, cols, contenu, rowid, silence, causes or {})
        return rowid

    def annuler(self, table, ligne, motif, source_id, effet="annule"):
        return self.ajouter("annulations", table_cible=table, ligne_cible=str(ligne), effet=effet, motif=motif, source_id=source_id)
