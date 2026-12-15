# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the pose Poser shows into the rest pose of a parsed FBX tree, before import.

Poser writes a figure's geometry and bind pose at its *zero* pose and puts the
pose it actually displays (the CR2's default pose plus ERC-driven joint
channels) only into a one-key animation take. The importer doesn't read that
take, so without this pass Victoria 4 / Michael 4 come in with the pointed feet
their zero-pose mesh is modeled with, and Aiko 4 / Hiro 4 lose the 1.75x eye
scale and moved eye/jaw joints their morphs drive.

The pass rewrites the tree as if Poser had exported its current pose as the
zero pose: mesh vertices, normals and shape-key deltas are deformed by the
FBX's own skin clusters, and bone binds and Lcl values move to the posed joint
positions. Bones are addressed by FBX uuid throughout, never by name, so
conforming figures with duplicate bone names can't get crossed.

Pure-numpy helpers at the top are covered by tests/test_fbx_rest_pose.py; the
tree functions import the vendored importer and mathutils lazily, so this file
also loads outside Blender.
"""

import array
import contextlib
import os
import traceback
from dataclasses import dataclass, field

import numpy as np

_LCL_FIELDS = {
    b"Lcl Translation": "loc",
    b"Lcl Rotation": "rot",
    b"Lcl Scaling": "sca",
}
_LIMB_TYPES = (b"Limb", b"LimbNode")
# Same threshold as Blender's armature deform: below it a vertex is left alone.
_MIN_TOTAL_WEIGHT = 1e-4
# FBX units are Poser centimeters; 1e-4 is far below anything visible.
_MOVED_EPS = 1e-4
# How far the pose may carry the neck or head joint sideways and still count as symmetric.
# Default poses move them 0.01 mm at most; A3_DeadRun.fbx moves them 2 cm.
_NECK_SIDEWAYS = 0.05


# --- Pure helpers -----------------------------------------------------------

def blend_skin_matrices(n_verts, clusters):
    """Per-vertex 3x4 affine blend of bone deformations (linear blend skinning).

    *clusters* yields ``(indexes, weights, matrix_3x4)``. Each vertex gets the
    weight-normalized sum of its bones' matrices, as Blender's armature deform
    computes it; vertices with (almost) no weight get the identity.
    """
    acc = np.zeros((n_verts, 3, 4))
    total = np.zeros(n_verts)
    for indexes, weights, matrix in clusters:
        indexes = np.asarray(indexes, dtype=np.int64)
        weights = np.asarray(weights, dtype=np.float64)
        np.add.at(acc, indexes, weights[:, None, None] * np.asarray(matrix, dtype=np.float64))
        np.add.at(total, indexes, weights)
    weighted = total > _MIN_TOTAL_WEIGHT
    acc[weighted] /= total[weighted][:, None, None]
    acc[~weighted] = np.hstack([np.eye(3), np.zeros((3, 1))])
    return acc


def apply_affine(matrices, co):
    """Transform points (N, 3) by per-vertex 3x4 matrices."""
    return np.einsum("nij,nj->ni", matrices[:, :, :3], co) + matrices[:, :, 3]


def apply_linear(matrices, vectors):
    """Transform offsets (N, 3) by the linear part only, as shape-key deltas need."""
    return np.einsum("nij,nj->ni", matrices[:, :, :3], vectors)


def apply_normal(matrices, normals):
    """Transform normals by the inverse-transpose of the linear part, renormalized."""
    inv_t = np.linalg.inv(matrices[:, :, :3]).transpose(0, 2, 1)
    out = np.einsum("nij,nj->ni", inv_t, normals)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


# --- Poser's posed OBJ as the rest mesh ----------------------------------------
#
# Skinning with the FBX's weights is only an estimate of Poser's pose: Poser
# deforms with joint zones the FBX export reduces to coarse weights (Hiro 4's
# groin and ankle come out up to 22 mm off, and upper-jaw vertices weighted
# fully to the head miss the jaw's 11.7 mm move). Poser's own OBJ export is the
# posed mesh, in the same vertex order as its FBX, so when the user supplies one
# it replaces the skinned vertices. Measured against Hiro4.obj, 2026-12-05.

# 1 Poser native unit = 8.6 ft = 262.128 cm, the FBX's unit.
POSER_UNIT_CM = 262.128
# The OBJ must agree with the skinned estimate almost everywhere: skinning is
# exact away from joints (toes, eyes, head: under 0.4 mm on Hiro 4), so a wrong
# figure, vertex order or export scale fails both tests. Hiro 4 passes with a
# median of 0.003 cm and 91 % of vertices within 0.1 cm. Units are FBX cm.
_OBJ_MEDIAN_MAX = 0.005
_OBJ_NEAR = 0.1
_OBJ_NEAR_SHARE_MIN = 0.8


def sibling_obj_path(fbx_path):
    """The OBJ saved beside *fbx_path* under the same name (``Hiro4.obj`` for ``Hiro4.fbx``), or "".

    Picking it up by name saves setting the sidebar field for every import
    (owner, 2026-12-05). Poser's OBJ export asks for a file name of its own,
    so a matching name means the user exported it for this FBX; one from
    another pose is still caught by plan_pose_bake()'s match check. Only the
    extension's case is relaxed: Windows writes ``.OBJ`` as readily as ``.obj``.
    """
    stem = os.path.splitext(fbx_path)[0]
    for ext in (".obj", ".OBJ"):
        if os.path.isfile(stem + ext):
            return stem + ext
    return ""


def read_obj_vertices(path):
    """The ``v`` positions of a Wavefront OBJ, in file order, as an (N, 3) array.

    Raises OSError if the file can't be read and ValueError if it has no
    vertices or a malformed ``v`` line.
    """
    coords = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line_no, line in enumerate(fh, 1):
            if not line.startswith("v "):
                continue
            parts = line.split()
            try:
                coords.append((float(parts[1]), float(parts[2]), float(parts[3])))
            except (IndexError, ValueError):
                raise ValueError(f"line {line_no} isn't a vertex: {line.strip()[:60]!r}") from None
    if not coords:
        raise ValueError("no vertices in the file")
    return np.array(coords, dtype=np.float64)


def read_obj_groups(path, names):
    """``(vertex count, {name: sorted 0-based vertex indices})`` for the faces under each named group.

    Poser writes a body part's faces under ``g <part>`` when Include body part names in
    polygon groups is ticked (its default); a ``g`` line naming several groups counts for each.
    A name with no faces maps to an empty list. Raises OSError if the file can't be read and
    ValueError on a malformed face index.
    """
    wanted = set(names)
    members = {name: set() for name in wanted}
    current = set()
    n_verts = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line_no, line in enumerate(fh, 1):
            if line.startswith("v "):
                n_verts += 1
            elif line.startswith("g "):
                current = wanted.intersection(line.split()[1:])
            elif line.startswith("f ") and current:
                try:
                    idx = [int(tok.split("/")[0]) for tok in line.split()[1:]]
                except ValueError:
                    raise ValueError(f"line {line_no} isn't a face: {line.strip()[:60]!r}") from None
                # OBJ indices are 1-based; negative ones count back from the last vertex read.
                idx = [i - 1 if i > 0 else n_verts + i for i in idx]
                for name in current:
                    members[name].update(idx)
    return n_verts, {name: sorted(v) for name, v in members.items()}


def rest_from_posed(posed, shapes):
    """The rest mesh that, with each shape key at its value, gives *posed*.

    *shapes* yields ``(indexes, deltas, value)``. Poser's OBJ has every dialed
    morph applied and the imported shape keys apply them again, so each one's
    contribution comes off here.
    """
    rest = np.array(posed, dtype=np.float64)
    for indexes, deltas, value in shapes:
        if value:
            np.add.at(rest, np.asarray(indexes, dtype=np.int64), -value * np.asarray(deltas, dtype=np.float64))
    return rest


def posed_obj_mismatch(candidate, predicted):
    """None if the OBJ's positions line up with the skinned estimate, else why not."""
    dist = np.linalg.norm(candidate - predicted, axis=1)
    median = float(np.median(dist))
    near = float(np.mean(dist <= _OBJ_NEAR))
    if median <= _OBJ_MEDIAN_MAX and near >= _OBJ_NEAR_SHARE_MIN:
        return None
    return (f"it doesn't line up with this FBX (median vertex {median * 10:.2f} mm off, "
            f"{near:.0%} within 1 mm): a different figure, pose or export scale")


