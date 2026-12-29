# -*- coding: utf-8 -*-
from __future__ import annotations

if __package__ in (None, ""):
    import modele as m
    import pieces_comptes
    from formats import date_longue, euros, euros_entiers, milliers
    from gabarit import ENTETE, MENTION, fait
else:
    from . import modele as m
    from . import pieces_comptes
    from .formats import date_longue, euros, euros_entiers, milliers
    from .gabarit import ENTETE, MENTION, fait

COPRO = m.COPRO


def _vote(voix: m.Voix) -> str:
    return "Ont vote pour : %s / %s tantiemes. Ont vote contre : %s. Se sont abstenus : %s.\n" % (
        milliers(voix.pour), milliers(m.TANTIEMES), milliers(voix.contre), milliers(voix.abstention))


_ISSUES = {
    m.ADOPTEE: "En consequence, cette resolution est adoptee.\n\n",
    m.REJETEE: "En consequence, cette resolution est rejetee.\n\n",
    None: "\n",
}


def _resolution(resolution: m.Resolution) -> str:
    texte = "Resolution n°%d : %s\n" % (resolution.numero, resolution.intitule)
    if resolution.majorite is not None:
        texte += "Majorite de l'article %s.\n" % resolution.majorite
    return texte + _vote(resolution.voix) + _ISSUES[resolution.issue]


def proces_verbal(ag: m.Assemblee) -> str:
    jour = date_longue(ag.date)
    return (
        "PROCES-VERBAL DE L'ASSEMBLEE GENERALE ORDINAIRE DU " + jour.upper() + "\n" + ENTETE
        + "Le " + jour + " a %d heures, les coproprietaires de la " % ag.heure + m.COPRO
        + " ont tenu leur assemblee generale ordinaire, convoquee par le syndic.\n"
        + "Il a ete etabli une feuille de presence. Presents ou representes : %s / %s tantiemes.\n\n"
        % (milliers(ag.presents), milliers(m.TANTIEMES))
        + "".join(_resolution(r) for r in ag.resolutions) + MENTION
    )


def convocation(conv: m.Convocation) -> str:
    return (
        "CONVOCATION A L'ASSEMBLEE GENERALE ORDINAIRE\n" + ENTETE + fait(conv.date)
        + "Vous etes convoque a l'assemblee generale ordinaire qui se tiendra le %s a %d heures, %s.\n\n"
        % (date_longue(conv.assemblee.date), conv.assemblee.heure, conv.lieu)
        + "ORDRE DU JOUR\n"
        + "".join("%d- %s (article %s)\n" % (p.numero, p.libelle, p.majorite) for p in conv.points)
        + "\nPieces jointes : " + ", ".join(conv.pieces_jointes) + "." + MENTION
    )


def devis(d: m.Devis) -> str:
    return (
        "DEVIS N° " + d.numero + "\n" + d.entreprise + "\n" + m.ENTREPRISE_ADRESSE + "\n" + fait(d.date)
        + "Client : syndicat des coproprietaires de la " + m.COPRO + ", represente par " + m.SYNDIC + "\n"
        + "Objet : " + d.objet + "\n\n"
        + "".join("%s : %s euros HT\n" % (ligne.libelle, euros(ligne.ht)) for ligne in d.lignes)
        + "\nTotal HT : %s euros\nTVA %d %% : %s euros\nTotal TTC : %s euros\n\n"
        % (euros(d.total_ht), d.taux_tva, euros(d.tva), euros(d.ttc))
        + "Validite : " + d.validite + ". Bon pour accord." + MENTION
    )


def ordre_de_service(os_: m.OrdreDeService) -> str:
    return (
        "ORDRE DE SERVICE\n" + ENTETE + fait(os_.date) + "Destinataire : " + os_.destinataire + "\n\n"
        + "En execution de la resolution n°%d votee le %s, le syndic donne ordre de demarrage des travaux "
        % (os_.resolution, date_longue(os_.assemblee.date))
        + "de ravalement conformement au devis %s, pour un montant de %s euros TTC.\n"
        % (os_.devis.numero, euros_entiers(os_.montant_ttc))
        + "Demarrage des travaux : %s. Duree previsionnelle : %s." % (date_longue(os_.demarrage), os_.duree)
        + MENTION
    )


