# SPDX-License-Identifier: GPL-3.0-or-later
"""Pose-bone drivers that let head dials move the eyes and jaw (Millennium 4, and Mil3 eyes).

core/dial_transforms.py collects the links from the CR2; this module turns them into drivers on
the figure's armature, reading the head-dial shape keys, and gives the driven parts rigid weights.
Measured on Hiro 4 against Poser's own export (developer docs, "Millennium 4 Drivers & Joint
Correctives", "Eye/jaw spike result"; CLAUDE.md links them): eyes, jaws and tongue within
0.02 mm with `FHMH4Realistic` dialed in place of Hiro4. Millennium 3 eyes (Aiko 3, Hiro 3) use
the same drivers; the module keeps its m4 name, which other code imports.

Drivers are relative to the rest pose. With Use Poser Pose as Rest, the rest already holds the
eyes and jaw at the export's dial values, so a driver applies only the change from those values;
without it, the rest is Poser's zero pose and a driver applies the dials' full effect.
"""

import bpy
from mathutils import Vector

from .dial_transforms import (
    MAX_EXPRESSION,
    collect_dial_transforms,
    head_dial_key_names,
    linear_expression,
    poser_to_blender_m,
    scale_expression,
)
from .fbx_rest_pose import read_obj_groups
from .naming import actor_bone_candidates

# On the mesh data, written by the import: whether Poser's pose was baked into the rest, and the
# posed OBJ the rest shape came from. The re-run button reads both, since by then the import's
# own state is gone.
REST_BAKED_PROP = "poser_rest_from_poser_pose"
POSED_OBJ_PROP = "poser_posed_obj_path"
# {shape key: value} the rest pose was baked at, saved by the first build. A later build (the
# re-run button) can't read them off the keys, which the user may have turned since.
REST_DIALS_PROP = "poser_rest_dial_values"


def _armature(obj):
    for mod in obj.modifiers:
        if mod.type == 'ARMATURE' and mod.object is not None and mod.object.type == 'ARMATURE':
            return mod.object
    return None


def _add_driver(arm, key, data_path, index, expression, key_names):
    driver = arm.driver_add(data_path, index).driver
    driver.type = 'SCRIPTED'
    for i, name in enumerate(key_names):
        var = driver.variables.new()
        var.name = f"v{i}"
        var.type = 'SINGLE_PROP'
        target = var.targets[0]
        target.id_type = 'KEY'
        target.id = key
        target.data_path = f'key_blocks["{bpy.utils.escape_identifier(name)}"].value'
    driver.expression = expression


