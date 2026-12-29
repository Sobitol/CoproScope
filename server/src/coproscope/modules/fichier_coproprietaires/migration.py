from __future__ import annotations

import hashlib, itertools, os, secrets, shutil, sqlite3, time
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from .. import zone_synchronisee
from . import migration_v2, version_schema as vs
from .registre import Registre
from .version_schema import HISTOIRE, empreinte_schema, version

SORTES = ("elargi", "lignes_neuves", "requete")


@dataclass(frozen=True)
class Declaration:
    sorte: str
    regle: str | None
    requete: str | None = None

    def __post_init__(self):
        empreinte = self.regle is None or (isinstance(self.regle, str) and len(self.regle) == 64
                                           and all(c in "0123456789abcdef" for c in self.regle))
        if self.sorte not in SORTES or (self.sorte == "requete") != (self.requete is not None) or not empreinte:
            raise ValueError(f"déclaration mal formée (sorte {self.sorte!r}) : Declaration(sorte, empreinte_regle(texte)"
                             ", requête pour la seule sorte « requete »)")


DECLARATIONS = MappingProxyType({
    2: {"annulations_table_cible": Declaration(
            "elargi", "a70048eba393ea6947b98e601cec111a20bbef2ce327ba570d3cf2eb14661ebb"),
        "annulations_coherence": Declaration(
            "elargi", "c599123dea354ee5ad9e8b12fbadbc77d09d26ff30dfb1d4e36cc03d7ad4cc81"),
        "personnes_etats_nature_de_sa_personne": Declaration(
            "requete", "7e49eb43bb617fcdcf7c142aef209c68a34eb630c0e23eff607ce1974c772eba",
            "SELECT count(*) FROM personnes_etats e WHERE EXISTS (SELECT 1 FROM personnes p "
            "WHERE p.personne_id = e.personne_id AND p.nature IS NOT e.nature)")},
    3: {"annulations_table_cible": Declaration(
            "elargi", "114775ecd04c1a776e2178089233795f9cd08debc940895c325d0cb2c9906a80"),
        "annulations_coherence": Declaration(
            "elargi", "04e94660ebc44a7c1aa24e31750a540a9af4e557c965255e514a087645916a83")},
})
ENTETE =("encoding", "page_size", "user_version", "application_id", "auto_vacuum", "journal_mode")
ANNEXES = ("-journal", "-wal", "-shm")
CODES = ("FICHIER_ANNEXE", "SCHEMA_INCONNU", "DEJA_A_JOUR", "PLUS_RECENT_QUE_LE_CODE", "HISTOIRE_DISCORDANTE",
         "CHAINE_ROMPUE", "RETRAIT", "TYPE_CHANGE", "COLONNE_NEUVE_NON_NULLE", "COLONNE_GENEREE",
         "DECLENCHEUR_NON_DECLARE", "COPIE_REFUSEE", "CONTROLE_ECHOUE", "REGISTRE_OCCUPE", "GARDE_INVALIDE")


@dataclass(frozen=True)
class Refus:
    code: str
    table: str | None = None
    objet: str | None = None
    detail: str = ""

    def __post_init__(self):
        if self.code not in CODES:
            raise ValueError(f"code de refus inconnu : {self.code}")


@dataclass
class CompteRendu:
    essai: bool
    version_avant: int | None = None
    empreinte_avant: str | None = None
    version_code: int | None = None
    empreinte_code: str | None = None
    lignes_avant: dict = field(default_factory=dict)
    lignes_apres: dict = field(default_factory=dict)
    calculs_non_rejouables: int = 0
    duree_ms: int = 0
    fichier_ancien: str | None = None
    garde_par: str | None = None
    refus: list = field(default_factory=list)

    @property
    def echange(self):
        return self.fichier_ancien is not None

    @property
    def migre(self):
        return self.echange and not self.refus


@dataclass(frozen=True)
class Cible:
    version: int
    empreinte: str
    objets: tuple
    colonnes: dict


