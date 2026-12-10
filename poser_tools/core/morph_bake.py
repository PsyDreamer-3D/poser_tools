# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake a figure's dialed morphs into its mesh, keeping a dialable copy to take keys back from.

Shape keys are the wrong tool once a figure's shape is chosen: a rig generator (Rigify, CloudRig)
or a sculpt wants a plain mesh. bake_morphs() folds every dialed key into the mesh (optionally
every key), first copying the figure into a hidden collection; copy_prebake_shape_keys() brings
chosen keys (expressions) back from that copy.

Millennium 4 figures add the eye/jaw drivers (core/m4_dial_drivers.py): they read head-dial keys
by name and write pose-bone channels, so a rebuilt rig drops them. When a mesh has them, the bake
also moves the eye and jaw geometry to where the drivers had posed it, moves those bones' rest to
match and removes the drivers; kept and copied-back keys are moved with the eyes and jaw.
Spike and numbers in the developer docs (CLAUDE.md links them), "Millennium 4 Drivers & Joint
Correctives", "Head-dial bake": Hiro 4 with FHMH4Realistic
dialed keeps its look to 0.000 mm, and keys copied back respond as they did before.

That eye/jaw step models the Armature modifier as linear blend skinning over vertex groups, which
is what it is with Preserve Volume and Bone Envelopes off (the import's setting); the bake refuses
anything else. Drivers write only scale and location, so every bone's change is a uniform scale
plus a translation: normals keep their direction and need no update.
"""

import bpy
import numpy as np
from mathutils import Matrix

from .fbx_rest_pose import apply_affine, apply_linear, blend_skin_matrices
from .jcm_drivers import driven_jcm_keys
from .m4_dial_drivers import REST_DIALS_PROP, _armature

# On the baked object: the pre-bake copy (an Object pointer, None once the user deletes it).
PREBAKE_PROP = "poser_prebake_object"
# On the baked mesh data: what copy_prebake_shape_keys needs to transform a key into the baked
# shape. JSON-like: version, bones {name: 16 floats, row-major, mesh-local; empty without eye/jaw
# drivers}, deform (every deform bone name, since an unmoved bone still dilutes a vertex's
# weight), values {key: value at bake}, dials [head-dial keys].
BAKE_RECORD_PROP = "poser_morph_bake"
PREBAKE_COLLECTION = "Poser Pre-Bake"
_RECORD_VERSION = 1

_IDENTITY_3X4 = np.hstack([np.eye(3), np.zeros((3, 1))])


class BakeError(Exception):
    """Raised before anything changes, with a message for the user."""


def _dial_drivers(arm, key):
    """The armature's driver curves that read `key`, and the bones and keys they involve."""
    curves, bones, keys = [], set(), set()
    if arm.animation_data is None:
        return curves, bones, keys
    for fc in arm.animation_data.drivers:
        names = [t.data_path.split('"')[1] for v in fc.driver.variables for t in v.targets
                 if t.id == key and t.data_path.startswith("key_blocks[")]
        if not names or not fc.data_path.startswith('pose.bones["'):
            continue
        curves.append(fc)
        bones.add(fc.data_path.split('"')[1])
        keys.update(names)
    return curves, bones, keys


def _bound_meshes(arm):
    """Every mesh object an Armature modifier binds to `arm`."""
    return [o for o in bpy.data.objects if o.type == 'MESH' and _armature(o) == arm]


def _check_modifier(obj):
    for mod in obj.modifiers:
        if mod.type != 'ARMATURE':
            continue
        if mod.use_deform_preserve_volume or mod.use_bone_envelopes or not mod.use_vertex_groups \
                or mod.vertex_group or mod.use_multi_modifier:
            raise BakeError(f"{obj.name}'s Armature modifier uses Preserve Volume, envelopes, a vertex "
                            "group mask or multi-modifier; the bake handles plain vertex-group "
                            "deformation only. Turn those off first")


def _blend(obj, bone_matrices, deform):
    """Per-vertex 3x4 skinning matrices for obj, from its vertex groups.

    `bone_matrices` maps moved bones to mesh-local 4x4 arrays; other deform bones count as
    identity, so a vertex shared with Head moves only by its jaw share.
    """
    groups = {g.index: g.name for g in obj.vertex_groups if g.name in deform}
    per_bone = {name: ([], []) for name in groups.values()}
    for v in obj.data.vertices:
        for g in v.groups:
            name = groups.get(g.group)
            if name is not None and g.weight > 0.0:
                per_bone[name][0].append(v.index)
                per_bone[name][1].append(g.weight)
    clusters = []
    for name, (indexes, weights) in per_bone.items():
        if not indexes:
            continue
        m = bone_matrices.get(name)
        clusters.append((indexes, weights, _IDENTITY_3X4 if m is None else m[:3, :]))
    return blend_skin_matrices(len(obj.data.vertices), clusters)


def _get_co(data, n):
    co = np.empty(n * 3)
    data.foreach_get("co", co)
    return co.reshape(-1, 3)


def _set_co(data, co):
    data.foreach_set("co", np.ascontiguousarray(co, dtype=np.float64).ravel())


def _subtree(arm, roots):
    names = set()
    for root in roots:
        bone = arm.data.bones[root]
        names.add(bone.name)
        names.update(c.name for c in bone.children_recursive)
    return names


def _make_prebake_copy(context, obj, arm, others):
    """Duplicate the figure (its mesh, its armature if any, and `others`) into a hidden collection.

    The copy keeps its drivers, now reading its own shape keys, so it stays a dialable figure.
    The armature is copied too, so the copy survives the original's rig being replaced.
    """
    coll = bpy.data.collections.get(PREBAKE_COLLECTION)
    if coll is None:
        coll = bpy.data.collections.new(PREBAKE_COLLECTION)
        coll.hide_render = True
    if coll.name not in context.scene.collection.children:
        context.scene.collection.children.link(coll)

    arm_copy = None
    if arm is not None:
        arm_copy = arm.copy()
        arm_copy.data = arm.data.copy()
        arm_copy.name = f"{arm.name} (Pre-Bake)"
        coll.objects.link(arm_copy)

    copies = {}
    for src in [obj, *others]:
        dup = src.copy()
        # Mesh.copy duplicates the shape-key datablock too, so the copy's keys are its own.
        dup.data = src.data.copy()
        dup.name = f"{src.name} (Pre-Bake)"
        if arm_copy is not None:
            for mod in dup.modifiers:
                if mod.type == 'ARMATURE' and mod.object == arm:
                    mod.object = arm_copy
            if dup.parent == arm:
                dup.parent = arm_copy
        coll.objects.link(dup)
        copies[src] = dup

    # Object.copy keeps the drivers but they still read the original's keys, and the JCM
    # drivers on a copied shape-key datablock still read the original's joints and properties.
    id_map = {src.data.shape_keys: dup.data.shape_keys for src, dup in copies.items()
              if src.data.shape_keys is not None}
    if arm_copy is not None:
        id_map[arm] = arm_copy
    holders = [arm_copy, *id_map.values()]
    for holder in holders:
        if holder is None or holder.animation_data is None:
            continue
        for fc in holder.animation_data.drivers:
            for var in fc.driver.variables:
                for target in var.targets:
                    if target.id in id_map:
                        target.id = id_map[target.id]

    layer = _find_layer_collection(context.view_layer.layer_collection, coll)
    if layer is not None:
        layer.hide_viewport = True
    return copies[obj], arm_copy


def _find_layer_collection(layer, coll):
    if layer.collection == coll:
        return layer
    for child in layer.children:
        found = _find_layer_collection(child, coll)
        if found is not None:
            return found
    return None


_POSE_CHANNELS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")
_REST_CHANNELS = {"location": (0, 0, 0), "rotation_quaternion": (1, 0, 0, 0),
                  "rotation_euler": (0, 0, 0), "rotation_axis_angle": (0, 0, 1, 0), "scale": (1, 1, 1)}


def _driven_deformation(context, arm, curves, subtree):
    """Armature-space 4x4 deformation of each subtree bone under the drivers alone.

    The user's own posing (a turned head, an opened jaw) isn't part of the bake, so every channel
    a driver doesn't write is put at rest while the pose is read, then restored by the caller.
    """
    driven = {(fc.data_path.split('"')[1], fc.data_path.rsplit(".", 1)[1]) for fc in curves}
    saved = {}
    for pb in arm.pose.bones:
        for ch in _POSE_CHANNELS:
            if (pb.name, ch) in driven:
                continue
            saved[(pb.name, ch)] = tuple(getattr(pb, ch))
            setattr(pb, ch, _REST_CHANNELS[ch])
    context.view_layer.update()
    deform = {}
    for name in subtree:
        pb = arm.pose.bones[name]
        deform[name] = np.array(pb.matrix) @ np.linalg.inv(np.array(pb.bone.matrix_local))
    return deform, saved


def _move_rest(context, arm, deform):
    """Move each bone's rest by its deformation, so its new rest is where the drivers had it."""
    view_layer = context.view_layer
    active = view_layer.objects.active
    view_layer.objects.active = arm
    # Edit bones are the only way to write rest positions; there's no data-API equivalent.
    bpy.ops.object.mode_set(mode='EDIT')
    # Writing a connected bone's head also moves its parent's tail (and a tail its connected
    # children's heads), and X-Axis Mirror copies each write to the other side. So every new
    # position is computed from the old ones first, and mirroring is off while they're written.
    mirror = arm.data.use_mirror_x
    arm.data.use_mirror_x = False
    try:
        targets = []
        for name, m in deform.items():
            eb = arm.data.edit_bones[name]
            mm = Matrix(m.tolist())
            targets.append((eb, mm @ eb.head, mm @ eb.tail, mm.to_3x3() @ eb.matrix.col[2].xyz))
        for eb, head, tail, z_axis in targets:
            eb.head = head
            eb.tail = tail
            eb.align_roll(z_axis)
    finally:
        arm.data.use_mirror_x = mirror
        bpy.ops.object.mode_set(mode='OBJECT')
        view_layer.objects.active = active


def bake_morphs(context, obj, keep_undialed=True):
    """Bake obj's dialed shape keys into its mesh; returns a report dict.

    With `keep_undialed`, keys at 0 (or muted) stay as working keys; without, every key goes.
    Head-dial keys (read by eye/jaw drivers) are always baked, even at 0: with their drivers
    gone, a live one would reshape the face but leave the eyes and jaw behind. JCM keys driven
    by the joints (core/jcm_drivers.py) are never baked, either way (owner, 2026-12-09): their
    value is the current pose's, not a look, and they stay correctives on the baked mesh.
    Raises BakeError, with nothing changed, when the mesh can't be baked.
    """
    key = obj.data.shape_keys
    if key is None or len(key.key_blocks) < 2:
        raise BakeError(f"{obj.name} has no shape keys to bake")
    if not key.use_relative:
        raise BakeError(f"{obj.name} uses absolute shape keys; the bake needs relative ones")
    blocks = key.key_blocks
    arm = _armature(obj)
    curves, driven_bones, dial_keys = _dial_drivers(arm, key) if arm else ([], set(), set())
    jcms = driven_jcm_keys(obj.data) & set(blocks.keys())
    values = {k.name: k.value for k in blocks[1:]
              if k.value != 0.0 and not k.mute and k.name not in jcms}
    if keep_undialed:
        baked_names = set(values) | dial_keys
        if not baked_names:
            raise BakeError(f"no shape key on {obj.name} is dialed in: nothing to bake")
    else:
        baked_names = {k.name for k in blocks[1:]} - jcms

    others = []
    if curves:
        if not arm.visible_get(view_layer=context.view_layer):
            raise BakeError(f"{arm.name} is hidden; show it so its rest pose can be edited")
        others = [o for o in _bound_meshes(arm) if o != obj]
        for o in [obj, *others]:
            _check_modifier(o)
        missing = sorted(b for b in driven_bones if b not in arm.data.bones)
        if missing:
            raise BakeError(f"drivers on {arm.name} name bones it doesn't have: {', '.join(missing)}")

    log = []
    backup, arm_backup = _make_prebake_copy(context, obj, arm, others)
    log.append(f"Pre-bake copy: {backup.name}" + (f" and {arm_backup.name}" if arm_backup else "")
               + f" in the hidden '{PREBAKE_COLLECTION}' collection"
               + (", drivers reading the copy's own keys" if curves else ""))

    moved, local, deform_names = {}, {}, set()
    if curves:
        subtree = _subtree(arm, driven_bones)
        deform_names = {b.name for b in arm.data.bones if b.use_deform}
        deform_arm, saved_pose = _driven_deformation(context, arm, curves, subtree)
        # Dials at the values the rest was built from still leave ~1e-9 of float noise; a micron
        # (armature units are meters) is well under anything visible.
        moved = {n: m for n, m in deform_arm.items() if not np.allclose(m, np.eye(4), atol=1e-6)}

    # Bone deformation is in armature space; each mesh needs it in its own local space, as the
    # Armature modifier applies it.
    def to_local(o):
        t = np.linalg.inv(np.array(arm.matrix_world)) @ np.array(o.matrix_world)
        t_inv = np.linalg.inv(t)
        return {n: t_inv @ m @ t for n, m in moved.items()}

    n = len(obj.data.vertices)
    blend = None
    if moved:
        local = to_local(obj)
        blend = _blend(obj, local, deform_names)
    # The current mix is Blender's own evaluation of every key (values, mutes, vertex-group
    # masks); keys at 0 add nothing, so it's the mesh with exactly the dialed keys applied.
    # Driven JCMs are muted for it: they stay keys, and in the mix they'd be applied twice.
    muted = {name: blocks[name].mute for name in jcms}
    for name in jcms:
        blocks[name].mute = True
    try:
        mix_key = obj.shape_key_add(name="__poser_bake_mix", from_mix=True)
        mix = _get_co(mix_key.data, n)
        obj.shape_key_remove(mix_key)
    finally:
        for name, was in muted.items():
            blocks[name].mute = was
    baked = mix if blend is None else apply_affine(blend, mix)

    # Kept keys are re-expressed against the new Basis, each offset moved with the eyes/jaw;
    # all are read before anything is removed, since a kept key may be relative to a baked one.
    kept = [k for k in blocks[1:] if k.name not in baked_names]
    kept_co = {}
    for k in kept:
        delta = _get_co(k.data, n) - _get_co(k.relative_key.data, n)
        kept_co[k.name] = baked + (delta if blend is None else apply_linear(blend, delta))

    for fc in curves:
        arm.animation_data.drivers.remove(fc)
    if kept:
        for name in baked_names:
            obj.shape_key_remove(blocks[name])
        basis = key.reference_key
        _set_co(basis.data, baked)
        for k in key.key_blocks[1:]:
            _set_co(k.data, kept_co[k.name])
            k.relative_key = basis
    else:
        obj.shape_key_clear()
    _set_co(obj.data.vertices, baked)
    obj.data.update()
    log.append(f"{obj.name}: {len(values)} dialed key(s) folded into the mesh; "
               f"{len(baked_names)} key(s) removed, {len(kept)} kept"
               + (f" ({len(jcms)} joint-driven JCM)" if jcms else ""))
    for name, value in sorted(values.items()):
        log.append(f"  {name} = {value:g}{'  (head dial)' if name in dial_keys else ''}")
    for name in sorted(dial_keys - set(values)):
        log.append(f"  {name} = 0  (head dial, removed with its driver)")

    # Other meshes on this armature (conforming items bound to it): move them the same way and
    # keep their keys, transformed with them so each still adds the same offset.
    for o in others:
        if not moved:
            break
        o_blend = _blend(o, to_local(o), deform_names)
        if np.allclose(o_blend, _IDENTITY_3X4, atol=1e-12):
            continue
        m = len(o.data.vertices)
        if o.data.shape_keys is not None:
            for kb in o.data.shape_keys.key_blocks:
                _set_co(kb.data, apply_affine(o_blend, _get_co(kb.data, m)))
        _set_co(o.data.vertices, apply_affine(o_blend, _get_co(o.data.vertices, m)))
        o.data.update()
        log.append(f"{o.name}: moved with the eyes/jaw, shape keys kept")

    if curves:
        _move_rest(context, arm, deform_arm)
        for pb in arm.pose.bones:
            for ch in _POSE_CHANNELS:
                if (pb.name, ch) in saved_pose:
                    setattr(pb, ch, saved_pose[(pb.name, ch)])
                else:
                    setattr(pb, ch, _REST_CHANNELS[ch])
        log.append(f"{arm.name}: {len(curves)} eye/jaw driver(s) removed; rest moved for "
                   f"{', '.join(sorted(moved)) or 'no bones (dials at their rest values)'}")
        # Driver-rebuild state; it describes keys that no longer exist.
        if REST_DIALS_PROP in obj.data:
            del obj.data[REST_DIALS_PROP]

    obj.data[BAKE_RECORD_PROP] = {
        "version": _RECORD_VERSION,
        "bones": {name: [float(x) for x in m.ravel()] for name, m in local.items()},
        "deform": sorted(deform_names),
        "values": values,
        "dials": sorted(dial_keys),
    }
    obj[PREBAKE_PROP] = backup
    context.view_layer.update()
    return {"backup": backup, "bones": sorted(moved), "drivers": len(curves),
            "dialed": len(values), "removed": len(baked_names), "kept": len(kept),
            "others": len(others), "log": log}


def prebake_copy(obj):
    """obj's pre-bake copy, or None (never baked, or the copy was deleted)."""
    return obj.get(PREBAKE_PROP) if BAKE_RECORD_PROP in obj.data else None


def copy_prebake_shape_keys(obj, names):
    """Add the named keys from obj's pre-bake copy to obj, fitted to the baked shape.

    When the bake moved the eyes/jaw, each key's offset is moved with them, so at a given value
    it moves the baked mesh the way it moved the posed one. Keys come in at 0: one that was dialed at the
    bake is already in the mesh. Returns ``{"added": [...], "log": [...]}``; raises BakeError when
    nothing can be copied.
    """
    backup = prebake_copy(obj)
    if backup is None:
        raise BakeError(f"{obj.name} has no pre-bake copy (not baked, or the copy was deleted)")
    record = obj.data[BAKE_RECORD_PROP].to_dict()
    if record.get("version") != _RECORD_VERSION:
        raise BakeError(f"{obj.name}'s bake record is version {record.get('version')}; "
                        f"this add-on reads version {_RECORD_VERSION}")
    src_keys = backup.data.shape_keys
    if src_keys is None:
        raise BakeError(f"{backup.name} has no shape keys")
    n = len(obj.data.vertices)
    if len(backup.data.vertices) != n:
        raise BakeError(f"{obj.name} has {n} vertices and {backup.name} {len(backup.data.vertices)}; "
                        "keys can't be copied between different meshes")

    bones = {name: np.array(flat).reshape(4, 4) for name, flat in record["bones"].items()}
    blend = _blend(backup, bones, set(record["deform"])) if bones else None
    values = record.get("values", {})
    dials = set(record.get("dials", []))

    log, added = [], []
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    blocks = obj.data.shape_keys.key_blocks
    basis = _get_co(blocks[0].data, n)
    for name in names:
        src = src_keys.key_blocks.get(name)
        if src is None or src == src_keys.reference_key:
            log.append(f"  {name}: not a shape key on {backup.name}, skipped")
            continue
        if name in blocks:
            log.append(f"  {name}: already on {obj.name}, skipped")
            continue
        delta = _get_co(src.data, n) - _get_co(src.relative_key.data, n)
        new = obj.shape_key_add(name=name, from_mix=False)
        _set_co(new.data, basis + (delta if blend is None else apply_linear(blend, delta)))
        new.slider_min, new.slider_max = src.slider_min, src.slider_max
        new.vertex_group = src.vertex_group
        new.interpolation = src.interpolation
        new.value = 0.0
        added.append(name)
        notes = []
        if name in values:
            notes.append(f"was at {values[name]:g} at the bake and that much is already in the mesh")
        if name in dials:
            notes.append("head dial: brings back its shape only, it no longer moves the eyes or jaw")
        log.append(f"  {name}" + (f": {'; '.join(notes)}" if notes else ""))
    log.insert(0, f"Copied {len(added)} of {len(names)} shape key(s) from {backup.name} to {obj.name}")
    return {"added": added, "log": log}
