# SPDX-License-Identifier: GPL-3.0-or-later

import json
import re
from collections import defaultdict
import bpy
import numpy as np

from .morph_names import has_millennium4_names, is_jsm_name

# Bump when the shape of the poser_shapekey_merges record on obj.data changes.
_MERGE_RECORD_VERSION = 1

# we need to check for existing value, and if it's there, it should be saved
# Older Daz and other Poser figures append "p" to morphs on body parts that are
# related to the fbm. If the morph has a lower-case p, it should be treated the same as if it had a number suffix

_TRAILING_DIGITS_RE = re.compile(r'\.[0-9]{3}')
_PBM_RE = re.compile(r'^PBM')

# Tighter than is_child_shapekey's sh_name[0] == 'p' check (which assumes the
# figure is already known to be legacy Daz) -- this one is used to detect
# that in the first place, so it needs to reject a coincidental lowercase-p
# morph name on a modern figure. Real M3/M4 exports always follow p+PascalCase
# ("pStylized", "pNavelRaise"); see the developer docs' "Shape-Key
# Consolidation" page (CLAUDE.md links it) for the LaFemme/Aiko3 numbers
# this was validated against.
_P_PREFIX_RE = re.compile(r'^p[A-Z]')

# Real data shows no gray zone (0 matches on modern figures, hundreds on
# legacy Daz ones) -- this floor just guards against a single coincidental
# name tripping detection, not a tuned cutoff.
_LEGACY_DAZ_MIN_MATCHES = 3

# Per-vertex displacement (world units) above which a child morph is considered
# to actually move a vertex. Below this is float32 noise. Used only for overlap
# detection — Poser's per-actor morph split is disjoint in every figure tested,
# so this is a tripwire for a malformed export, not an expected code path.
_OVERLAP_EPS = 1e-5


def mute_all_shapekeys(shapekeys):
    for sh in shapekeys:
        sh_name = sh.name
        if sh_name == "Basis":
            continue

        if sh.mute is True:
            continue

        sh.mute = True


def unmute_all_shapekeys(shapekeys):
    for sh in shapekeys:
        sh_name = sh.name
        if sh_name == "Basis":
            continue

        if sh.mute is False:
            continue

        sh.mute = False


def build_parent_shapekey_list(shapekeys, _is_daz=False, log=None):
    _fbm_shape_keys = {}
    for sh in shapekeys:
        sh_name = sh.name
        if sh_name == "Basis":
            continue

        if not is_child_shapekey(sh_name, _is_daz):
            if log is not None and sh_name[:1] == 'p':
                log.append(f'note: "{sh_name}" is p-prefixed but treated as a full-body morph')
            _fbm_shape_keys[sh_name] = sh.value

    return _fbm_shape_keys


def build_child_shapekey_list(shapekeys, _is_daz=False):
    _fbm_shape_keys = {}

    for sh in shapekeys:
        sh_name = sh.name
        if not is_child_shapekey(sh_name, _is_daz):
            continue

        _fbm_shape_keys[sh_name] = sh.value

    return _fbm_shape_keys


def build_fbm_shapekey_list(shapekeys, _is_daz=False, log=None):
    parent_shapekeys = build_parent_shapekey_list(shapekeys, _is_daz, log)
    child_shapekeys = build_child_shapekey_list(shapekeys, _is_daz)

    fbms = {}
    for fbm in parent_shapekeys:
        fbms[fbm] = {
            "value": parent_shapekeys[fbm],
            "children": {}
        }

        for ch in child_shapekeys:
            if fbm != get_parent_name(ch, _is_daz):
                continue

            fbms[fbm]["children"][ch] = child_shapekeys[ch]

    # Promote orphaned children (no matching parent) to standalone parents.
    # Group siblings by their shared missing parent name so that the un-numbered
    # variant (e.g. pPregnant) becomes the promoted parent and its numbered
    # siblings (pPregnant.001, pPregnant.002, …) become its children —
    # matching the normal consolidation flow.
    orphan_groups = defaultdict(list)
    for ch in child_shapekeys:
        parent_name = get_parent_name(ch, _is_daz)
        if parent_name not in fbms:
            orphan_groups[parent_name].append(ch)

    for missing_parent, orphans in orphan_groups.items():
        base = [o for o in orphans if not _TRAILING_DIGITS_RE.search(o)]
        numbered = [o for o in orphans if _TRAILING_DIGITS_RE.search(o)]

        if base:
            promoted = base[0]
            # Any extra base morphs (shouldn't happen) fall back to numbered.
            extra = base[1:]
            children = extra + numbered
            if log is not None:
                log.append(
                    f'warning: no full-body morph for "{missing_parent}" — '
                    f'promoting "{promoted}" as standalone with {len(children)} child(ren)'
                )
            fbms[promoted] = {
                "value": child_shapekeys[promoted],
                "children": {ch: child_shapekeys[ch] for ch in children},
                "is_promoted_orphan": True,
            }
        else:
            # All orphans are numbered; promote each independently.
            for orphan in numbered:
                if log is not None:
                    log.append(
                        f'warning: no full-body morph for "{missing_parent}" — '
                        f'promoting "{orphan}" as standalone'
                    )
                fbms[orphan] = {"value": child_shapekeys[orphan], "children": {}}

    return fbms


