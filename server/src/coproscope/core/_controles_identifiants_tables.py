# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass

LU_LE = "2026-12-18"


@dataclass(frozen=True)
class ReferenceDatee:

    cle: str
    titre: str
    organisme: str
    adresse: str
    version: str
    lu_le: str
    officielle: bool
    lecture: str
    reserve: str


REFERENCES_DATEES: dict[str, ReferenceDatee] = {r.cle: r for r in (
    ReferenceDatee(
        "insee.cle_luhn",
        "Identifiants économiques : SIREN, NIC et SIRET, section 8 « Contrôles de clés »",
        "INSEE", "https://xml.insee.fr/schema/siret.html", "page non datée", LU_LE, True,
        "directe, par l'outil de lecture de pages (citations courtes)",
        "Elle dit « formule (ou clé) de Luhn », « doubler les chiffres de rang impair », "
        "ajouter les chiffres d'un double supérieur à 9, et « multiple de 10 ». Elle ne dit pas "
        "dans quel sens le rang se compte. Lecture retenue : formule de Luhn usuelle, chiffre de "
        "droite non doublé. Les essais la départagent sur des numéros publiés : l'autre lecture "
        "(rang impair depuis la gauche) refuse le SIREN d'un établissement public existant."),
    ReferenceDatee(
        "insee.siren_definition",
        "Numéro Siren (définition)",
        "INSEE", "https://www.insee.fr/fr/metadonnees/definition/c2047",
        "mise à jour le 21/10/2025", LU_LE, True, "directe, par l'outil de lecture de pages",
        "Dit que le SIREN a neuf chiffres et que le neuvième est un chiffre de contrôle. "
        "Ne décrit pas le calcul."),
    ReferenceDatee(
        "insee.avis_de_situation",
        "Avis de situation au répertoire Sirene, établissements de La Poste",
        "INSEE", "https://api-avis-situation-sirene.insee.fr/identification/pdf/",
        "avis édités à la date du 18/12/2026", LU_LE, True,
        "directe : six avis ouverts et lus en texte (cinq SIRET du SIREN 356000000, plus le "
        "siège ; un SIRET d'un autre SIREN de La Poste)",
        "Ces avis montrent des SIRET qui échouent à la clé de Luhn et dont la somme des "
        "chiffres est un multiple de 5. Ils n'énoncent pas la règle."),
    ReferenceDatee(
        "stdnum.siret_la_poste",
        "python-stdnum, fr/siret.py : exception de La Poste",
        "projet libre, non officiel",
        "https://sources.debian.org/src/python-stdnum/2.1-3/stdnum/fr/siret.py",
        "2.1-3", LU_LE, False,
        "indirecte : résumé d'un moteur de recherche ; le fichier a répondu 404 en lecture directe",
        "Règle rapportée : un SIRET qui commence par 356000000 (hors siège) a une somme de "
        "chiffres multiple de 5. AUCUN texte officiel lu ne l'énonce : elle repose sur ce "
        "résumé et sur les avis de l'INSEE ci-dessus. Le code accepte la clé de Luhn OU la "
        "somme multiple de 5 pour ce SIREN, et dit laquelle a conclu."),
    ReferenceDatee(
        "dgfip.tva_composition",
        "Les numéros d'identification (numéro de TVA intracommunautaire)",
        "Direction générale des Finances publiques",
        "https://www.impots.gouv.fr/professionnel/les-numeros-didentification",
        "publié le 27/07/2016", LU_LE, True, "directe, par l'outil de lecture de pages",
        "Dit « 2 lettres (FR en France) et 11 chiffres (clé informatique de 2 chiffres + le "
        "numéro SIREN) ». Aucune formule de la clé sur cette page."),
    ReferenceDatee(
        "ue.tva_structure",
        "European Union VAT identification numbers (structure par pays)",
        "EUIPO, agence de l'Union européenne, programme COSME",
        "https://euipo.europa.eu/tunnel-web/secure/webdav/guest/document_library/Documents/"
        "COSME/VAT%20numbers%20EU.pdf",
        "fichier modifié le 29/02/2024", LU_LE, True, "directe, PDF lu en image",
        "France : « FRXX 999999999 », soit 2 caractères puis 9 chiffres. La clé n'est donc pas "
        "garantie numérique ; ce document n'est pas de l'administration fiscale."),
    ReferenceDatee(
        "tva.cle_formule",
        "Clé du numéro de TVA français : (12 + 3 × (SIREN modulo 97)) modulo 97",
        "Wikipédia (anglais), article sur les numéros d'identification à la TVA",
        "https://en.wikipedia.org/wiki/VAT_identification_number",
        "page lue le 18/12/2026", LU_LE, False, "directe, par l'outil de lecture de pages",
        "AUCUNE source officielle de la formule n'a été trouvée : la page de l'administration "
        "fiscale lue ne la donne pas. L'article l'attribue à l'INSEE sans renvoi précis. Elle "
        "retombe juste sur deux numéros publiés par des sources indépendantes (essais). Deux "
        "exemples chiffrés de sites de calcul tiers sont faux d'après ce même calcul : ils ne "
        "servent pas d'oracle."),
    ReferenceDatee(
        "swift.registre_iban_r94",
        "IBAN Registry, release 94 (avril 2023)",
        "SWIFT, autorité d'enregistrement de l'ISO 13616",
        "https://banguat.gob.gt/sites/default/files/banguat/Publica/SPagos/"
        "IBAN_Registry_apr2023_GT1.pdf",
        "release 94, avril 2023", LU_LE, True,
        "copie hébergée par la Banque du Guatemala ; swift.com refuse les lectures "
        "automatiques (HTTP 403)",
        "85 pays. La release 103 (septembre 2026) n'a été vue que dans un résultat de "
        "recherche et n'a pas été lue : un pays ajouté depuis la release 94 est absent de la "
        "table, et sa longueur est dite non vérifiable, jamais fausse. DEUX exemples de ce "
        "registre (Nicaragua, Russie) ne respectent pas leur propre clé : le recalcul donne 45 "
        "et 03 là où il est écrit 04 et 17. Signalé, non corrigé ; les essais les gardent."),
    ReferenceDatee(
        "iso.13616_7064",
        "ISO 13616-1 (structure de l'IBAN) et ISO/IEC 7064 MOD 97-10 (clé)",
        "ISO, citées par le registre SWIFT", "", "citées par le registre release 94",
        LU_LE, True, "indirecte : citées par le registre ; normes payantes, non lues",
        "Le registre dit seulement que la clé suit le schéma MOD97-10. La procédure "
        "(déplacer les quatre premiers caractères à la fin, lettres de A=10 à Z=35, reste "
        "égal à 1) n'a pas été lue dans un texte officiel de l'IBAN ; 83 des 85 exemples du "
        "registre la vérifient (les deux autres : voir la référence du registre). Le registre dit aussi : code pays de deux lettres, deux "
        "chiffres de clé, au plus trente caractères alphanumériques."),
    ReferenceDatee(
        "coproscope.arrondi",
        "Tolérance d'arrondi de HT + TVA = TTC",
        "CoproScope", "", "18/12/2026", LU_LE, False, "règle propre au produit",
        "Un montant arrondi au centime s'écarte d'au plus un demi-centime de sa valeur "
        "exacte : trois montants arrondis, 0,015 au plus, sans arrondi supplémentaire. "
        "Le tronc emploie déjà 0,02 (`_factures_admission.TOLERANCE`) et 0,05 "
        "(`extractors/invoices/base.py`) : ni l'une ni l'autre ne dérive d'un invariant lu, "
        "elles ne sont ni reprises ni corrigées ici."),
    ReferenceDatee(
        "coproscope.numero_nul",
        "Un numéro fait de zéros n'est pas un numéro attribué",
        "CoproScope", "", "18/12/2026", LU_LE, False, "règle propre au produit",
        "Une suite de zéros passe la clé de Luhn (la somme est nulle) sans être un SIREN "
        "attribué : sans cette règle, une valeur par défaut recevrait « conforme »."),
)}

