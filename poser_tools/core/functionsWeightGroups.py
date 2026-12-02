# SPDX-License-Identifier: GPL-3.0-or-later

import re

from .naming import add_prefix, to_blender_side_name


def strip_trailing_digits(text):
    matched = re.search(r'\.[0-9]{3}', text)

    if matched is None:
        return text

    return re.sub(r'\.[0-9]{3}', '', text)


def rename_vertex_groups(mesh) -> int:
    """Give every Poser-sided vertex group Blender's .L/.R suffix. Returns how many changed.

    Uses the same conversion as the bones (core/naming.py), so a group still
    matches its bone afterwards. A duplicate suffix (.001, left by conforming
    figures) is dropped first so the group matches the main figure's bone.
    """
    renamed = 0
    for vg in mesh.vertex_groups:
        new = to_blender_side_name(strip_trailing_digits(vg.name))
        if new != vg.name:
            vg.name = new
            renamed += 1
    return renamed


def prefix_vertex_groups(mesh, prefix: str) -> int:
    """Add *prefix* to every vertex group name not already carrying it. Returns how many changed.

    Root groups are skipped to match prefix_bones(), so a prefixed group still
    matches its prefixed bone.
    """
    prefixed = 0
    for vg in mesh.vertex_groups:
        if "root" in vg.name.lower():
            continue
        new = add_prefix(vg.name, prefix)
        if new != vg.name:
            vg.name = new
            prefixed += 1
    return prefixed