def is_jcm_shapekey(sh_name):
    """True for a joint-corrective morph: driven from the CR2, or else baked and deleted.

    Poser's FBX export names these either spaced ("JCM Left Knee Bend 90") or
    camelCase ("JCMrElbowBend130"); Blender's dedup can add a .NNN suffix. The
    check is `startswith`, not a substring — LaFemme ships a control morph
    literally named "ON <- Use JCM -> OFF" that a substring test would eat.
    Verified against LaFemme / Aiko3 / Kira FBX exports.
    """
    return sh_name.startswith('JCM')


def is_child_shapekey(sh_name, _is_daz=False):
    if _is_daz and (sh_name[0] == 'p' or _PBM_RE.match(sh_name)):
        return True
    if _TRAILING_DIGITS_RE.search(sh_name):
        return True
    return False


def get_parent_name(sh_name, _is_daz=False):
    has_trailing_digits = _TRAILING_DIGITS_RE.search(sh_name) is not None

    if _is_daz and _PBM_RE.match(sh_name):
        base = _PBM_RE.sub('', sh_name)
        return _TRAILING_DIGITS_RE.sub('', base)

    if _is_daz and sh_name[0] == 'p':
        return _TRAILING_DIGITS_RE.sub('', sh_name[1:])

    if has_trailing_digits:
        return _TRAILING_DIGITS_RE.sub('', sh_name)


def detect_legacy_daz(shapekeys):
    """Sniff the raw (pre-consolidation) shape-key names for the Millennium 3-era
    Daz 'p'/'PBM' naming convention, instead of requiring the user to know
    which figure an FBX came from -- the FBX carries no figure identity, but
    the morph names themselves are a reliable enough signal.

    Millennium 4 names veto it: their PBM morphs are whole morphs, not children
    (see core/morph_names.py).
    """
    if has_millennium4_names(sh.name for sh in shapekeys):
        return False
    matches = sum(
        1 for sh in shapekeys
        if sh.name != "Basis" and (_P_PREFIX_RE.match(sh.name) or _PBM_RE.match(sh.name))
    )
    return matches >= _LEGACY_DAZ_MIN_MATCHES


def resolve_legacy_daz(mode, shapekeys, log=None):
    """Resolve an 'AUTO'/'ON'/'OFF' mode to the bool consolidate_poser_shapekeys()
    and friends expect, logging how the decision was reached."""
    if mode == 'ON':
        if log is not None:
            log.append("Legacy Daz3D naming: forced on.")
        return True
    if mode == 'OFF':
        if log is not None:
            log.append("Legacy Daz3D naming: forced off.")
        return False

    is_daz = detect_legacy_daz(shapekeys)
    if log is not None:
        reason = " (Millennium 4 morph names)" if has_millennium4_names(sh.name for sh in shapekeys) else ""
        log.append(f"Legacy Daz3D naming: auto-detected {'yes' if is_daz else 'no'}{reason}.")
    return is_daz


def remove_shapekey(obj, key_block):
    obj.shape_key_remove(key_block)


def is_shapekey_empty(sh_name, shapekeys, basis_co):
    key_co = np.empty(len(basis_co), dtype=np.float32)
    shapekeys[sh_name].data.foreach_get("co", key_co)
    return np.array_equal(basis_co, key_co)


def _detect_child_overlap(child_coords, basis_co):
    """Return overlap info if >1 child moves the same vertex, else None.

    Poser's per-actor morph split is disjoint in every figure tested, so this
    should always return None. It exists to make a malformed export loud rather
    than silently double-counting a vertex's delta in accumulate_fbm_shapekey().
    """
    if len(child_coords) < 2:
        return None

    basis3 = basis_co.reshape(-1, 3)
    names = list(child_coords)
    masks = [
        np.linalg.norm(child_coords[ch].reshape(-1, 3) - basis3, axis=1) > _OVERLAP_EPS
        for ch in names
    ]
    hit_count = np.sum(masks, axis=0)
    overlap_verts = int(np.count_nonzero(hit_count >= 2))
    if not overlap_verts:
        return None

    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            shared = int(np.count_nonzero(masks[i] & masks[j]))
            if shared:
                pairs.append((names[i], names[j], shared))
    pairs.sort(key=lambda t: -t[2])
    return {"vert_count": overlap_verts, "pairs": pairs}


