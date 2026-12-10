# SPDX-License-Identifier: GPL-3.0-or-later
"""Millennium 4 head dials that move the eyes and jaw. Pure Python, no bpy.

DAZ's full-head morphs (FHM…) change the face's shape and, through ERC links in the CR2, also
scale and move the eyes and move the jaws (FHMH4HiroBase: eyes 1.75×). An FBX keeps the shape as a
shape key and drops the links, so a dial turned in Blender reshapes the face but leaves the eyes
and jaw where the export put them. core/m4_dial_drivers.py rebuilds the links as pose-bone drivers
from what this module collects. The developer docs (CLAUDE.md links them), "Millennium 4
Drivers & Joint Correctives", "Eye/jaw spike result", have the measurements behind the scope.

Scope is what the spike checked against Poser's own export: FHM ``deltaAdd`` links into the eyes'
scale and translation and the jaws' translation. Everything else that links a head dial into a
transform (Aiko 4 / Victoria 4 turn the jaws' xrot, a jaw's scale) is listed in ``skipped``, not
driven. PHM expression dials also move the eyes, but with them an eye driver needs ~20 terms and
Blender cuts a driver expression at 255 characters (checked on 5.3), so they're left out too.
"""

from collections import defaultdict
from dataclasses import dataclass, field

# Poser's native unit in metres, the same factor fbx_rest_pose uses (262.128 cm).
POSER_UNIT_M = 2.62128

# Blender keeps at most this many characters of a driver expression and drops the rest silently.
MAX_EXPRESSION = 255

_TRANSLATE_AXES = {"xtran": 0, "ytran": 1, "ztran": 2}
_DRIVEN = {
    "lEye": ("scale", "xtran", "ytran", "ztran"),
    "rEye": ("scale", "xtran", "ytran", "ztran"),
    "upperJaw": ("xtran", "ytran", "ztran"),
    "lowerJaw": ("xtran", "ytran", "ztran"),
}
_TRANSFORM_CHANNELS = {"scale", "xscale", "yscale", "zscale", "xtran", "ytran", "ztran",
                       "xrot", "yrot", "zrot"}


@dataclass
class DialTransforms:
    """Head-dial links into body-part transforms, keyed by actor and then dial internal name.

    scale      {actor: {dial: delta}}: Poser adds ``delta × dial`` to the actor's scale, which
               starts at 1, and scales about the actor's origin.
    translate  {actor: {dial: [dx, dy, dz]}}: Poser units, Poser axes, in the parent's frame.
    skipped    {"actor.channel (op)": count}: links into transforms that aren't driven.
    """
    scale: dict = field(default_factory=dict)
    translate: dict = field(default_factory=dict)
    skipped: dict = field(default_factory=dict)


def collect_dial_transforms(figure):
    """DialTransforms from a parsed CR2 (core/cr2/cr2_parser.Figure, with its readScript chain).

    Channel names are matched case-insensitively: Aiko 4 and Victoria 4 call the eye's scale
    channel ``Scale``, Hiro 4 ``scale``.
    """
    out = DialTransforms()
    skipped = defaultdict(int)
    for actor in figure.actors:
        name = actor.name.split(":")[0]
        for ch in actor.channels:
            channel = ch.internal_name.lower()
            if channel not in _TRANSFORM_CHANNELS:
                continue
            for op in ch.value_operations:
                if not op.target_channel.startswith("FHM"):
                    continue
                if op.op_type != "deltaAdd" or channel not in _DRIVEN.get(name, ()):
                    skipped[f"{name}.{ch.internal_name} ({op.op_type})"] += 1
                    continue
                dial = op.target_channel
                if channel == "scale":
                    per_dial = out.scale.setdefault(name, {})
                    per_dial[dial] = per_dial.get(dial, 0.0) + op.delta
                else:
                    vec = out.translate.setdefault(name, {}).setdefault(dial, [0.0, 0.0, 0.0])
                    vec[_TRANSLATE_AXES[channel]] += op.delta
    out.skipped = dict(skipped)
    return out


def poser_to_blender_m(vec):
    """A Poser translation (Poser units, x right / y up / z forward) as Blender metres."""
    return (vec[0] * POSER_UNIT_M, -vec[2] * POSER_UNIT_M, vec[1] * POSER_UNIT_M)


def _term(coefficient, var, first):
    sign = "-" if coefficient < 0 else ("" if first else "+")
    return f"{sign}{abs(coefficient):.6g}*{var}"


def scale_expression(deltas, refs):
    """Driver expression for a scale relative to the rest pose, variables v0, v1, ….

    *deltas* and *refs* are per variable: the link's delta and the dial's value in the rest pose
    (its export value when Poser's pose was baked into the rest, else 0). The rest already
    holds ``1 + Σ delta·ref``, so the driver scales by the ratio to that.
    """
    rest = 1.0 + sum(d * r for d, r in zip(deltas, refs))
    terms = "".join(_term(d, f"v{i}", False) for i, d in enumerate(deltas))
    return f"(1{terms})/{rest:.6g}"


def linear_expression(coefficients, refs):
    """Driver expression ``Σ c·(v − ref)`` for a location, variables v0, v1, …; "" if all c are 0."""
    used = [(i, c) for i, c in enumerate(coefficients) if c != 0.0]
    if not used:
        return ""
    expr = "".join(_term(c, f"v{i}", n == 0) for n, (i, c) in enumerate(used))
    offset = sum(c * refs[i] for i, c in used)
    if offset:
        expr += f"{'+' if offset < 0 else '-'}{abs(offset):.6g}"
    return expr