def face_vertices(polygon_vertex_index):
    """Sorted indexes of the vertices some face uses, from an FBX PolygonVertexIndex array.

    Poser's FBX also carries loose seam vertices (Hiro 4: 2,140 of 69,759) that
    its OBJ export leaves out; the OBJ lists the face vertices, in FBX order.
    """
    pvi = np.asarray(polygon_vertex_index, dtype=np.int64)
    # A polygon's last index is stored as -(index + 1).
    return np.unique(np.where(pvi < 0, -pvi - 1, pvi))


def polygon_edges(polygon_vertex_index):
    """``(E, 2)`` vertex pairs along every polygon's sides, from an FBX PolygonVertexIndex array."""
    pvi = np.asarray(polygon_vertex_index, dtype=np.int64)
    ends = pvi < 0
    verts = np.where(ends, -pvi - 1, pvi)
    # Each corner links to the next one, and a polygon's last corner back to its first.
    starts = np.concatenate(([0], np.flatnonzero(ends)[:-1] + 1))
    nxt = np.roll(verts, -1)
    nxt[ends] = verts[starts]
    return np.stack([verts, nxt], axis=1)


def spread_to_neighbors(dominant, missing, edges):
    """Give each *missing* vertex the cluster most of its mesh neighbors have, spreading inward.

    *dominant* is dominant_cluster()'s per-vertex cluster index (-1: none). Ring by ring, a
    missing vertex next to vertices that have one takes the commonest among them (the lowest
    index on a tie). Returns the new array; vertices no assigned vertex reaches stay -1.
    """
    dominant = np.asarray(dominant, dtype=np.int64).copy()
    missing = np.asarray(missing, dtype=bool).copy()
    edges = np.concatenate([edges, edges[:, ::-1]])
    while missing.any():
        source = edges[~missing[edges[:, 0]] & missing[edges[:, 1]] & (dominant[edges[:, 0]] >= 0)]
        if not len(source):
            break
        pairs, counts = np.unique(np.stack([source[:, 1], dominant[source[:, 0]]], axis=1),
                                  axis=0, return_counts=True)
        # Per target, the most common cluster first (np.unique sorted ties by cluster index).
        pairs = pairs[np.lexsort((-counts, pairs[:, 0]))]
        _, first = np.unique(pairs[:, 0], return_index=True)
        targets, chosen = pairs[first, 0], pairs[first, 1]
        dominant[targets] = chosen
        missing[targets] = False
    return dominant


def dominant_cluster(n_verts, clusters):
    """Per vertex, the index into *clusters* with the largest weight; -1 if none."""
    best = np.full(n_verts, -1, dtype=np.int64)
    best_w = np.zeros(n_verts)
    for i, (indexes, weights, _matrix) in enumerate(clusters):
        indexes = np.asarray(indexes, dtype=np.int64)
        weights = np.asarray(weights, dtype=np.float64)
        better = weights > best_w[indexes]
        best[indexes[better]] = i
        best_w[indexes[better]] = weights[better]
    return best


# --- FBX tree access ----------------------------------------------------------

def _first(elem, elem_id):
    return next((e for e in elem.elems if e.id == elem_id), None)


def _name(elem):
    return elem.props[1].split(b"\x00")[0].decode("utf-8", "replace")


def _is_limb(elem):
    return elem.id == b"Model" and len(elem.props) > 2 and elem.props[2] in _LIMB_TYPES


@dataclass
class _Graph:
    by_id: dict
    parent: dict = field(default_factory=dict)       # Model uuid -> parent Model uuid
    children: dict = field(default_factory=dict)     # uuid -> [uuid] over every OO link
    curve_node_target: dict = field(default_factory=dict)  # curve node -> (Model uuid, Lcl prop)
    curves: dict = field(default_factory=dict)       # curve node -> {b"d|X": curve elem}


def _index(root):
    objects = _first(root, b"Objects")
    connections = _first(root, b"Connections")
    graph = _Graph(by_id={e.props[0]: e for e in objects.elems
                          if e.props and isinstance(e.props[0], int)})
    for c in connections.elems:
        kind, src_id, dst_id = c.props[0], c.props[1], c.props[2]
        src, dst = graph.by_id.get(src_id), graph.by_id.get(dst_id)
        if src is None or dst is None:
            continue
        if kind == b"OO":
            graph.children.setdefault(dst_id, []).append(src_id)
            if src.id == b"Model" and dst.id == b"Model":
                graph.parent[src_id] = dst_id
        elif kind == b"OP":
            if src.id == b"AnimationCurveNode" and dst.id == b"Model" and c.props[3] in _LCL_FIELDS:
                graph.curve_node_target[src_id] = (dst_id, c.props[3])
            elif src.id == b"AnimationCurve" and dst.id == b"AnimationCurveNode":
                graph.curves.setdefault(dst_id, {})[c.props[3]] = src
    return graph


def frame0_values(root):
    """Poser's displayed pose: ``{limb Model uuid: {Lcl prop: [x, y, z]}}``.

    Each channel is its curve's first key, or the curve node's own ``d|X/Y/Z``
    default when that channel has no curve. Only limbs: non-bone Models (the
    mesh, the root) aren't part of the pose; props have their own reader,
    prop_frame0_values().
    """
    graph = _index(root)
    return _frame0(graph, lambda mid: _is_limb(graph.by_id[mid]))


def _is_prop(graph, mid):
    """A mesh Model no skin deforms: a Poser prop, on a body part (hair, eyes, a hat) or in the scene."""
    elem = graph.by_id[mid]
    if elem.id != b"Model" or len(elem.props) < 3 or elem.props[2] != b"Mesh":
        return False
    return not any(graph.by_id[d].id == b"Deformer" and graph.by_id[d].props[2] == b"Skin"
                   for g in graph.children.get(mid, ()) if graph.by_id[g].id == b"Geometry"
                   for d in graph.children.get(g, ()))


def prop_frame0_values(root):
    """Where Poser shows each prop: ``{prop Model uuid: {Lcl prop: [x, y, z]}}``.

    A prop's own translate, rotate and scale dials, like the limbs' pose, are only in the
    take; the Model's Lcl values are the prop at zero. AnimeDoll's eye props are one mesh
    each, both centered, that Poser moves 5.5 cm sideways, turns 24 degrees and scales to
    0.84 onto their eyes; read at zero, both land in the middle of the face. Skinned meshes
    (the figure, conformed clothing) follow their bones instead.
    """
    graph = _index(root)
    return _frame0(graph, lambda mid: _is_prop(graph, mid))


