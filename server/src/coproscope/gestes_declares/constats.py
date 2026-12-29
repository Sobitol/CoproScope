from __future__ import annotations

from ..core.gestes_types import Geste

GESTES_DECLARES = (
    Geste(
        id="constats.compter", module="constats", libelle="Compter les constats",
        maquette="sans écran : aucune ligne au registre des maquettes", etat_ecran="à valider",
        effet="lit", lit=("piece",), ecrit=(), niveau_ia=0, commande=("constats", "compter"),
    ),
)