def _objets(db, base="main"):
    return [tuple(r) for r in db.execute(f"SELECT type, name, tbl_name, sql FROM {base}.sqlite_master "
                                         "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]


def _tables(db, base="main"):
    return [o[1] for o in _objets(db, base) if o[0] == "table"]


def _colonnes(db, table, base="main"):
    return {r[1]: tuple(r[2:]) for r in db.execute(f"PRAGMA {base}.table_xinfo({table})")}


def _comptes(db, base="main"):
    return {t: db.execute(f"SELECT count(*) FROM {base}.{t}").fetchone()[0] for t in _tables(db, base)}


def _entete(db):
    return {p: db.execute(f"PRAGMA {p}").fetchone()[0] for p in ENTETE}


def _sequence(db, base="main"):
    if not db.execute(f"SELECT 1 FROM {base}.sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
        return None
    return [tuple(r) for r in db.execute(f"SELECT name, seq FROM {base}.sqlite_sequence ORDER BY name")]


def _ouvrir(chemin, mode="ro"):
    return sqlite3.connect(f"{Path(chemin).resolve().as_uri()}?mode={mode}", uri=True, isolation_level=None)


def _lire(chemin, fonction):
    db = _ouvrir(chemin)
    try:
        return fonction(db)
    finally:
        db.close()


def _empreinte_fichier(chemin):
    return hashlib.sha256(Path(chemin).read_bytes()).hexdigest()


def _annexes(chemin):
    return [s for s in ANNEXES if Path(f"{chemin}{s}").exists()]


def cible_du_code():
    emp = vs.empreinte_du_code()
    n = vs.VERSIONS.get(emp)
    if n is None:
        raise RuntimeError(vs.CODE_NON_DECLARE)
    nn = Registre(creer=True)
    try:
        objets = tuple(_objets(nn.db))
        tables = [o[1] for o in objets if o[0] == "table"]
        if n > 1 and HISTOIRE not in tables:
            raise RuntimeError(f"la version {n} n'a pas de table {HISTOIRE}")
        return Cible(n, emp, objets, {t: _colonnes(nn.db, t) for t in tables})
    finally:
        nn.db.close()


def _avant(db, cible):
    n, emp = version(db)
    h = vs.histoire(db)
    if n is None:
        if h is not None and h[0] > cible.version:
            return [Refus("PLUS_RECENT_QUE_LE_CODE", HISTOIRE, detail=f"version {h[0]} selon sa dernière migration")], []
        return [Refus("SCHEMA_INCONNU")], []
    if h is not None and h != (n, emp):
        return [Refus("HISTOIRE_DISCORDANTE", HISTOIRE)], []
    if n == cible.version:
        return [Refus("DEJA_A_JOUR")], []
    if n > cible.version:
        return [Refus("PLUS_RECENT_QUE_LE_CODE")], []
    refus = []
    for t in _tables(db):
        if t not in cible.colonnes:
            refus.append(Refus("RETRAIT", t))
        else:
            refus += _colonnes_comparees(t, _colonnes(db, t), cible.colonnes[t])
    r, requetes = _declencheurs(db, n, cible)
    return refus + r, requetes


def _colonnes_comparees(table, anc, neu):
    refus = []
    for c in {**anc, **neu}:
        if (c in anc and anc[c][4]) or (c in neu and neu[c][4]):
            refus.append(Refus("COLONNE_GENEREE", table, c))
        elif c not in neu:
            refus.append(Refus("RETRAIT", table, c))
        elif c not in anc:
            if neu[c][1] or neu[c][2] is not None or neu[c][3]:
                refus.append(Refus("COLONNE_NEUVE_NON_NULLE", table, c))
        elif (anc[c][0], anc[c][3]) != (neu[c][0], neu[c][3]):
            refus.append(Refus("TYPE_CHANGE", table, c))
    return refus


def _declarees(de, vers):
    out = {}
    for v in range(de + 1, vers + 1):
        for nom, d in DECLARATIONS.get(v, {}).items():
            if not isinstance(d, Declaration):
                raise ValueError(f"déclaration du déclencheur {nom} (version {v}) sans la règle qu'elle accepte : "
                                 "Declaration(sorte, empreinte_regle(texte de la règle))")
            out.setdefault(nom, []).append(d)
    return out


def _declencheurs(db, n, cible):
    anciens = {o[1]: o for o in _objets(db) if o[0] == "trigger"}
    neufs = {o[1]: o for o in cible.objets if o[0] == "trigger"}
    declarees, tables, refus, requetes = _declarees(n, cible.version), set(_tables(db)), [], []
    for nom in sorted(anciens.keys() | neufs.keys()):
        a, b = anciens.get(nom), neufs.get(nom)
        regle = vs.empreinte_regle(b[3] if b else None)
        if a and vs.empreinte_regle(a[3]) == regle:
            continue
        visees = sorted({x[2] for x in (a, b) if x} & tables)
        pleines = [t for t in visees if db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone()]
        if not pleines:
            continue
        chemin = declarees.get(nom, [])
        if not any(d.regle == regle for d in chemin):
            refus.append(Refus("DECLENCHEUR_NON_DECLARE", pleines[0], nom,
                               "déclaré sur le chemin pour un autre texte de la règle" if chemin else ""))
        requetes += [(pleines[0], nom, d.requete) for d in chemin if d.sorte == "requete"]
    return refus, requetes


def _construire(ancien, temp, cible, entete, requetes):
    db = _ouvrir(temp, "rwc")
    try:
        for p in ("encoding", "page_size", "auto_vacuum"):
            v = entete[p]
            db.execute(f"PRAGMA {p} = " + (f"'{v}'" if isinstance(v, str) else str(int(v))))
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("ATTACH DATABASE ? AS ancien", (f"{Path(ancien).resolve().as_uri()}?mode=ro",))
        db.execute("BEGIN IMMEDIATE")
        refus = _copier(db, cible, requetes)
        if refus:
            db.execute("ROLLBACK")
            return refus
        db.execute(f"PRAGMA user_version = {int(entete['user_version'])}")
        db.execute(f"PRAGMA application_id = {int(entete['application_id'])}")
        db.execute("COMMIT")
        db.execute("DETACH DATABASE ancien")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            return [Refus("CONTROLE_ECHOUE", detail="intégrité du registre neuf")]
        return []
    finally:
        db.close()


def _copier(db, cible, requetes):
    for typ, _, _, sql in cible.objets:
        if typ == "table":
            db.execute(sql)
    for t in _tables(db, "ancien"):
        cols = ", ".join(_colonnes(db, t, "ancien"))
        try:
            db.execute(f"INSERT INTO main.{t} (rowid, {cols}) SELECT rowid, {cols} FROM ancien.{t}")
        except sqlite3.IntegrityError as e:
            return [Refus("COPIE_REFUSEE", t, detail=str(e))]
    if _sequence(db) is not None:
        db.execute("DELETE FROM main.sqlite_sequence")
        if _sequence(db, "ancien") is not None:
            db.execute("INSERT INTO main.sqlite_sequence (name, seq) SELECT name, seq FROM ancien.sqlite_sequence")
    for typ, nom, table, sql in cible.objets:
        if typ != "table":
            try:
                db.execute(sql)
            except sqlite3.IntegrityError as e:
                return [Refus("COPIE_REFUSEE", table, nom, str(e))]
    orphelines = {}
    for table, *_ in db.execute("PRAGMA main.foreign_key_check").fetchall():
        orphelines[table] = orphelines.get(table, 0) + 1
    refus = [Refus("COPIE_REFUSEE", t, detail=f"{k} ligne(s) sans leur parent") for t, k in sorted(orphelines.items())]
    for table, nom, sql in requetes:
        k = db.execute(sql).fetchone()[0]
        if k:
            refus.append(Refus("COPIE_REFUSEE", table, nom, f"{k} ligne(s) passée(s) contraire(s) à la règle déclarée"))
    return refus


def _types(ligne):
    return [(type(v), v) for v in ligne]


def _controler(ancien, temp, cible):
    if _lire(temp, empreinte_schema) != cible.empreinte:
        return [Refus("CONTROLE_ECHOUE", detail="schéma différent de celui d'un nouveau-né")]
    R, a = Registre(temp, lecture_seule=True), _ouvrir(ancien)
    try:
        n = R.db
        anomalies = R.verifier()
        if anomalies:
            return [Refus("CHAINE_ROMPUE", detail=f"{len(anomalies)} anomalie(s) dans la chaîne recopiée")]
        refus = []
        if _entete(a) != _entete(n):
            refus.append(Refus("CONTROLE_ECHOUE", detail="en-tête différent"))
        if _sequence(a) != _sequence(n):
            refus.append(Refus("CONTROLE_ECHOUE", "sqlite_sequence", detail="séquence différente"))
        anciennes = _tables(a)
        for t in anciennes:
            q = f"SELECT rowid, {', '.join(_colonnes(a, t))} FROM {t} ORDER BY rowid"
            for x, y in itertools.zip_longest(a.execute(q), n.execute(q)):
                if x is None or y is None or _types(x) != _types(tuple(y)):
                    refus.append(Refus("CONTROLE_ECHOUE", t, detail="lignes différentes de celles de l'ancien"))
                    break
        for t in _tables(n):
            if t not in anciennes and n.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone():
                refus.append(Refus("CONTROLE_ECHOUE", t, detail="table neuve non vide"))
        return refus
    finally:
        R.db.close()
        a.close()


def _tracer(temp, auteur, n, emp, cible):
    R = Registre(temp)
    try:
        with R.transaction(auteur, f"migration du schéma du registre, de la version {n} à la version "
                                   f"{cible.version}") as tx:
            tx.ajouter(HISTOIRE, version_avant=n, empreinte_avant=emp, version_apres=cible.version,
                       empreinte_apres=cible.empreinte)
            for v in range(n + 1, cible.version + 1):
                if v in migration_v2.ETAPES:
                    migration_v2.ETAPES[v](R, tx)
        anomalies = R.verifier()
        return [Refus("CONTROLE_ECHOUE", detail=f"{len(anomalies)} anomalie(s) après la trace")] if anomalies else []
    finally:
        R.db.close()


def _garde_refusee(chemin, garde, essai):
    if garde is None:
        return None if essai else Refus("GARDE_INVALIDE", detail="dossier de garde requis hors essai")
    g, d = Path(garde).resolve(), Path(chemin).resolve().parent
    if not g.is_dir():
        return Refus("GARDE_INVALIDE", detail="dossier de garde absent ; l'outil ne le crée pas")
    if g == d or d in g.parents:
        return Refus("GARDE_INVALIDE", detail="dossier de garde dans le dossier du registre")
    zone = zone_synchronisee.raison_de_refus(g)
    if zone:
        return Refus("GARDE_INVALIDE", detail=f"dossier de garde refusé, l'ancien registre n'y va pas : {zone}")
    return None


def _nom_du_depot(chemin, n):
    return f"{chemin.name}.v{n}.{time.strftime('%Y%m%d-%H%M%S', time.gmtime())}.{secrets.token_hex(4)}.ancien"


def _copier_vers(source, depot):
    with open(depot, "xb") as dst:
        finie = False
        try:
            with open(source, "rb") as src:
                shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
            finie = True
        finally:
            if not finie:
                dst.close()
                Path(depot).unlink(missing_ok=True)


def _deposer(chemin, depot, empreinte_avant):
    try:
        os.link(chemin, depot)
        return "lien", None
    except OSError:
        pass
    try:
        _copier_vers(chemin, depot)
    except OSError as e:
        return None, Refus("GARDE_INVALIDE", detail=f"dépôt impossible dans le dossier de garde ({type(e).__name__})")
    if _empreinte_fichier(depot) != empreinte_avant:
        depot.unlink()
        return None, Refus("REGISTRE_OCCUPE", detail="le registre a changé pendant sa copie dans le dossier de garde")
    return "copie", None


def _retirer(depot):
    try:
        depot.unlink(missing_ok=True)
        return ""
    except OSError as e:
        return (f" ; le dépôt {depot.name} n'a pas pu être retiré du dossier de garde ({type(e).__name__}) : ce n'est "
                "pas un ancien, le registre est resté en place")


def _echanger(chemin, temp, empreinte_avant, n, garde):
    if _annexes(chemin):
        return None, None, Refus("FICHIER_ANNEXE", detail="apparu pendant la migration")
    if _empreinte_fichier(chemin) != empreinte_avant:
        return None, None, Refus("REGISTRE_OCCUPE", detail="le registre a changé pendant la migration")
    depot = Path(garde) / _nom_du_depot(chemin, n)
    moyen, refus = _deposer(chemin, depot, empreinte_avant)
    if refus:
        return None, None, refus
    regle = False
    try:
        os.replace(temp, chemin)
        regle = True
    except PermissionError:
        retrait, regle = _retirer(depot), True
        return None, None, Refus("REGISTRE_OCCUPE", detail="le registre est ouvert par un autre processus" + retrait)
    finally:
        if not regle:
            _retirer(depot)
    return depot, moyen, None


REMEDE = "remède : l'ancien fichier déposé dans la garde redevient le registre, par la même procédure d'échange"


def _apres(chemin, depot, empreinte_avant, cible, comptes):
    bon = _lire(chemin, empreinte_schema) == cible.empreinte
    if bon:
        R = Registre(chemin, lecture_seule=True)
        try:
            bon = not R.verifier() and _comptes(R.db) == comptes
        finally:
            R.db.close()
    if bon and _empreinte_fichier(depot) == empreinte_avant:
        return []
    return [Refus("CONTROLE_ECHOUE", detail=f"après l'échange ; {REMEDE}")]


def migrer(chemin, auteur, essai=False, garde=None):
    debut, chemin = time.monotonic(), Path(chemin)
    cr = CompteRendu(essai=essai)
    try:
        refus = _garde_refusee(chemin, garde, essai)
        annexes = _annexes(chemin)
        if refus or annexes:
            cr.refus = [refus] if refus else [Refus("FICHIER_ANNEXE", detail=", ".join(annexes))]
            return cr
        cible = cible_du_code()
        cr.version_code, cr.empreinte_code = cible.version, cible.empreinte
        empreinte_avant = _empreinte_fichier(chemin)
        db = _ouvrir(chemin)
        try:
            cr.version_avant, cr.empreinte_avant = version(db)
            cr.lignes_avant = _comptes(db)
            cr.calculs_non_rejouables = cr.lignes_avant.get("calculs", 0)
            cr.refus, requetes = _avant(db, cible)
            entete = _entete(db)
        except sqlite3.OperationalError as e:
            if "locked" not in str(e):
                raise
            cr.refus = [Refus("REGISTRE_OCCUPE", detail="verrouillé par un autre processus")]
        finally:
            db.close()
        if cr.refus:
            return cr
        temp = chemin.with_name(f".{chemin.name}.{secrets.token_hex(8)}.migration")
        try:
            for etape in (lambda: _construire(chemin, temp, cible, entete, requetes),
                          lambda: _controler(chemin, temp, cible),
                          lambda: _tracer(temp, auteur, cr.version_avant, cr.empreinte_avant, cible)):
                cr.refus = etape()
                if cr.refus:
                    return cr
            db = _ouvrir(temp)
            try:
                cr.lignes_apres = _comptes(db)
            finally:
                db.close()
            if essai:
                return cr
            depot, moyen, refus = _echanger(chemin, temp, empreinte_avant, cr.version_avant, garde)
            if refus:
                cr.refus = [refus]
                return cr
            cr.fichier_ancien, cr.garde_par = depot.name, moyen
            try:
                cr.refus = _apres(chemin, depot, empreinte_avant, cible, cr.lignes_apres)
            except (sqlite3.Error, OSError, ValueError, TypeError) as e:
                cr.refus = [Refus("CONTROLE_ECHOUE", detail=f"après l'échange, contrôle impossible ({type(e).__name__}) : "
                                                            f"le registre neuf est en place et l'ancien dans la garde, "
                                                            f"à contrôler avant tout usage ; {REMEDE}")]
            return cr
        finally:
            for s in ("", *ANNEXES):
                Path(f"{temp}{s}").unlink(missing_ok=True)
    finally:
        cr.duree_ms = round((time.monotonic() - debut) * 1000)
