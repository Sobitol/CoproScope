# -*- coding: utf-8 -*-
import csv
import io
import sqlite3
import unicodedata
from datetime import date
from typing import Any
from urllib.parse import urlencode

from ..modules.fichier_coproprietaires import ecran_vue
from ..modules.fichier_coproprietaires.ecran import ACTIONS, FORMES, fr, mot, ordre_lot
from ..modules.fichier_coproprietaires.import_commande import ROLES, ImportRefuse, chemin_du_registre
from ..modules.fichier_coproprietaires.registre import Registre
from ..modules.fichier_coproprietaires.version_schema import RegistreIncompatible
from ._identite_coque import identite_coque
from .coproprietaires_gestes_route import CIBLES, register_coproprietaires_gestes_routes
from .coproprietaires_gestes_view import actions_liees, avec_gestes, formulaire, message

ROUTE = "/coproprietaires"
VUES = {"comptes": "Par copropriétaire", "lots": "Par lot"}
TRIS = {"lots": "numéro de lot", "nom": "nom", "tantiemes": "tantièmes", "actions": "actions requises"}
AIDE_IMPORT = {
    "commande": "coprocs fichier importer <fichier> --instance <dossier de l'instance> --auteur conseil_syndical",
    "essai": "Ajoutez --essai pour jouer l'import entier sans rien écrire : les mêmes refus, rien d'écrit.",
    "format": ("Un fichier de faits au format fichier-coproprietaires/1 : une ligne d'en-tête, puis une ligne JSON "
               "par fait, en UTF-8."),
    "roles": ", ".join(ROLES),
}
ETATS = {
    "sans_instance": "Aucune copropriété n'est ouverte",
    "coffre_absent": "Le coffre local n'est pas déclaré pour cette copropriété",
    "registre_absent": "Aucun fichier des copropriétaires n'a encore été importé",
    "registre_illisible": "Le fichier des copropriétaires n'a pas pu être lu",
    "registre_refuse": "Le fichier des copropriétaires n'a pas été ouvert",
    "registre_vide": "Le fichier ne porte encore aucun lot",
}
DEBUTS_DE_FORMULE = ("=", "+", "-", "@", "\t", "\r")
BOM = chr(0xFEFF)


def _lire(instance: Any, jour: str, fiche: str, demande: dict[str, Any] | None = None) -> dict[str, Any]:
    if instance is None:
        return {"etat": "sans_instance"}
    try:
        chemin = chemin_du_registre(instance)
    except ImportRefuse:
        return {"etat": "coffre_absent"}
    if not chemin.is_file():
        return {"etat": "registre_absent"}
    registre = None
    try:
        registre = Registre(chemin, lecture_seule=True)
        vue = ecran_vue.lire(registre, jour, fiche=fiche)
        if demande and vue.get("fiche"):
            vue["formulaire"] = formulaire(registre, vue, demande)
    except RegistreIncompatible as refus:
        return {"etat": "registre_refuse", "erreur": str(refus)}
    except sqlite3.Error as erreur:
        return {"etat": "registre_illisible", "erreur": type(erreur).__name__}
    finally:
        if registre is not None:
            registre.db.close()
    if vue["vide"] or not vue["lots"]:
        return {"etat": "registre_vide", "vue": vue}
    return {"etat": "lu", "vue": vue}


def _sans_accent(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)).casefold()


def _nombre(valeur: Any) -> str:
    return "" if valeur is None else f"{valeur:,}".replace(",", " ")


def _pluriel(nombre: int, singulier: str, pluriel: str) -> str:
    return f"{nombre} {singulier if nombre < 2 else pluriel}"


def _choix(valeur: str, admises: Any, defaut: str = "") -> str:
    return valeur if valeur in admises else defaut