def add_dial_drivers(obj, links, key_name):
    """Drive the eyes' and jaws' pose bones from obj's head-dial shape keys.

    *links* is a DialTransforms (core/dial_transforms.py); *key_name* maps a dial's internal
    name to its shape key: ``Millennium4Names.key_name`` on Millennium 4, a lookup in
    ``head_dial_key_names()`` on Millennium 3. Run after consolidation, when the keys have their
    final names. Replaces drivers it made before on the same bones, so a re-run doesn't stack
    them. Returns ``{"bones": [...], "drivers": n, "reweighted": n, "log": [...]}``.
    """
    out = {"bones": [], "drivers": 0, "reweighted": 0, "log": []}
    log = out["log"]
    actors = sorted(set(links.scale) | set(links.translate))
    for name, count in sorted(links.skipped.items()):
        log.append(f"  head-dial link not driven: {name} ×{count}")
    if not actors or obj.data.shape_keys is None:
        return out
    arm = _armature(obj)
    if arm is None:
        log.append(f"Eye/jaw drivers: {obj.name} has no Armature modifier, so none were added")
        return out

    key = obj.data.shape_keys
    blocks = key.key_blocks
    # Conforming clothing and hair are consolidated too, and are bound to the figure's armature.
    # Millennium 4 clothing carries FBM/PBM body-morph names, so it gets the M4 pass, but it has
    # no head-dial keys: rebuilding from it would remove the figure's drivers and add none.
    dials = {d for links_by_actor in (links.scale, links.translate)
             for per_actor in links_by_actor.values() for d in per_actor}
    if not any(key_name(d) in blocks for d in dials):
        log.append(f"Eye/jaw drivers: {obj.name} has none of the head-dial shape keys; "
                   "the armature's drivers are left as they are")
        return out
    rest_baked = obj.data.get(REST_BAKED_PROP)
    if rest_baked is None:
        # Meshes imported before this property existed; Use Poser Pose as Rest is the default.
        rest_baked = True
        log.append("Eye/jaw drivers: assumed Use Poser Pose as Rest was on for this import")

    # The first build runs right after the M4 pass (at import, or the re-run that finishes a
    # pending figure), while the keys still hold the export's values.
    stored = obj.data.get(REST_DIALS_PROP)
    rest_values = dict(stored) if stored else {}

    def rest_value(name):
        if not rest_baked:
            return 0.0
        return rest_values.setdefault(name, blocks[name].value)

    missing = set()

    def resolve(dials):
        pairs = []
        for dial in sorted(dials):
            name = key_name(dial)
            if name in blocks:
                pairs.append((dial, name))
            else:
                missing.add(dial)
        return pairs

    moved = []
    for actor in actors:
        # Mil4 FBXs name these bones by actor (lEye), Mil3 ones by display name (Left_Eye).
        bone = next((arm.data.bones[n] for n in actor_bone_candidates(actor) if n in arm.data.bones), None)
        if bone is None:
            log.append(f"Eye/jaw drivers: no bone for '{actor}' on {arm.name} (renamed?), not driven")
            continue
        path = f'pose.bones["{bpy.utils.escape_identifier(bone.name)}"]'
        arm.driver_remove(f"{path}.scale")
        arm.driver_remove(f"{path}.location")
        added = 0

        pairs = resolve(links.scale.get(actor, {}))
        if pairs:
            names = [n for _, n in pairs]
            refs = [rest_value(n) for n in names]
            expr = scale_expression([links.scale[actor][d] for d, _ in pairs], refs)
            if len(expr) > MAX_EXPRESSION:
                log.append(f"Eye/jaw drivers: {bone.name} scale needs a {len(expr)}-character expression, "
                           f"over Blender's {MAX_EXPRESSION}; not driven")
            else:
                for axis in range(3):
                    _add_driver(arm, key, f"{path}.scale", axis, expr, names)
                added += 3

        pairs = resolve(links.translate.get(actor, {}))
        if pairs and bone.use_connect:
            log.append(f"Eye/jaw drivers: {bone.name} is connected to its parent, so it can't move; "
                       "translation not driven")
        elif pairs:
            names = [n for _, n in pairs]
            refs = [rest_value(n) for n in names]
            # Poser translates in the parent's frame, which is the figure's own axes while the
            # head chain is unrotated (every Millennium 4 default pose). After the import's
            # transform_apply the armature's space is the figure's, so only the bone's rest
            # orientation stands between the two.
            to_bone = bone.matrix_local.to_3x3().inverted()
            coefs = [to_bone @ Vector(poser_to_blender_m(links.translate[actor][d])) for d, _ in pairs]
            for axis in range(3):
                expr = linear_expression([c[axis] for c in coefs], refs)
                if not expr:
                    continue
                if len(expr) > MAX_EXPRESSION:
                    log.append(f"Eye/jaw drivers: {bone.name} location needs a {len(expr)}-character "
                               f"expression, over Blender's {MAX_EXPRESSION}; axis {axis} not driven")
                    continue
                _add_driver(arm, key, f"{path}.location", axis, expr, names)
                added += 1
            moved.append((actor, bone.name))

        if added:
            out["bones"].append(bone.name)
            out["drivers"] += added
    if missing:
        log.append(f"Eye/jaw drivers: no shape key for {', '.join(sorted(missing))}; those dials "
                   "stay at their export value")

    if rest_baked and rest_values:
        obj.data[REST_DIALS_PROP] = rest_values
    out["reweighted"] = _rigid_part_weights(obj, arm, moved, log)
    log.insert(0, f"Eye/jaw drivers: {out['drivers']} on {', '.join(out['bones']) or 'no bones'} "
                  f"(rest {'at the export dial values' if rest_baked else 'at zero dials'})")
    return out