def accumulate_fbm_shapekey(master_shapekeys, morph, shapekeys, basis_co, child_coords, fbm_has_data):
    fbm_key = shapekeys[morph]
    n = len(basis_co)

    if fbm_has_data:
        # Start from FBM's own coords, then add each child's displacement on top
        result_co = np.empty(n, dtype=np.float32)
        fbm_key.data.foreach_get("co", result_co)
        # result = FBM_co + sum(child_co - basis_co)
    else:
        result_co = basis_co.copy()
        # result = basis_co + sum(child_co - basis_co)

    overlap = _detect_child_overlap(child_coords, basis_co)

    for child_co in child_coords.values():
        result_co += child_co - basis_co

    fbm_key.data.foreach_set("co", result_co)
    fbm_key.slider_max = 1.0
    fbm_key.slider_min = -1.0
    fbm_key.value = master_shapekeys[morph]['value']
    fbm_key.mute = True
    return overlap


def bake_and_remove_shapekeys(obj, shapekeys, names, kind, log):
    """Fold the named keys' current values into the Basis, then delete them.

    For joint correctives nothing in Blender drives: JSMs always (Millennium 4), JCMs when
    there's no CR2 to drive them from. Poser exports them at the value its displayed pose
    gives them: on Hiro 4, 22 JSMs are non-zero (feet 0.44, thighs 0.02-0.06), moving 130
    verts by up to 2.9 mm; LaFemme's default-pose JCMs move 222 verts over 1 mm. Deleting them
    outright would lose that, so their mix is added to the Basis and to every other key (keys
    store absolute positions; adding it to all of them keeps each key's own delta) and to the
    mesh vertices. With the JSMs folded in, Hiro 4 still matches Poser's no-morphs export.

    Returns ({baked name: value}, [removed names]).
    """
    names = [name for name in names if name in shapekeys]
    if not names:
        return {}, []

    n = len(obj.data.vertices) * 3
    delta = np.zeros(n, dtype=np.float64)
    baked = {}
    key_co = np.empty(n, dtype=np.float32)
    rel_co = np.empty(n, dtype=np.float32)
    for name in names:
        sh = shapekeys[name]
        value = 0.0 if sh.mute else sh.value
        if value == 0.0:
            continue
        sh.data.foreach_get("co", key_co)
        sh.relative_key.data.foreach_get("co", rel_co)
        delta += value * (key_co.astype(np.float64) - rel_co)
        baked[name] = value

    if baked:
        removing = set(names)
        for sh in shapekeys:
            if sh.name in removing:
                continue
            sh.data.foreach_get("co", key_co)
            sh.data.foreach_set("co", (key_co + delta).astype(np.float32))
        obj.data.vertices.foreach_get("co", key_co)
        obj.data.vertices.foreach_set("co", (key_co + delta).astype(np.float32))
        obj.data.update()
        log.append(f"Baked {len(baked)} {kind} morph(s) into the Basis at their Poser values:")
        for name, value in baked.items():
            log.append(f"  {name} = {value:g}")

    log.append(f"Removed {len(names)} {kind} morph(s).")
    for name in names:
        obj.shape_key_remove(shapekeys[name])
    return baked, names


def merge_jcm_slices(obj, shapekeys, jcm_plan, log):
    """Merge each driven JCM's slices into one key named as the plan says.

    *jcm_plan* is core/jcm_drivers.plan_jcm_drivers()'s result. Returns
    {key name: [slice names merged into it]}.
    """
    basis_co = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    shapekeys[0].data.foreach_get("co", basis_co)
    out = {}
    for key_name, slice_names in jcm_plan["slices"].items():
        slice_names = list(slice_names)
        if key_name in shapekeys and key_name not in slice_names:
            if _DEDUP_SUFFIX_RE.sub("", slice_names[0]) != key_name:
                log.append(f'  JCM "{key_name}" not driven: a shape key already has that name')
                continue
            # A slice of the same morph with no geometry (an actor whose piece has no deltas
            # in the FBX): it takes the name, and adding the others to it changes nothing.
            slice_names.insert(0, key_name)
        target = slice_names[0]
        for name in slice_names[1:]:
            _merge_key_into(obj, shapekeys, name, target, basis_co, log)
        if key_name != target:
            shapekeys[target].name = key_name
            log.append(f'  renamed "{target}" → "{key_name}"')
        out[key_name] = list(slice_names)
    return out