class _Page:

    def __init__(self, v: dict[str, Any], vue: str, forme: str, nature: str, suivi: str, anciens: str, cle: str,
                 tri: str, fiche: str) -> None:
        self.v = v
        self.codes = sorted({a["code"] for c in v["comptes"] for a in c["actions"]})
        self.compte_du_lot = {lot: c for c in v["comptes"] for lot in c["lot_ids"]}
        self.lot_par_id = {l["lot"]["id"]: l for l in v["lots"]}
        self.defaut_cle = v["generales"][0] if len(v["generales"]) == 1 else ""
        self.etat = {
            "vue": _choix(vue, VUES, "comptes"),
            "forme": _choix(forme, {c["forme"] for c in v["comptes"]}),
            "nature": _choix(nature, {n["nature"] for n in v["natures"]}),
            "suivi": _choix(suivi, {"actions", *self.codes}),
            "anciens": "1" if anciens == "1" and vue != "lots" and v["anciens"] else "",
            "cle": _choix(cle, {c["cle"] for c in v["cles"]}),
            "tri": _choix(tri, TRIS, "lots"),
            "fiche": fiche if v["fiche"] and v["fiche"]["sorte"] != "inconnue" else "",
        }
        self.cle = self.etat["cle"] or self.defaut_cle

    def adresse(self, chemin: str = ROUTE, **change: str) -> str:
        etat = {**self.etat, **change}
        defauts = {"vue": "comptes", "tri": "lots", "cle": self.defaut_cle}
        q = urlencode({k: x for k, x in etat.items() if x and x != defauts.get(k)})
        return f"{chemin}?{q}" if q else chemin

    @staticmethod
    def garde(compte: dict[str, Any] | None, e: dict[str, str]) -> bool:
        if compte is None:
            return not (e["forme"] or e["suivi"])
        if e["forme"] and compte["forme"] != e["forme"]:
            return False
        if e["suivi"] == "actions":
            return bool(compte["actions"])
        return not e["suivi"] or any(a["code"] == e["suivi"] for a in compte["actions"])

    def comptes_retenus(self, e: dict[str, str]) -> list[dict[str, Any]]:
        return [c for c in self.v["comptes"] if self.garde(c, e) and (not e["nature"] or e["nature"] in c["natures"])]

    def lots_retenus(self, e: dict[str, str]) -> list[dict[str, Any]]:
        return [l for l in self.v["lots"] if self.garde(self.compte_du_lot.get(l["lot"]["id"]), e)
                and (not e["nature"] or l["lot"]["nature"] == e["nature"])]

    def compter(self, **change: str) -> int:
        e = {**self.etat, **change}
        if e["anciens"]:
            return len(self.v["anciens"])
        return len(self.lots_retenus(e) if e["vue"] == "lots" else self.comptes_retenus(e))

    def comptes(self) -> list[dict[str, Any]]:
        e = self.etat
        retenus = self.comptes_retenus(e)
        cle = {"nom": lambda c: (_sans_accent(c["libelle"]), ordre_lot(c["id"])),
               "tantiemes": lambda c: (c["tantiemes"].get(self.cle) is None, -(c["tantiemes"].get(self.cle) or 0)),
               "actions": lambda c: (-len(c["actions"]), ordre_lot(c["id"]))}.get(e["tri"])
        return [self.ligne_compte(c) for c in (sorted(retenus, key=cle) if cle else retenus)]

    def ligne_compte(self, c: dict[str, Any]) -> dict[str, Any]:
        return {"id": c["id"], "href": self.adresse(fiche=f"compte:{c['id']}"), "libelle": c["libelle"],
                "forme": c["forme_libelle"], "lots": c["lots_libelle"], "pastilles": self.pastilles(c),
                "tantiemes": _nombre(c["tantiemes"].get(self.cle)),
                "tantiemes_valeur": c["tantiemes"].get(self.cle),
                "par_cle": [{"cle": k["cle"], "libelle": k["libelle"], "valeur": _nombre(c["tantiemes"].get(k["cle"]))}
                            for k in self.v["cles"] if k["cle"] != self.cle],
                "votes": c["votes"], "contact": c["contact"], "actions": actions_liees(self.adresse, c),
                "choisi": self.etat["fiche"] == f"compte:{c['id']}"}

    def pastilles(self, c: dict[str, Any]) -> dict[str, Any]:
        lots = []
        for lot_id in c["lot_ids"]:
            l = self.lot_par_id[lot_id]
            valeur = l["tantiemes"].get(self.cle) if self.cle else None
            lots.append({"id": lot_id, "nature": l["lot"]["nature"], "situation": l["lot"]["situation"],
                         "tantiemes": _nombre(valeur), "absent": valeur is None,
                         "href": self.adresse(fiche=f"lot:{lot_id}")})
        total = c["tantiemes"].get(self.cle) if self.cle else None
        return {"lots": lots, "nombre": _pluriel(len(lots), "lot", "lots"), "total": _nombre(total),
                "sans_valeur": [x["id"] for x in lots if x["absent"]], "cle": self.cle_libelle()}

    def cle_libelle(self) -> str:
        return next((k["libelle"] for k in self.v["cles"] if k["cle"] == self.cle), "")

    def lots(self) -> list[dict[str, Any]]:
        e = self.etat
        retenus = self.lots_retenus(e)
        cle = {"nom": lambda l: (l["compte"] is None, _sans_accent(l["compte"]["libelle"] if l["compte"] else ""),
                                 ordre_lot(l["lot"]["id"])),
               "tantiemes": lambda l: (l["tantiemes"].get(self.cle) is None, -(l["tantiemes"].get(self.cle) or 0)),
               "actions": lambda l: (-len(l["compte"]["actions"] if l["compte"] else []), ordre_lot(l["lot"]["id"]))
               }.get(e["tri"])
        out = []
        for l in sorted(retenus, key=cle) if cle else retenus:
            vote = l["vote"] or {}
            out.append({"id": l["lot"]["id"], "href": self.adresse(fiche=f"lot:{l['lot']['id']}"),
                        "nature": l["lot"]["nature"], "situation": l["lot"]["situation"],
                        "tantiemes": _nombre(l["tantiemes"].get(self.cle)), "tantiemes_valeur": l["tantiemes"].get(self.cle),
                        "compte": dict(l["compte"], href=self.adresse(fiche=f"compte:{l['compte']['id']}"),
                                       actions=actions_liees(self.adresse, self.compte_du_lot[l["lot"]["id"]]))
                        if l["compte"] else None,
                        "vote": vote.get("libelle", ""), "titre": vote.get("titre", ""),
                        "choisi": self.etat["fiche"] == f"lot:{l['lot']['id']}"})
        return out

    def anciens(self) -> list[dict[str, Any]]:
        return [{"id": a["personne_id"], "href": self.adresse(fiche=f"ancien:{a['personne_id']}"),
                 "libelle": a["libelle"], "lots": a["lots_libelle"], "sortie": fr(a["sortie"]),
                 "choisi": self.etat["fiche"] == f"ancien:{a['personne_id']}"} for a in self.v["anciens"]]

    def options(self) -> dict[str, list[dict[str, Any]]]:
        formes = sorted({c["forme"] for c in self.v["comptes"]})
        suivis = (["actions"] if any(c["actions"] for c in self.v["comptes"]) else []) + self.codes
        libelle = lambda s: "au moins une action requise" if s == "actions" else mot(ACTIONS, s)
        def option(filtre: str, code: str, libelle: str) -> dict[str, Any]:
            actif = self.etat[filtre] == code
            return {"code": code, "libelle": f"{libelle} ({self.compter(anciens='', **{filtre: code})})", "actif": actif,
                    "href": self.adresse(**{filtre: "" if actif else code, "anciens": "", "fiche": ""})}
        return {
            "forme": [option("forme", f, mot(FORMES, f)) for f in formes],
            "nature": [option("nature", n["nature"], n["nature"]) for n in self.v["natures"]],
            "suivi": [option("suivi", s, libelle(s)) for s in suivis],
        }

    def entete(self) -> dict[str, Any]:
        v = self.v
        actions = [a for c in v["comptes"] for a in c["actions"]]
        avec = [c for c in v["comptes"] if c["actions"]]
        return {
            "comptes": _pluriel(len(v["comptes"]), "copropriétaire", "copropriétaires"),
            "lots": _pluriel(len(v["lots"]), "lot", "lots"),
            "natures": " · ".join(f"{n['nature']} {n['nombre']}" for n in v["natures"]),
            "nb_actions": len(actions),
            "actions": _pluriel(len(actions), "action requise", "actions requises"),
            "avec_actions": _pluriel(len(avec), "copropriétaire", "copropriétaires"),
            "actions_href": self.adresse(suivi="actions", vue="comptes", anciens="", fiche="", forme="", nature=""),
            "anciens": len(v["anciens"]),
        }

    def cles(self) -> list[dict[str, Any]]:
        return [{"cle": c["cle"], "libelle": c["libelle"], "base": _nombre(c["base"]), "somme": _nombre(c["somme"]),
                 "sans_valeur": len(c["sans_valeur"]), "generale": c["cle"] in self.v["generales"],
                 "choisie": c["cle"] == self.cle, "href": self.adresse(cle=c["cle"])} for c in self.v["cles"]]