def add_mil3_eye_drivers(obj, figure):
    """add_dial_drivers() for a figure without Millennium 4 names, from its parsed CR2.

    Millennium 3 eyes (core/dial_transforms.py); the keys are found by head_dial_key_names().
    A CR2 with no such links builds nothing, and one whose dials have no key on obj leaves the
    armature alone (add_dial_drivers()).
    """
    names = head_dial_key_names(figure)
    return add_dial_drivers(obj, collect_dial_transforms(figure), lambda dial: names.get(dial, dial))


def _rigid_part_weights(obj, arm, parts, log):
    """Give each moved part's vertices to its own bone; returns how many vertices changed.

    *parts* is ``[(actor, bone name)]``: the posed OBJ's groups are named after the actor, the
    vertex groups after the bone (``leftEye`` and ``Left_Eye`` on Millennium 3).

    Poser moves a body part rigidly, but its FBX weights some upper-jaw vertices partly to Head
    (Hiro 4: 1,372, e.g. 0.97/0.03), so a translated jaw bone left the gums behind. Weight held by
    a bone outside the part's own bone and its children (lowerJaw keeps tongueBase) moves onto
    the part's bone. The rest shape doesn't change: every bone is at rest when this runs.

    Part membership is exact from the posed OBJ's body-part groups. Without one, it's the
    vertices whose largest weight is the part's bone, which on Hiro 4 misses 260 of the upper
    jaw's 4,869 (the ones weighted mostly to Head).
    """
    if not parts:
        return 0
    actors = [actor for actor, _ in parts]
    members = None
    obj_path = obj.data.get(POSED_OBJ_PROP, "")
    if obj_path:
        try:
            n_verts, members = read_obj_groups(obj_path, actors)
        except (OSError, ValueError) as exc:
            log.append(f"Eye/jaw weights: couldn't read the posed OBJ's groups ({exc}); using the "
                       "largest weight instead")
            members = None
        else:
            if n_verts != len(obj.data.vertices):
                members = None
            elif not any(members.values()):
                log.append("Eye/jaw weights: the posed OBJ has no body-part groups (Include body part "
                           "names in polygon groups unticked?); using the largest weight instead")
                members = None
    method = "posed OBJ groups" if members else "largest weight"

    groups = obj.vertex_groups
    index_of = {g.name: g.index for g in groups}
    changed = 0
    for actor, bone_name in parts:
        if bone_name not in index_of:
            continue
        part = index_of[bone_name]
        own = {index_of[b] for b in [bone_name] + [c.name for c in arm.data.bones[bone_name].children_recursive]
               if b in index_of}
        if members:
            candidates = [obj.data.vertices[i] for i in members[actor]]
        else:
            candidates = [v for v in obj.data.vertices
                          if v.groups and max(v.groups, key=lambda g: g.weight).group == part]
        n_part = 0
        for v in candidates:
            outside = [(g.group, g.weight) for g in v.groups if g.group not in own and g.weight > 0.0]
            if not outside:
                continue
            for group, _ in outside:
                groups[group].remove([v.index])
            groups[part].add([v.index], sum(w for _, w in outside), 'ADD')
            n_part += 1
        if n_part:
            log.append(f"Eye/jaw weights: {n_part} {actor} vertices given fully to {bone_name} ({method})")
        changed += n_part
    return changed
