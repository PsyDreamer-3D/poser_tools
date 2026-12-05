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
    mesh, the root) aren't part of the pose this pass bakes.
    """
    graph = _index(root)
    out = {}
    for node_id, (model_id, prop) in graph.curve_node_target.items():
        if not _is_limb(graph.by_id[model_id]):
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


def plan_pose_bake(root):
    """Compute the bake for a parsed Poser FBX. Raises on anything unexpected; the tree is untouched."""
    import math
    from mathutils import Euler, Matrix
    from ..vendor.io_scene_fbx import import_fbx
    from ..vendor.io_scene_fbx.fbx_utils import array_to_matrix4, matrix4_to_array

    graph = _index(root)
    by_id = graph.by_id
    posed_values = frame0_values(root)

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

    static = world_matrices({})
    posed = world_matrices(posed_values)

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

    plan = PoseBakePlan(summary={
        "bones_moved": sorted(moved), "bones_scaled": sorted(scaled),
        "meshes": 0, "shape_keys": 0, "skipped": [],
    })
    if not moved:
        # Nothing to bake. Leaving the tree alone also keeps binds exactly as exported.
        return plan

    # Poser's own binds are pure translations, and the importer orients leaf
    # bones (toes, eyes) from the bind rotation: rotated binds would point lToe
    # into the floor. Keeping them rotation-free means every later armature fix
    # sees the same kind of skeleton it always has.
    new_world = {mid: (Matrix.Translation(posed[mid].translation) if mid in limbs else static[mid])
                 for mid in posed}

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

    for geom_id, geom in by_id.items():
        if geom.id != b"Geometry" or geom.props[2] != b"Mesh":
            continue
        skins = [k for k in graph.children.get(geom_id, ())
                 if by_id[k].id == b"Deformer" and by_id[k].props[2] == b"Skin"]
        if not skins:
            continue
        vertices_elem = _first(geom, b"Vertices")
        vertices = np.asarray(vertices_elem.props[0], dtype=np.float64).reshape(-1, 3)

        clusters = []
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
                if indexes is not None and weights is not None:
                    clusters.append((indexes.props[0], weights.props[0], deform_mesh))
                rebound = new_world[bone_id]
                if link_elem is not None:
                    plan.array_writes.append((link_elem, matrix4_to_array(rebound)))
                if mesh_elem is not None:
                    plan.array_writes.append((mesh_elem, matrix4_to_array(rebound.inverted_safe() @ mesh_bind)))
                else:
                    plan.summary["skipped"].append(f"cluster '{_name(cluster)}' has no Transform")

        skin = blend_skin_matrices(len(vertices), clusters)
        plan.array_writes.append((vertices_elem, apply_affine(skin, vertices).ravel()))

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
        for blend_id in graph.children.get(geom_id, ()):
            if by_id[blend_id].id != b"Deformer" or by_id[blend_id].props[2] != b"BlendShape":
                continue
            for channel_id in graph.children.get(blend_id, ()):
                for shape_id in graph.children.get(channel_id, ()):
                    shape = by_id[shape_id]
                    if shape.id != b"Geometry" or shape.props[2] != b"Shape":
                        continue
                    shape_indexes, shape_vertices = _first(shape, b"Indexes"), _first(shape, b"Vertices")
                    if shape_indexes is None or shape_vertices is None or not len(shape_indexes.props[0]):
                        continue
                    idx = np.asarray(shape_indexes.props[0], dtype=np.int64)
                    deltas = np.asarray(shape_vertices.props[0], dtype=np.float64).reshape(-1, 3)
                    plan.array_writes.append((shape_vertices, apply_linear(skin[idx], deltas).ravel()))
                    plan.summary["shape_keys"] += 1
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


@dataclass
class PoseBakeResult:
    summary: dict = None
    error: Exception = None
    traceback: str = ""


@contextlib.contextmanager
def poser_pose_baked(enabled):
    """While active, every vendored ``parse_fbx.parse`` call bakes Poser's pose into the parsed tree.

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
    result = PoseBakeResult()
    if not enabled:
        yield result
        return

    from ..vendor.io_scene_fbx import parse_fbx
    original_parse = parse_fbx.parse

    def parse_and_bake(*args, **kwargs):
        root, version = original_parse(*args, **kwargs)
        try:
            plan = plan_pose_bake(root)
        except Exception as exc:
            result.error = exc
            result.traceback = traceback.format_exc()
            return root, version
        result.summary = apply_pose_bake(plan)
        return root, version

    parse_fbx.parse = parse_and_bake
    try:
        yield result
    finally:
        parse_fbx.parse = original_parse
