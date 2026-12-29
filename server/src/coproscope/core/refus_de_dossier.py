from __future__ import annotations

from .refus_d_ouverture import RefusDOuverture


class DossierHorsDuPoste(SystemExit, RefusDOuverture):
    PHRASE = ("Cette copropriété est dans un dossier qui n'est pas seulement sur cet ordinateur : OneDrive, Google Drive,"
              " un disque réseau ou une clé. CoproScope ne l'ouvre pas là, pour protéger ses pièces. Déplacez son dossier"
              " ailleurs sur cet ordinateur, puis relancez CoproScope.")
