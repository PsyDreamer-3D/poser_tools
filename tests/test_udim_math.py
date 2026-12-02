# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: python -m pytest tests/  (or python tests/test_udim_math.py)"""

import importlib.util
import pathlib

import numpy as np

_path = pathlib.Path(__file__).parents[1] / "poser_tools" / "core" / "udim_math.py"
_spec = importlib.util.spec_from_file_location("udim_math", _path)
um = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(um)


def test_tile_offset():
    assert um.tile_offset(1001) == (0.0, 0.0)
    assert um.tile_offset(1002) == (1.0, 0.0)
    assert um.tile_offset(1010) == (9.0, 0.0)
    assert um.tile_offset(1011) == (0.0, 1.0)
    assert um.tile_offset(1023) == (2.0, 2.0)
    for bad in (1000, 2001):
        try:
            um.tile_offset(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_per_loop_slots_handles_unsorted_polys():
    # poly 0 is a tri at loops 4–6, poly 1 a quad at loops 0–3
    mat = np.array([5, 2]); start = np.array([4, 0]); total = np.array([3, 4])
    assert um.per_loop_slots(mat, start, total).tolist() == [2, 2, 2, 2, 5, 5, 5]


def test_apply_offsets_and_unmapped_slot():
    uv = np.array([[0.1, 0.2], [0.5, 0.5], [0.9, 0.9]], dtype=np.float32)
    slots = np.array([0, 1, 2])
    table = um.build_offset_table({0: 1001, 1: 1003}, 3)   # slot 2 unmapped
    out = um.apply_offsets(uv, slots, table)
    np.testing.assert_allclose(out, [[0.1, 0.2], [2.5, 0.5], [0.9, 0.9]], rtol=1e-6)
    np.testing.assert_allclose(uv[0], [0.1, 0.2])            # input untouched


def test_material_index_past_last_slot_clamps():
    uv = np.zeros((2, 2), dtype=np.float32)
    table = um.build_offset_table({1: 1002}, 2)
    out = um.apply_offsets(uv, np.array([1, 7]), table)
    np.testing.assert_allclose(out[:, 0], [1.0, 1.0])


def test_out_of_bounds():
    uv = np.array([[0, 0], [1, 1], [1.00005, 0.5], [-0.2, 0.3], [0.5, 1.4]], dtype=np.float32)
    slots = np.array([0, 0, 0, 1, 2])
    bad = um.out_of_bounds_slots(uv, slots, [0, 1, 2, 3])
    assert set(bad) == {1, 2}                                # slot 0 within epsilon
    assert bad[2][3] > 1.39


def _quad(u0, v0, u1, v1):
    return [[u0, v0], [u1, v0], [u1, v1], [u0, v1]]


def test_existing_tile_layout_lafemme_style():
    # head in 0–1, torso slots 1+2 in 1–2, eyes in 3–4 (LaFemme's real layout, simplified)
    uv = np.array(_quad(0.1, 0.1, 0.9, 0.9) + _quad(1.02, 0.4, 1.12, 0.66)
                  + _quad(1.0, 0.0, 2.0, 1.0) + _quad(3.0, 0.0, 3.99, 0.99), dtype=np.float32)
    slots = np.repeat([0, 1, 2, 3], 4)
    assert um.existing_tile_layout(uv, slots, [[0], [1, 2], [3]]) == [1001, 1002, 1004]


def test_existing_tile_layout_second_row_and_empty_group():
    uv = np.array(_quad(0.0, 0.0, 1.0, 1.0) + _quad(0.2, 1.2, 0.8, 1.8), dtype=np.float32)
    slots = np.repeat([0, 1], 4)
    assert um.existing_tile_layout(uv, slots, [[0], [1], [5]]) == [1001, 1011, None]


def test_existing_tile_layout_rejects_overflow_and_sharing():
    slots = np.repeat([0, 1], 4)
    # V3-style overflow: an island spills a little past u=1
    spill = np.array(_quad(0.1, 0.1, 0.9, 0.9) + _quad(0.5, 0.2, 1.05, 0.6), dtype=np.float32)
    assert um.existing_tile_layout(spill, slots, [[0], [1]]) is None
    # two groups on the same tile
    shared = np.array(_quad(1.1, 0.1, 1.4, 0.4) + _quad(1.5, 0.5, 1.9, 0.9), dtype=np.float32)
    assert um.existing_tile_layout(shared, slots, [[0], [1]]) is None
    # negative UVs
    neg = np.array(_quad(-0.5, 0.1, -0.1, 0.4) + _quad(1.5, 0.5, 1.9, 0.9), dtype=np.float32)
    assert um.existing_tile_layout(neg, slots, [[0], [1]]) is None
    # everything on 1001 isn't a UDIM layout, it's the overlapping case
    flat = np.array(_quad(0.1, 0.1, 0.4, 0.4) + _quad(0.5, 0.5, 0.9, 0.9), dtype=np.float32)
    assert um.existing_tile_layout(flat, slots, [[0], [1]]) is None


def test_is_head_material():
    for name in ("Figure_SkinHead", "LaFemme_Pro_SkinHead", "V4_Face", "1_SkinFace", "HEAD"):
        assert um.is_head_material(name), name
    for name in ("LaFemme_Pro_EyeSurface", "Figure_SkinScalp", "Headband", "Figure_SkinTorso", "skinhead"):
        assert not um.is_head_material(name), name


def test_names():
    assert um.sanitize("Specular IOR Level") == "specular_ior_level"
    assert um.sanitize("Aiko 3 (V3)") == "aiko_3_v3"
    assert um.udim_filename("aiko3", "base_color", "<UDIM>", ".jpg") == "aiko3_base_color.<UDIM>.jpg"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