def root_placement(root):
    """Poser's whole-figure placement (its BODY dials), which the import leaves out.

    Like the limbs' pose, a figure's BODY translate, rotate and scale are only in the take, on
    the skeleton's Root model; nothing applies them, with or without the bake, so the figure
    comes in where BODY is at zero. NearMe's BODY yTran 0.015 PNU (3.93 cm, checked against
    its PZ3) and Syleth's BODY scale 0.96 are both lost. Applying them was ruled out (owner,
    2026-12-14): the move would have to be carried onto conformed items by hand (the FBX writes
    their own BODY dials, at zero), and a scale baked into the rest changes the dial and JCM
    drivers' units. This is the warning instead.

    Returns ``{figure name: [dial description, ...]}`` in Poser's terms (``"yTran +39.3 mm"``,
    ``"Scale 96%"``), so the user knows what to zero. A figure is named after the skinned mesh
    its skeleton deforms, else its Root's own name.
    """
    graph = _index(root)
    by_id = graph.by_id
    roots = {mid for mid, e in by_id.items()
             if e.id == b"Model" and len(e.props) > 2 and e.props[2] == b"Root"}
    take = _frame0(graph, lambda mid: mid in roots)

    def top(mid):
        while mid in graph.parent:
            mid = graph.parent[mid]
        return mid

    # Root -> mesh name, through each skin cluster's bone.
    mesh_of = {}
    for geom_id, geom in by_id.items():
        if geom.id != b"Geometry" or geom.props[2] != b"Mesh":
            continue
        model_id = next((m for m, kids in graph.children.items()
                         if geom_id in kids and by_id[m].id == b"Model"), None)
        for skin_id in graph.children.get(geom_id, ()):
            if by_id[skin_id].id != b"Deformer" or by_id[skin_id].props[2] != b"Skin":
                continue
            for cluster_id in graph.children.get(skin_id, ()):
                for bone_id in graph.children.get(cluster_id, ()):
                    if by_id[bone_id].id == b"Model" and model_id is not None:
                        mesh_of.setdefault(top(bone_id), _name(by_id[model_id]))

    out = {}
    for mid, channels in take.items():
        elem = by_id[mid]
        found = []
        translation = channels.get(b"Lcl Translation")
        if translation is not None:
            static = _p70_value(elem, b"Lcl Translation") or [0.0, 0.0, 0.0]
            # FBX units are Poser centimeters, on Poser's axes.
            found += [f"{axis}Tran {(v - s) * 10:+.1f} mm" for axis, v, s in zip("xyz", translation, static)
                      if abs(v - s) > _MOVED_EPS]
        rotation = channels.get(b"Lcl Rotation")
        if rotation is not None:
            static = _p70_value(elem, b"Lcl Rotation") or [0.0, 0.0, 0.0]
            found += [f"{axis}Rotate {v - s:+.1f}°" for axis, v, s in zip("xyz", rotation, static)
                      if abs(v - s) > _MOVED_EPS]
        scale = channels.get(b"Lcl Scaling")
        if scale is not None:
            static = _p70_value(elem, b"Lcl Scaling") or [1.0, 1.0, 1.0]
            if any(abs(v - s) > _MOVED_EPS for v, s in zip(scale, static)):
                ratios = [v / s if s else v for v, s in zip(scale, static)]
                if max(ratios) - min(ratios) <= _MOVED_EPS:
                    found.append(f"Scale {ratios[0] * 100:.0f}%")
                else:
                    found.append("Scale x/y/z " + "/".join(f"{r * 100:.0f}" for r in ratios) + "%")
        if found:
            out[mesh_of.get(mid, _name(elem))] = found
    return out


# Bones every Millennium 4 export has and no other tested figure does: on 2026-12-14 every FBX in
# Test_Poser_Assets/ was checked, and Mil3, LaFemme, Jessi, AnimeDoll, Futapen, NearMe and DawnSE
# have none of the jaw bones. Read from the skeleton rather than the morph names, so an export
# made with Poser's "Bake all morphs" (no shape keys at all) is recognized too.
MILLENNIUM4_BONES = frozenset({"lEye", "rEye", "upperJaw", "lowerJaw"})


def is_millennium4_skeleton(bone_names):
    """True if *bone_names* include every MILLENNIUM4_BONES bone (Victoria, Michael, Aiko, Hiro 4)."""
    return MILLENNIUM4_BONES <= set(bone_names)


def limb_names(root):
    """Names of every bone (limb Model) in a parsed FBX, conformed items' included."""
    return [_name(e) for e in _index(root).by_id.values() if _is_limb(e)]


def _frame0(graph, keep):
    out = {}
    for node_id, (model_id, prop) in graph.curve_node_target.items():
        if not keep(model_id):
            continue
        node_p70 = _first(graph.by_id[node_id], b"Properties70")
        values = []
        for channel in (b"d|X", b"d|Y", b"d|Z"):
            value = None
            curve = graph.curves.get(node_id, {}).get(channel)
            keys = _first(curve, b"KeyValueFloat") if curve is not None else None
            if keys is not None and len(keys.props[0]):
                value = float(keys.props[0][0])
            elif node_p70 is not None:
                p = next((e for e in node_p70.elems if e.props[0] == channel), None)
                value = float(p.props[4]) if p is not None else None
            values.append(value)
        if None not in values:
            out.setdefault(model_id, {})[prop] = values
    return out


# --- Plan / apply ---------------------------------------------------------------

@dataclass
class PoseBakePlan:
    """Everything apply_pose_bake() writes, computed without touching the tree."""
    array_writes: list = field(default_factory=list)   # (elem, new values)
    lcl_writes: list = field(default_factory=list)     # (Model elem, prop, [x, y, z])
    summary: dict = field(default_factory=dict)
    posed_values: dict = field(default_factory=dict)   # the pose baked in, figure and items


def _p70_value(elem, prop):
    """A Model's own Properties70 entry *prop* as a list of floats, or None if it isn't set."""
    p70 = _first(elem, b"Properties70")
    entry = next((e for e in (p70.elems if p70 is not None else ()) if e.props[0] == prop), None)
    return [float(x) for x in entry.props[4:]] if entry is not None else None


def _transform_tools(root, graph):
    """``(transform_data, world_matrices)`` for the importer's own transform math.

    ``transform_data(model_id, overrides)`` is the importer's preprocessed transform of a
    Model, with ``{Lcl prop: [x, y, z]}`` overrides; ``world_matrices(overrides)`` maps every
    Model uuid to its world matrix (FBX axes) with ``{uuid: overrides}`` applied.
    """
    from mathutils import Matrix
    from ..vendor.io_scene_fbx import import_fbx

    by_id = graph.by_id
    model_template = None
    definitions = _first(root, b"Definitions")
    for d in (definitions.elems if definitions is not None else ()):
        if d.id == b"ObjectType" and d.props[0] == b"Model":
            template = _first(d, b"PropertyTemplate")
            model_template = _first(template, b"Properties70") if template is not None else None

    def transform_data(model_id, overrides=None):
        elem = by_id[model_id]
        td = import_fbx.blen_read_object_transform_preprocess(
            (_first(elem, b"Properties70"), model_template), elem, Matrix(), True)
        if overrides:
            td = td._replace(**{_LCL_FIELDS[prop]: list(v) for prop, v in overrides.items()})
        return td

    def world_matrices(overrides):
        # Same composition as the importer: children inherit the parent's matrix
        # without its geometric transform.
        cache = {}

        def world(model_id):
            if model_id not in cache:
                td = transform_data(model_id, overrides.get(model_id))
                matrix, matrix_as_parent, _ = import_fbx.blen_read_object_transform_do(td)
                parent_id = graph.parent.get(model_id)
                parent_as_parent = world(parent_id)[1] if parent_id is not None else Matrix()
                cache[model_id] = (parent_as_parent @ matrix, parent_as_parent @ matrix_as_parent)
            return cache[model_id]

        return {mid: world(mid)[0] for mid, e in by_id.items() if e.id == b"Model"}

    return transform_data, world_matrices


