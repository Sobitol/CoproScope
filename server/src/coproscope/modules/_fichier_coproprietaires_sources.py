from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:

    cle: str
    texte: str
    article: str
    legiarti: str
    version_debut: str
    choix: str
    lu_le: str = "2026-10-13"

    def citation(self) -> str:
        return f"{self.article} {self.texte} ({self.legiarti}, version du {self.version_debut})"


_LOI = "de la loi n. 65-557 du 10 juillet 1965"
_D67 = "du decret n. 67-223 du 17 mars 1967"
_D19 = "du decret n. 2019-502 du 23 mai 2019"

SOURCES: dict[str, Source] = {
    "loi.11": Source(
        "loi.11", _LOI, "article 11", "LEGIARTI000039280650", "2020-01-01",
        "un tantieme ne change que par un acte: l'import des tableaux n'ecrit jamais"
        " de changement, et deux pieces qui different se contredisent",
        lu_le="2026-10-24",
    ),
    "loi.17-2": Source(
        "loi.17-2", _LOI, "article 17-2", "LEGIARTI000039313554", "2020-06-01",
        "le syndic non professionnel est une personne du fichier, avec ses lots dates;"
        " son mandat tombe trois mois apres la perte de la qualite de coproprietaire",
    ),
    "loi.18": Source(
        "loi.18", _LOI, "article 18", "LEGIARTI000049398867", "2024-04-11",
        "la position de chaque coproprietaire se tient par compte; les occupants a"
        " informer sont dans le fichier; les archives se conservent",
        lu_le="2026-10-24",
    ),
    "loi.18-2": Source(
        "loi.18-2", _LOI, "article 18-2", "LEGIARTI000049398757", "2024-04-11",
        "le fichier et son journal s'exportent en entier, lisibles hors du produit",
        lu_le="2026-10-24",
    ),
    "loi.22": Source(
        "loi.22", _LOI, "article 22", "LEGIARTI000039313531", "2020-06-01",
        "les voix suivent les tantiemes; les delegations de vote sont plafonnees",
        lu_le="2026-10-25",
    ),
    "loi.23": Source(
        "loi.23", _LOI, "article 23", "LEGIARTI000039313581", "2020-06-01",
        "qui vote: le mandataire commun d'une indivision; en cas d'usufruit, a defaut"
        " d'accord, le nu-proprietaire s'il est seul; dans les autres demembrements, le"
        " proprietaire; un lot demembre compte ses voix une seule fois",
        lu_le="2026-10-24",
    ),
    "loi.42": Source(
        "loi.42", _LOI, "article 42", "LEGIARTI000039329680", "2020-06-01",
        "opposants, defaillants et date de notification du proces-verbal se"
        " gardent par resolution",
    ),
    "loi.42-1": Source(
        "loi.42-1", _LOI, "article 42-1", "LEGIARTI000049398877", "2024-04-11",
        "la voie electronique est la regle; la demande de voie postale est un acte date",
    ),
    "d67.5": Source(
        "d67.5", _D67, "article 5", "LEGIARTI000053191253", "2025-12-25",
        "l'historique financier de chaque lot se garde sur au moins deux exercices",
    ),
    "d67.6": Source(
        "d67.6", _D67, "article 6", "LEGIARTI000042078621", "2020-07-04",
        "les droits sur un lot forment une liste fermee; une vente porte la date de"
        " l'acte, celle de la notification au syndic et son auteur",
    ),
    "d67.6-2": Source(
        "d67.6-2", _D67, "article 6-2", "LEGIARTI000053191265", "2025-12-25",
        "regle du titulaire: la date de l'acte dit"
        " qui est proprietaire, la notification juge ce que le syndic devait faire",
    ),
    "d67.6-3": Source(
        "d67.6-3", _D67, "article 6-3", "LEGIARTI000006488324", "2004-09-01",
        "une convention entre vendeur et acquereur ne change pas le debiteur a"
        " l'egard du syndicat",
    ),
    "d67.32": Source(
        "d67.32", _D67, "article 32", "LEGIARTI000053191325", "2025-12-25",
        "le fichier recense coproprietaires et titulaires de droits, personnes"
        " physiques, morales ou collectifs, et les mandats notifies",
    ),
    "d67.33": Source(
        "d67.33", _D67, "article 33", "LEGIARTI000042078759", "2020-07-04",
        "les decisions prises hors assemblee se gardent comme les resolutions;"
        " aucune duree de conservation des archives n'est fixee",
    ),
    "d67.35-2": Source(
        "d67.35-2", _D67, "article 35-2", "LEGIARTI000053191350", "2025-12-25",
        "une adresse electronique se garde avec son usage, dont les appels de fonds",
    ),
    "d67.64": Source(
        "d67.64", _D67, "article 64", "LEGIARTI000053191373", "2025-12-25",
        "pour chaque envoi electronique, la date de transmission de l'avis, d'ou"
        " court le delai",
    ),
    "d67.64-1": Source(
        "d67.64-1", _D67, "article 64-1", "LEGIARTI000053191378", "2025-12-25",
        "pour chaque envoi postal demande, la date de premiere presentation",
    ),
    "d67.64-2": Source(
        "d67.64-2", _D67, "article 64-2", "LEGIARTI000053191386", "2025-12-25",
        "la mention de la voie postale se controle sur appels et convocations",
    ),
    "d67.64-3": Source(
        "d67.64-3", _D67, "article 64-3", "LEGIARTI000053191391", "2025-12-25",
        "la remise contre emargement est une voie d'envoi des convocations",
    ),
    "d67.64-4": Source(
        "d67.64-4", _D67, "article 64-4", "LEGIARTI000053191398", "2025-12-25",
        "la demande de voie postale porte sa date de reception et sa date d'effet",
    ),
    "d67.64-5": Source(
        "d67.64-5", _D67, "article 64-5", "LEGIARTI000042078847", "2020-07-04",
        "les preuves d'envoi electronique se gardent dans le produit, le prestataire"
        " ne les gardant qu'un an au minimum",
    ),
    "d67.64-8": Source(
        "d67.64-8", _D67, "article 64-8", "LEGIARTI000042077902", "2020-07-04",
        "l'historique de transmission se garde dans le produit au-dela d'un an",
    ),
    "d67.64-9": Source(
        "d67.64-9", _D67, "article 64-9", "LEGIARTI000042077904", "2020-07-04",
        "les regles d'envoi valent aussi quand le president du conseil syndical ou"
        " un coproprietaire convoque l'assemblee",
    ),
    "d67.65": Source(
        "d67.65", _D67, "article 65", "LEGIARTI000053191401", "2025-12-25",
        "seule l'adresse declaree par l'interesse vaut pour notifier; les autres se"
        " gardent, sans valeur pour notifier",
    ),
    "d19.1": Source(
        "d19.1", _D19, "article 1er", "LEGIARTI000042412719", "2020-10-10",
        "les pieces ouvertes a tous les coproprietaires fondent le premier public d'une"
        " information (modele, section 10, regle R12; publics a arbitrer, question 8)",
        lu_le="2026-10-24",
    ),
    "d19.2": Source(
        "d19.2", _D19, "article 2", "LEGIARTI000038503795", "2019-05-25",
        "les pieces propres a chaque coproprietaire, dont ses appels de fonds, fondent"
        " le public « chacun pour son lot »",
        lu_le="2026-10-24",
    ),
    "d19.3": Source(
        "d19.3", _D19, "article 3", "LEGIARTI000038503789", "2019-05-25",
        "les pieces reservees aux membres du conseil syndical fondent un public a part;"
        " la liste de tous les coproprietaires (4 deg.) y figure, pour l'espace en ligne"
        " d'un syndic professionnel",
        lu_le="2026-10-24",
    ),
}


def source(cle: str) -> Source:

    return SOURCES[cle]
