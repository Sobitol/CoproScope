from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Source:

    cle: str
    texte: str
    article: str
    legiarti: str
    version_debut: str
    lue_le: str

    def citation(self) -> str:
        return (
            f"{self.texte}, {self.article} ({self.legiarti}, "
            f"version du {self.version_debut}, lue le {self.lue_le})"
        )


_LOI = "loi 65-557 du 10 juillet 1965"
_D67 = "decret 67-223 du 17 mars 1967"
_D19 = "decret 2019-502 du 23 mai 2019"
_D70 = "loi 70-9 du 2 janvier 1970"

SOURCES: dict[str, Source] = {
    "loi.18-I": Source(
        "loi.18-I", _LOI, "article 18 I", "LEGIARTI000049398867",
        "2024-04-11", "2026-09-03",
    ),
    "d67.33-1-1": Source(
        "d67.33-1-1", _D67, "article 33-1-1", "LEGIARTI000042078765",
        "2020-07-04", "2026-10-15",
    ),
    "d19.1": Source(
        "d19.1", _D19, "article 1er", "LEGIARTI000042412719",
        "2020-10-10", "2026-10-14",
    ),
    "d19.2": Source(
        "d19.2", _D19, "article 2", "LEGIARTI000038503795",
        "2019-05-25", "2026-10-14",
    ),
    "d19.3": Source(
        "d19.3", _D19, "article 3", "LEGIARTI000038503789",
        "2019-05-25", "2026-10-14",
    ),
    "loi70.3": Source(
        "loi70.3", _D70, "article 3", "LEGIARTI000006480362",
        "1972-01-01", "2026-09-03",
    ),
}


def source(cle: str) -> Source:
    try:
        return SOURCES[cle]
    except KeyError:
        raise KeyError(
            f"Source inconnue: {cle!r}. Un controle sans identifiant LEGIARTI "
            f"n'entre pas dans le referentiel. Sources declarees: "
            f"{', '.join(sorted(SOURCES))}."
        ) from None


COLLEGE_A = "A"
COLLEGE_B = "B"
COLLEGE_C = "C"
PREALABLE = "PREALABLE"
TRANSVERSAL = "TRANSVERSAL"

ATTENDU_TEXTE = "TEXTE"
ATTENDU_DUREE = "DUREE"
ATTENDU_CONTINUITE = "CONTINUITE"
ATTENDU_DECLARE = "DECLARE"
ATTENDU_MENTIONS = "MENTIONS"
ATTENDU_INCONNU = "INCONNU"

ATTENDUS_NON_COMPTABLES = (ATTENDU_MENTIONS, ATTENDU_INCONNU)

ATTENDUS_AVEC_RESERVE = {
    ATTENDU_DUREE: "le compte ne vérifie pas que la période exigée est couverte",
    ATTENDU_CONTINUITE: "le compte ne verifie pas que la serie est sans trou",
}

SERVI_EN_APPARENCE = "SERVI_EN_APPARENCE"
NON_SERVI = "NON_SERVI"
NON_RATTACHE = "NON_RATTACHE"
NON_PARCOURUE = "NON_PARCOURUE"
SANS_OBJET = "SANS_OBJET"
INDETERMINE = "INDETERMINE"

CONFORME = "CONFORME"
NON_CONFORME = "NON_CONFORME"

ETATS_OBSERVABLES = (
    SERVI_EN_APPARENCE,
    NON_SERVI,
    NON_RATTACHE,
    NON_PARCOURUE,
    SANS_OBJET,
    INDETERMINE,
)
ETATS_RESERVES = (CONFORME, NON_CONFORME)


@dataclass(frozen=True)
class Rubrique:

    identifiant: str
    college: str
    intitule: str
    critere_presence: str
    critere_complementaire: str
    source: str
    attendu_source: str = ATTENDU_DECLARE
    attendu: int | None = None
    recouvre: tuple[str, ...] = field(default_factory=tuple)
    condition: str = ""
    contenu_interdit: bool = False

    def citation(self) -> str:
        return source(self.source).citation()


def _r(*args, **kwargs) -> Rubrique:
    return Rubrique(*args, **kwargs)


PREALABLES: tuple[Rubrique, ...] = (
    _r("EXT-000", PREALABLE,
       "Un espace en ligne securise existe et est accessible au compte",
       "Connexion aboutie, arborescence lisible.",
       "Manquement de premier rang: le reste devient sans objet.",
       "loi.18-I", ATTENDU_INCONNU),
    _r("EXT-001", PREALABLE,
       "Un espace distinct est servi au conseil syndical",
       "Zone dont le contenu depasse le college tous coproprietaires.",
       "Indeterminable depuis un seul compte: exige de comparer avec un compte "
       "hors conseil syndical.",
       "d19.3", ATTENDU_INCONNU),
    _r("EXT-002", PREALABLE,
       "Aucune resolution d'assemblee ne dispense le syndic de l'espace en ligne",
       "Lecture des proces-verbaux.",
       "Dispense votable a la majorite de l'article 25. Si votee, tout le "
       "referentiel bascule en SANS_OBJET.",
       "loi.18-I", ATTENDU_INCONNU),
    _r("EXT-003", PREALABLE,
       "Le syndic est un syndic professionnel",
       "Contrat de syndic, carte professionnelle.",
       "Si syndic benevole ou cooperatif, l'obligation ne s'applique pas.",
       "loi.18-I", ATTENDU_INCONNU),
)

