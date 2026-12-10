# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive joint-corrective shape keys (JCMs, and Millennium 4's JSMs) from bone rotations, as
Poser's ERC links do. "JCM" below means either.

The figure's CR2 says what drives each JCM (core/erc_chain.py); the FBX keeps the corrective
shapes but drops those links, so without this a JCM key never moves. Three layers of drivers,
all on the shape-key datablock (custom properties), each a simple expression so they run
without Auto Run Python Scripts and stay under Blender's 255 characters:

1. per joint, four properties `poser_q_<bone>_w/x/y/z`: Poser's rotation for that joint as a
   quaternion, a linear map of the bone's local rotation (core/joint_frames.py);
2. per joint axis a chain reads, `poser_rot_<bone>_<axis>`: the Euler angle in degrees, in the
   joint's rotation order;
3. the JCM key's value: the chain's expression over those angles and the figure's dials.

Dials a chain reads but nothing drives (LaFemme's master switch, "ON <- Use JCM -> OFF", and her
per-JCM BODY dials) become properties `poser_dial_<channel>` on the same datablock, drawn in the
Joint Correctives panel. Spike numbers: developer docs (Notion), "JCM driver spike".

Weight-mapped/TriAx rigging stays out of scope (CLAUDE.md): this drives morphs the FBX already
has from rotations, and changes no weights and no joint deformation.
"""

import json
import re

import bpy
import numpy as np

from . import erc_chain, joint_frames
from .naming import actor_bone_candidates

# On the figure's armature object, written by the import: joint_frames() per bone, JSON.
JOINT_FRAMES_PROP = "poser_joint_frames"
# On the mesh data: what build_jcm_drivers() made, JSON, so a rebuild can remove it and other
# steps (Bake Morphs, the panel) can tell driven JCMs apart.
JCM_DRIVERS_PROP = "poser_jcm_drivers"
# JSMs are Millennium 4's joint correctives, built the same way. On Hiro 4 the drivers give the
# default pose's exported values back (feet 0.44, thighs 0.06 / 0.02, to Poser's 1 % rounding),
# so a driven JSM needs no bake. DAZ's left-thumb JCMs (JCMlThmbS{Bk,Fw}Ti, Hiro 4 and Michael 4)
# multiply by the thumb's side factor twice, once from lThumb1 and once from lHand, where the
# right side does it once. Poser runs the chain as written, so it's driven as written: with
# both thumbs at Twist 12, Bend +/-12, Poser exports 0.03 left and 0.07 right (owner's
# Hiro4_ThumbsBent.fbx, 2026-12-10); the drivers give 0.0346 and 0.072.
PREFIXES = ("JCM", "JSM")
_DEDUP_RE = re.compile(r"\.\d{3}$")
# A slice that moves no vertex further than this is one of Poser's one-vertex dial stubs.
_EMPTY_EPS = 1e-6


def figure_armature(obj):
    for mod in obj.modifiers:
        if mod.type == 'ARMATURE' and mod.object is not None and mod.object.type == 'ARMATURE':
            return mod.object
    return None


def base_name(name):
    return _DEDUP_RE.sub("", name)


def is_jcm_name(name):
    return name.startswith(PREFIXES)


def _moved(key_block, basis_co):
    co = np.empty(len(basis_co), dtype=np.float32)
    key_block.data.foreach_get("co", co)
    return np.flatnonzero(np.abs(co - basis_co).reshape(-1, 3).max(axis=1) > _EMPTY_EPS)


def _resolve_bone(figure, actor_name, bones):
    actor = figure.get_actor(actor_name)
    display = actor.display_name if actor is not None else ""
    return next((b for b in actor_bone_candidates(actor_name, display) if b in bones), None)


def plan_jcm_drivers(obj, figure, log):
    """Which of obj's JCM keys the CR2 can drive, and how; None if it can't drive any.

    Checks that the CR2 belongs to this figure (owner, 2026-12-09): it must name at least half
    of the mesh's JCM morphs that have geometry, and at least half the joints its chains read
    must be bones of the armature with frames recorded by the import. Otherwise the CR2 is
    ignored for JCMs, with a warning, and they're baked like a figure without one.

    Returns ``{"correctives": [...], "bone_of": {actor: bone}, "slices": {key: [slice names]}}``
    with only the correctives that can be built; refusals are logged.
    """
    arm = figure_armature(obj)
    key = obj.data.shape_keys
    if key is None:
        return None
    basis_co = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    key.reference_key.data.foreach_get("co", basis_co)

    slices = {}  # base name -> [(key name, moved vertex indices)]
    for kb in key.key_blocks:
        if is_jcm_name(kb.name):
            moved = _moved(kb, basis_co)
            if len(moved):
                slices.setdefault(base_name(kb.name), []).append((kb.name, moved))
    if not slices:
        return None

    correctives, refused = erc_chain.corrective_chains(figure, PREFIXES)
    named = {c.name for c in correctives} | {name for name, _, _ in refused}
    hit = set(slices) & named
    if len(hit) * 2 < len(slices):
        log.append(f"WARNING: JCM drivers not built: the CR2 names {len(hit)} of this mesh's "
                   f"{len(slices)} JCM morphs, so it isn't this figure's CR2. The JCMs were "
                   "baked at their Poser values instead.")
        return None
    if arm is None or JOINT_FRAMES_PROP not in arm:
        log.append("WARNING: JCM drivers not built: the mesh's armature has no joint frames. "
                   "They're recorded by the import from this version on; re-import the figure.")
        return None
    frames = json.loads(arm[JOINT_FRAMES_PROP])
    bones = {b.name for b in arm.data.bones if b.name in frames}

    actors = {inp.actor for c in correctives if c.name in slices
              for inp in c.chain.inputs.values() if isinstance(inp, erc_chain.AngleInput)}
    bone_of = {a: _resolve_bone(figure, a, bones) for a in actors}
    found = [a for a, b in bone_of.items() if b]
    if len(found) * 2 < len(actors):
        log.append(f"WARNING: JCM drivers not built: {len(actors) - len(found)} of the "
                   f"{len(actors)} joints the CR2's JCMs read aren't bones of {arm.name} "
                   f"({', '.join(sorted(a for a in actors if not bone_of[a]))}). The JCMs "
                   "were baked at their Poser values instead.")
        return None
    # The owners of a split corrective's pieces, for telling its slices apart.
    for c in correctives:
        for a in c.actors:
            if a not in bone_of:
                bone_of[a] = _resolve_bone(figure, a, {b.name for b in arm.data.bones})

    for name, actor, reason in refused:
        if name in slices:
            log.append(f"  JCM {name} ({actor}) not driven: {reason}")
    kept = []
    for c in correctives:
        if c.name not in slices:
            continue
        missing = sorted({inp.actor for inp in c.chain.inputs.values()
                          if isinstance(inp, erc_chain.AngleInput) and not bone_of.get(inp.actor)})
        if missing:
            log.append(f"  JCM {c.key_name} not driven: no bone for {', '.join(missing)}")
            continue
        kept.append(c)
    refused_names = {name for name, _, _ in refused}
    # A morph with a refused piece is baked whole: driving only some of its slices would
    # leave the rest at a value nothing changes.
    kept = [c for c in kept if c.name not in refused_names]

    assignment = _assign_slices(obj, kept, slices, bone_of, log)
    kept = [c for c in kept if c.key_name in assignment]
    if not kept:
        log.append("WARNING: the CR2 has no JCM chain this add-on can drive; the JCMs were baked.")
        return None
    return {"correctives": kept, "bone_of": bone_of, "slices": assignment}


def _assign_slices(obj, correctives, slices, bone_of, log):
    """{corrective key name: [slice key names]}.

    One corrective per name takes all its slices. A split one (different chains per actor,
    LaFemme's knee) takes the slices whose vertices are mostly weighted to its own actors'
    bones; a slice no part claims makes the whole morph undriven.
    """
    by_name = {}
    for c in correctives:
        by_name.setdefault(c.name, []).append(c)
    groups = {vg.index: vg.name for vg in obj.vertex_groups}
    out = {}
    for name, parts in by_name.items():
        if len(parts) == 1:
            out[parts[0].key_name] = [s for s, _ in slices[name]]
            continue
        owner = {bone_of.get(a): p for p in parts for a in p.actors if bone_of.get(a)}
        claimed = {p.key_name: [] for p in parts}
        unclaimed = []
        for slice_name, moved in slices[name]:
            weight = {}
            for i in moved:
                for g in obj.data.vertices[i].groups:
                    group = groups.get(g.group)
                    weight[group] = weight.get(group, 0.0) + g.weight
            ranked = sorted(weight.items(), key=lambda kv: -kv[1])
            part = next((owner[g] for g, _ in ranked if g in owner), None)
            if part is None:
                unclaimed.append(slice_name)
            else:
                claimed[part.key_name].append(slice_name)
        if unclaimed or not all(claimed.values()):
            log.append(f"  JCM {name} not driven: can't tell which leg/side its slices belong to "
                       f"({', '.join(unclaimed) or 'a part has no slice'})")
            continue
        out.update(claimed)
    return out


def _prop_path(name):
    return f'["{bpy.utils.escape_identifier(name)}"]'


def _remove_previous(key):
    record = json.loads(key.user.get(JCM_DRIVERS_PROP, "{}") or "{}")
    for key_name in record.get("keys", {}):
        if key_name in key.key_blocks:
            key.key_blocks[key_name].driver_remove("value")
    for prop in record.get("props", []):
        if prop in key:
            key.driver_remove(_prop_path(prop))
            # Dials keep their values: the user may have turned them.
            if not prop.startswith("poser_dial_"):
                del key[prop]
    return record


def build_jcm_drivers(obj, figure_plan, log):
    """Add the three driver layers for the planned JCM keys of obj. Replaces a previous build.

    Run after consolidation, when the keys have their final names and the armature its final
    bones. Returns ``{"keys": [...], "joints": [...], "log": log}``.
    """
    key = obj.data.shape_keys
    arm = figure_armature(obj)
    frames = json.loads(arm[JOINT_FRAMES_PROP])
    previous = _remove_previous(key)
    bone_of = figure_plan["bone_of"]

    props = []
    record = {"version": 1, "armature": arm.name, "keys": {}, "props": props, "dials": {}}

    def quaternion(bone):
        names = [f"poser_q_{bone}_{c}" for c in "wxyz"]
        if names[0] in props:
            return names
        J, _, q0 = joint_frames.frame_from_record(frames[bone])
        B = np.array(arm.data.bones[bone].matrix_local.to_3x3())
        terms = joint_frames.quat_terms(joint_frames.conversion(J, B, q0))
        for name, comp, expr in zip(names, "wxyz", terms):
            key[name] = 1.0 if comp == "w" else 0.0
            driver = key.driver_add(_prop_path(name)).driver
            driver.type = 'SCRIPTED'
            for c in "wxyz":
                var = driver.variables.new()
                var.name = c
                var.type = 'TRANSFORMS'
                t = var.targets[0]
                t.id = arm
                t.bone_target = bone
                t.transform_type = f"ROT_{c.upper()}"
                t.rotation_mode = 'QUATERNION'
                t.transform_space = 'LOCAL_SPACE'
            driver.expression = expr
            props.append(name)
        return names

    def angle(bone, axis):
        name = f"poser_rot_{bone}_{axis}"
        if name in props:
            return name
        quat = quaternion(bone)
        _, order, _ = joint_frames.frame_from_record(frames[bone])
        key[name] = 0.0
        driver = key.driver_add(_prop_path(name)).driver
        driver.type = 'SCRIPTED'
        for c, prop in zip("wxyz", quat):
            _single_prop(driver, c, key, prop)
        driver.expression = joint_frames.euler_angle_expr(order, axis)
        props.append(name)
        return name

    def dial(inp):
        name = f"poser_dial_{inp.channel}"
        if name not in props:
            if name not in key:
                key[name] = float(inp.value)
            ui = key.id_properties_ui(name)
            limits = {}
            if inp.min is not None and inp.max is not None and inp.min < inp.max:
                limits = {"min": inp.min, "max": inp.max, "soft_min": inp.min, "soft_max": inp.max}
            ui.update(description=f"Poser dial: {inp.label}", **limits)
            props.append(name)
            record["dials"][name] = inp.label
        return name

    built, not_simple = [], []
    for corr in figure_plan["correctives"]:
        kb = key.key_blocks.get(corr.key_name)
        if kb is None:
            continue
        sources = {}
        for var, inp in corr.chain.inputs.items():
            if isinstance(inp, erc_chain.AngleInput):
                sources[var] = angle(bone_of[inp.actor], inp.axis)
            else:
                sources[var] = dial(inp)
        # Poser's math decides the value, and a chain can leave 0..1 (a dial plus a joint
        # term); the slider range is the hard limit on a key's value, so it mustn't clamp it.
        # Nobody drags a driven key, so the wide range costs nothing.
        kb.slider_min, kb.slider_max = -10.0, 10.0
        driver = kb.driver_add("value").driver
        driver.type = 'SCRIPTED'
        for var, prop in sources.items():
            _single_prop(driver, var, key, prop)
        driver.expression = corr.chain.expression
        if not driver.is_simple_expression:
            not_simple.append(corr.key_name)
        record["keys"][corr.key_name] = {
            "joints": sorted({f"{bone_of[i.actor]}.{i.axis}" for i in corr.chain.inputs.values()
                              if isinstance(i, erc_chain.AngleInput)}),
            "expression": corr.chain.expression,
            # The Joint Correctives panel puts a dial only this key reads on the key's row.
            "dials": sorted({prop for var, prop in sources.items()
                             if isinstance(corr.chain.inputs[var], erc_chain.DialInput)}),
        }
        built.append(corr.key_name)

    # Dials from an earlier build that this one no longer reads go.
    for prop in previous.get("props", []):
        if prop.startswith("poser_dial_") and prop not in props and prop in key:
            del key[prop]
    obj.data[JCM_DRIVERS_PROP] = json.dumps(record)
    key.update_tag()

    joints = sorted({p[len("poser_q_"):-2] for p in props if p.startswith("poser_q_")})
    log.append(f"JCM drivers: {len(built)} key(s) driven by {len(joints)} joint(s) "
               f"({', '.join(joints)}), {len(record['dials'])} dial(s)")
    for name in built:
        log.append(f"  {name} <- {', '.join(record['keys'][name]['joints'])}: "
                   f"{record['keys'][name]['expression']}")
    if not_simple:
        log.append("WARNING: these drivers need Auto Run Python Scripts: " + ", ".join(not_simple))
    return {"keys": built, "joints": joints, "log": log}


def _single_prop(driver, var_name, key, prop):
    var = driver.variables.new()
    var.name = var_name
    var.type = 'SINGLE_PROP'
    target = var.targets[0]
    target.id_type = 'KEY'
    target.id = key
    target.data_path = _prop_path(prop)


def driven_jcm_keys(mesh_data):
    """Names of the shape keys build_jcm_drivers() drives on this mesh."""
    record = json.loads(mesh_data.get(JCM_DRIVERS_PROP, "{}") or "{}")
    return set(record.get("keys", {}))


def store_joint_frames(arm, frames):
    arm[JOINT_FRAMES_PROP] = json.dumps(frames)
