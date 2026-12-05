# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: .venv/bin/python -m pytest tests/

Covers the pure-numpy skinning helpers and frame-0 extraction of
core/fbx_rest_pose.py. The tree bake itself needs Blender (mathutils and the
vendored importer); it's checked headless against Test_Poser_Assets/.
"""

import importlib.util
import pathlib
from collections import namedtuple

import numpy as np
import pytest

_path = pathlib.Path(__file__).parents[1] / "poser_tools" / "core" / "fbx_rest_pose.py"
_spec = importlib.util.spec_from_file_location("fbx_rest_pose", _path)
rp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rp)

IDENTITY = np.hstack([np.eye(3), np.zeros((3, 1))])


def rot_z(deg, translation=(0.0, 0.0, 0.0)):
    a = np.radians(deg)
    m = np.array([[np.cos(a), -np.sin(a), 0.0], [np.sin(a), np.cos(a), 0.0], [0.0, 0.0, 1.0]])
    return np.hstack([m, np.array(translation, dtype=float)[:, None]])


def test_partial_weight_total_is_normalized_to_rigid_transform():
    m = rot_z(30, (1.0, 2.0, 3.0))
    blended = rp.blend_skin_matrices(1, [([0], [0.5], m)])
    np.testing.assert_allclose(blended[0], m, atol=1e-12)


def test_unweighted_vertices_are_left_alone():
    blended = rp.blend_skin_matrices(3, [([1], [1.0], rot_z(90))])
    np.testing.assert_allclose(blended[0], IDENTITY)
    np.testing.assert_allclose(blended[2], IDENTITY)


def test_negligible_weight_counts_as_unweighted():
    blended = rp.blend_skin_matrices(1, [([0], [1e-6], rot_z(90))])
    np.testing.assert_allclose(blended[0], IDENTITY)


def test_two_bone_even_blend_is_the_average():
    a, b = rot_z(0, (2.0, 0.0, 0.0)), rot_z(0, (0.0, 4.0, 0.0))
    blended = rp.blend_skin_matrices(1, [([0], [0.5], a), ([0], [0.5], b)])
    np.testing.assert_allclose(blended[0], (a + b) / 2)


def test_points_get_translation_deltas_do_not():
    m = rot_z(90, (10.0, 0.0, 0.0))[None]
    point = np.array([[1.0, 0.0, 0.0]])
    np.testing.assert_allclose(rp.apply_affine(m, point), [[10.0, 1.0, 0.0]], atol=1e-12)
    np.testing.assert_allclose(rp.apply_linear(m, point), [[0.0, 1.0, 0.0]], atol=1e-12)


def test_normals_stay_unit_length_under_eye_scale():
    m = np.hstack([np.eye(3) * 1.75, np.zeros((3, 1))])[None].repeat(2, axis=0)
    normals = np.array([[0.0, 0.0, 1.0], [0.6, 0.8, 0.0]])
    np.testing.assert_allclose(rp.apply_normal(m, normals), normals, atol=1e-12)


def test_normals_follow_a_nonuniform_scale_like_a_surface():
    # Stretching X flattens a 45-degree surface, so its normal tips toward Y.
    m = np.diag([2.0, 1.0, 1.0])
    m = np.hstack([m, np.zeros((3, 1))])[None]
    n = rp.apply_normal(m, np.array([[np.sqrt(0.5), np.sqrt(0.5), 0.0]]))
    np.testing.assert_allclose(n, [[1 / np.sqrt(5), 2 / np.sqrt(5), 0.0]], atol=1e-12)


# --- frame0_values on a hand-built tree (same shape as the vendored FBXElem) ---

Elem = namedtuple("Elem", ("id", "props", "props_type", "elems"))


def elem(id_, *props, children=()):
    return Elem(id_, list(props), b"", list(children))


def p70(*entries):
    return elem(b"Properties70", children=[elem(b"P", name, b"", b"", b"A", *values)
                                          for name, values in entries])


def tree():
    foot = elem(b"Model", 10, b"Left_Foot\x00\x01Model", b"Limb")
    mesh = elem(b"Model", 20, b"Figure\x00\x01Model", b"Mesh")
    rot_node = elem(b"AnimationCurveNode", 30, b"R", b"", children=[p70((b"d|X", [5.0]), (b"d|Y", [6.0]), (b"d|Z", [7.0]))])
    curve_x = elem(b"AnimationCurve", 31, b"", b"", children=[elem(b"KeyValueFloat", [-20.0, 0.0])])
    mesh_node = elem(b"AnimationCurveNode", 40, b"T", b"", children=[p70((b"d|X", [1.0]), (b"d|Y", [1.0]), (b"d|Z", [1.0]))])
    objects = elem(b"Objects", children=[foot, mesh, rot_node, curve_x, mesh_node])
    connections = elem(b"Connections", children=[
        elem(b"C", b"OP", 30, 10, b"Lcl Rotation"),
        elem(b"C", b"OP", 31, 30, b"d|X"),
        elem(b"C", b"OP", 40, 20, b"Lcl Translation"),
    ])
    return elem(b"", children=[objects, connections])


def test_curve_key_wins_and_missing_curves_fall_back_to_node_defaults():
    assert rp.frame0_values(tree()) == {10: {b"Lcl Rotation": [-20.0, 6.0, 7.0]}}


def test_non_limb_models_are_ignored():
    assert 20 not in rp.frame0_values(tree())
