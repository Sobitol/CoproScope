from __future__ import annotations

from ...core.reconnaissance_des_mots import Nature
from ...modules.tickets.note_listes import NATURES
from ..declarations import ChampDeclare, Fiche, Source
from ._listes_fixes import empreinte_de_la_liste, lire_la_liste

CHAMPS = (
    ChampDeclare("nom", Nature.TEXTE, poids=4),
    ChampDeclare("texte", Nature.TEXTE, poids=1, rendu=False),
)


def fiches() -> tuple[Fiche, ...]:
    return tuple(Fiche(cle=n.code, libelle=n.un[:1].upper() + n.un[1:], detail="", lien="", valeurs={"nom": n.un, "texte": n.nom + " " + n.mots})
                 for n in NATURES)


SOURCE = Source(
    cle="demandes", type="demande", titre="Pièces à demander", nom_du_type="Pièce à demander", champs=CHAMPS,
    lire=lire_la_liste(fiches), empreinte=empreinte_de_la_liste(fiches),
)