TRANSVERSAUX: tuple[Rubrique, ...] = (
    _r("EXT-X-01", TRANSVERSAL,
       "Acces par code personnel securise, identification fiable",
       "Presence d'une authentification personnelle.",
       "Le texte exige que le code garantisse la fiabilite de l'identification "
       "des coproprietaires.",
       "d67.33-1-1", ATTENDU_INCONNU),
    _r("EXT-X-02", TRANSVERSAL,
       "Documents telechargeables et imprimables",
       "Un document consulte peut etre telecharge et imprime.",
       "Un extranet qui affiche sans laisser telecharger est un cas frequent, "
       "et c'est un manquement au texte.",
       "d67.33-1-1", ATTENDU_INCONNU),
    _r("EXT-X-03", TRANSVERSAL,
       "Actualisation au moins annuelle, dans les trois mois suivant "
       "l'assemblee annuelle des comptes",
       "Millesime le plus recent coherent avec la derniere assemblee des comptes.",
       "Regle unique d'actualisation, et non une regle de fraicheur par "
       "document. Mesurable seulement par observation repetee.",
       "d67.33-1-1", ATTENDU_INCONNU),
)

COLLEGE_A_RUBRIQUES: tuple[Rubrique, ...] = (
    _r("EXT-A-01", COLLEGE_A,
       "Reglement de copropriete, etat descriptif de division et actes les modifiant",
       "Documents servis et ouvrables.",
       "Uniquement s'ils ont ete publies: la condition de publication ecarte "
       "les actes non publies, qui ne sont pas dus.",
       "d19.1", ATTENDU_DECLARE, None, (),
       "seuls les actes PUBLIES sont dus"),
    _r("EXT-A-02", COLLEGE_A,
       "Derniere fiche synthetique de la copropriete",
       "Document servi.",
       "Millesime coherent avec la mise a jour annuelle de l'article 8-2.",
       "d19.1", ATTENDU_TEXTE, 1),
    _r("EXT-A-03", COLLEGE_A,
       "Carnet d'entretien de l'immeuble",
       "Document servi.",
       "Derniere mise a jour datee.",
       "d19.1", ATTENDU_TEXTE, 1),
    _r("EXT-A-04", COLLEGE_A,
       "Diagnostics techniques des parties communes",
       "Chaque diagnostic applicable servi.",
       "En cours de validite: le texte ne vise que ceux-la. Le nombre depend "
       "des equipements de l'immeuble.",
       "d19.1", ATTENDU_DECLARE, None, (),
       "seuls les diagnostics APPLICABLES a cet immeuble sont dus"),
    _r("EXT-A-05", COLLEGE_A,
       "Contrats d'assurance de l'immeuble conclus par le syndic",
       "Documents servis.",
       "En cours de validite. Une attestation echue ne satisfait pas le texte, "
       "et occupe pourtant la rubrique.",
       "d19.1", ATTENDU_DECLARE),
    _r("EXT-A-06", COLLEGE_A,
       "Ensemble des contrats et marches en cours signes par le syndic",
       "Liste servie et documents ouvrables.",
       "Se recouvre avec les contrats d'entretien: un contrat d'entretien est "
       "aussi un contrat en cours.",
       "d19.1", ATTENDU_DECLARE, None, ("EXT-A-07",)),
    _r("EXT-A-07", COLLEGE_A,
       "Contrats d'entretien et de maintenance des equipements communs en cours",
       "Liste servie et documents ouvrables.",
       "Rapprochement possible avec les charges. Se recouvre avec l'ensemble "
       "des contrats en cours.",
       "d19.1", ATTENDU_DECLARE, None, ("EXT-A-06",)),
    _r("EXT-A-08", COLLEGE_A,
       "Proces-verbaux des trois dernieres assemblees generales annuelles "
       "appelees a connaitre des comptes",
       "Trois proces-verbaux servis.",
       "L'unite est l'assemblee appelee a connaitre des comptes, pas "
       "l'exercice ni l'assemblee. Deux assemblees dans l'annee dont une seule "
       "sur les comptes n'en comptent qu'une.",
       "d19.1", ATTENDU_TEXTE, 3),
    _r("EXT-A-09", COLLEGE_A,
       "Contrat de syndic en cours",
       "Document servi.",
       "Periode de mandat couvrant la date d'observation.",
       "d19.1", ATTENDU_TEXTE, 1),
)

