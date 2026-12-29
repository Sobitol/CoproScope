from __future__ import annotations

import linecache
from pathlib import Path
from typing import Any

FRAGMENT_SUFFIX = ".pyfrag"


def fragment_sources(package_dir: Path) -> list[tuple[str, str]]:
    sources: list[tuple[str, str]] = []
    for directory in sorted({p.parent for p in package_dir.rglob("*" + FRAGMENT_SUFFIX)}):
        parts = sorted(directory.glob("*" + FRAGMENT_SUFFIX))
        source = "".join(part.read_text(encoding="utf-8") for part in parts)
        sources.append((f"{directory.relative_to(package_dir)}#fragments", source))
    return sources


def exec_source_fragments(module_globals: dict[str, Any], module_file: str, fragments_dir_name: str) -> None:
    module_path = Path(module_file)
    fragments_dir = module_path.with_name(fragments_dir_name)
    parts = sorted(fragments_dir.glob("*" + FRAGMENT_SUFFIX))
    if not parts:
        raise ImportError(f"No source fragments found in {fragments_dir}")

    source = "".join(part.read_text(encoding="utf-8") for part in parts)
    virtual_filename = f"{module_path}#fragments"
    linecache.cache[virtual_filename] = (
        len(source),
        None,
        source.splitlines(keepends=True),
        virtual_filename,
    )
    exec(compile(source, virtual_filename, "exec"), module_globals, module_globals)