# Set on a mesh whose Millennium 4 morphs were consolidated without the figure's CR2, so
# the slice merge and collision renames still need doing; the re-run button clears it.
M4_CR2_PENDING_PROP = "poser_m4_cr2_pending"

# The CR2 a mesh was consolidated with, so the re-run button can reuse it.
CR2_PATH_PROP = "poser_cr2_path"

# Set by the import on a conforming item's mesh (hair, clothing): one whose armature was split
# off from the figure's and whose Armature modifier now points at the figure's armature.
CONFORMING_PROP = "poser_conforming"


def is_conforming(obj):
    """True for a conforming item's mesh, as tagged by the import (see CONFORMING_PROP)."""
    return bool(obj.data.get(CONFORMING_PROP))

_DEDUP_SUFFIX_RE = re.compile(r'\.[0-9]{3}$')


def _merge_key_into(obj, shapekeys, name, target, basis_co, log):
    """Add key `name`'s displacement to key `target`, then delete `name`. Returns the overlap."""
    n = len(basis_co)
    piece_key, target_key = shapekeys[name], shapekeys[target]
    piece_co = np.empty(n, dtype=np.float32)
    target_co = np.empty(n, dtype=np.float32)
    piece_key.data.foreach_get("co", piece_co)
    target_key.data.foreach_get("co", target_co)

    overlap = _detect_child_overlap({target: target_co, name: piece_co}, basis_co)
    if overlap:
        log.append(f'  WARNING: "{name}" and "{target}" both move {overlap["vert_count"]} vert(s); summed')
    if abs(piece_key.value - target_key.value) > 1e-6:
        log.append(f'  note: "{name}" was at {piece_key.value:g}, "{target}" at {target_key.value:g}; '
                   f'kept {target_key.value:g}')

    target_key.data.foreach_set("co", target_co + (piece_co - basis_co))
    obj.shape_key_remove(piece_key)
    log.append(f'  merged "{name}" into "{target}"')
    return overlap


def apply_millennium4_cr2_names(obj, shapekeys, m4_names, basis_co, merge_record, log):
    """The Millennium 4 pass: merge morph pieces and rename label collisions, per the CR2.

    Runs after the parent/child pass, at import or from the re-run button.
    `m4_names` is a core/morph_names.Millennium4Names.

    1. Each key named for a hidden piece (internal name N) is merged into the visible
       key (label L) from m4_names.slice_targets, when both are on the mesh: "PHMH4MouthLaugh"
       into "MouthLaugh", "FHMH4HiroBase" into "Hiro4", and on Victoria 4 with Morphs++
       "PBMWaistWidth" (hip, chest, thighs) into "WaistWidth" (abdomen). The pieces move other
       body parts' vertices, so the displacements add; the visible key keeps its value.
    2. A key whose label more than one dial uses gets the internal name of the one with
       geometry (m4_names.collision_renames): "Realistic" -> "FHMH4Realistic". Skipped when
       a key already has that name.

    `merge_record` (the dict written to mesh["poser_shapekey_merges"]) is updated in place:
    a merged piece and its own children move under the head key, and renamed keys are
    re-keyed and added to "renamed", composed with earlier renames.

    Returns {"slices_merged": {N: L}, "collision_renamed": {L: N}, "overlaps": {L: overlap},
    "not_in_cr2": [names]}.
    """
    out = {"slices_merged": {}, "collision_renamed": {}, "overlaps": {}, "not_in_cr2": []}
    merges = merge_record.setdefault("merges", {})
    renamed = merge_record.setdefault("renamed", {})

    log.append("Millennium 4 names from the CR2:")
    for name, target in sorted(m4_names.slice_targets.items()):
        if name not in shapekeys or target not in shapekeys:
            continue
        overlap = _merge_key_into(obj, shapekeys, name, target, basis_co, log)
        if overlap:
            out["overlaps"][target] = overlap
        out["slices_merged"][name] = target
        entry = merges.setdefault(target, {"children": [], "promoted_orphan": False})
        entry["children"].append(name)
        if name in merges:
            entry["children"].extend(merges.pop(name)["children"])

    for label, internal in sorted(m4_names.collision_renames.items()):
        if label not in shapekeys:
            continue
        if internal in shapekeys:
            log.append(f'  WARNING: kept "{label}": a key named "{internal}" is already on the mesh')
            continue
        shapekeys[label].name = internal
        log.append(f'  renamed "{label}" → "{internal}" (DAZ gave this label to more than one dial)')
        out["collision_renamed"][label] = internal
        if label in merges:
            merges[internal] = merges.pop(label)
        earlier = [old for old, new in renamed.items() if new == label]
        for old in earlier:
            renamed[old] = internal
        if not earlier:
            renamed[label] = internal

    for label, internal_names in sorted(m4_names.ambiguous_labels.items()):
        if label in shapekeys:
            log.append(f'  note: kept "{label}": the CR2 has several morphs with that label '
                       f'({", ".join(internal_names)})')

    known = m4_names.known_names
    out["not_in_cr2"] = sorted(
        sh.name for sh in shapekeys
        if sh.name != "Basis" and _DEDUP_SUFFIX_RE.sub('', sh.name) not in known
    )
    if out["not_in_cr2"]:
        log.append(f'  {len(out["not_in_cr2"])} key(s) aren\'t in the CR2 (morphs from outside '
                   "the figure's own files, or a CR2 for another figure); left as they are.")
        # Injected morph packs (Morphs++, character packs) live in the user's Poser scene, not
        # in the figure's own readScript chain, so a pack's body morphs stay split in two. A
        # CR2 saved from Poser's library after injecting has them inline (owner, 2026-12-06).
        log.append("  If they come from an injected morph pack (Morphs++, …), save the figure "
                   "to Poser's library after injecting, set that .cr2 as Figure CR2 and "
                   "re-import:")
        log.extend(f"    {name}" for name in out["not_in_cr2"])
    if m4_names.unresolved_scripts:
        log.append(f"  WARNING: {len(m4_names.unresolved_scripts)} readScript file(s) the CR2 "
                   "names weren't found, so morphs in them can't be paired:")
        log.extend(f"    {path} (from {source})" for path, source in m4_names.unresolved_scripts)
    log.append(f'  {len(out["slices_merged"])} piece(s) merged, '
               f'{len(out["collision_renamed"])} label collision(s) renamed.')
    return out