RELEASE_REGISTRE_IBAN = "94, avril 2023"
LONGUEUR_IBAN_MAXIMALE = 34
LONGUEURS_IBAN: dict[str, int] = {t[:2]: int(t[2:]) for t in (
    "AD24 AE23 AL28 AT20 AZ28 BA20 BE16 BG22 BH22 BI27 BR29 BY28 CH21 CR22 CY28 CZ24 DE22 "
    "DJ27 DK18 DO28 EE20 EG29 ES24 FI18 FO18 FR27 GB22 GE22 GI23 GL18 GR27 GT28 HR21 HU28 "
    "IE22 IL23 IQ23 IS26 IT27 JO30 KW30 KZ20 LB28 LC32 LI21 LT20 LU20 LV21 LY25 MC27 MD24 "
    "ME22 MK19 MN20 MR27 MT31 MU30 NI28 NL18 NO15 PK24 PL28 PS29 PT25 QA29 RO24 RS22 RU33 "
    "SA24 SC31 SD18 SE24 SI19 SK24 SM27 SO23 ST25 SV28 TL23 TN24 TR26 UA29 VA22 VG24 XK20"
).split()}

SIREN_LA_POSTE = "356000000"

OBJETS = {
    "siren": "SIREN", "siret": "SIRET", "siren_ou_siret": "SIREN ou SIRET",
    "tva_fr": "numéro de TVA", "iban": "IBAN", "ht_tva_ttc": "total",
}

NOMS_DE_CONSTAT = {
    "forme": "la forme", "cle": "la clé", "cle_siren": "la clé du SIREN",
    "cle_siret": "la clé du SIRET", "longueur": "la longueur", "cle_tva": "la clé de TVA",
    "siren_contenu": "le SIREN contenu", "correspondance_siren": "l'accord avec le SIREN",
    "ttc": "HT + TVA = TTC", "montants": "la lecture des montants",
    "tolerance": "la tolérance d'arrondi",
}

