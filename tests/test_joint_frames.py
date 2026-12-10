# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for core/joint_frames.py: Poser joint angles from Blender bone rotations."""

import math
import random

import numpy as np
import pytest

from core import joint_frames as jf

_ENV = {"degrees": math.degrees, "asin": math.asin, "atan2": math.atan2,
        "clamp": lambda v, lo, hi: max(lo, min(hi, v))}


def _eval(expr, **values):
    return eval(expr, {"__builtins__": {}}, {**_ENV, **values})  # noqa: S307


def _random_rotation(rng):
    return jf.euler_matrix([rng.uniform(-170, 170) for _ in range(3)], "XYZ")


@pytest.mark.parametrize("order", list(jf.FBX_ORDER.values()))
def test_euler_angle_expr_recovers_the_angles(order):
    rng = random.Random(order)
    for _ in range(50):
        # Keep the middle angle off +-90 (gimbal lock), where the outer two aren't unique.
        angles = [rng.uniform(-170, 170) for _ in range(3)]
        angles["xyz".index(order[1].lower())] = rng.uniform(-80, 80)
        w, x, y, z = jf.quat_from_matrix(jf.euler_matrix(angles, order))
        got = [_eval(jf.euler_angle_expr(order, axis), w=w, x=x, y=y, z=z) for axis in "xyz"]
        assert got == pytest.approx(angles, abs=1e-6)


def test_quat_from_matrix_round_trip():
    rng = random.Random(1)
    for _ in range(100):
        m = _random_rotation(rng)
        w, x, y, z = jf.quat_from_matrix(m)
        back = np.array((
            (1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
            (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
            (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y))))
        assert back == pytest.approx(m, abs=1e-9)


@pytest.mark.parametrize("with_rest_pose", [False, True])
def test_conversion_gives_poser_rotation(with_rest_pose):
    """K·q == quaternion of C·Q·C⁻¹·R0, C = J⁻¹·B."""
    rng = random.Random(with_rest_pose)
    for _ in range(50):
        J, B, Q = (_random_rotation(rng) for _ in range(3))
        R0 = _random_rotation(rng) if with_rest_pose else np.eye(3)
        K = jf.conversion(J, B * 0.01, jf.quat_from_matrix(R0))  # scale is dropped
        C = J.T @ B
        expected = jf.quat_from_matrix(C @ Q @ C.T @ R0)
        got = K @ jf.quat_from_matrix(Q)
        got = -got if got[0] < 0 else got
        assert got == pytest.approx(expected, abs=1e-9)


def test_quat_terms_evaluate_like_the_matrix():
    rng = random.Random(7)
    K = jf.conversion(_random_rotation(rng), _random_rotation(rng),
                      jf.quat_from_matrix(_random_rotation(rng)))
    q = jf.quat_from_matrix(_random_rotation(rng))
    terms = jf.quat_terms(K)
    got = [_eval(t, w=q[0], x=q[1], y=q[2], z=q[3]) for t in terms]
    assert got == pytest.approx(K @ q, abs=1e-5)


def test_quat_terms_of_a_signed_permutation_stay_short():
    # A bone whose rest axes are the joint frame's, permuted: the common case without the bake.
    J = np.eye(3)
    B = np.array(((0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))
    terms = jf.quat_terms(jf.conversion(J, B))
    assert all(len(t) <= 24 for t in terms), terms


def test_frame_record_round_trip():
    J = jf.euler_matrix((10, 20, 30), "YZX")
    J2, order, q0 = jf.frame_from_record(jf.frame_record(J, "YZX", (1, 0, 0, 0)))
    assert J2 == pytest.approx(J) and order == "YZX" and q0 == (1, 0, 0, 0)