def finish_millennium4_names(obj, m4_names):
    """The re-run button's path for a mesh consolidated without its CR2: run only the
    Millennium 4 pass, update the stored merge record and clear the pending flag.

    Returns the same dict as apply_millennium4_cr2_names() plus "log".
    """
    log = []
    shapekeys = obj.data.shape_keys.key_blocks
    n = len(obj.data.vertices) * 3
    basis_co = np.empty(n, dtype=np.float32)
    shapekeys["Basis"].data.foreach_get("co", basis_co)

    stored = obj.data.get("poser_shapekey_merges")
    if stored:
        merge_record = json.loads(stored)
    else:
        log.append('note: no mesh["poser_shapekey_merges"] record; starting a new one.')
        merge_record = {"version": _MERGE_RECORD_VERSION, "merges": {}, "renamed": {}}

    out = apply_millennium4_cr2_names(obj, shapekeys, m4_names, basis_co, merge_record, log)
    obj.data["poser_shapekey_merges"] = json.dumps(merge_record)
    log.append(f'Merge record updated on mesh["poser_shapekey_merges"] '
               f'({len(merge_record["merges"])} merge(s)).')
    if M4_CR2_PENDING_PROP in obj:
        del obj[M4_CR2_PENDING_PROP]
    out["log"] = log
    return out