def _lcl_values(transform_data, mid, local):
    """Lcl values that give Model *mid* the matrix *local* under its parent, or None if none can.

    *local* is relative to the parent and includes the Model's geometric transform, as
    world_matrices() composes it. Works through the Model's own pivots, pre/post rotations and
    rotation order. None means a shear, which Lcl values can't express (a non-uniform scale
    under a rotated parent).
    """
    import math
    from mathutils import Euler
    from ..vendor.io_scene_fbx import import_fbx

    td = transform_data(mid)
    geom = import_fbx.blen_read_object_transform_do(td)[2]
    base = local @ geom.inverted_safe()
    _, quat, scale = base.decompose()
    pre = Euler([math.radians(x) for x in td.pre_rot], 'XYZ').to_matrix()
    post = Euler([math.radians(x) for x in td.pst_rot], 'XYZ').to_matrix()
    # Pre @ R @ Post^-1 is the rotation the matrix shows.
    rotation = [math.degrees(a) for a in (pre.inverted() @ quat.to_matrix() @ post).to_euler(td.rot_ord)]
    values = {b"Lcl Translation": [0.0, 0.0, 0.0], b"Lcl Rotation": rotation, b"Lcl Scaling": list(scale)}
    # Lcl Translation is the outermost factor, so it is whatever the pivots leave over.
    at_origin = import_fbx.blen_read_object_transform_do(transform_data(mid, values))[1]
    values[b"Lcl Translation"] = list(base.translation - at_origin.translation)
    check = import_fbx.blen_read_object_transform_do(transform_data(mid, values))[0]
    if max(abs(a - b) for ra, rb in zip(check, local) for a, b in zip(ra, rb)) > 1e-3:
        return None
    return values


def _conform_reparented(graph, transform_data, world_matrices, posed_values, reparented, skipped):
    """Pose conform_to_figure()'s *reparented* bones in place: each moves with its figure bone.

    The figure bone's change from its zero pose, a rigid move about its own joint, is applied
    to the item bone's zero-pose matrix, and the result expressed under the item bone's own
    (posed) parent. Parents first, so a bone under another reparented one sees it placed.
    """
    from mathutils import Matrix

    def depth(mid):
        return 0 if mid not in graph.parent else 1 + depth(graph.parent[mid])

    static = world_matrices({})
    for level in sorted({depth(mid) for mid, _ in reparented}):
        posed = world_matrices(posed_values)
        for mid, src in reparented:
            if depth(mid) != level:
                continue
            parent_id = graph.parent.get(mid)
            parent_world = posed[parent_id] if parent_id is not None else Matrix()
            target = posed[src] @ static[src].inverted_safe() @ static[mid]
            values = _lcl_values(transform_data, mid, parent_world.inverted_safe() @ target)
            if values is None:
                skipped.append(f"conformed bone '{_name(graph.by_id[mid])}' (can't follow the figure's)")
                continue
            posed_values[mid] = values


def _place_props(graph, transform_data, parent_world, posed, plan):
    """Write each prop's Lcl values so it sits where Poser shows it, under its parent's new rest.

    *parent_world* maps a Model uuid to the world matrix it will have after the bake; *posed* has
    the props at their prop_frame0_values(). A prop already there is left alone.
    """
    from mathutils import Matrix
    from ..vendor.io_scene_fbx import import_fbx

    for mid, elem in graph.by_id.items():
        if not _is_prop(graph, mid):
            continue
        parent_id = graph.parent.get(mid)
        local = (parent_world(parent_id) if parent_id is not None else Matrix()).inverted_safe() @ posed[mid]
        current = import_fbx.blen_read_object_transform_do(transform_data(mid))[0]
        if max(abs(a - b) for ra, rb in zip(current, local) for a, b in zip(ra, rb)) <= _MOVED_EPS:
            continue
        values = _lcl_values(transform_data, mid, local)
        if values is None:
            plan.summary["skipped"].append(f"prop '{_name(elem)}' (can't express its Poser placement)")
            continue
        for prop, prop_values in values.items():
            plan.lcl_writes.append((elem, prop, prop_values))
        plan.summary["props_placed"].append(_name(elem))


def _skeletons(graph):
    """``{root limb uuid: [limb uuids]}``, one entry per skeleton in the file."""
    skeletons = {}
    for mid, elem in graph.by_id.items():
        if not _is_limb(elem):
            continue
        top = mid
        while top in graph.parent:
            top = graph.parent[top]
        skeletons.setdefault(top, []).append(mid)
    return skeletons


def joint_frames(root, posed_values=None):
    """Each figure bone's Poser joint frame at the rest the import will build; see joint_frames.py.

    ``{bone name: frame_record()}``, for the skeleton with the most bones (the figure; a
    conformed item's skeleton repeats its names). *posed_values* is what the rest-pose bake
    bakes in (plan_pose_bake()'s pose), or None when the rest stays the zero pose. Then a
    joint's frame is its parent's posed world rotation times its PreRotation, and its Poser
    rotation at rest is its frame-0 Lcl Rotation; without the bake, the zero-pose parent and
    identity. Call it before apply_pose_bake() rewrites the tree.
    """
    import math
    from mathutils import Euler
    from . import joint_frames as jf

    graph = _index(root)
    by_id = graph.by_id
    skeletons = _skeletons(graph)
    if not skeletons:
        return {}
    figure = skeletons[max(skeletons, key=lambda r: len(skeletons[r]))]
    transform_data, world_matrices = _transform_tools(root, graph)
    world = world_matrices(posed_values or {})

    out = {}
    for mid in figure:
        td = transform_data(mid)
        parent_id = graph.parent.get(mid)
        parent = np.array(world[parent_id].to_3x3()) if parent_id is not None else np.eye(3)
        pre = np.array(Euler([math.radians(x) for x in td.pre_rot], 'XYZ').to_matrix())
        J = jf.CONV @ jf.orthonormal(parent) @ pre
        order = jf.FBX_ORDER.get(int((_p70_value(by_id[mid], b"RotationOrder") or [0])[0]), "XYZ")
        q0 = (1.0, 0.0, 0.0, 0.0)
        rot = (posed_values or {}).get(mid, {}).get(b"Lcl Rotation")
        if rot is not None:
            q0 = tuple(jf.quat_from_matrix(jf.euler_matrix(rot, order)))
        out[_name(by_id[mid])] = jf.frame_record(J, order, q0)
    return out


def conform_to_figure(root, posed_values):
    """Give conformed items' skeletons the figure's pose; returns ``(posed values, conformed, reparented)``.

    Poser's FBX writes each conformed item (clothing, hair) as its own skeleton and, in the
    take, every one of its bones at zero, while in Poser those bones follow the figure's. Baked
    as written, the figure's legs bent to Aiko 4's stance while her socks stayed straight with
    pointed feet (toes 6.5 cm below hers). Nothing in the FBX links an item to its figure, so it
    goes by bone name: the skeleton with the most bones is the figure (the same rule the
    importer uses to pick the main armature), and a skeleton whose take rotations are all zero
    takes the figure's rotation and scale, and its translation change, bone by bone. A skeleton
    with any rotation of its own is posed independently and left alone. A bone whose rotation
    order differs from the figure's is skipped, since its Euler values would mean another turn.

    Values copy only between bones under the same-named parent. Poser conforms each body part
    to its ``conformingTarget`` wherever the item's CR2 hangs it, and shoes often hang their
    feet straight off BODY: AnimeDoll's socks and shoes do, so given the foot's local values
    they stayed 4.3 cm below her feet, which her hip lift had raised. Those bones keep their own
    take values here and are listed in *reparented* as ``(item bone uuid, figure bone uuid)``,
    for plan_pose_bake() to place in world space, rotation order regardless.

    *conformed* lists ``(bones matched, bones skipped)`` per skeleton that took the pose.
    """
    graph = _index(root)
    by_id = graph.by_id
    skeletons = _skeletons(graph)
    if len(skeletons) < 2:
        return posed_values, [], []

    def parent_name(mid):
        parent_id = graph.parent.get(mid)
        return _name(by_id[parent_id]) if parent_id is not None else None

    figure_root = max(skeletons, key=lambda r: len(skeletons[r]))
    figure = {_name(by_id[m]): m for m in skeletons[figure_root]}

    def own_rotation(mid):
        return any(abs(v) > _MOVED_EPS for v in posed_values.get(mid, {}).get(b"Lcl Rotation", ()))

    out = {mid: dict(values) for mid, values in posed_values.items()}
    conformed = []
    reparented = []
    for top, members in skeletons.items():
        if top == figure_root or any(own_rotation(m) for m in members):
            continue
        matched = skipped = 0
        for mid in members:
            src = figure.get(_name(by_id[mid]))
            if src is None or src not in posed_values:
                continue
            if parent_name(mid) != parent_name(src):
                reparented.append((mid, src))
                matched += 1
                continue
            if _p70_value(by_id[mid], b"RotationOrder") != _p70_value(by_id[src], b"RotationOrder"):
                skipped += 1
                continue
            source = posed_values[src]
            values = out.setdefault(mid, {})
            for prop in (b"Lcl Rotation", b"Lcl Scaling"):
                if prop in source:
                    values[prop] = list(source[prop])
            if b"Lcl Translation" in source:
                # The figure's change from its exported offset, not the offset itself: an item's
                # joints sit where its own skeleton puts them, close to the figure's but not equal.
                fig_rest = _p70_value(by_id[src], b"Lcl Translation") or [0.0, 0.0, 0.0]
                own = values.get(b"Lcl Translation") or _p70_value(by_id[mid], b"Lcl Translation") \
                    or [0.0, 0.0, 0.0]
                values[b"Lcl Translation"] = [o + p - r for o, p, r in
                                              zip(own, source[b"Lcl Translation"], fig_rest)]
            matched += 1
        if matched or skipped:
            conformed.append((matched, skipped))
    return out, conformed, reparented


