"""
CRUD managers for `MATLDATA.LIB` and `QUDATA.LIB` matching AC3 v1.2 format rules.

Verified directly against `C:\\AC3\\MATLDATA.LIB` (173 steels + BLANK header) and
`C:\\AC3\\QUDATA.LIB` (9 quenchants, 7-char right-padded names, `1e-4` scaling rule).
"""
from __future__ import annotations

from pathlib import Path

from .data_loader import Quenchant, SteelComposition, load_matldata, load_qudata
from .exceptions import AC3FileFormatError

MAX_STEELS = 500
MAX_QUENCHANTS = 50
HEADER_PAD = " " * 53


class MaterialLibrary:
    """CRUD manager for `MATLDATA.LIB`."""

    def __init__(self, steels: dict[str, SteelComposition] | None = None) -> None:
        self._steels: dict[str, SteelComposition] = dict(steels) if steels else {}

    @classmethod
    def load(cls, path: Path | None = None) -> MaterialLibrary:
        return cls(load_matldata(path))

    def save(self, path: Path) -> Path:
        dest = Path(path)
        count = len(self._steels)
        lines = [f'{count:3d},"{HEADER_PAD}"']
        for name, s in self._steels.items():
            padded = f"{name[:7]:>7s}"
            vals = ",".join(f"{v:.2f}" for v in (
                s.C, s.Mn, s.Ni, s.Cr, s.Mo, s.Si, s.V, s.Cu, s.Al_W, s.P
            ))
            lines.append(f'"{padded}",{vals}')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))
        return dest

    def names(self) -> list[str]:
        return list(self._steels.keys())

    def get(self, name: str) -> SteelComposition:
        key = name.strip()
        if key not in self._steels:
            raise KeyError(f"Steel not found: {key!r}")
        return self._steels[key]

    def search(self, query: str) -> list[SteelComposition]:
        q = query.strip().upper()
        return [s for n, s in self._steels.items() if q in n.upper()]

    def add(self, comp: SteelComposition) -> None:
        key = comp.name.strip()
        if not key:
            raise AC3FileFormatError("Steel name cannot be empty")
        if key in self._steels:
            raise ValueError(f"Steel already exists: {key!r}")
        if len(self._steels) >= MAX_STEELS:
            raise AC3FileFormatError(f"MATLDATA.LIB capacity limit ({MAX_STEELS}) reached")
        self._steels[key] = comp

    def update(self, comp: SteelComposition) -> None:
        key = comp.name.strip()
        if key not in self._steels:
            raise KeyError(f"Steel not found: {key!r}")
        self._steels[key] = comp

    def delete(self, name: str) -> None:
        key = name.strip()
        if key not in self._steels:
            raise KeyError(f"Steel not found: {key!r}")
        del self._steels[key]

    def __len__(self) -> int:
        return len(self._steels)


class QuenchantLibrary:
    """CRUD manager for `QUDATA.LIB`."""

    def __init__(self, quenchants: dict[str, Quenchant] | None = None) -> None:
        self._quenchants: dict[str, Quenchant] = dict(quenchants) if quenchants else {}

    @classmethod
    def load(cls, path: Path | None = None) -> QuenchantLibrary:
        return cls(load_qudata(path))

    def save(self, path: Path) -> Path:
        dest = Path(path)
        count = len(self._quenchants) + 1
        lines = [f'{count:3d},"{HEADER_PAD}"']
        for name, q in self._quenchants.items():
            if len(q.h_values) != 10:
                raise AC3FileFormatError(f"Quenchant {name!r} must have exactly 10 h(T) values")
            padded = f"{name[:7]:>7s}"
            vals = ",".join(f"{v:.4f}" for v in q.h_values)
            lines.append(f'"{padded}",{vals}')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))
        return dest

    def names(self) -> list[str]:
        return list(self._quenchants.keys())

    def get(self, name: str) -> Quenchant:
        key = name.strip()
        if key not in self._quenchants:
            raise KeyError(f"Quenchant not found: {key!r}")
        return self._quenchants[key]

    def search(self, query: str) -> list[Quenchant]:
        q = query.strip().upper()
        return [qu for n, qu in self._quenchants.items() if q in n.upper()]

    def add(self, quenchant: Quenchant) -> None:
        key = quenchant.name.strip()
        if not key:
            raise AC3FileFormatError("Quenchant name cannot be empty")
        if len(quenchant.h_values) != 10:
            raise AC3FileFormatError("Quenchant must have exactly 10 h(T) values")
        if key in self._quenchants:
            raise ValueError(f"Quenchant already exists: {key!r}")
        if len(self._quenchants) >= MAX_QUENCHANTS:
            raise AC3FileFormatError(f"QUDATA.LIB capacity limit ({MAX_QUENCHANTS}) reached")
        self._quenchants[key] = quenchant

    def update(self, quenchant: Quenchant) -> None:
        key = quenchant.name.strip()
        if key not in self._quenchants:
            raise KeyError(f"Quenchant not found: {key!r}")
        if len(quenchant.h_values) != 10:
            raise AC3FileFormatError("Quenchant must have exactly 10 h(T) values")
        self._quenchants[key] = quenchant

    def delete(self, name: str) -> None:
        key = name.strip()
        if key not in self._quenchants:
            raise KeyError(f"Quenchant not found: {key!r}")
        del self._quenchants[key]

    def __len__(self) -> int:
        return len(self._quenchants)