def _shell_model(year: int, instance: Any | None) -> dict[str, Any]:
    return {
        "instance": identite_coque(instance, year),
        "ux": {
            "shell": {
                "app_title": "CoproScope",
                "page_title": "Copropriétaires",
                "active_page": "coproprietaires",
                "search_placeholder": "Rechercher un document rattaché ou une preuve...",
                "notification_count": 0,
                "sharing_mode_label": "Fichier local",
                "sharing_mode_status": "Chaque enregistrement inscrit un état, avec sa pièce ; rien ne s'efface",
            }
        },
        "action_summary": {"total": "", "accounting": "", "scope_counts": {}},
        "kpis": {"actions": "", "doc_requests": "", "decisions": "", "privacy_reviews": ""},
    }


def build_coproprietaires_view(
    instance: Any | None = None,
    year: int = 2025,
    *,
    vue: str = "comptes",
    forme: str = "",
    nature: str = "",
    suivi: str = "",
    anciens: str = "",
    cle: str = "",
    tri: str = "",
    fiche: str = "",
    geste: str = "",
    cible: dict[str, str] | None = None,
    ecrit: str = "",
    saisie: dict[str, str] | None = None,
    refus: Any = None,
    aujourdhui: date | None = None,
) -> dict[str, Any]:
    jour = (aujourdhui or date.today()).isoformat()
    demande = {"geste": geste, "retour": fiche, **(cible or {}), "saisie": saisie, "refus": refus} if geste else None
    lu = _lire(instance, jour, fiche, demande)
    modele: dict[str, Any] = {
        "shell_model": _shell_model(year, instance), "title": "Copropriétaires", "etat": lu["etat"],
        "titre_etat": ETATS.get(lu["etat"], ""), "erreur": lu.get("erreur", ""), "aide_import": AIDE_IMPORT,
        "date": fr(jour), "K": None,
    }
    if lu["etat"] != "lu":
        return modele
    v = lu["vue"]
    page = _Page(v, vue, forme, nature, suivi, anciens, cle, tri, fiche)
    e = page.etat
    lignes = page.anciens() if e["anciens"] else page.lots() if e["vue"] == "lots" else page.comptes()
    total = len(v["anciens"]) if e["anciens"] else len(v["lots"]) if e["vue"] == "lots" else len(v["comptes"])
    form = v.get("formulaire")
    return {
        **modele, "K": v["K"], "etat_page": e, "entete": page.entete(), "options": page.options(), "cles": page.cles(),
        "formulaire": dict(form, annuler_href=page.adresse()) if form else None,
        "refus_seul": message(refus, geste) if refus is not None and not form else "",
        "ecrit": ecrit if ecrit.isdigit() and 0 < int(ecrit) <= v["K"] else "",
        "cle": page.cle, "cle_libelle": next((c["libelle"] for c in v["cles"] if c["cle"] == page.cle), ""),
        "vues": [{"code": code, "libelle": libelle, "actif": code == e["vue"] and not e["anciens"],
                  "nombre": page.compter(vue=code, anciens=""),
                  "href": page.adresse(vue=code, anciens="", fiche="")} for code, libelle in VUES.items()],
        "anciens_href": page.adresse(vue="comptes", anciens="" if e["anciens"] else "1", fiche="",
                                     forme="", nature="", suivi=""),
        "tris": [{"code": code, "libelle": libelle} for code, libelle in TRIS.items()],
        "tri_hrefs": {code: page.adresse(tri=code) for code in TRIS},
        "lignes": lignes, "total": total,
        "filtre_actif": bool(e["forme"] or e["nature"] or e["suivi"]),
        "sans_filtre_href": page.adresse(forme="", nature="", suivi="", fiche=""),
        "export_href": page.adresse(f"{ROUTE}.csv", fiche=""),
        "fermer_href": page.adresse(fiche=""),
        "fiche": _fiche(page, v["fiche"]) if e["fiche"] else None,
        "fiche_inconnue": bool(fiche) and not e["fiche"],
        "controles": v["controles"],
    }


