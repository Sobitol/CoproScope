from __future__ import annotations

from ...core import commandes_communes as communes
from ...core.reconnaissance_des_mots import Nature
from ..declarations import ChampDeclare, Fiche, Source
from ._listes_fixes import empreinte_de_la_liste, lire_la_liste

ENDROIT = communes.NOTE
CHAMPS = (
    ChampDeclare("nom", Nature.TEXTE, poids=4),
    ChampDeclare("touche", Nature.TEXTE, poids=2),
    ChampDeclare("texte", Nature.TEXTE, poids=1, rendu=False),
)


def detail_de(commande: communes.Commande) -> str:
    ici = commande.sens.get(ENDROIT)
    if ici is not None:
        return ("à venir : " if ici.a_venir else "") + ici.texte
    ailleurs = [communes.ENDROITS[cle] for cle in commande.sens]
    return "n'agit pas ici : " + " et ".join(ailleurs) if ailleurs else "n'agit pas ici"


def fiches() -> tuple[Fiche, ...]:
    sorties = []
    for c in communes.pour(ENDROIT):
        sens = " ".join(s.texte for s in c.sens.values())
        sorties.append(Fiche(cle=c.id, libelle=c.nom_ici(ENDROIT), detail=detail_de(c), lien="",
                             valeurs={"nom": c.nom_ici(ENDROIT), "touche": c.touche, "texte": sens}))
    return tuple(sorties)


SOURCE = Source(
    cle="commandes_de_la_note", type="commande", titre="Commandes", nom_du_type="Commande", champs=CHAMPS,
    lire=lire_la_liste(fiches), empreinte=empreinte_de_la_liste(fiches),
)
