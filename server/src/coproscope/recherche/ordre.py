from __future__ import annotations

from collections.abc import Sequence

from ..core.reconnaissance_des_mots import RequeteLue, porte_un_chiffre
from .reponse import Groupe

NOM, NOMBRE, DATE, REFERENCE, MOTS = "nom", "nombre", "date", "reference", "mots"
CHIFFRES_D_UN_NOMBRE_COURT = 3

ORDRES: dict[str, tuple[str, ...]] = {
    NOM: ("personne", "entreprise", "lot", "cle", "ticket", "demande", "intervention", "commande", "piece", "piece_attendue", "operation"),
    NOMBRE: ("lot", "cle", "personne", "ticket", "demande", "intervention", "commande", "piece", "entreprise", "piece_attendue", "operation"),
    DATE: ("piece", "demande", "intervention", "commande", "ticket", "piece_attendue", "personne", "lot", "cle", "entreprise", "operation"),
    MOTS: ("ticket", "entreprise", "demande", "intervention", "commande", "piece", "piece_attendue", "personne", "lot", "cle", "operation"),
}


def forme_tapee(lue: RequeteLue, groupes: Sequence[Groupe]) -> str:
    termes = lue.termes
    if not termes:
        return MOTS
    if lue.dates and len(lue.rangs_de_date) == len(termes):
        return DATE
    if all(terme.isdecimal() and len(terme) <= CHIFFRES_D_UN_NOMBRE_COURT for terme in termes):
        return NOMBRE
    if any(porte_un_chiffre(terme) and any(lettre.isalpha() for lettre in terme) for terme in termes):
        return REFERENCE
    meilleurs = [g.resultats[0] for g in groupes if g.resultats]
    if meilleurs and any(r.par_un_nom for r in meilleurs):
        return NOM
    return MOTS


def ranger_les_groupes(groupes: Sequence[Groupe], lue: RequeteLue) -> tuple[Groupe, ...]:
    forme = forme_tapee(lue, groupes)
    table = ORDRES.get(forme, ORDRES[MOTS])

    def cle(position: int, groupe: Groupe) -> tuple[object, ...]:
        if not groupe.resultats:
            return (1, (), 0, 0, position)
        meilleur = groupe.resultats[0]
        rang = table.index(groupe.type) if groupe.type in table else len(table)
        devant = 0 if forme == REFERENCE and meilleur.par_une_reference else 1
        return (0, meilleur.force, devant, rang, position)

    classes = sorted(enumerate(groupes), key=lambda paire: cle(*paire))
    return tuple(groupe for _, groupe in classes)