def _fiche(page: _Page, f: dict[str, Any]) -> dict[str, Any]:
    f = avec_gestes(page.adresse, f)
    if f["sorte"] == "compte":
        lots = [dict(l, href=page.adresse(fiche=f"lot:{l['lot']['id']}"),
                     tantiemes=[{"libelle": c["libelle"], "valeur": _nombre(l["tantiemes"].get(c["cle"]))}
                                for c in f["cles"]]) for l in f["lots"]]
        totaux = [{"libelle": c["libelle"], "valeur": _nombre(f["compte"]["tantiemes"].get(c["cle"]))} for c in f["cles"]]
        avec = [{"libelle": c["libelle"], "rang": i} for i, c in enumerate(f["cles"])
                if any(l["tantiemes"][i]["valeur"] for l in lots)]
        sans = [c["libelle"] for i, c in enumerate(f["cles"]) if i not in {k["rang"] for k in avec}]
        return dict(f, lots=lots, totaux=totaux, cles_avec_valeur=avec, cles_sans_valeur=sans)
    if f["sorte"] == "lot":
        compte = dict(f["compte"], href=page.adresse(fiche=f"compte:{f['compte']['id']}")) if f["compte"] else None
        tantiemes = [dict(t, valeur=_nombre(t["valeur"]), base=_nombre(t["base"])) for t in f["tantiemes"]]
        return dict(f, compte=compte, tantiemes=tantiemes)
    periodes = [dict(p, debut=fr(p["debut"]), fin=fr(p["fin"]), href=page.adresse(fiche=f"lot:{p['lot']['id']}"))
                for p in f["ancien"]["periodes"]]
    return dict(f, ancien=dict(f["ancien"], periodes=periodes, sortie=fr(f["ancien"]["sortie"])),
                identite=dict(f["identite"], droit="", parts=[]))


