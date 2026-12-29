from __future__ import annotations

from pathlib import Path as _Path

_PART_DIR = _Path(__file__).with_name('_cli_parts')
_PART_FILES = (
    '01_imports_and_parser.py',
    '01a_parser_documents.py',
    '01b_parser_interface_registres.py',
    '01c_parser_coffre_drive.py',
    '01d_parser_instance_analyses.py',
    '02_dispatch.py',
)

for _part_file in _PART_FILES:
    _part_path = _PART_DIR / _part_file
    exec(compile(_part_path.read_text(encoding="utf-8"), str(_part_path), "exec"), globals())

del _Path, _PART_DIR, _PART_FILES, _part_file, _part_path
