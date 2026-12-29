from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from ..core.reconnaissance_des_mots import SeuilDeDebut
from .declarations import Source
from .filtres import mots_cles_derives

SIRENE = "sirene"
VUE_ENTREPRISE = "entreprise"
SUGGESTIONS_PAR_TYPE = 8
FAMILLES = ("barre", "listes", "champs")
FAMILLE_PAR_DEFAUT = "champs"


class VueInvalide(ValueError):
    pass


class VueInconnue(LookupError):
    pass


@dataclass(frozen=True)
class Vue:
    nom: str
    types: tuple[str, ...]
    filtres_poses: Mapping[str, str] = field(default_factory=dict)
    sources_externes: tuple[str, ...] = ()
    actions: tuple[str, ...] = ()
    suggestions_par_type: int = SUGGESTIONS_PAR_TYPE
    seuil_de_frappe: int | None = None
    seuil_avec_chiffre: int | None = None
    liste_entiere: bool = False
    famille: str = FAMILLE_PAR_DEFAUT
    non_lus: tuple[tuple[str, str], ...] = ()
    liste_a_l_ouverture: bool = False


_GROUPES = ("groupe", "Groupes")
_LIEUX = ("lieu", "Lieux")
_COMPTES = ("compte", "Comptes des copropriétaires")

def _vues_des_pieces_attendues() -> tuple[Vue, ...]:
    from ..core.libelle_public import type_lisible
    from ..modules.dossiers_de_decision import declaration as natures

    return tuple(Vue(f"gouvernance.piece.{n.cle}", types=("piece",), famille="champs", filtres_poses={"nature-de-la-piece": type_lisible(n.type_registre)})
                 for n in natures.NATURES_DE_PIECE if n.type_registre)


VUES: tuple[Vue, ...] = (
    Vue("barre", types=("piece", "piece_attendue", "ticket", "personne", "lot"), famille="barre"),
    Vue("documents", types=("piece",), famille="listes"),
    Vue("tickets.liste", types=("ticket",), famille="listes"),
    Vue("note.mention", types=("personne", "lot"), famille="champs", non_lus=(_GROUPES, _LIEUX)),
    Vue("note.boucle", types=("personne",), famille="champs", non_lus=(_GROUPES,)),
    Vue("note.lieu", types=("lot",), famille="champs", non_lus=(_LIEUX,)),
    Vue("note.affectation", types=("cle",), famille="champs", non_lus=(_COMPTES,), liste_a_l_ouverture=True),
    Vue("note.document", types=("piece", "ticket"), famille="champs", liste_a_l_ouverture=True),
    Vue("note.intervention", types=("intervention",), famille="champs", liste_a_l_ouverture=True),
    Vue("note.entreprise", types=("entreprise",), famille="champs", liste_a_l_ouverture=True),
    Vue("note.demande", types=("demande",), famille="champs", liste_a_l_ouverture=True),
    Vue("note.commandes", types=("commande",), famille="listes", liste_a_l_ouverture=True, suggestions_par_type=40),
    Vue("comptes.preuve", types=("piece",), famille="champs", liste_a_l_ouverture=True),
    Vue("comptes.rattacher", types=("operation",), famille="champs", liste_a_l_ouverture=True),
    *_vues_des_pieces_attendues(),
)


def verifier(vues: Iterable[Vue], sources: Iterable[Source]) -> dict[str, Vue]:
    sources = tuple(sources)
    types_connus = {source.type for source in sources}
    par_nom: dict[str, Vue] = {}
    for vue in vues:
        if vue.nom in par_nom:
            raise VueInvalide(f"vue « {vue.nom} » : déclarée deux fois")
        if not vue.types and not vue.non_lus:
            raise VueInvalide(f"vue « {vue.nom} » : aucun ordre de types, et rien qu'elle dise ne pas lire")
        if len(set(vue.types)) != len(vue.types):
            raise VueInvalide(f"vue « {vue.nom} » : un type revient deux fois dans son ordre")
        if len({type_ for type_, _ in vue.non_lus}) != len(vue.non_lus) or set(vue.types) & {type_ for type_, _ in vue.non_lus}:
            raise VueInvalide(f"vue « {vue.nom} » : un type revient deux fois, ou est à la fois lu et « non lu »")
        for type_ in vue.types:
            if type_ not in types_connus:
                raise VueInvalide(f"vue « {vue.nom} » : le type « {type_} » n'a aucune source (source inconnue)")
        derives = mots_cles_derives(source for source in sources if source.type in vue.types)
        for nom in vue.filtres_poses:
            if nom not in derives:
                raise VueInvalide(f"vue « {vue.nom} » : le filtre posé d'avance « {nom} » n'est dérivé d'aucun champ déclaré")
        if SIRENE in vue.sources_externes and vue.nom != VUE_ENTREPRISE:
            raise VueInvalide(f"vue « {vue.nom} » : SIRENE n'est admise que dans la vue « {VUE_ENTREPRISE} »")
        if vue.suggestions_par_type < 1:
            raise VueInvalide(f"vue « {vue.nom} » : un nombre de suggestions n'est pas positif")
        if (vue.seuil_de_frappe is None) != (vue.seuil_avec_chiffre is None):
            raise VueInvalide(f"vue « {vue.nom} » : ne déclare qu'un seul de ses deux seuils (texte, mot qui porte un chiffre)")
        if vue.seuil_de_frappe is not None:
            try:
                SeuilDeDebut(vue.seuil_de_frappe, vue.seuil_avec_chiffre)
            except ValueError as erreur:
                raise VueInvalide(f"vue « {vue.nom} » : {erreur}") from None
        if vue.famille not in FAMILLES:
            raise VueInvalide(f"vue « {vue.nom} » : famille « {vue.famille} » inconnue (connues : {', '.join(FAMILLES)})")
        if vue.liste_entiere:
            raise VueInvalide(
                f"vue « {vue.nom} » : déclare `liste_entiere` avec un plafond de {vue.suggestions_par_type} par type ; une liste "
                "entière ne se coupe pas, et son contrat (A2) n'existe pas encore : la vue garde le seuil de R0")
        par_nom[vue.nom] = vue
    return par_nom
