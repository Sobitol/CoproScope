from __future__ import annotations

from collections import Counter, defaultdict

CITEES = ("source", "mutation")


def appliquer_les_regles(noeuds, regles) -> dict:
    comptes = {r.numero: 0 for r in regles}
    for n in noeuds:
        for r in regles:
            if r.sorte == n.sorte and r.vise(n.champs):
                n.regles.append(r.numero)
                comptes[r.numero] += not n.attestation
        if n.regles and n.cause is None:
            n.cause = "regle"
    return comptes


class Propagation:

    def __init__(self, noeuds):
        self.noeuds = noeuds
        self.fournisseurs, self.citeurs, self.soutiens = defaultdict(list), defaultdict(list), defaultdict(list)
        for n in noeuds:
            for k in n.fournit:
                self.fournisseurs[k].append(n)
            for k in n.cite:
                self.citeurs[k].append(n)
            for p in n.soutient:
                self.soutiens[p].append(n)

    def calculer(self):
        encore = True
        while encore:
            encore = False
            for n in self.noeuds:
                if n.cause is None and (cause := self._cause(n)):
                    n.cause, encore = cause, True

    def _cause(self, n):
        sans, perdus = False, False
        for k in n.cite:
            sans = sans or not self.fournisseurs.get(k)
            perdus = perdus or (bool(self.fournisseurs.get(k)) and all(f.cause for f in self.fournisseurs[k]))
        if sans:
            return "orpheline"
        if perdus:
            return "propagation"
        if n.sorte == "personne":
            return self._sans_soutien(self.soutiens.get(n.champs["id"]))
        if n.sorte in CITEES:
            return self._sans_soutien(self.citeurs.get((n.sorte, n.champs["id"])))
        return None

    @staticmethod
    def _sans_soutien(soutiens):
        return "propagation" if soutiens and all(s.cause for s in soutiens) else None


def comptes(noeuds) -> dict:
    out = defaultdict(Counter)
    for n in noeuds:
        if not n.attestation:
            out[n.cause][n.sorte] += 1
    return out
