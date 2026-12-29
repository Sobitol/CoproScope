from __future__ import annotations

from ._actes_vocabulaire import (
    PORTEE_APPROBATION_COMPTES,
    PORTEE_AUTORISATION_COPROPRIETAIRE,
    PORTEE_BUDGET,
    PORTEE_DELEGATION_CS,
    PORTEE_DESIGNATION_ORGANE,
    PORTEE_DESIGNATION_SYNDIC,
    PORTEE_ENGAGEMENT_DEPENSE,
    PORTEE_FONDS_TRAVAUX,
    PORTEE_MODALITES,
    PORTEE_ORDINAIRE,
    PORTEE_SEUIL,
    PORTEES,
    REL_ANNEXE_VISEE,
    REL_AVIS_CS,
    REL_DEVIS_RETENU,
    REL_RAPPORT_CS,
    REL_SEUIL_NON_ATTRIBUE,
)


FONDEMENT_PORTEE: dict[str, tuple[str, tuple[tuple[str, str], ...]]] = {
    PORTEE_DESIGNATION_SYNDIC: (
        "designe la personne qui represente legalement le syndicat",
        (("loi 65-557 art. 25 c", "LEGIARTI000051749507"),
         ("decret 67-223 art. 11 I 4 - projet de contrat joint",
          "LEGIARTI000053191281")),
    ),
    PORTEE_DESIGNATION_ORGANE: (
        "designe une personne a une fonction du syndicat autre que le syndic: "
        "membres et president du conseil syndical, bureau de l'assemblee, "
        "representant du syndicat secondaire au conseil du syndicat principal",
        (("loi 65-557 art. 21 - conseil syndical", "LEGIARTI000039313574"),
         ("loi 65-557 art. 25 c - majorite", "LEGIARTI000051749507"),
         ("decret 67-223 art. 15 - bureau de l'assemblee",
          "LEGIARTI000022124075"),
         ("decret 67-223 art. 24 - representant au syndicat principal",
          "LEGIARTI000006488509")),
    ),
    PORTEE_APPROBATION_COMPTES: (
        "porte sur un exercice CLOS: elle arrete des comptes deja executes, "
        "elle n'engage rien",
        (("loi 65-557 art. 24 I", "LEGIARTI000051749514"),
         ("decret 67-223 art. 11 I 1 - etat financier et compte de gestion",
          "LEGIARTI000053191281"),
         ("decret 2005-240 art. 8 - cinq annexes obligatoires",
          "LEGIARTI000006239516")),
    ),
    PORTEE_BUDGET: (
        "vote l'enveloppe des depenses courantes d'un exercice A VENIR; ce vote "
        "vaut autorisation de ces depenses, sans resolution ligne a ligne",
        (("loi 65-557 art. 14-1 I", "LEGIARTI000043977299"),
         ("decret 67-223 art. 11 I 2 - projet de budget joint",
          "LEGIARTI000053191281")),
    ),
    PORTEE_FONDS_TRAVAUX: (
        "alimente le fonds de travaux ou arrete le plan pluriannuel de travaux",
        (("loi 65-557 art. 14-2 - plan pluriannuel de travaux",
          "LEGIARTI000043977289"),
         ("loi 65-557 art. 14-2-1 - cotisation au fonds de travaux",
          "LEGIARTI000043967792")),
    ),
    PORTEE_ENGAGEMENT_DEPENSE: (
        "engage l'argent du syndicat sur un marche, un contrat ou des travaux "
        "non compris dans le budget previsionnel: un montant, un beneficiaire",
        (("loi 65-557 art. 14-1 II - renvoi au decret",
          "LEGIARTI000043977299"),
         ("decret 67-223 art. 44 - liste des depenses hors budget",
          "LEGIARTI000006488761"),
         ("decret 67-223 art. 45 - definition de la maintenance",
          "LEGIARTI000006488770"),
         ("decret 67-223 art. 11 I 3 - conditions essentielles du contrat",
          "LEGIARTI000053191281")),
    ),
    PORTEE_AUTORISATION_COPROPRIETAIRE: (
        "autorise un coproprietaire a faire A SES FRAIS des travaux affectant "
        "les parties communes: le syndicat n'engage aucune depense",
        (("loi 65-557 art. 25 b", "LEGIARTI000051749507"),
         ("loi 65-557 art. 25-1 - passerelle au second vote",
          "LEGIARTI000049398359")),
    ),
    PORTEE_DELEGATION_CS: (
        "delegue au conseil syndical des decisions relevant de l'article 24, "
        "pour deux ans au plus et sous un montant maximum",
        (("loi 65-557 art. 21-1 - conditions et matieres exclues",
          "LEGIARTI000039301559"),
         ("loi 65-557 art. 21-2 - montant maximum", "LEGIARTI000039301561"),
         ("loi 65-557 art. 21-3 - deux ans au plus", "LEGIARTI000039301563"),
         ("loi 65-557 art. 21-5 - compte rendu et rapport",
          "LEGIARTI000039301567")),
    ),
    PORTEE_SEUIL: (
        "arrete le montant des marches et contrats au-dela duquel la "
        "consultation du conseil syndical, ou la mise en concurrence, devient "
        "obligatoire",
        (("loi 65-557 art. 21 al. 2", "LEGIARTI000039313574"),),
    ),
    PORTEE_MODALITES: (
        "regle une modalite d'organisation ou de financement sans engager de "
        "depense propre: appels de fonds, exigibilite, recouvrement, "
        "habilitation a agir en justice, pouvoir d'execution donne au syndic",
        (("loi 65-557 art. 14-1 I al. 2 et 3, et II - exigibilite",
          "LEGIARTI000043977299"),
         ("decret 67-223 art. 35 - les huit fondements d'un appel de fonds",
          "LEGIARTI000053191341"),
         ("decret 67-223 art. 55 - habilitation a agir en justice",
          "LEGIARTI000053191360"),
         ("loi 65-557 art. 24 II h - autorisation permanente police municipale",
          "LEGIARTI000051749514")),
    ),
    PORTEE_ORDINAIRE: (
        "portee non determinee: aucun type n'a ete reconnu, et il n'est pas "
        "suppose. Tous les controles restent appliques - c'est le seul cas ou "
        "l'ecran a le droit de se tromper, et il doit le dire",
        (),
    ),
}