def _wrong_side_bones(graph, static):
    """Uuids of the bones the zero pose has across the midline from their name and their weights.

    The same rule as mirror_wrong_side_bones() (LaFemme's lower lip and cheek bones), read
    from the file. The zero pose is symmetric, so a bone on the wrong side there is an export
    error, while a posed rest can carry a good bone across (A3_DeadRun.fbx's left collar,
    behind a twisted torso).
    """
    from ..vendor.io_scene_fbx.fbx_utils import array_to_matrix4
    from .naming import is_on_wrong_side, side_of

    by_id = graph.by_id
    sums = {}   # bone uuid -> [weighted sum of vertex X, total weight]
    for geom_id, geom in by_id.items():
        if geom.id != b"Geometry" or geom.props[2] != b"Mesh":
            continue
        vertices = np.asarray(_first(geom, b"Vertices").props[0], dtype=np.float64).reshape(-1, 3)
        for skin_id in graph.children.get(geom_id, ()):
            if by_id[skin_id].id != b"Deformer" or by_id[skin_id].props[2] != b"Skin":
                continue
            for cluster_id in graph.children.get(skin_id, ()):
                cluster = by_id[cluster_id]
                bone_id = next((b for b in graph.children.get(cluster_id, ()) if by_id[b].id == b"Model"), None)
                indexes, weights = _first(cluster, b"Indexes"), _first(cluster, b"Weights")
                if bone_id is None or indexes is None or weights is None:
                    continue
                weights = np.asarray(weights.props[0], dtype=np.float64)
                keep = weights >= 0.1   # compute_vertex_group_centroids() ignores weaker ones too
                if not keep.any():
                    continue
                link_elem, mesh_elem = _first(cluster, b"TransformLink"), _first(cluster, b"Transform")
                bind = array_to_matrix4(link_elem.props[0]) if link_elem is not None else static[bone_id]
                mesh_bind = bind @ array_to_matrix4(mesh_elem.props[0]) if mesh_elem is not None else bind
                row = np.array(mesh_bind)[0]
                x = vertices[np.asarray(indexes.props[0], dtype=np.int64)[keep]] @ row[:3] + row[3]
                total = sums.setdefault(bone_id, [0.0, 0.0])
                total[0] += float(x @ weights[keep])
                total[1] += float(weights[keep].sum())

    limb_children = {}
    for mid, parent_id in graph.parent.items():
        if _is_limb(by_id[mid]):
            limb_children.setdefault(parent_id, []).append(mid)
    wrong = []
    for mid, (x_sum, total_w) in sums.items():
        side = side_of(_name(by_id[mid]))
        # An only child sits on its parent's tail, which mirroring it would drag along.
        if side is None or len(limb_children.get(graph.parent.get(mid), ())) < 2:
            continue
        # 0.01 cm: the same 0.1 mm the armature-space check allows.
        if is_on_wrong_side(side, static[mid].translation.x, x_sum / total_w, tolerance=0.01):
            wrong.append(mid)
    return wrong


def _neck_posed_sideways(graph, static, posed):
    """True if the pose carries the figure's neck joint, or the one above it, off to a side."""
    skeletons = _skeletons(graph)
    if not skeletons:
        return False
    figure = max(skeletons.values(), key=len)
    necks = [m for m in figure if "neck" in _name(graph.by_id[m]).lower()]
    joints = necks + [m for m in figure if graph.parent.get(m) in necks]
    return any(abs(posed[m].translation.x - static[m].translation.x) > _NECK_SIDEWAYS for m in joints)


def plan_props_only(root):
    """A plan that moves only the props to where Poser shows them; every bone keeps its zero pose.

    Used by Auto-Detect to find props Poser moved off their zero placement
    (``summary["props_placed"]``): any there, and the figure's pose is baked as well, because
    Poser placed them for the posed figure. Placing props on an unposed figure doesn't work:
    AnimeDoll's zero pose sinks her 43 mm, and in AnimeDoll_Clothes.fbx, whose eye props hang
    off no bone, the eyes stayed 44 mm above her head. Left at zero, they stack in the middle
    of her face instead. With none moved, the plan writes nothing.
    """
    graph = _index(root)
    transform_data, world_matrices = _transform_tools(root, graph)
    static = world_matrices({})
    posed = world_matrices(prop_frame0_values(root))
    plan = PoseBakePlan(summary={
        "bones_moved": [], "bones_scaled": [], "conformed": [], "meshes": 0, "shape_keys": 0,
        "skipped": [], "posed_obj": None, "props_placed": [], "mirrored": [], "neck_sideways": False,
    })
    _place_props(graph, transform_data, lambda mid: static[mid], posed, plan)
    return plan


