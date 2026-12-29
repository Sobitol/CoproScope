from __future__ import annotations

from ...core.reconnaissance_des_mots import Nature
from ...modules.tickets.note_listes import INTERVENTIONS
from ..declarations import ChampDeclare, Fiche, Source
from ._listes_fixes import empreinte_de_la_liste, lire_la_liste

CHAMPS = (
    ChampDeclare("nom", Nature.TEXTE, poids=4),
    ChampDeclare("texte", Nature.TEXTE, poids=1, rendu=False),
)


def fiches() -> tuple[Fiche, ...]:
    return tuple(Fiche(cle=i.code, libelle=i.nom, detail=i.detail, lien="", valeurs={"nom": i.nom, "texte": i.detail + " " + i.mots})
                 for i in INTERVENTIONS)


SOURCE = Source(
    cle="interventions", type="intervention", titre="Interventions", nom_du_type="Intervention", champs=CHAMPS,
    lire=lire_la_liste(fiches), empreinte=empreinte_de_la_liste(fiches),
)