CTRL_SEUIL = REL_SEUIL_NON_ATTRIBUE
CTRL_AVIS_CS = REL_AVIS_CS
CTRL_RAPPORT_CS = REL_RAPPORT_CS
CTRL_DEVIS = REL_DEVIS_RETENU
CTRL_ANNEXE = REL_ANNEXE_VISEE
CTRL_EXECUTION = "EXECUTION"
CTRL_MAJORITE = "MAJORITE"
CONTROLES = (
    CTRL_SEUIL,
    CTRL_AVIS_CS,
    CTRL_RAPPORT_CS,
    CTRL_DEVIS,
    CTRL_ANNEXE,
    CTRL_EXECUTION,
    CTRL_MAJORITE,
)

HORS_CONTROLE: dict[str, dict[str, str]] = {
    PORTEE_DESIGNATION_SYNDIC: {
        CTRL_DEVIS: "une designation ne retient pas un devis",
        CTRL_EXECUTION: (
            "les honoraires du syndic sont une charge du budget previsionnel, "
            "pas une depense rattachee a la resolution qui le designe"
        ),
    },
    PORTEE_DESIGNATION_ORGANE: {
        CTRL_SEUIL: (
            "l'article 21 al. 2 fait porter les deux seuils sur les marches et "
            "les contrats. Une designation de personne n'est ni l'un ni l'autre"
        ),
        CTRL_AVIS_CS: (
            "on ne consulte pas le conseil syndical sur l'election de ses "
            "propres membres"
        ),
        CTRL_DEVIS: "une designation ne retient pas un devis",
        CTRL_ANNEXE: (
            "le decret art. 11 I n'exige de piece de validite que pour la "
            "designation du syndic (4), pas pour les autres fonctions"
        ),
        CTRL_EXECUTION: "une designation n'engage aucun euro",
    },
    PORTEE_APPROBATION_COMPTES: {
        CTRL_SEUIL: (
            "les seuils de l'article 21 al. 2 portent sur des marches et des "
            "contrats a passer. L'approbation des comptes porte sur un exercice "
            "clos: elle n'en passe aucun"
        ),
        CTRL_AVIS_CS: (
            "ce n'est pas la consultation prealable de l'article 21 al. 2 qui "
            "s'y rattache, c'est le compte rendu annuel du conseil syndical - "
            "voir CTRL_RAPPORT_CS, qui lui s'y applique"
        ),
        CTRL_DEVIS: "un exercice clos ne retient pas de devis",
        CTRL_EXECUTION: (
            "les depenses de l'exercice sont deja executees: leur rattachement "
            "se controle piece par piece, pas contre la resolution qui les "
            "arrete"
        ),
    },
    PORTEE_BUDGET: {
        CTRL_SEUIL: (
            "un budget previsionnel n'est ni un marche ni un contrat: "
            "l'article 14-1 I le vote globalement, pour les depenses courantes"
        ),
        CTRL_AVIS_CS: (
            "l'article 18 II fait etablir le budget en concertation avec le "
            "conseil syndical, en amont; ce n'est pas la consultation par seuil "
            "de l'article 21 al. 2"
        ),
        CTRL_DEVIS: "une enveloppe annuelle ne retient pas un devis",
        CTRL_EXECUTION: (
            "une enveloppe ne se rapproche pas d'une depense: elle se compare a "
            "un realise. Exiger une depense rattachee a un budget "
            "produirait un constat a chaque exercice"
        ),
    },
    PORTEE_FONDS_TRAVAUX: {
        CTRL_SEUIL: (
            "une cotisation au fonds de travaux constitue une reserve; elle ne "
            "passe ni marche ni contrat, seuls objets des seuils de l'art. 21 "
            "al. 2"
        ),
        CTRL_AVIS_CS: (
            "aucun marche n'est passe, donc la consultation prealable de "
            "l'art. 21 al. 2 n'a pas d'objet. Le conseil syndical intervient "
            "ici en aval, au titre du controle de gestion"
        ),
        CTRL_DEVIS: "aucun devis n'est retenu par une cotisation",
        CTRL_EXECUTION: (
            "le fonds est une reserve: sa contrepartie est un solde, pas une "
            "depense rattachee"
        ),
    },
    PORTEE_AUTORISATION_COPROPRIETAIRE: {
        CTRL_SEUIL: (
            "l'article 25 b autorise des travaux faits A LEURS FRAIS par "
            "certains coproprietaires. Le syndicat ne passe aucun marche, donc "
            "aucun seuil de l'article 21 n'a d'objet"
        ),
        CTRL_AVIS_CS: (
            "aucun marche du syndicat n'est passe: le coproprietaire contracte "
            "pour son compte, et la consultation de l'art. 21 al. 2 porte sur "
            "les marches du syndicat"
        ),
        CTRL_DEVIS: (
            "le devis, s'il existe, lie le coproprietaire a son entreprise; il "
            "n'engage pas le syndicat"
        ),
        CTRL_EXECUTION: (
            "aucun euro du syndicat n'est engage: exiger une depense rattachee "
            "reviendrait a reprocher au syndicat de n'avoir pas paye ce qu'il "
            "n'a pas a payer"
        ),
    },
    PORTEE_DELEGATION_CS: {
        CTRL_SEUIL: (
            "la delegation de l'article 21-1 n'est pas un marche. Son controle "
            "propre est ailleurs: deux ans au plus (art. 21-3), montant maximum "
            "(art. 21-2), matieres exclues (art. 21-1 al. 2) et compte rendu "
            "devant l'assemblee votant les comptes (art. 21-5)"
        ),
        CTRL_DEVIS: "une delegation ne retient pas un devis",
        CTRL_EXECUTION: (
            "une delegation ne se consomme pas ligne a ligne mais en cumul sur "
            "sa periode: c'est v_cumul_delegation qui la controle"
        ),
    },
    PORTEE_SEUIL: {
        CTRL_SEUIL: (
            "une resolution qui ARRETE un seuil ne se controle pas contre un "
            "seuil: elle est la source du controle, pas son sujet"
        ),
        CTRL_AVIS_CS: (
            "meme renversement: la resolution qui arrete le montant declenchant "
            "la consultation du conseil syndical n'est pas elle-meme soumise a "
            "cette consultation"
        ),
        CTRL_DEVIS: "un seuil ne retient pas un devis",
        CTRL_EXECUTION: "un seuil n'engage aucune depense; il a une echeance",
    },
    PORTEE_MODALITES: {
        CTRL_SEUIL: (
            "une modalite d'appel de fonds, de recouvrement ou de consultation "
            "des pieces ne passe aucun marche. La depense qu'elle finance a ete "
            "votee par une AUTRE resolution, qui porte le controle"
        ),
        CTRL_AVIS_CS: (
            "la consultation prealable porte sur le marche, donc sur la "
            "resolution qui l'engage, pas sur celle qui en regle l'exigibilite"
        ),
        CTRL_DEVIS: "aucun devis n'est retenu par une modalite",
        CTRL_EXECUTION: (
            "rattacher la depense a la modalite qui l'appelle la compterait "
            "deux fois: une fois sur la resolution qui l'a votee, une fois ici"
        ),
    },
}