def plan_pose_bake(root, posed_obj=None):
    """Compute the bake for a parsed Poser FBX. Raises on anything unexpected; the tree is untouched.

    *posed_obj*, Poser's OBJ export of the same pose (``read_obj_vertices()``,
    Poser units), replaces the skinned vertices of the first mesh whose vertex
    count, or count of face vertices, it matches, if it lines up with the
    estimate; the outcome is in ``summary["posed_obj"]``.
    """
    import math
    from mathutils import Euler, Matrix, Vector
    from ..vendor.io_scene_fbx import import_fbx
    from ..vendor.io_scene_fbx.fbx_utils import array_to_matrix4, matrix4_to_array

    graph = _index(root)
    by_id = graph.by_id
    posed_values, conformed, reparented = conform_to_figure(root, frame0_values(root))
    transform_data, world_matrices = _transform_tools(root, graph)
    skipped = []
    _conform_reparented(graph, transform_data, world_matrices, posed_values, reparented, skipped)

    static = world_matrices({})
    # Props ride along in the world matrices; they aren't bones, so they stay out of posed_values.
    posed = world_matrices({**posed_values, **prop_frame0_values(root)})

    limbs = [mid for mid, e in by_id.items() if _is_limb(e)]
    # "Moved" means posed by its own channels, not carried along by a parent:
    # Aiko 3's 1.6 mm hip shift would otherwise count every bone in the figure.
    moved, scaled = [], []
    for mid in posed_values:
        static_local = import_fbx.blen_read_object_transform_do(transform_data(mid))[1]
        posed_local = import_fbx.blen_read_object_transform_do(transform_data(mid, posed_values[mid]))[1]
        if max(abs(a - b) for ra, rb in zip(static_local, posed_local) for a, b in zip(ra, rb)) > _MOVED_EPS:
            moved.append(_name(by_id[mid]))
            if (static_local.to_scale() - posed_local.to_scale()).length > _MOVED_EPS:
                scaled.append(_name(by_id[mid]))

    plan = PoseBakePlan(posed_values=posed_values, summary={
        # By name: a conformed item's bones repeat the figure's names.
        "bones_moved": sorted(set(moved)), "bones_scaled": sorted(set(scaled)), "conformed": conformed,
        "meshes": 0, "shape_keys": 0, "skipped": skipped, "posed_obj": None, "props_placed": [],
        # For the armature fixes after the import, which can't tell a posed joint from a wrong one.
        "mirrored": [], "neck_sideways": _neck_posed_sideways(graph, static, posed),
    })
    if not moved:
        # Nothing to bake. Leaving the bones alone also keeps binds exactly as exported; a prop
        # Poser moved off its zero still needs its own Lcl values.
        _place_props(graph, transform_data, lambda mid: static[mid], posed, plan)
        if posed_obj is not None:
            plan.summary["posed_obj"] = {"status": "unused", "parts": [],
                                         "message": "the figure is in its zero pose, so the FBX's mesh is already exact"}
        return plan

    # Poser's own binds are pure translations, and the importer orients leaf
    # bones (toes, eyes) from the bind rotation: rotated binds would point lToe
    # into the floor. Keeping them rotation-free means every later armature fix
    # sees the same kind of skeleton it always has.
    new_world = {mid: (Matrix.Translation(posed[mid].translation) if mid in limbs else static[mid])
                 for mid in posed}

    # Mirrored in the zero pose, then carried by the parent's pose: on a turned head, mirroring
    # the posed position would put the bone somewhere else entirely.
    for mid in _wrong_side_bones(graph, static):
        parent_id = graph.parent.get(mid)
        carry = posed[parent_id] @ static[parent_id].inverted_safe() if parent_id is not None else Matrix()
        shift = carry.to_3x3() @ Vector((-2.0 * static[mid].translation.x, 0.0, 0.0))
        new_world[mid] = Matrix.Translation(posed[mid].translation + shift)
        plan.summary["mirrored"].append(_name(by_id[mid]))

    for mid in limbs:
        parent_id = graph.parent.get(mid)
        parent_world = new_world[parent_id] if parent_id is not None else Matrix()
        local = parent_world.inverted_safe() @ new_world[mid]
        td = transform_data(mid)
        pre = Euler([math.radians(x) for x in td.pre_rot], 'XYZ').to_matrix()
        post = Euler([math.radians(x) for x in td.pst_rot], 'XYZ').to_matrix()
        # Pre @ R @ Post^-1 == I  ->  R = Pre^-1 @ Post (zero for Poser, where Pre == Post).
        rotation = [math.degrees(a) for a in (pre.inverted() @ post).to_euler(td.rot_ord)]
        # With R cancelling Pre/Post, the pivots cancel too and only the offsets remain.
        translation = [local.translation[i] - td.rot_ofs[i] - td.sca_ofs[i] for i in range(3)]
        new_values = {b"Lcl Translation": translation, b"Lcl Rotation": rotation,
                      b"Lcl Scaling": [1.0, 1.0, 1.0]}
        # Geometric transforms aren't inherited, so compare without them.
        _, check, _ = import_fbx.blen_read_object_transform_do(transform_data(mid, new_values))
        err = max(abs(a - b) for ra, rb in zip(check, local) for a, b in zip(ra, rb))
        if err > 1e-3:
            raise ValueError(f"bone '{_name(by_id[mid])}': can't express its new rest as Lcl values "
                             f"(off by {err:.4g}); unusual pivots or inherit type")
        for prop, values in new_values.items():
            plan.lcl_writes.append((by_id[mid], prop, values))

    # After the limbs: a prop's parent bone loses its posed rotation in the rotation-free rest, so
    # the prop is re-solved against the new rest even when Poser left it at zero, to keep the
    # bone's turn (Aiko 4's hair moves 0.3 mm with her head's).
    _place_props(graph, transform_data, lambda mid: new_world[mid], posed, plan)

    mesh_counts = []    # vertex counts of the skinned meshes, for the posed-OBJ report
    for geom_id, geom in by_id.items():
        if geom.id != b"Geometry" or geom.props[2] != b"Mesh":
            continue
        skins = [k for k in graph.children.get(geom_id, ())
                 if by_id[k].id == b"Deformer" and by_id[k].props[2] == b"Skin"]
        if not skins:
            continue
        vertices_elem = _first(geom, b"Vertices")
        vertices = np.asarray(vertices_elem.props[0], dtype=np.float64).reshape(-1, 3)
        mesh_counts.append(len(vertices))

        clusters = []
        cluster_bones = []      # bone uuid per entry of clusters, for the posed-OBJ report
        # The root (BODY) is no joint in Poser; see assign_root_only_vertices(), which already
        # gave the vertices weighted only to it a bone. The importer makes no vertex group for
        # it, and skinned as a joint that never moves it held AnimeDoll's shoe tops on the
        # floor while her feet rose 4.3 cm, so it's left out here too.
        for skin_id in skins:
            for cluster_id in graph.children.get(skin_id, ()):
                cluster = by_id[cluster_id]
                if cluster.id != b"Deformer" or cluster.props[2] != b"Cluster":
                    continue
                bone_id = next((b for b in graph.children.get(cluster_id, ()) if by_id[b].id == b"Model"), None)
                if bone_id is None:
                    raise ValueError(f"skin cluster '{_name(cluster)}' isn't linked to a bone")
                link_elem = _first(cluster, b"TransformLink")
                mesh_elem = _first(cluster, b"Transform")
                bind = array_to_matrix4(link_elem.props[0]) if link_elem is not None else static[bone_id]
                to_bone = array_to_matrix4(mesh_elem.props[0]) if mesh_elem is not None else Matrix()
                mesh_bind = bind @ to_bone
                deform = posed[bone_id] @ bind.inverted_safe()
                deform_mesh = np.array(mesh_bind.inverted_safe() @ deform @ mesh_bind)[:3]
                indexes, weights = _first(cluster, b"Indexes"), _first(cluster, b"Weights")
                if indexes is not None and weights is not None and _is_limb(by_id[bone_id]):
                    clusters.append((indexes.props[0], weights.props[0], deform_mesh))
                    cluster_bones.append(bone_id)
                rebound = new_world[bone_id]
                if link_elem is not None:
                    plan.array_writes.append((link_elem, matrix4_to_array(rebound)))
                if mesh_elem is not None:
                    plan.array_writes.append((mesh_elem, matrix4_to_array(rebound.inverted_safe() @ mesh_bind)))
                else:
                    plan.summary["skipped"].append(f"cluster '{_name(cluster)}' has no Transform")

        skin = blend_skin_matrices(len(vertices), clusters)
        skinned = apply_affine(skin, vertices)

        for layer in geom.elems:
            if layer.id != b"LayerElementNormal":
                continue
            mapping = _first(layer, b"MappingInformationType")
            reference = _first(layer, b"ReferenceInformationType")
            normals_elem = _first(layer, b"Normals")
            if (mapping is None or mapping.props[0] not in (b"ByVertice", b"ByVertex")
                    or (reference is not None and reference.props[0] != b"Direct") or normals_elem is None):
                plan.summary["skipped"].append(
                    f"normals of '{_name(geom)}' ({mapping.props[0].decode() if mapping else '?'} mapping)")
                continue
            normals = np.asarray(normals_elem.props[0], dtype=np.float64).reshape(-1, 3)
            plan.array_writes.append((normals_elem, apply_normal(skin, normals).ravel()))

        # Shape keys: Geometry(Shape) -> BlendShapeChannel -> BlendShape -> this Geometry.
        # Shape Normals aren't touched: the importer never reads them.
        dialed = []     # (indexes, posed deltas, value) for rest_from_posed()
        for blend_id in graph.children.get(geom_id, ()):
            if by_id[blend_id].id != b"Deformer" or by_id[blend_id].props[2] != b"BlendShape":
                continue
            for channel_id in graph.children.get(blend_id, ()):
                # Read as the importer reads it: a missing DeformPercent means fully on.
                percent = _first(by_id[channel_id], b"DeformPercent")
                value = float(percent.props[0]) / 100.0 if percent is not None else 1.0
                for shape_id in graph.children.get(channel_id, ()):
                    shape = by_id[shape_id]
                    if shape.id != b"Geometry" or shape.props[2] != b"Shape":
                        continue
                    shape_indexes, shape_vertices = _first(shape, b"Indexes"), _first(shape, b"Vertices")
                    if shape_indexes is None or shape_vertices is None or not len(shape_indexes.props[0]):
                        continue
                    idx = np.asarray(shape_indexes.props[0], dtype=np.int64)
                    deltas = np.asarray(shape_vertices.props[0], dtype=np.float64).reshape(-1, 3)
                    posed_deltas = apply_linear(skin[idx], deltas)
                    plan.array_writes.append((shape_vertices, posed_deltas.ravel()))
                    dialed.append((idx, posed_deltas, value))
                    plan.summary["shape_keys"] += 1

        new_vertices = skinned
        obj_rows = None     # which of this mesh's vertices the OBJ's rows are
        if posed_obj is not None and plan.summary["posed_obj"] is None:
            if len(posed_obj) == len(vertices):
                obj_rows = np.arange(len(vertices))
            else:
                pvi = _first(geom, b"PolygonVertexIndex")
                used = face_vertices(pvi.props[0]) if pvi is not None else np.empty(0, dtype=np.int64)
                if len(used) == len(posed_obj):
                    obj_rows = used
                mesh_counts[-1] = f"{len(vertices)} ({len(used)} in faces)"
        if obj_rows is not None:
            model_id = next((m for m, kids in graph.children.items()
                             if geom_id in kids and by_id[m].id == b"Model"), None)
            mesh_world = np.array(static[model_id]) if model_id is not None else np.eye(4)
            world = np.asarray(posed_obj) * POSER_UNIT_CM
            local = (world - mesh_world[:3, 3]) @ np.linalg.inv(mesh_world[:3, :3]).T
            # Compare like with like: the OBJ has the dialed morphs applied.
            predicted = rest_from_posed(skinned, ((i, -d, v) for i, d, v in dialed))
            dist = np.linalg.norm(local - predicted[obj_rows], axis=1)
            parts = {}
            for c, d in zip(dominant_cluster(len(vertices), clusters)[obj_rows], dist):
                name = _name(by_id[cluster_bones[c]]) if c >= 0 else "(unweighted)"
                parts[name] = max(parts.get(name, 0.0), float(d))
            report = {"mesh": _name(geom), "verts": len(obj_rows),
                      "parts": sorted(((n, d * 10) for n, d in parts.items()), key=lambda x: -x[1])}
            why = posed_obj_mismatch(local, predicted[obj_rows])
            if why is None:
                # Vertices the OBJ doesn't list (loose ones, deleted after import) keep the estimate.
                posed_full = predicted.copy()
                posed_full[obj_rows] = local
                new_vertices = rest_from_posed(posed_full, dialed)
                report.update(status="used", max_mm=float(dist.max()) * 10,
                              over_1mm=int((dist > _OBJ_NEAR).sum()))
            else:
                report.update(status="refused", message=why)
            plan.summary["posed_obj"] = report
        plan.array_writes.append((vertices_elem, new_vertices.ravel()))
        plan.summary["meshes"] += 1

    objects = _first(root, b"Objects")
    for pose in objects.elems:
        if pose.id != b"Pose" or len(pose.props) < 3 or pose.props[2] != b"BindPose":
            continue
        for pose_node in pose.elems:
            if pose_node.id != b"PoseNode":
                continue
            node, matrix = _first(pose_node, b"Node"), _first(pose_node, b"Matrix")
            if node is not None and matrix is not None and node.props[0] in limbs:
                plan.array_writes.append((matrix, matrix4_to_array(new_world[node.props[0]])))
    if posed_obj is not None and plan.summary["posed_obj"] is None:
        plan.summary["posed_obj"] = {
            "status": "refused", "parts": [],
            "message": f"no skinned mesh has its {len(posed_obj)} vertices "
                       f"(this FBX's: {', '.join(str(n) for n in mesh_counts) or 'none'})"}
    return plan