def facture(f: m.Facture) -> str:
    return (
        "FACTURE N° " + f.numero + "\n" + f.fournisseur + "\n" + fait(f.date)
        + "Client : syndicat des coproprietaires de la " + m.COPRO + "\n"
        + "Objet : " + f.objet + "\n\n"
        + "Montant HT : %s euros\nTVA %d %% : %s euros\nTotal TTC : %s euros\nNet a payer : %s euros"
        % (euros(f.ht), f.taux_tva, euros(f.tva), euros(f.ttc), euros(f.net_a_payer))
        + MENTION
    )


def contrat(c: m.Contrat) -> str:
    return (
        "CONTRAT D'ENTRETIEN D'ASCENSEUR\n" + ENTETE + fait(c.date) + "Prestataire : " + c.prestataire + "\n\n"
        + c.objet + "\n"
        + "Duree : %s. Redevance annuelle : %s euros TTC." % (c.duree, euros(c.redevance_annuelle_ttc))
        + MENTION
    )


def declaration_sinistre(s: m.Sinistre) -> str:
    return (
        "DECLARATION DE SINISTRE\n" + ENTETE + fait(s.declare_le)
        + "Nature : %s constate le %s dans %s, %s.\n" % (s.nature, date_longue(s.constate_le), s.lieu, s.origine)
        + "Declaration de sinistre adressee a %s le %s.\n" % (s.destinataire, date_longue(s.declare_le))
        + "Mesure conservatoire : bache posee le %s. Expertise a programmer." % date_longue(s.bache_le)
        + MENTION
    )


def courrier(c: m.Courrier) -> str:
    return (
        "LETTRE DU CONSEIL SYNDICAL AU SYNDIC\n" + c.expediteur + "\n" + fait(c.date)
        + "Destinataire : " + c.destinataire + "\n\n"
        + "Objet : " + c.objet + "\n\n"
        + c.introduction + "\n"
        + "".join("- %s%s\n" % (demande, " ;" if rang < len(c.demandes) - 1 else ".")
                  for rang, demande in enumerate(c.demandes))
        + c.conclusion + MENTION
    )


def attestation(a: m.Attestation) -> str:
    return (
        "ATTESTATION D'ASSURANCE\n" + ENTETE + fait(a.date)
        + "L'assureur " + a.assureur + " atteste que le syndicat des coproprietaires de la " + m.COPRO
        + " est titulaire d'un contrat d'assurance %s du %s au %s." % (a.contrat, date_longue(a.debut),
                                                                       date_longue(a.fin))
        + MENTION
    )


RENDUS = {
    m.Assemblee: proces_verbal,
    m.Convocation: convocation,
    m.Devis: devis,
    m.OrdreDeService: ordre_de_service,
    m.Facture: facture,
    m.Contrat: contrat,
    m.Sinistre: declaration_sinistre,
    m.Courrier: courrier,
    m.AnnexesComptables2024: pieces_comptes.annexes_comptables_2024,
    m.AnnexesExercice: pieces_comptes.annexes_exercice,
    m.Attestation: attestation,
}


def texte(piece: m.Piece) -> str:
    try:
        rendu = RENDUS[type(piece.contenu)]
    except KeyError:
        raise TypeError("aucun rendu pour %s (%s)" % (type(piece.contenu).__name__, piece.nom_fichier)) from None
    return rendu(piece.contenu)


def textes(pool: m.Pool) -> list[tuple[str, str]]:
    return [(piece.nom_fichier, texte(piece)) for piece in pool.pieces]


PIECES: list[tuple[str, str]] = textes(m.POOL)
