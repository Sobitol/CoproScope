from contextlib import contextmanager


class Memoire:
    _memo = None

    @contextmanager
    def memoire(self):
        if self._memo is not None:
            yield self
            return
        self._memo, avant = {}, self.db.total_changes
        try:
            yield self
        finally:
            self._memo = None
        if self.db.total_changes != avant:
            raise RuntimeError("mémoire des lectures : le bloc a écrit, et ses lectures gardées ne le voyaient pas")

    def _garde(self, cle, lire):
        if self._memo is None:
            return lire()
        if cle not in self._memo:
            self._memo[cle] = lire()
        return self._memo[cle]