MODELES: dict[str, tuple[str, str]] = {
    "conforme": ("conforme", "Contrôlé sans réserve : {passes}."),
    "valeur_absente": ("rien à lire", "Aucune valeur à contrôler : le champ est vide."),
    "type_inattendu": ("illisible", "La valeur transmise n'est pas un texte : rien n'est jugé."),
    "caracteres_inattendus": (
        "caractères inattendus",
        "{nombre} caractère(s) qui n'entrent pas dans un {objet} ont été lus : la lecture est "
        "à reprendre, rien n'est jugé faux."),
    "pas_un_siren": ("pas un SIREN", "Ce n'est pas un SIREN : {lus} chiffres lus, 9 attendus."),
    "pas_un_siret": ("pas un SIRET", "Ce n'est pas un SIRET : {lus} chiffres lus, 14 attendus."),
    "ni_siren_ni_siret": (
        "ni SIREN ni SIRET", "Ni un SIREN ni un SIRET : {lus} chiffres lus, 9 ou 14 attendus."),
    "numero_nul": (
        "numéro nul",
        "Que des zéros : la clé s'accorde, mais ce n'est pas un numéro attribué."),
    "cle_fausse": (
        "clé fausse",
        "{objet} : la clé de contrôle est fausse. Une faute de frappe ou de lecture donne ce "
        "résultat ; une exception que ce contrôle ne connaît pas aussi. À vérifier sur la pièce."),
    "pas_un_iban": (
        "pas un IBAN",
        "La forme d'un IBAN n'est pas là (deux lettres, deux chiffres, puis des lettres et des "
        "chiffres) : la valeur n'est pas contrôlée comme un IBAN, rien n'est jugé faux."),
    "longueur_inattendue_pour_ce_pays": (
        "longueur inattendue",
        "Longueur inattendue pour ce pays ({pays}) : {lus} caractères lus, {attendus} attendus "
        "d'après le registre (release " + RELEASE_REGISTRE_IBAN + ")."),
    "iban_trop_long": (
        "trop long", "Trop long pour un IBAN : {lus} caractères lus, {maximum} au plus."),
    "pays_hors_table": (
        "pays hors table",
        "Le pays {pays} n'est pas dans la table des longueurs lue (release "
        + RELEASE_REGISTRE_IBAN + ") : la clé est contrôlée, la longueur ne peut pas l'être."),
    "prefixe_absent": (
        "préfixe FR absent",
        "Le préfixe FR n'est pas lu : un numéro de TVA français commence par FR, rien n'est "
        "jugé faux."),
    "tva_hors_france": (
        "TVA hors France",
        "Numéro de TVA d'un autre pays ({pays}) : ce contrôle ne couvre que les numéros "
        "français, rien n'est jugé faux."),
    "tva_longueur_inattendue": (
        "longueur inattendue",
        "Un numéro de TVA français compte 13 caractères (FR, 2 de clé, 9 chiffres) : {lus} lus."),
    "tva_forme_inconnue": (
        "forme inconnue",
        "Ce n'est pas la forme d'un numéro de TVA français (FR, 2 caractères de clé, 9 chiffres) : "
        "rien n'est jugé faux."),
    "cle_non_numerique": (
        "clé non vérifiable",
        "La clé contient des lettres : le calcul public lu ne vaut que pour une clé de deux "
        "chiffres. Ni juste ni fausse."),
    "cle_tva_fausse": (
        "clé de TVA fausse",
        "La clé de ce numéro de TVA ne correspond pas à son SIREN. Une faute de frappe ou de "
        "lecture donne ce résultat. À vérifier sur la pièce."),
    "siren_contenu_faux": (
        "SIREN contenu faux", "Le SIREN contenu dans ce numéro de TVA a une clé fausse."),
    "siren_different": (
        "SIREN différent", "Le SIREN contenu dans le numéro de TVA n'est pas celui de la pièce."),
    "siren_de_comparaison_illisible": (
        "SIREN à comparer illisible",
        "Le SIREN à comparer n'est ni un SIREN ni un SIRET lisible : l'accord n'est pas jugé."),
    "montant_absent": ("montant absent", "Un montant manque ({lequel}) : la somme n'est pas jugée."),
    "montant_illisible": (
        "montant illisible", "Un montant est illisible ({lequel}) : la somme n'est pas jugée."),
    "tolerance_invalide": (
        "tolérance invalide", "La tolérance d'arrondi n'est pas un montant positif : rien n'est jugé."),
    "somme_differente_du_ttc": (
        "HT + TVA ≠ TTC",
        "HT + TVA {sens} le TTC de {ecart} € ; l'arrondi admis est de {tolerance} €."),
    "non_evalue": ("non évalué", "Non évalué : une vérification précédente n'a pas conclu."),
}