def consolidate_poser_shapekeys(obj, shapekeys, legacy_daz_mode='AUTO', m4_names=None, jcm_plan=None,
                                keep_jcm=False):
    """Merge Poser's split parent/child morphs into single shape keys.

    legacy_daz_mode is 'AUTO' (detect from the raw shape-key names -- see
    detect_legacy_daz()), 'ON', or 'OFF'.

    m4_names is the figure's CR2 read by core/morph_names.read_millennium4_cr2(), or None.
    A mesh with Millennium 4 morph names needs it for apply_millennium4_cr2_names(); without
    it that pass is skipped, the report says so, and obj[M4_CR2_PENDING_PROP] is set so the
    re-run button can finish the job once a CR2 is given. A conforming item's mesh
    (is_conforming()) never gets that pass, with or without m4_names.

    jcm_plan is core/jcm_drivers.plan_jcm_drivers()'s result for this mesh, or None: the JCM
    keys it names are merged and kept for build_jcm_drivers(); every other JCM is baked into
    the Basis at its value and deleted. The same goes for JSMs (Millennium 4's joint
    correctives), which the plan drives too. keep_jcm (Joint Correctives: Keep Without
    Drivers; jcm_plan must then be None) skips the bake: JCMs and JSMs merge like any other
    morph and stay as plain shape keys at their Poser values.

    Returns a summary dict:
        consolidated      – FBM names that absorbed one or more children
        working_kept      – childless non-empty keys left untouched
        empty_removed     – keys deleted because they and all their children
                            match the basis (see the comment where it's filled)
        promoted          – orphan children promoted to standalone parents
        renamed           – {old_name: new_name} for promoted-orphan prefix strips
        children_deleted  – child key names removed after merging
        jcm_driven        – {JCM key kept for drivers: [slice keys merged into it]}
        jcm_baked         – {JCM name: value} folded into the Basis before deletion
        jcm_removed       – JCM (joint-corrective) key names deleted from the mesh
        jcm_driven also holds driven JSMs, and jcm_kept the JSMs keep_jcm kept
        jcm_kept          – JCM keys left as plain shape keys (keep_jcm)
        jsm_baked         – {JSM name: value} folded into the Basis before deletion
        jsm_removed       – JSM (Millennium 4 joint-corrective) key names deleted
        m4_cr2            – 'applied', 'pending' (Millennium 4 names, no CR2) or None
        slices_merged     – {hidden-piece key: visible head key it was merged into}
        collision_renamed – {shared label: internal name} renamed from the CR2
        not_in_cr2        – keys the CR2 doesn't name (Millennium 4 pass only)
        overlaps          – {fbm: {vert_count, pairs}} where >1 child moved a vertex
        merge_record      – the dict also serialised to obj.data['poser_shapekey_merges']
        key_count         – shape keys left on the mesh, Basis included
        log               – full itemized text, one entry per line, for _write_report()
    """
    log = []
    result = {
        "consolidated": [],
        "working_kept": [],
        "empty_removed": [],
        "promoted": [],
        "renamed": {},
        "children_deleted": [],
        "jcm_driven": {},
        "jcm_baked": {},
        "jcm_removed": [],
        "jcm_kept": [],
        "jsm_baked": {},
        "jsm_removed": [],
        "m4_cr2": None,
        "slices_merged": {},
        "collision_renamed": {},
        "not_in_cr2": [],
        "overlaps": {},
        "merge_record": {},
        "log": log,
    }

    is_m4 = has_millennium4_names(sh.name for sh in shapekeys)
    _is_daz = resolve_legacy_daz(legacy_daz_mode, shapekeys, log)

    # JCM morphs are pose-driven joint correctives. FBX export bakes the shape but discards the
    # ERC links that fire it. With the figure's CR2 those links come back as drivers
    # (core/jcm_drivers.py): the keys it can drive are merged here, one per morph, and kept.
    # The rest (no CR2, or links it can't express) are baked at their Poser values and deleted.
    from .m4_dial_drivers import REST_BAKED_PROP
    if obj.data.get(REST_BAKED_PROP) is False:
        # Poser's values belong to its displayed pose, and this rest is the zero pose
        # (Use Poser Pose as Rest kept it, as Auto-Detect does on LaFemme). There the joints
        # give every corrective 0: baking LaFemme's stance values would put bent-knee
        # corrections on straight legs. None (meshes from before the flag) keeps the values.
        zeroed = [sh.name for sh in shapekeys
                  if (is_jcm_shapekey(sh.name) or is_jsm_name(sh.name)) and sh.value != 0.0]
        for name in zeroed:
            shapekeys[name].value = 0.0
        if zeroed:
            log.append(f"Joint correctives set to 0 for the zero-pose rest ({len(zeroed)} were "
                       f"non-zero in Poser's pose): {', '.join(sorted(zeroed))}")
    if jcm_plan is not None:
        log.append("JCM morphs the CR2 drives:")
        result["jcm_driven"] = merge_jcm_slices(obj, shapekeys, jcm_plan, log)
    # Keep Without Drivers is for users who drive the JCMs themselves (or from a rig): the
    # keys go through the parent/child pass below with every other morph.
    if keep_jcm:
        if jcm_plan is not None:
            raise ValueError("keep_jcm and jcm_plan are exclusive")
        log.append("JCM and JSM morphs kept as plain shape keys, without drivers (Joint "
                   "Correctives: Keep Without Drivers).")
    else:
        jcm_names = [sh.name for sh in shapekeys
                     if is_jcm_shapekey(sh.name) and sh.name not in result["jcm_driven"]]
        result["jcm_baked"], result["jcm_removed"] = bake_and_remove_shapekeys(
            obj, shapekeys, jcm_names, "JCM", log)
        jsm_names = [sh.name for sh in shapekeys
                     if is_jsm_name(sh.name) and sh.name not in result["jcm_driven"]]
        result["jsm_baked"], result["jsm_removed"] = bake_and_remove_shapekeys(
            obj, shapekeys, jsm_names, "JSM", log)

    fbm_shapekeys = build_fbm_shapekey_list(shapekeys, _is_daz, log)
    result["promoted"] = [m for m, d in fbm_shapekeys.items() if d.get("is_promoted_orphan")]

    mute_all_shapekeys(shapekeys)

    n = len(obj.data.vertices) * 3
    basis_co = np.empty(n, dtype=np.float32)
    shapekeys["Basis"].data.foreach_get("co", basis_co)

    # Build a flat list of child names so we know the total work upfront.
    all_child_names = [
        ch
        for morph_data in fbm_shapekeys.values()
        for ch in morph_data['children']
    ]
    total_steps = len(all_child_names) + len(fbm_shapekeys)

    wm = bpy.context.window_manager
    wm.progress_begin(0, max(total_steps, 1))
    step = 0

    try:
        # Pre-read all child coords before any deletions.
        all_child_coords = {}
        for child_name in all_child_names:
            buf = np.empty(n, dtype=np.float32)
            shapekeys[child_name].data.foreach_get("co", buf)
            all_child_coords[child_name] = buf
            step += 1
            wm.progress_update(step)

        log.append("Converting shape keys...")
        shapekeys_processed = []
        empty_log = []

        for morph in fbm_shapekeys:
            has_children = len(fbm_shapekeys[morph]['children']) > 0
            fbm_empty = is_shapekey_empty(morph, shapekeys, basis_co)

            # A dial with no geometry anywhere in its group can't do anything
            # in Blender, so it's deleted (like JCMs). Poser's FBX export writes a
            # visible dial with no deltas of its own as an empty one-vertex stub
            # and skips `hidden 1` morph channels entirely, so these are: dials
            # whose shape lives in hidden per-body-part morphs (most DAZ
            # Millennium 4 full-body and head morphs), and control dials that
            # drive bones (LaFemme's Grasp/Spread, Hiro 3's ScaleHand). The shape
            # behind the first kind isn't in the file at all; the report says so.
            group_empty = fbm_empty and all(
                np.array_equal(all_child_coords[ch], basis_co)
                for ch in fbm_shapekeys[morph]['children']
            )

            if group_empty:
                child_names = list(fbm_shapekeys[morph]['children'])
                result["empty_removed"].append(morph)
                empty_log.append(f"  {morph} (+{len(child_names)} child)" if child_names else f"  {morph}")
                for name in (morph, *child_names):
                    remove_shapekey(obj, shapekeys[name])
            elif not has_children:
                log.append(f'  {morph}: working shape key — kept as-is')
                result["working_kept"].append(morph)
                shapekeys_processed.append(morph)
            else:
                # has_children is True from here
                child_coords = {ch: all_child_coords[ch] for ch in fbm_shapekeys[morph]['children']}
                overlap = accumulate_fbm_shapekey(
                    fbm_shapekeys, morph, shapekeys, basis_co, child_coords, not fbm_empty
                )

                child_names = list(fbm_shapekeys[morph]['children'])
                log.append(f'  {morph}: converted ({len(child_names)} child(ren) merged)')
                if overlap:
                    result["overlaps"][morph] = overlap
                    log.append(
                        f'      WARNING: {overlap["vert_count"]} vert(s) moved by >1 child — '
                        f'deltas were summed, which may over-shoot:'
                    )
                    for a, b, cnt in overlap["pairs"]:
                        log.append(f'        {a} & {b}: {cnt} shared vert(s)')
                result["consolidated"].append(morph)
                shapekeys_processed.append(morph)

                for child_key in child_names:
                    log.append(f'      deleted child shape key {child_key}')
                    result["children_deleted"].append(child_key)
                    remove_shapekey(obj, shapekeys[child_key])

            step += 1
            wm.progress_update(step)

        for morph in shapekeys_processed:
            shapekeys[morph].mute = False

        # Rename promoted orphan morphs: strip the child prefix so they read as
        # full-body morphs (e.g. pPregnant → Pregnant).
        for morph in shapekeys_processed:
            if not fbm_shapekeys[morph].get('is_promoted_orphan'):
                continue
            new_name = get_parent_name(morph, _is_daz)
            if new_name and new_name not in shapekeys:
                log.append(f'  renamed "{morph}" → "{new_name}"')
                result["renamed"][morph] = new_name
                shapekeys[morph].name = new_name

        if result["empty_removed"]:
            log.append(
                f"Removed {len(result['empty_removed'])} empty morph(s): no geometry in the FBX. "
                "Poser doesn't export morphs marked hidden, so a dial that only drives hidden "
                "per-body-part morphs (most DAZ Millennium 4 full-body and head morphs) arrives "
                "empty, as does a dial that drives bones rather than a shape:"
            )
            log.extend(empty_log)

    finally:
        wm.progress_end()

    # Round-trip record: what merged into what, keyed by the shape key's final
    # name. Stored on the mesh data-block (bpy.types.ShapeKey has no ID props).
    # Lets a later pass — e.g. resolving a PZ2 pose that dials 'BreastSize.002'
    # — map a pre-merge child name back to the surviving morph.
    merges = {}
    for morph in result["consolidated"]:
        final_name = result["renamed"].get(morph, morph)
        merges[final_name] = {
            "children": list(fbm_shapekeys[morph]["children"]),
            "promoted_orphan": bool(fbm_shapekeys[morph].get("is_promoted_orphan")),
        }
    for key_name, slice_names in result["jcm_driven"].items():
        children = [n for n in slice_names if n != key_name]
        if children:
            merges[key_name] = {"children": children, "promoted_orphan": False}
    merge_record = {
        "version": _MERGE_RECORD_VERSION,
        "merges": merges,
        "renamed": dict(result["renamed"]),
    }

    if is_m4 and is_conforming(obj):
        # Millennium 4 clothing carries FBM/PBM names, but its morphs aren't hidden: each is
        # split per body part and linked to the item's own dial, so the parent/child pass above
        # already merged it. The CR2 pass reads the figure's CR2, which doesn't describe the
        # item, so it's skipped rather than flagged as pending.
        log.append("Conforming item: Millennium 4 CR2 step skipped (the figure's CR2 doesn't "
                   "describe it, and its morphs merge without one).")
    elif is_m4 and m4_names is not None:
        m4 = apply_millennium4_cr2_names(obj, shapekeys, m4_names, basis_co, merge_record, log)
        result["m4_cr2"] = "applied"
        result["slices_merged"] = m4["slices_merged"]
        result["collision_renamed"] = m4["collision_renamed"]
        result["not_in_cr2"] = m4["not_in_cr2"]
        result["overlaps"].update(m4["overlaps"])
        result["renamed"] = dict(merge_record["renamed"])
    elif is_m4:
        result["m4_cr2"] = "pending"
        obj[M4_CR2_PENDING_PROP] = True
        log.append(
            "WARNING: Millennium 4 morph names, but no CR2 given. Head morphs whose pieces sit on "
            "other body parts are still two keys, and labels DAZ used twice (Realistic, Hiro4, "
            "Aiko4, Stylized) aren't renamed. Set the figure's .cr2 in the Shape Key "
            "Consolidation panel and press Consolidate Shape Keys to finish."
        )

    if keep_jcm:
        result["jcm_kept"] = [sh.name for sh in shapekeys
                              if is_jcm_shapekey(sh.name) or is_jsm_name(sh.name)]

    result["merge_record"] = merge_record
    obj.data["poser_shapekey_merges"] = json.dumps(merge_record)
    log.append(f'Merge record written to mesh["poser_shapekey_merges"] ({len(merges)} merge(s)).')

    # The counts above are per category, so the summary also gives the total the Shape Keys
    # list shows; it's the number a re-import is checked against.
    key_data = obj.data.shape_keys
    result["key_count"] = len(key_data.key_blocks) if key_data else 0

    return result


