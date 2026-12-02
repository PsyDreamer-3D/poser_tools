# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-numpy helpers for UDIM conversion.

No bpy import here on purpose: everything in this module is unit-testable
outside Blender (see tests/test_udim_math.py).
"""

import re

import numpy as np

UDIM_BASE = 1001
UDIM_ROW = 10          # tiles per row in the UDIM convention
UDIM_MAX = 2000        # Blender's upper tile limit
BOUNDS_EPS = 1e-4      # tolerance for UVs sitting exactly on the 0/1 edges


def tile_offset(tile: int) -> tuple[float, float]:
    """Return the (u, v) shift that moves 0–1 space onto *tile*."""
    if not UDIM_BASE <= tile <= UDIM_MAX:
        raise ValueError(f"UDIM tile {tile} outside {UDIM_BASE}–{UDIM_MAX}")
    i = tile - UDIM_BASE
    return float(i % UDIM_ROW), float(i // UDIM_ROW)


def per_loop_slots(poly_material_index: np.ndarray,
                   poly_loop_start: np.ndarray,
                   poly_loop_total: np.ndarray) -> np.ndarray:
    """Expand per-polygon material indices to one entry per loop (face corner).

    Sorted by loop_start so the result lines up with the mesh's loop order
    even if polygon order and loop order ever disagree.
    """
    order = np.argsort(poly_loop_start, kind="stable")
    return np.repeat(poly_material_index[order], poly_loop_total[order])


def build_offset_table(slot_tiles: dict[int, int], n_slots: int) -> np.ndarray:
    """(n_slots, 2) float32 table of UV shifts; unmapped slots get (0, 0)."""
    table = np.zeros((max(n_slots, 1), 2), dtype=np.float32)
    for slot, tile in slot_tiles.items():
        if 0 <= slot < len(table):
            table[slot] = tile_offset(tile)
    return table


def clamp_slots(loop_slots: np.ndarray, n_slots: int) -> np.ndarray:
    """Blender renders an out-of-range material_index with the last slot; mirror that."""
    return np.clip(loop_slots, 0, max(n_slots, 1) - 1)


def apply_offsets(uv: np.ndarray, loop_slots: np.ndarray, table: np.ndarray) -> np.ndarray:
    """Return a new (n_loops, 2) UV array shifted per loop by its slot's tile."""
    return uv + table[clamp_slots(loop_slots, len(table))]


def out_of_bounds_slots(uv: np.ndarray, loop_slots: np.ndarray, slots,
                        eps: float = BOUNDS_EPS) -> dict[int, tuple[float, float, float, float]]:
    """Slots whose source UVs leave 0–1 (they'd spill into a neighboring tile).

    Returns {slot: (u_min, v_min, u_max, v_max)} for offending slots only.
    """
    bad = {}
    for slot in slots:
        mask = loop_slots == slot
        if not mask.any():
            continue
        sub = uv[mask]
        lo = sub.min(axis=0)
        hi = sub.max(axis=0)
        if (lo < -eps).any() or (hi > 1.0 + eps).any():
            bad[slot] = (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
    return bad


def existing_tile_layout(uv: np.ndarray, loop_slots: np.ndarray, groups,
                         eps: float = BOUNDS_EPS) -> list[int | None] | None:
    """The UDIM tile each group already occupies, if the UVs are already laid out that way.

    *groups* is a list of slot lists (one per texture group). Returns one tile
    per group (None for a group with no faces), or None unless every group
    sits wholly inside one whole tile, no two groups share a tile, and at
    least one group is off 1001. Some figures (LaFemme) ship this way: the
    UVs are already UDIM and only the textures aren't, so shifting the
    groups again would scramble them. Plain overflow (islands spilling past
    a tile edge) returns None.
    """
    tiles = []
    for slots in groups:
        mask = np.isin(loop_slots, list(slots))
        if not mask.any():
            tiles.append(None)
            continue
        sub = uv[mask]
        lo = sub.min(axis=0)
        hi = sub.max(axis=0)
        cell = np.floor(lo + eps)
        if (cell < 0).any() or cell[0] >= UDIM_ROW or (hi > cell + 1.0 + eps).any():
            return None
        tile = UDIM_BASE + int(cell[0]) + UDIM_ROW * int(cell[1])
        if tile > UDIM_MAX:
            return None
        tiles.append(tile)
    used = [t for t in tiles if t is not None]
    if len(used) != len(set(used)) or all(t == UDIM_BASE for t in used):
        return None
    return tiles


# Name tokens that mark the head's skin material: Aiko 3 / V3 "SkinHead",
# V4 / M4 "Face". Whole tokens only, so "EyeSurface" or "Headband" don't match.
_HEAD_TOKENS = {"head", "face"}


def is_head_material(name: str) -> bool:
    """True if *name* reads as the head's skin material ('Figure_SkinHead', 'V4_Face')."""
    tokens = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)
    return any(t.lower() in _HEAD_TOKENS for t in tokens)


def sanitize(name: str) -> str:
    """Filesystem- and channel-safe snake_case."""
    return re.sub(r"[^0-9a-z]+", "_", name.lower()).strip("_") or "unnamed"


def udim_filename(prefix: str, channel: str, tile, ext: str) -> str:
    """'aiko3_base_color.1001.jpg'; pass tile='<UDIM>' for Blender's token form."""
    return f"{prefix}_{channel}.{tile}{ext}"