def _cellule(valeur: Any) -> str:
    texte = "" if valeur is None else str(valeur)
    return "'" + texte if texte.startswith(DEBUTS_DE_FORMULE) else texte


def export_csv(view: dict[str, Any]) -> str:
    flux = io.StringIO()
    ecrivain = csv.writer(flux, delimiter=";", lineterminator="\r\n")
    cle = f"Tantièmes ({view['cle_libelle']})" if view.get("cle") else "Tantièmes"
    e = view.get("etat_page") or {}
    if view["etat"] != "lu":
        ecrivain.writerow([view["titre_etat"]])
    elif e["anciens"]:
        ecrivain.writerow(["Ancien copropriétaire", "Lots", "Sorti le"])
        ecrivain.writerows([[_cellule(x) for x in (l["libelle"], l["lots"], l["sortie"])] for l in view["lignes"]])
    elif e["vue"] == "lots":
        ecrivain.writerow(["Lot", "Nature", "Situation", cle, "Copropriétaire", "Vote", "Actions requises"])
        for l in view["lignes"]:
            actions = " ; ".join(a["libelle"] for a in l["compte"]["actions"]) if l["compte"] else ""
            ecrivain.writerow([_cellule(x) for x in (l["id"], l["nature"], l["situation"], l["tantiemes_valeur"],
                                                     l["compte"]["libelle"] if l["compte"] else "", l["vote"], actions)])
    else:
        ecrivain.writerow(["Copropriétaire", "Forme", "Lots", cle, "Vote", "Courriel", "Téléphone", "Actions requises"])
        for l in view["lignes"]:
            vote = " ; ".join(f"{x['libelle']} ({x['titre']})" if x["titre"] else x["libelle"]
                              for x in l["votes"] if x["libelle"])
            ecrivain.writerow([_cellule(x) for x in (
                l["libelle"], l["forme"], l["lots"], l["tantiemes_valeur"], vote, l["contact"]["courriel"] or "",
                l["contact"]["telephone"] or "", " ; ".join(a["libelle"] for a in l["actions"]))])
    return BOM + flux.getvalue()


def register_coproprietaires_routes(
    app: Any,
    templates: Any,
    context: Any,
    year: int,
    require_token: Any,
    html_response: Any,
) -> None:
    from fastapi import Request as FastAPIRequest
    from fastapi.responses import Response

    def _vue(request: FastAPIRequest) -> dict[str, Any]:
        q = request.query_params
        return build_coproprietaires_view(
            instance=getattr(app.state, "instance", None), year=year,
            **{nom: q.get(nom, "") for nom in ("vue", "forme", "nature", "suivi", "anciens", "cle", "tri", "fiche",
                                               "geste", "ecrit")},
            cible={nom: q.get(nom, "") for nom in CIBLES},
        )

    def _vue_refusee(instance: Any, retour: str, saisie: dict[str, str], refus: Any) -> dict[str, Any]:
        return build_coproprietaires_view(instance=instance, year=year, fiche=retour, geste=saisie.get("geste", ""),
                                          cible={nom: saisie.get(nom, "") for nom in CIBLES}, saisie=saisie, refus=refus)

    register_coproprietaires_gestes_routes(app, templates, context, require_token, html_response, _vue_refusee)

    @app.get(ROUTE, response_class=html_response)
    def coproprietaires_page(request: FastAPIRequest):
        require_token(request)
        view = _vue(request)
        return templates.TemplateResponse(
            request=request,
            name="coproprietaires.html",
            context=context(request, "coproprietaires", model=view["shell_model"], fichier=view),
        )

    @app.get(f"{ROUTE}.csv")
    def coproprietaires_export(request: FastAPIRequest):
        require_token(request)
        view = _vue(request)
        nom = f"coproprietaires_{view['date'].replace('/', '-')}.csv"
        return Response(
            content=export_csv(view),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "no-store"},
        )
