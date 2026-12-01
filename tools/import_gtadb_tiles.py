#!/usr/bin/env python3
"""Importa os tiles "day" do gtadb.org (CC BY 4.0) para o layout XYZ padrão.

gtadb: <src>/{z}/{z},{y},{x}.jpg, com 2^(z+2) tiles por lado cobrindo 32768 m
centrados em (0, 0). XYZ: <dst>/{z+2}/{x}/{y}.jpg.

Uso: import_gtadb_tiles.py <src: gtadb.org/maps/tiles/6/day> <dst: tiles/day>
"""

import re
import shutil
import sys
from pathlib import Path

ZOOM_OFFSET = 2
NAME = re.compile(r"^(\d+),(\d+),(\d+)\.jpg$")


def main(src: Path, dst: Path) -> None:
    if not src.is_dir():
        sys.exit(f"origem inexistente: {src}")

    copied = 0
    for tile in sorted(src.glob("*/*.jpg")):
        m = NAME.match(tile.name)
        if not m or m.group(1) != tile.parent.name:
            sys.exit(f"nome fora do padrão gtadb: {tile}")
        z, y, x = (int(g) for g in m.groups())
        target = dst / str(z + ZOOM_OFFSET) / str(x) / f"{y}.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(tile, target)
        copied += 1

    print(f"{copied} tiles copiados para {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