def apply_pose_bake(plan):
    """Write a plan from plan_pose_bake() into the tree. Returns the plan's summary."""
    from ..vendor.io_scene_fbx import data_types
    from ..vendor.io_scene_fbx.parse_fbx import FBXElem

    for elem, values in plan.array_writes:
        old = elem.props[0]
        typecode = old.typecode if isinstance(old, array.array) else 'd'
        elem.props[0] = array.array(typecode, [float(v) for v in values])
    for model, prop, values in plan.lcl_writes:
        p70 = _first(model, b"Properties70")
        p = next((e for e in p70.elems if e.props[0] == prop), None)
        if p is None:
            # Poser omits Lcl Rotation on bones that aren't rotated at rest (the feet, for one).
            p70.elems.append(FBXElem(b"P", [prop, prop, b"", b"A", *values],
                                     bytes((data_types.STRING,) * 4 + (data_types.FLOAT64,) * 3), []))
        else:
            p.props[4:7] = list(values)
    return plan.summary


def assign_root_only_vertices(root):
    """Weight the vertices Poser weights only to a figure's root to their neighbors' bone, in place.

    Poser's export weights some vertices to the root (BODY): the falloff toward a body part's
    parent, where BODY is the parent, though BODY has no geometry in Poser and a body part's
    move carries its whole group. The importer makes no vertex group for the root, so a
    vertex weighted only to it ends up in none and stays behind when the skeleton is posed:
    82 at the top of AnimeDoll's shoes, which hang their feet off BODY. Each is added, at full
    weight, to the cluster (bone) most of its mesh neighbors belong to. Partly root-weighted
    vertices are left alone; Blender normalizes their other weights.

    Returns ``{mesh name: (vertices assigned, vertices left: no weighted neighbor)}``.
    """
    graph = _index(root)
    by_id = graph.by_id
    writes = []
    out = {}
    for geom_id, geom in by_id.items():
        if geom.id != b"Geometry" or geom.props[2] != b"Mesh":
            continue
        limb_clusters, root_weighted = [], None
        n_verts = len(_first(geom, b"Vertices").props[0]) // 3
        for skin_id in graph.children.get(geom_id, ()):
            if by_id[skin_id].id != b"Deformer" or by_id[skin_id].props[2] != b"Skin":
                continue
            for cluster_id in graph.children.get(skin_id, ()):
                cluster = by_id[cluster_id]
                indexes, weights = _first(cluster, b"Indexes"), _first(cluster, b"Weights")
                bone_id = next((b for b in graph.children.get(cluster_id, ()) if by_id[b].id == b"Model"), None)
                if bone_id is None or indexes is None or weights is None:
                    continue
                if _is_limb(by_id[bone_id]):
                    limb_clusters.append((indexes, weights))
                    continue
                if root_weighted is None:
                    root_weighted = np.zeros(n_verts, dtype=bool)
                w = np.asarray(weights.props[0], dtype=np.float64)
                root_weighted[np.asarray(indexes.props[0], dtype=np.int64)[w > _MIN_TOTAL_WEIGHT]] = True
        if root_weighted is None or not limb_clusters:
            continue
        dominant = dominant_cluster(n_verts, [(i.props[0], w.props[0], None) for i, w in limb_clusters])
        missing = root_weighted & (dominant < 0)
        if not missing.any():
            continue
        pvi = _first(geom, b"PolygonVertexIndex")
        edges = polygon_edges(pvi.props[0]) if pvi is not None else np.empty((0, 2), dtype=np.int64)
        spread = spread_to_neighbors(dominant, missing, edges)
        assigned = missing & (spread >= 0)
        for k, (indexes, weights) in enumerate(limb_clusters):
            new = np.flatnonzero(assigned & (spread == k))
            if len(new):
                writes.append((indexes, [*indexes.props[0], *new.tolist()]))
                writes.append((weights, [*weights.props[0], *([1.0] * len(new))]))
        model_id = next((m for m, kids in graph.children.items()
                         if geom_id in kids and by_id[m].id == b"Model"), None)
        name = _name(by_id[model_id]) if model_id is not None else _name(geom)
        out[name] = (int(assigned.sum()), int((missing & ~assigned).sum()))
    # Every array is built before any is swapped in, so a failure leaves the tree as exported.
    built = []
    for elem, values in writes:
        old = elem.props[0]
        typecode = old.typecode if isinstance(old, array.array) else ('i' if elem.id == b"Indexes" else 'd')
        built.append((elem, array.array(typecode, values)))
    for elem, values in built:
        elem.props[0] = values
    return out


