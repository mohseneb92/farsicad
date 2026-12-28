# Common engineering material presets for mass estimation.
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class Material:
    key: str
    name: str
    density_kg_m3: float
    category: str


_PRESETS = {
    "steel": Material("steel", "فولاد کربنی", 7850.0, "فلزات"),
    "stainless_steel": Material("stainless_steel", "فولاد زنگ‌نزن", 8000.0, "فلزات"),
    "aluminum": Material("aluminum", "آلومینیوم", 2700.0, "فلزات"),
    "copper": Material("copper", "مس", 8960.0, "فلزات"),
    "brass": Material("brass", "برنج", 8500.0, "فلزات"),
    "titanium": Material("titanium", "تیتانیوم", 4500.0, "فلزات"),
    "cast_iron": Material("cast_iron", "چدن", 7200.0, "فلزات"),
    "abs": Material("abs", "پلاستیک ABS", 1040.0, "پلیمرها"),
    "pla": Material("pla", "پلاستیک PLA", 1240.0, "پلیمرها"),
}
MATERIALS = MappingProxyType(_PRESETS)


def list_materials() -> tuple[Material, ...]:
    return tuple(MATERIALS.values())


def get_material(key: str) -> Material:
    if not isinstance(key, str):
        raise ValueError("شناسه ماده باید متن باشد.")
    try:
        return MATERIALS[key.strip().lower()]
    except KeyError as exc:
        raise ValueError(f"ماده تعریف نشده است: {key}") from exc