RAPPORT_CS_EXIGIBLE = (PORTEE_APPROBATION_COMPTES, PORTEE_DELEGATION_CS)

for _portee in PORTEES:
    if _portee not in RAPPORT_CS_EXIGIBLE:
        HORS_CONTROLE.setdefault(_portee, {})[CTRL_RAPPORT_CS] = (
            "le compte rendu annuel du conseil syndical est rattache a "
            "l'assemblee qui approuve les comptes (decret art. 22 al. 2) et a "
            "la delegation qui en rend compte (loi art. 21-5), pas a chaque "
            "resolution"
        )
del _portee


for _portee, _retraits in HORS_CONTROLE.items():
    if _portee not in PORTEES:
        raise ValueError(
            f"HORS_CONTROLE: portee inconnue {_portee!r}. Une portee qui n'est "
            "pas dans le vocabulaire ne sera jamais rencontree, et le retrait "
            "qu'elle porte ne s'appliquerait a rien."
        )
    for _controle in _retraits:
        if _controle not in CONTROLES:
            raise ValueError(
                f"HORS_CONTROLE[{_portee!r}]: controle inconnu {_controle!r}. "
                f"Attendu l'un de {sorted(CONTROLES)}. Un nom errone n'exclut "
                "rien: il laisse le controle s'appliquer partout, en silence."
            )
del _portee, _retraits, _controle


def _exiger_controle(controle: str) -> None:
    if controle not in CONTROLES:
        raise ValueError(
            f"Controle inconnu: {controle!r}. Attendu l'un de {sorted(CONTROLES)}. "
            "Un nom hors liste rallumerait le controle sur toutes les portees "
            "sans qu'aucune cellule ne change d'apparence."
        )


def controle_applicable(portee: str, controle: str) -> bool:
    _exiger_controle(controle)
    return controle not in HORS_CONTROLE.get(portee, {})


def motif_hors_controle(portee: str, controle: str) -> str:
    _exiger_controle(controle)
    return HORS_CONTROLE.get(portee, {}).get(controle, "")


def portees_soumises(controle: str) -> tuple[str, ...]:
    _exiger_controle(controle)
    return tuple(p for p in PORTEES if controle_applicable(p, controle))


def portees_retirees(controle: str) -> tuple[str, ...]:
    _exiger_controle(controle)
    return tuple(p for p in PORTEES if not controle_applicable(p, controle))