@dataclass
class PoseBakeResult:
    summary: dict = None
    error: Exception = None
    # True if the figure's pose went into the rest pose (Force On, or Auto-Detect on a
    # Millennium 4 skeleton or moved props); meaningless if error is set.
    baked: bool = False
    # Why Auto-Detect baked: "millennium4", or "props" (with the props' names in
    # summary["props_placed"]); "" when it kept the zero pose, or for Force On / Off.
    auto_reason: str = ""
    # Auto-Detect found neither, so the figure kept its zero pose.
    auto_kept_zero: bool = False
    traceback: str = ""
    # What happened to the posed OBJ, None if none was given; set even when it couldn't
    # be read: {"status": "used"/"refused"/"unused", "message"/"max_mm"..., "parts": [...]}.
    posed_obj: dict = None
    # joint_frames() of the figure at the rest the import builds, for JCM drivers; empty
    # with joint_frames_error set if they couldn't be read (the import goes on without).
    joint_frames: dict = field(default_factory=dict)
    joint_frames_error: str = ""
    # assign_root_only_vertices()'s result, or its error; the import goes on either way.
    root_only: dict = field(default_factory=dict)
    root_only_error: str = ""
    # root_placement()'s result, or its error: the figure placement the import leaves out.
    root_placement: dict = field(default_factory=dict)
    root_placement_error: str = ""


@contextlib.contextmanager
def poser_pose_baked(mode, posed_obj_path=""):
    """While active, every vendored ``parse_fbx.parse`` call bakes Poser's pose into the parsed tree.

    *mode* is the import's **Use Poser Pose as Rest** setting:

    - ``'AUTO'`` bakes the figure's pose into a Millennium 4 skeleton
      (is_millennium4_skeleton()), whose zero pose is wrong (pointed feet, Victoria 4's eyes
      on Aiko 4 and Hiro 4), and into any figure with props Poser moved for the pose
      (plan_props_only(); AnimeDoll's eyes). Other figures keep their zero pose: there
      Poser's default pose is a stance users mostly don't want as rest (LaFemme's bent knees,
      Jessi's arms; owner, 2026-12-14).
    - ``'ON'`` bakes any figure's pose; ``'OFF'`` changes nothing, props included.

    Either way ``result.joint_frames`` gets the figure's joint frames (joint_frames()) for
    the rest the import builds, and vertices weighted only to a figure's root get a bone
    (assign_root_only_vertices(), first, so the bake skins them too), and
    ``result.root_placement`` gets the figure placement the import leaves out
    (root_placement()), in every mode.

    *posed_obj_path* is an optional OBJ Poser exported in the same pose; see
    plan_pose_bake(). It's read only when the pose is baked. One that can't be read is
    reported in ``result.posed_obj`` and the bake goes ahead with skinning alone.

    The vendored importer's load() parses the file itself, and editing the
    vendored copy to add a hook was ruled out (owner, 2026-12-04: it stays as
    shipped), so the module's ``parse`` is swapped for the duration of the
    load() call and always restored.

    load() wraps parse() in ``except Exception`` and would report any error
    here as "Couldn't open file", so planning errors are caught in the wrapper
    instead: the tree is still untouched at that point, the import goes ahead
    unbaked, and the caller reports ``result.error``. A failure while writing
    the plan isn't caught; it cancels the import rather than letting a
    half-rewritten file through.
    """
    if mode not in ('AUTO', 'ON', 'OFF'):
        raise ValueError(f"unknown Use Poser Pose as Rest mode {mode!r}")
    result = PoseBakeResult()

    def read_posed_obj():
        try:
            return read_obj_vertices(posed_obj_path)
        except (OSError, ValueError) as exc:
            result.posed_obj = {"status": "refused", "parts": [], "message": f"couldn't read it: {exc}"}
            return None

    from ..vendor.io_scene_fbx import parse_fbx
    original_parse = parse_fbx.parse

    def read_frames(root, posed_values):
        # Before the bake rewrites Lcl values; a failure only costs the JCM drivers.
        try:
            result.joint_frames = joint_frames(root, posed_values)
        except Exception as exc:
            result.joint_frames_error = f"{type(exc).__name__}: {exc}"

    def parse_and_bake(*args, **kwargs):
        root, version = original_parse(*args, **kwargs)
        try:
            result.root_only = assign_root_only_vertices(root)
        except Exception as exc:
            # Planned before any write, so the tree is as exported; reported by the operator.
            result.root_only_error = f"{type(exc).__name__}: {exc}"
        try:
            result.root_placement = root_placement(root)
        except Exception as exc:
            # Read-only; only the warning is lost.
            result.root_placement_error = f"{type(exc).__name__}: {exc}"
        if mode == 'OFF':
            read_frames(root, None)
            return root, version
        try:
            bake_pose = mode == 'ON'
            plan = None
            if mode == 'AUTO':
                if is_millennium4_skeleton(limb_names(root)):
                    bake_pose, result.auto_reason = True, "millennium4"
                else:
                    plan = plan_props_only(root)
                    if plan.summary["props_placed"]:
                        bake_pose, result.auto_reason = True, "props"
                        props_moved = plan.summary["props_placed"]
                result.auto_kept_zero = not bake_pose
            posed_obj = None
            if posed_obj_path and bake_pose:
                posed_obj = read_posed_obj()
            elif posed_obj_path:
                result.posed_obj = {
                    "status": "unused", "parts": [],
                    "message": "Auto-Detect keeps the zero pose on this figure (not Millennium 4, "
                               "no props Poser moved); set Use Poser Pose as Rest to Force On to use it",
                }
            if bake_pose:
                plan = plan_pose_bake(root, posed_obj)
                if result.auto_reason == "props" and not plan.summary["props_placed"]:
                    # Props carried by their bone into place need no Lcl write of their
                    # own, so the full plan doesn't list them; the report still should.
                    plan.summary["props_placed"] = props_moved
        except Exception as exc:
            result.error = exc
            result.traceback = traceback.format_exc()
            read_frames(root, None)
            return root, version
        read_frames(root, plan.posed_values if plan.summary.get("bones_moved") else None)
        result.summary = apply_pose_bake(plan)
        result.baked = bake_pose
        if plan.summary.get("posed_obj") is not None:
            result.posed_obj = plan.summary["posed_obj"]
        return root, version

    parse_fbx.parse = parse_and_bake
    try:
        yield result
    finally:
        parse_fbx.parse = original_parse