def format_consolidation_summary(report):
    """One-line summary of a consolidate_poser_shapekeys() result, for self.report / text block."""
    summary = (
        f"Consolidated {len(report['consolidated'])} morph(s), "
        f"kept {len(report['working_kept'])} working, "
        f"removed {len(report['empty_removed'])} empty"
    )
    if report['promoted']:
        summary += f", promoted {len(report['promoted'])} orphan(s)"
    if report.get('jcm_driven'):
        summary += f", kept {len(report['jcm_driven'])} JCM/JSM for drivers"
    if report.get('jcm_kept'):
        summary += f", kept {len(report['jcm_kept'])} JCM/JSM without drivers"
    if report['jcm_removed']:
        summary += f", removed {len(report['jcm_removed'])} JCM ({len(report.get('jcm_baked', {}))} baked into Basis)"
    if report['jsm_removed']:
        summary += f", removed {len(report['jsm_removed'])} JSM ({len(report['jsm_baked'])} baked into Basis)"
    if report.get('slices_merged'):
        summary += f", merged {len(report['slices_merged'])} morph piece(s)"
    if report.get('collision_renamed'):
        summary += f", renamed {len(report['collision_renamed'])} label collision(s)"
    if report.get('m4_cr2') == 'pending':
        summary += "; Millennium 4 figure needs its CR2 to finish (see report)"
    if report.get('key_count') is not None:
        summary += f". {report['key_count']} shape key(s) on the mesh, Basis included"
    return summary
