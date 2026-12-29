from __future__ import annotations

from pathlib import Path as _Path

_PART_DIR = _Path(__file__).with_name('_docuscope_parts')
_PART_FILES = (
    '00_source_encoding.py',
    '01_inventory_and_extraction.py',
    '01a_lecteurs_de_formats.py',
    '01b_champs_de_regle.py',
    '02_classification.py',
    '02b_empreintes_concurrentes.py',
    '03_title_signature.py',
    '02c_modificatif.py',
    '04b_completude_rendu.py',
    '04_completeness_and_kpis.py',
)

for _part_file in _PART_FILES:
    _part_path = _PART_DIR / _part_file
    exec(compile(_part_path.read_text(encoding="utf-8"), str(_part_path), "exec"), globals())

del _Path, _PART_DIR, _PART_FILES, _part_file, _part_path
