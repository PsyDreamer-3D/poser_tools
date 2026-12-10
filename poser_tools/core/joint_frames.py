# SPDX-License-Identifier: GPL-3.0-or-later
"""Poser joint angles from Blender bone rotations. Pure numpy, no bpy.

A JCM chain reads a joint's Euler angle (`lThigh zrot`) in Poser's frame for that joint,
in the joint's own rotation order. A Blender bone's local rotation is in another frame:
the importer re-aims bones and fixes their rolls. For each joint the import records,
from the FBX:

- J, the joint's rotation frame in Blender armature axes at the imported rest:
  conv · (parent's world rotation) · PreRotation, conv being FBX Y-up to Blender Z-up;
- the Euler order (FBX RotationOrder, the order Poser's channels apply in);
- q0, Poser's rotation at the imported rest: its displayed pose when Use Poser Pose
  as Rest baked it, else identity.

With B the bone's rest matrix (`bone.matrix_local`) and C = J⁻¹·B, a pose-bone rotation
Q (local space) is Poser's rotation R = C·Q·C⁻¹·R0. As quaternions that's linear in Q's
components, r = K·q, so a driver can compute r from the bone's four quaternion channels,
and the Euler angle from r. Derivation and checks: JCM driver spike in the developer docs
(Notion, "JCM driver spike"); LaFemme's thigh and Aiko 3's collar reproduce Poser's
exported JCM values both with and without the rest-pose bake.
"""

import math

import numpy as np

# FBX RotationOrder enum -> order the rotations apply in (first letter first), the same
# convention as Blender's Euler orders.
FBX_ORDER = {0: "XYZ", 1: "XZY", 2: "YZX", 3: "YXZ", 4: "ZXY", 5: "ZYX"}
# FBX's Y-up axes in Blender's Z-up ones, as the importer's axis_up='Y' / axis_forward='-Z'.
CONV = np.array(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)))


def axis_matrix(axis: str, degrees: float) -> np.ndarray:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    i = "xyz".index(axis.lower())
    j, k = (i + 1) % 3, (i + 2) % 3
    m = np.eye(3)
    m[j, j], m[j, k], m[k, j], m[k, k] = c, -s, s, c
    return m


def euler_matrix(angles_deg, order: str) -> np.ndarray:
    """Rotation for Euler angles (x, y, z) in degrees, the first axis of `order` applied first."""
    m = np.eye(3)
    for axis in order.lower():
        m = axis_matrix(axis, angles_deg["xyz".index(axis)]) @ m
    return m


def quat_from_matrix(m) -> np.ndarray:
    """(w, x, y, z) of a rotation matrix, w >= 0."""
    m = np.asarray(m, dtype=float)
    t = np.trace(m)
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s]
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = math.sqrt(1.0 + m[i, i] - m[j, j] - m[k, k]) * 2
        q = [0.0] * 4
        q[0] = (m[k, j] - m[j, k]) / s
        q[1 + i] = 0.25 * s
        q[1 + j] = (m[j, i] + m[i, j]) / s
        q[1 + k] = (m[k, i] + m[i, k]) / s
    q = np.array(q)
    return -q if q[0] < 0 else q


def quat_mul(a, b) -> np.ndarray:
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return np.array((aw * bw - ax * bx - ay * by - az * bz,
                     aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw))


def orthonormal(m) -> np.ndarray:
    """The rotation part of a 3x3 (drops scale, such as Poser's 1.75x eyes)."""
    u, _, vt = np.linalg.svd(np.asarray(m, dtype=float))
    r = u @ vt
    if np.linalg.det(r) < 0:
        u[:, -1] *= -1
        r = u @ vt
    return r


def conversion(J, B, q0=(1.0, 0.0, 0.0, 0.0)) -> np.ndarray:
    """4x4 K with Poser's quaternion r = K·q for a bone's local quaternion q (w, x, y, z).

    r = q_C ⊗ q ⊗ q_C⁻¹ ⊗ q0, C = J⁻¹·B (rotation parts only).
    """
    C = orthonormal(J).T @ orthonormal(B)
    qc = quat_from_matrix(C)
    qc_inv = qc * np.array((1.0, -1.0, -1.0, -1.0))
    K = np.zeros((4, 4))
    for j in range(4):
        e = np.zeros(4)
        e[j] = 1.0
        K[:, j] = quat_mul(quat_mul(quat_mul(qc, e), qc_inv), q0)
    return K


def _coef(c: float) -> str:
    return f"{c:+.6f}".rstrip("0").rstrip(".")


def quat_terms(K, names="wxyz") -> list:
    """K·q as four expressions in the variables `names`."""
    out = []
    for i in range(4):
        parts = []
        for j in range(4):
            c = K[i][j]
            if abs(c) < 1e-6:
                continue
            if abs(abs(c) - 1) < 1e-6:
                parts.append(("+" if c > 0 else "-") + names[j])
            else:
                parts.append(f"{_coef(c)}*{names[j]}")
        out.append("".join(parts).lstrip("+") or "0")
    return out


def euler_angle_expr(order: str, axis: str, names="wxyz") -> str:
    """Euler angle in degrees about `axis` of the unit quaternion (`names`), for `order`.

    With M = R3·R2·R1 (first letter of `order` applied first), the middle angle is an
    asin of one element and the outer two are atan2 of two others. The quaternion is
    built from four separately driven components, so it may drift from unit length by
    rounding; the forms below don't divide by its norm and stay within asin's domain
    through clamp().
    """
    w, q = names[0], {0: names[1], 1: names[2], 2: names[3]}

    def M(i, j):
        if i == j:
            o = [c for c in range(3) if c != i]
            return f"(1-2*({q[o[0]]}*{q[o[0]]}+{q[o[1]]}*{q[o[1]]}))"
        k = 3 - i - j
        s = "+" if (i, j) in ((1, 0), (0, 2), (2, 1)) else "-"
        return f"2*({q[i]}*{q[j]}{s}{w}*{q[k]})"

    a, b, c = ("xyz".index(ch) for ch in order.lower())
    even = (a, b, c) in ((0, 1, 2), (1, 2, 0), (2, 0, 1))
    par = "" if even else "-"
    neg = "-" if even else ""
    ax = "xyz".index(axis.lower())
    if ax == b:
        return f"degrees(asin(clamp({neg}{M(c, a)},-1,1)))"
    if ax == a:
        return f"degrees(atan2({par}{M(c, b)},{M(c, c)}))"
    return f"degrees(atan2({par}{M(b, a)},{M(a, a)}))"


def frame_record(J, order: str, q0=(1.0, 0.0, 0.0, 0.0)) -> dict:
    """What the import stores per bone (JSON-ready)."""
    return {"J": [round(float(x), 9) for x in np.asarray(J).reshape(-1)], "order": order,
            "q0": [round(float(x), 9) for x in q0]}


def frame_from_record(rec):
    return np.asarray(rec["J"], dtype=float).reshape(3, 3), rec["order"], tuple(rec["q0"])