COLLEGE_B_RUBRIQUES: tuple[Rubrique, ...] = (
    _r("EXT-B-01", COLLEGE_B,
       "Compte individuel du coproprietaire",
       "Situation de compte servie.",
       "Arrete apres approbation des comptes par l'assemblee annuelle, et non "
       "a jour du dernier appel.",
       "d19.2", ATTENDU_TEXTE, 1),
    _r("EXT-B-02", COLLEGE_B,
       "Charges courantes et hors budget previsionnel des deux derniers "
       "exercices clos, payees par le coproprietaire",
       "Montants servis pour deux exercices.",
       "Le texte vise ce qui a ete paye, pas ce qui a ete appele. Deux "
       "exercices peuvent tenir sur une meme page: l'unite est l'exercice, pas "
       "le fichier.",
       "d19.2", ATTENDU_MENTIONS, 2),
    _r("EXT-B-03", COLLEGE_B,
       "Part du fonds de travaux rattachee au lot",
       "Montant servi.",
       "Du seulement si le syndicat dispose d'un fonds de travaux.",
       "d19.2", ATTENDU_TEXTE, 1, (),
       "du seulement si le syndicat dispose d'un fonds de travaux"),
    _r("EXT-B-04", COLLEGE_B,
       "Avis d'appel de fonds",
       "Documents servis.",
       "Sur les trois dernieres annees: duree fixee par le texte.",
       "d19.2", ATTENDU_DUREE),
)

COLLEGE_C_RUBRIQUES: tuple[Rubrique, ...] = (
    _r("EXT-C-01", COLLEGE_C,
       "Balances generales des comptes du syndicat, et releve general des "
       "charges et produits de l'exercice echu",
       "Balance servie, et releve general servi.",
       "Deux membres, et non un seul: le releve general est le second, oublie "
       "par la premiere version du referentiel. Rien n'oblige a deux fichiers "
       "distincts.",
       "d19.3", ATTENDU_MENTIONS, 2),
    _r("EXT-C-02", COLLEGE_C,
       "Releves periodiques des comptes bancaires separes",
       "Releves servis, serie sans trou.",
       "Le cas echeant: une absence de compte separe est a ecarter avant de "
       "conclure.",
       "d19.3", ATTENDU_CONTINUITE, None, (),
       "du seulement si la copropriete a un compte bancaire separe"),
    _r("EXT-C-03", COLLEGE_C,
       "Assignations en justice en cours, et decisions de justice dont les "
       "delais de recours n'ont pas expire",
       "Documents servis.",
       "Seule rubrique qui revele un contentieux en cours. A fort enjeu pour "
       "un conseil syndical.",
       "d19.3", ATTENDU_DECLARE),
    _r("EXT-C-04", COLLEGE_C,
       "Liste de tous les coproprietaires",
       "Liste servie: presence ou absence, jamais le contenu.",
       "Contient etat civil, domicile et adresse electronique de chaque "
       "coproprietaire. A constater comme presente ou absente; son contenu ne "
       "se capture jamais. Sa completude se verifie ailleurs, apres "
       "pseudonymisation, par recoupement d'alias - RM-2026-0095.",
       "d19.3", ATTENDU_TEXTE, 1, (),
       condition="", contenu_interdit=True),
    _r("EXT-C-05", COLLEGE_C,
       "Carte professionnelle du syndic, attestation d'assurance "
       "responsabilite civile professionnelle, attestation de garantie financiere",
       "Trois justifications servies - eventuellement portees par un seul "
       "document.",
       "En cours de validite.",
       "loi70.3", ATTENDU_MENTIONS, 3),
)

RUBRIQUES: tuple[Rubrique, ...] = (
    PREALABLES
    + TRANSVERSAUX
    + COLLEGE_A_RUBRIQUES
    + COLLEGE_B_RUBRIQUES
    + COLLEGE_C_RUBRIQUES
)

LISTE_MINIMALE: tuple[Rubrique, ...] = (
    COLLEGE_A_RUBRIQUES + COLLEGE_B_RUBRIQUES + COLLEGE_C_RUBRIQUES
)

_PAR_IDENTIFIANT: dict[str, Rubrique] = {r.identifiant: r for r in RUBRIQUES}


def rubrique(identifiant: str) -> Rubrique:
    try:
        return _PAR_IDENTIFIANT[identifiant]
    except KeyError:
        raise KeyError(
            f"Rubrique inconnue: {identifiant!r}. Le referentiel porte "
            f"{len(RUBRIQUES)} entrees, dont {len(LISTE_MINIMALE)} obligations."
        ) from None


def par_college(college: str) -> tuple[Rubrique, ...]:
    return tuple(r for r in RUBRIQUES if r.college == college)


CONDITIONNELLES: tuple[str, ...] = tuple(
    r.identifiant for r in RUBRIQUES if r.condition
)

CONTENU_INTERDIT: tuple[str, ...] = tuple(
    r.identifiant for r in RUBRIQUES if r.contenu_interdit
)


def dedupliquer(identifiants: set[str]) -> set[str]:
    garde: set[str] = set()
    for candidat in RUBRIQUES:
        if candidat.identifiant not in identifiants:
            continue
        if any(autre in garde for autre in candidat.recouvre):
            continue
        garde.add(candidat.identifiant)
    return garde
