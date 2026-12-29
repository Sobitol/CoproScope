class Joindre:

    def _ensemble(self, table, filtre, params, D, K):
        fins = self._fins(table, K)
        return [l for l in self._lignes_valides(table, filtre, dict(params, K=K))
                if (l["date_effet"] or l["date_piece"]) <= D
                and (str(l["ligne_id"]) not in fins or fins[str(l["ligne_id"])]["date_fin"] > D)]

    def coordonnees(self, pid, D, K):
        out = []
        for c in self._ensemble("coordonnees", "x.personne_id = :p", {"p": pid}, D, K):
            c = self._avec_identite("coordonnees", c)
            c["dit"] = self.ce_que_dit("coordonnees", c["ligne_id"], K)
            c.update({champ: d["valeur"] for champ, d in c["dit"].items()})
            c["usages"] = [self._avec_identite("usages_coordonnees", u) for u in self._ensemble(
                "usages_coordonnees", "x.coordonnee_id = :c", {"c": c["ligne_id"]}, D, K)]
            out.append(c)
        return out

    def adresse_qui_vaut(self, pid, usage, D, K):
        candidats = [dict(c, usage_retenu=u) for c in self.coordonnees(pid, D, K) for u in c["usages"]
                     if u["usage"] == usage]
        declarees = [c for c in candidats if c["usage_retenu"]["declare_par_interesse"] == "oui"]
        debut = lambda c: c["usage_retenu"]["date_effet"] or c["usage_retenu"]["date_piece"]
        derniere = max((debut(c) for c in declarees), default=None)
        retenues = list({c["ligne_id"]: c for c in declarees if debut(c) == derniere}.values())
        return {"usage": usage, "etat_K": K, "vaut": retenues[0] if len(retenues) == 1 else None,
                "a_verifier": len(retenues) != 1, "candidats": candidats}

    def preferences(self, pid, D, K):
        r = self._dernier_etat("preferences_etats", "x.personne_id = :p", {"p": pid, "D": D, "K": K})
        return r[0] if r else None

    def telephone_principal(self, pid, D, K):
        p = self.preferences(pid, D, K)
        vivantes = {c["ligne_id"]: c for c in self.coordonnees(pid, D, K)}
        return vivantes.get(p["telephone_principal"]) if p and p["telephone_principal"] else None

    def voie_postale(self, pid, D, K):
        p = self.preferences(pid, D, K)
        return bool(p and p["voie_postale"] == "oui" and p["voie_postale_effet_le"] and p["voie_postale_effet_le"] <= D)

    def contacts_urgence(self, lot, D, K):
        out = []
        for c in sorted(self._ensemble("contacts_urgence", "x.lot_id = :l", {"l": lot}, D, K), key=lambda c: (c["ordre"], c["ligne_id"])):
            c = self._avec_identite("contacts_urgence", c)
            c["personne"] = self.personne(c["personne_id"], K)
            out.append(c)
        return out

    def occupations(self, lot, D, K):
        return self._ensemble("occupations", "x.lot_id = :l", {"l": lot}, D, K)
