from __future__ import annotations

SEUILS_SUIVIS = ("SEUIL_CONSULTATION_CS", "SEUIL_MISE_EN_CONCURRENCE")


def seuils_en_vigueur(lignes: list[dict[str, str]], date: str) -> list[dict[str, object]]:
    etats: list[dict[str, object]] = []
    for seuil in SEUILS_SUIVIS:
        portant = [
            ligne
            for ligne in lignes
            if seuil in (ligne.get("qualifications") or "")
            and ligne.get("resultat") == "ADOPTEE"
            and ligne.get("valide_du")
        ]
        portant.sort(key=lambda ligne: ligne.get("valide_du", ""))
        actif = [
            ligne
            for ligne in portant
            if ligne.get("valide_du", "") <= date
            and (not ligne.get("valide_au") or date <= ligne["valide_au"])
        ]
        dernier = portant[-1] if portant else None
        expire = [
            ligne for ligne in portant
            if ligne.get("valide_au") and ligne["valide_au"] < date
        ]
        reprise = bool(
            actif
            and expire
            and expire[-1].get("valide_du", "") > actif[-1].get("valide_du", "")
        )
        concurrents = [
            {
                "montant": ligne.get("montant_seuil", ""),
                "valide_du": ligne.get("valide_du", ""),
                "valide_au": ligne.get("valide_au", ""),
            }
            for ligne in actif[:-1]
        ]
        etats.append(
            {
                "seuil": seuil,
                "en_vigueur": bool(actif),
                "montant": actif[-1].get("montant_seuil", "") if actif else "",
                "valide_au": actif[-1].get("valide_au", "") if actif else "",
                "dernier_vote": dernier.get("valide_du", "") if dernier else "",
                "expire_sans_renouvellement": bool(expire) and not actif,
                "expire_le": (
                    expire[-1].get("valide_au", "") if expire and (not actif or reprise) else ""
                ),
                "reprise_seuil_anterieur": reprise,
                "seuils_concurrents": concurrents,
                "sans_terme": bool(portant) and not any(l.get("valide_au") for l in portant),
            }
        )
    return etats
