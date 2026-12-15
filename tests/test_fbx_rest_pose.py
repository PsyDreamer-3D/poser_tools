# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: .venv/bin/python -m pytest tests/

Covers the pure-numpy skinning helpers and frame-0 extraction of
core/fbx_rest_pose.py. The tree bake itself needs Blender (mathutils and the
vendored importer); it's checked headless against Test_Poser_Assets/.
"""

import array
import importlib.util
import pathlib
from collections import namedtuple

import numpy as np
import pytest

_path = pathlib.Path(__file__).parents[1] / "poser_tools" / "core" / "fbx_rest_pose.py"
_spec = importlib.util.spec_from_file_location("fbx_rest_pose", _path)
rp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rp)

IDENTITY = np.hstack([np.eye(3), np.zeros((3, 1))])


def rot_z(deg, translation=(0.0, 0.0, 0.0)):
    a = np.radians(deg)
    m = np.array([[np.cos(a), -np.sin(a), 0.0], [np.sin(a), np.cos(a), 0.0], [0.0, 0.0, 1.0]])
    return np.hstack([m, np.array(translation, dtype=float)[:, None]])


def test_partial_weight_total_is_normalized_to_rigid_transform():
    m = rot_z(30, (1.0, 2.0, 3.0))
    blended = rp.blend_skin_matrices(1, [([0], [0.5], m)])
    np.testing.assert_allclose(blended[0], m, atol=1e-12)


def test_unweighted_vertices_are_left_alone():
    blended = rp.blend_skin_matrices(3, [([1], [1.0], rot_z(90))])
    np.testing.assert_allclose(blended[0], IDENTITY)
    np.testing.assert_allclose(blended[2], IDENTITY)


def test_negligible_weight_counts_as_unweighted():
    blended = rp.blend_skin_matrices(1, [([0], [1e-6], rot_z(90))])
    np.testing.assert_allclose(blended[0], IDENTITY)


def test_two_bone_even_blend_is_the_average():
    a, b = rot_z(0, (2.0, 0.0, 0.0)), rot_z(0, (0.0, 4.0, 0.0))
    blended = rp.blend_skin_matrices(1, [([0], [0.5], a), ([0], [0.5], b)])
    np.testing.assert_allclose(blended[0], (a + b) / 2)


def test_points_get_translation_deltas_do_not():
    m = rot_z(90, (10.0, 0.0, 0.0))[None]
    point = np.array([[1.0, 0.0, 0.0]])
    np.testing.assert_allclose(rp.apply_affine(m, point), [[10.0, 1.0, 0.0]], atol=1e-12)
    np.testing.assert_allclose(rp.apply_linear(m, point), [[0.0, 1.0, 0.0]], atol=1e-12)


def test_normals_stay_unit_length_under_eye_scale():
    m = np.hstack([np.eye(3) * 1.75, np.zeros((3, 1))])[None].repeat(2, axis=0)
    normals = np.array([[0.0, 0.0, 1.0], [0.6, 0.8, 0.0]])
    np.testing.assert_allclose(rp.apply_normal(m, normals), normals, atol=1e-12)


def test_normals_follow_a_nonuniform_scale_like_a_surface():
    # Stretching X flattens a 45-degree surface, so its normal tips toward Y.
    m = np.diag([2.0, 1.0, 1.0])
    m = np.hstack([m, np.zeros((3, 1))])[None]
    n = rp.apply_normal(m, np.array([[np.sqrt(0.5), np.sqrt(0.5), 0.0]]))
    np.testing.assert_allclose(n, [[1 / np.sqrt(5), 2 / np.sqrt(5), 0.0]], atol=1e-12)


# --- frame0_values on a hand-built tree (same shape as the vendored FBXElem) ---

Elem = namedtuple("Elem", ("id", "props", "props_type", "elems"))


def elem(id_, *props, children=()):
    return Elem(id_, list(props), b"", list(children))


def p70(*entries):
    return elem(b"Properties70", children=[elem(b"P", name, b"", b"", b"A", *values)
                                          for name, values in entries])


def tree():
    foot = elem(b"Model", 10, b"Left_Foot\x00\x01Model", b"Limb")
    mesh = elem(b"Model", 20, b"Figure\x00\x01Model", b"Mesh")
    rot_node = elem(b"AnimationCurveNode", 30, b"R", b"", children=[p70((b"d|X", [5.0]), (b"d|Y", [6.0]), (b"d|Z", [7.0]))])
    curve_x = elem(b"AnimationCurve", 31, b"", b"", children=[elem(b"KeyValueFloat", [-20.0, 0.0])])
    mesh_node = elem(b"AnimationCurveNode", 40, b"T", b"", children=[p70((b"d|X", [1.0]), (b"d|Y", [1.0]), (b"d|Z", [1.0]))])
    objects = elem(b"Objects", children=[foot, mesh, rot_node, curve_x, mesh_node])
    connections = elem(b"Connections", children=[
        elem(b"C", b"OP", 30, 10, b"Lcl Rotation"),
        elem(b"C", b"OP", 31, 30, b"d|X"),
        elem(b"C", b"OP", 40, 20, b"Lcl Translation"),
    ])
    return elem(b"", children=[objects, connections])


def test_curve_key_wins_and_missing_curves_fall_back_to_node_defaults():
    assert rp.frame0_values(tree()) == {10: {b"Lcl Rotation": [-20.0, 6.0, 7.0]}}


def test_non_limb_models_are_ignored():
    assert 20 not in rp.frame0_values(tree())


# --- conform_to_figure: conformed items take the figure's pose by bone name ---

def skeleton(root_id, bones, rot_order=None):
    """A Root model plus a chain of limbs; *bones* is [(uuid, name, Lcl Translation)]."""
    models = [elem(b"Model", root_id, b"Body\x00\x01Model", b"Root")]
    links = []
    parent = root_id
    for uuid, name, translation in bones:
        props = [(b"Lcl Translation", translation)]
        if rot_order is not None:
            props.append((b"RotationOrder", [rot_order]))
        models.append(elem(b"Model", uuid, name.encode() + b"\x00\x01Model", b"Limb", children=[p70(*props)]))
        links.append(elem(b"C", b"OO", uuid, parent))
        parent = uuid
    return models, links


def two_skeletons(item_rot_order=None):
    fig, fig_links = skeleton(1, [(10, "Hip", [0.0, 100.0, 0.0]), (11, "Left_Shin", [10.0, -50.0, 0.0]),
                                  (12, "Left_Foot", [0.0, -40.0, 0.0])])
    item, item_links = skeleton(2, [(20, "Hip", [0.0, 101.0, 0.0]), (21, "Left_Shin", [10.0, -51.0, 0.0]),
                                    (22, "Left_Foot", [0.0, -40.0, 0.0])],
                                rot_order=item_rot_order)
    return elem(b"", children=[elem(b"Objects", children=fig + item),
                               elem(b"Connections", children=fig_links + item_links)])


FIGURE_POSE = {
    10: {b"Lcl Translation": [0.0, 100.5, 0.0], b"Lcl Rotation": [0.0, 0.0, 0.0]},
    11: {b"Lcl Rotation": [3.0, 0.0, 0.0]},
    12: {b"Lcl Rotation": [-20.0, -10.0, 0.0], b"Lcl Scaling": [1.0, 1.0, 1.0]},
}


def test_a_zero_posed_item_takes_the_figures_pose_by_bone_name():
    posed = {**FIGURE_POSE, 20: {b"Lcl Rotation": [0.0, 0.0, 0.0]}, 22: {b"Lcl Rotation": [0.0, 0.0, 0.0]}}
    out, conformed, reparented = rp.conform_to_figure(two_skeletons(), posed)
    assert out[21][b"Lcl Rotation"] == [3.0, 0.0, 0.0]
    assert out[22][b"Lcl Rotation"] == [-20.0, -10.0, 0.0]
    assert out[22][b"Lcl Scaling"] == [1.0, 1.0, 1.0]
    # The figure's hip moved 0.5 from its own offset; the item's moves by the same from its own.
    assert out[20][b"Lcl Translation"] == [0.0, 101.5, 0.0]
    assert conformed == [(3, 0)] and reparented == []
    assert posed[22][b"Lcl Rotation"] == [0.0, 0.0, 0.0]     # the input is left alone


def test_an_item_with_its_own_rotation_is_left_alone():
    posed = {**FIGURE_POSE, 22: {b"Lcl Rotation": [5.0, 0.0, 0.0]}}
    out, conformed, reparented = rp.conform_to_figure(two_skeletons(), posed)
    assert out[22][b"Lcl Rotation"] == [5.0, 0.0, 0.0]
    assert conformed == [] and reparented == []


def test_a_bone_with_another_rotation_order_is_skipped():
    posed = dict(FIGURE_POSE)
    out, conformed, reparented = rp.conform_to_figure(two_skeletons(item_rot_order=3), posed)
    assert not {20, 21, 22} & set(out)
    assert conformed == [(0, 3)]      # reported, so the import can say which bones it left out


def shoe_skeletons():
    """The figure's foot under its shin; the shoe's straight under its hip, as AnimeDoll's shoes hang them."""
    fig, fig_links = skeleton(1, [(10, "Hip", [0.0, 100.0, 0.0]), (11, "Left_Shin", [10.0, -50.0, 0.0]),
                                  (12, "Left_Foot", [0.0, -40.0, 0.0])])
    shoe, shoe_links = skeleton(2, [(20, "Hip", [0.0, 100.0, 0.0]), (22, "Left_Foot", [10.0, -90.0, 0.0])],
                                rot_order=3)
    return elem(b"", children=[elem(b"Objects", children=fig + shoe),
                               elem(b"Connections", children=fig_links + shoe_links)])


def test_a_bone_under_another_parent_is_left_for_world_space():
    posed = {**FIGURE_POSE, 22: {b"Lcl Translation": [10.0, -90.0, 0.0]}}
    out, conformed, reparented = rp.conform_to_figure(shoe_skeletons(), posed)
    # Not copied (local values mean another thing under another parent) and placed by
    # plan_pose_bake() instead, whatever its rotation order.
    assert out[22] == {b"Lcl Translation": [10.0, -90.0, 0.0]}
    assert reparented == [(22, 12)]
    assert conformed == [(1, 1)]      # the foot matched; the hip's rotation order differs


def test_one_skeleton_is_returned_unchanged():
    out, conformed, reparented = rp.conform_to_figure(tree(), {10: {b"Lcl Rotation": [-20.0, 6.0, 7.0]}})
    assert out == {10: {b"Lcl Rotation": [-20.0, 6.0, 7.0]}} and conformed == [] and reparented == []


# --- prop_frame0_values: props have their own placement in the take ---

def prop_tree():
    eye = elem(b"Model", 10, b"LEye\x00\x01Model", b"LimbNode")
    prop = elem(b"Model", 20, b"AnimeEye1L\x00\x01Model", b"Mesh")
    loose = elem(b"Model", 21, b"Ball\x00\x01Model", b"Mesh")
    figure = elem(b"Model", 22, b"Figure\x00\x01Model", b"Mesh")
    geometry = elem(b"Geometry", 23, b"Figure\x00\x01Geometry", b"Mesh")
    skin = elem(b"Deformer", 24, b"Skin\x00\x01Deformer", b"Skin")
    t_node = elem(b"AnimationCurveNode", 30, b"T", b"", children=[p70((b"d|X", [2.09]), (b"d|Y", [-178.5]), (b"d|Z", [-7.3]))])
    s_node = elem(b"AnimationCurveNode", 31, b"S", b"", children=[p70((b"d|X", [0.84]), (b"d|Y", [0.84]), (b"d|Z", [0.84]))])
    loose_node = elem(b"AnimationCurveNode", 32, b"T", b"", children=[p70((b"d|X", [1.0]), (b"d|Y", [1.0]), (b"d|Z", [1.0]))])
    eye_node = elem(b"AnimationCurveNode", 33, b"R", b"", children=[p70((b"d|X", [0.0]), (b"d|Y", [0.0]), (b"d|Z", [0.0]))])
    figure_node = elem(b"AnimationCurveNode", 34, b"T", b"", children=[p70((b"d|X", [0.0]), (b"d|Y", [5.0]), (b"d|Z", [0.0]))])
    objects = elem(b"Objects", children=[eye, prop, loose, figure, geometry, skin,
                                         t_node, s_node, loose_node, eye_node, figure_node])
    connections = elem(b"Connections", children=[
        elem(b"C", b"OO", 20, 10),
        elem(b"C", b"OO", 23, 22),
        elem(b"C", b"OO", 24, 23),
        elem(b"C", b"OP", 30, 20, b"Lcl Translation"),
        elem(b"C", b"OP", 31, 20, b"Lcl Scaling"),
        elem(b"C", b"OP", 32, 21, b"Lcl Translation"),
        elem(b"C", b"OP", 33, 10, b"Lcl Rotation"),
        elem(b"C", b"OP", 34, 22, b"Lcl Translation"),
    ])
    return elem(b"", children=[objects, connections])


def test_props_on_a_bone_or_in_the_scene_get_their_frame0_placement():
    assert rp.prop_frame0_values(prop_tree()) == {
        20: {b"Lcl Translation": [2.09, -178.5, -7.3], b"Lcl Scaling": [0.84, 0.84, 0.84]},
        21: {b"Lcl Translation": [1.0, 1.0, 1.0]},
    }


def test_a_skinned_mesh_is_not_a_prop():
    assert 22 not in rp.prop_frame0_values(prop_tree())


def test_props_stay_out_of_the_bones_pose():
    assert rp.frame0_values(prop_tree()) == {10: {b"Lcl Rotation": [0.0, 0.0, 0.0]}}


# --- Poser's posed OBJ as the rest mesh ---

def test_obj_reader_keeps_file_order_and_skips_other_lines(tmp_path):
    obj = tmp_path / "fig.obj"
    obj.write_text("# Poser\nmtllib fig.mtl\nv 1 2 3\nvt 0.5 0.5\nvn 0 1 0\ng hip\nv -1 0.5 2e-3\nf 1 2 1\n")
    np.testing.assert_allclose(rp.read_obj_vertices(str(obj)), [[1, 2, 3], [-1, 0.5, 0.002]])


def test_obj_reader_rejects_empty_and_malformed_files(tmp_path):
    empty = tmp_path / "empty.obj"
    empty.write_text("# nothing\n")
    with pytest.raises(ValueError, match="no vertices"):
        rp.read_obj_vertices(str(empty))
    bad = tmp_path / "bad.obj"
    bad.write_text("v 1 2\n")
    with pytest.raises(ValueError, match="line 1"):
        rp.read_obj_vertices(str(bad))


def test_obj_groups_collect_face_vertices_per_part(tmp_path):
    obj = tmp_path / "fig.obj"
    obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 1 1 0\ng head\nf 1/1 2/2 3/3\n"
                   "g upperJaw\nf 2 4 3\nf -1 -2 -3\ng lEye rEye\nf 1 2 4\n")
    n, groups = rp.read_obj_groups(str(obj), ["upperJaw", "lEye", "tongue01"])
    assert n == 4
    assert groups == {"upperJaw": [1, 2, 3], "lEye": [0, 1, 3], "tongue01": []}


def test_obj_groups_reject_malformed_faces(tmp_path):
    obj = tmp_path / "bad.obj"
    obj.write_text("v 0 0 0\ng upperJaw\nf a b c\n")
    with pytest.raises(ValueError, match="line 3"):
        rp.read_obj_groups(str(obj), ["upperJaw"])


def test_sibling_obj_path_matches_the_fbx_name(tmp_path):
    fbx = tmp_path / "Hiro4.fbx"
    fbx.write_text("")
    assert rp.sibling_obj_path(str(fbx)) == ""
    (tmp_path / "Hiro4_Realistic.obj").write_text("")
    assert rp.sibling_obj_path(str(fbx)) == ""
    (tmp_path / "Hiro4.OBJ").write_text("")
    assert rp.sibling_obj_path(str(fbx)) == str(tmp_path / "Hiro4.OBJ")


def test_rest_from_posed_takes_each_dialed_morph_off_once():
    posed = np.array([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [2.0, 2.0, 2.0]])
    shapes = [
        ([1, 2], [[0.0, 1.0, 0.0], [0.0, 2.0, 0.0]], 1.0),
        ([2], [[1.0, 0.0, 0.0]], 0.5),
        ([0], [[9.0, 9.0, 9.0]], 0.0),          # undialed: no effect
    ]
    rest = rp.rest_from_posed(posed, shapes)
    np.testing.assert_allclose(rest, [[0, 0, 0], [1, 0, 1], [1.5, 0, 2]])
    np.testing.assert_allclose(posed[1], [1, 1, 1])   # input untouched


def test_posed_obj_is_accepted_when_only_joint_zones_differ():
    rng = np.random.default_rng(1)
    predicted = rng.normal(size=(1000, 3)) * 50
    candidate = predicted.copy()
    candidate[:100] += [2.0, 0.0, 0.0]         # 10 % moved 2 cm, as at Hiro 4's groin
    assert rp.posed_obj_mismatch(candidate, predicted) is None


def test_posed_obj_is_refused_for_another_scale_or_order():
    rng = np.random.default_rng(2)
    predicted = rng.normal(size=(1000, 3)) * 50
    assert "export scale" in rp.posed_obj_mismatch(predicted * 1.01, predicted)
    assert rp.posed_obj_mismatch(predicted[::-1], predicted) is not None


def test_dominant_cluster_picks_the_heaviest_bone():
    clusters = [([0, 1], [0.7, 0.2], None), ([1, 2], [0.8, 0.1], None)]
    np.testing.assert_array_equal(rp.dominant_cluster(4, clusters), [0, 1, 1, -1])


def test_face_vertices_decodes_polygon_ends_and_skips_loose_vertices():
    # Two triangles over vertices 0, 1, 3, 4; vertex 2 is loose. Ends are -(i + 1).
    np.testing.assert_array_equal(rp.face_vertices([0, 1, -4, 1, 3, -5]), [0, 1, 3, 4])


# --- Vertices weighted only to the figure's root follow their neighbors ---

def test_polygon_edges_walk_each_polygon_and_close_it():
    # A triangle 0-1-2 and a quad 2-1-3-4; the last index of each is stored as -(i + 1).
    edges = rp.polygon_edges([0, 1, -3, 2, 1, 3, -5])
    assert edges.tolist() == [[0, 1], [1, 2], [2, 0], [2, 1], [1, 3], [3, 4], [4, 2]]


def test_root_only_vertices_take_their_neighbors_cluster_ring_by_ring():
    # Strip 0 - 1 - 2 - 3 - 4: 0 and 1 on cluster 0, 4 on cluster 1; 2 and 3 root-only.
    edges = np.array([[0, 1], [1, 2], [2, 3], [3, 4]])
    out = rp.spread_to_neighbors([0, 0, -1, -1, 1], [False, False, True, True, False], edges)
    assert out.tolist() == [0, 0, 0, 1, 1]


def test_the_commonest_neighbor_cluster_wins_and_ties_take_the_lower_index():
    # 3 touches two cluster-1 vertices and one cluster-0; 4 touches one of each.
    edges = np.array([[0, 3], [1, 3], [2, 3], [0, 4], [1, 4]])
    out = rp.spread_to_neighbors([0, 1, 1, -1, -1], [False, False, False, True, True], edges)
    assert out[3] == 1 and out[4] == 0


def test_an_unreached_root_only_island_stays_unassigned():
    out = rp.spread_to_neighbors([0, -1, -1], [False, True, True], np.array([[1, 2]]))
    assert out.tolist() == [0, -1, -1]


def skinned_strip():
    """Two triangles, 0-1-2 and 1-3-2, on a foot bone; vertex 3 weighted only to the root."""
    root_model = elem(b"Model", 1, b"Body\x00\x01Model", b"Root")
    foot = elem(b"Model", 2, b"Left_Foot\x00\x01Model", b"LimbNode")
    mesh_model = elem(b"Model", 3, b"Shoes\x00\x01Model", b"Mesh")
    geom = elem(b"Geometry", 10, b"Shoes\x00\x01Geometry", b"Mesh", children=[
        elem(b"Vertices", array.array("d", [0.0] * 12)),
        elem(b"PolygonVertexIndex", array.array("i", [0, 1, ~2, 1, 3, ~2])),
    ])
    skin = elem(b"Deformer", 11, b"Skin\x00\x01Deformer", b"Skin")
    foot_cluster = elem(b"Deformer", 12, b"lFoot\x00\x01SubDeformer", b"Cluster", children=[
        elem(b"Indexes", array.array("i", [0, 1, 2])), elem(b"Weights", array.array("d", [1.0, 0.9, 1.0]))])
    root_cluster = elem(b"Deformer", 13, b"BODY\x00\x01SubDeformer", b"Cluster", children=[
        elem(b"Indexes", array.array("i", [1, 3])), elem(b"Weights", array.array("d", [0.1, 1.0]))])
    objects = elem(b"Objects", children=[root_model, foot, mesh_model, geom, skin, foot_cluster, root_cluster])
    connections = elem(b"Connections", children=[
        elem(b"C", b"OO", 10, 3), elem(b"C", b"OO", 11, 10), elem(b"C", b"OO", 12, 11), elem(b"C", b"OO", 13, 11),
        elem(b"C", b"OO", 2, 12), elem(b"C", b"OO", 1, 13), elem(b"C", b"OO", 2, 1),
    ])
    return elem(b"", children=[objects, connections]), foot_cluster, root_cluster


def test_root_only_vertices_join_their_neighbors_cluster_in_the_tree():
    tree_, foot_cluster, root_cluster = skinned_strip()
    assert rp.assign_root_only_vertices(tree_) == {"Shoes": (1, 0)}
    assert list(foot_cluster.elems[0].props[0]) == [0, 1, 2, 3]
    assert list(foot_cluster.elems[1].props[0]) == [1.0, 0.9, 1.0, 1.0]
    assert foot_cluster.elems[0].props[0].typecode == "i"
    # The root's own cluster, and vertex 1's partial root weight, are left as exported.
    assert list(root_cluster.elems[0].props[0]) == [1, 3]


def test_a_mesh_with_nothing_root_only_is_untouched():
    tree_, foot_cluster, root_cluster = skinned_strip()
    root_cluster.elems[0].props[0] = array.array("i", [1])
    root_cluster.elems[1].props[0] = array.array("d", [0.1])
    assert rp.assign_root_only_vertices(tree_) == {}
    assert list(foot_cluster.elems[0].props[0]) == [0, 1, 2]


# --- root_placement: Poser's whole-figure placement, warned about, not applied ---

def placed_figures():
    """A figure lifted 39.3 mm (NearMe), its conformed item left at zero, and a scaled skeleton with no mesh."""
    figure_root = elem(b"Model", 1, b"Body\x00\x01Model", b"Root",
                       children=[p70((b"Lcl Translation", [0.0, 76.5414, 6.0289]))])
    hip = elem(b"Model", 2, b"Hip\x00\x01Model", b"Limb")
    mesh_model = elem(b"Model", 3, b"near_me\x00\x01Model", b"Mesh")
    geom = elem(b"Geometry", 4, b"near_me\x00\x01Geometry", b"Mesh")
    skin = elem(b"Deformer", 5, b"Skin\x00\x01Deformer", b"Skin")
    cluster = elem(b"Deformer", 6, b"hip\x00\x01SubDeformer", b"Cluster")
    item_root = elem(b"Model", 7, b"Body\x00\x01Model", b"Root",
                     children=[p70((b"Lcl Translation", [0.0, 76.5414, 6.0289]))])
    scaled_root = elem(b"Model", 8, b"Body\x00\x01Model", b"Root")
    lift = elem(b"AnimationCurveNode", 20, b"T", b"",
                children=[p70((b"d|X", [0.0]), (b"d|Y", [80.4733]), (b"d|Z", [6.0289]))])
    turn = elem(b"AnimationCurveNode", 21, b"R", b"", children=[p70((b"d|X", [0.0]), (b"d|Y", [0.0]), (b"d|Z", [0.0]))])
    item_still = elem(b"AnimationCurveNode", 22, b"T", b"",
                      children=[p70((b"d|X", [0.0]), (b"d|Y", [76.5414]), (b"d|Z", [6.0289]))])
    shrink = elem(b"AnimationCurveNode", 23, b"S", b"",
                  children=[p70((b"d|X", [0.96]), (b"d|Y", [0.96]), (b"d|Z", [0.96]))])
    objects = elem(b"Objects", children=[figure_root, hip, mesh_model, geom, skin, cluster, item_root,
                                         scaled_root, lift, turn, item_still, shrink])
    connections = elem(b"Connections", children=[
        elem(b"C", b"OO", 2, 1), elem(b"C", b"OO", 4, 3), elem(b"C", b"OO", 5, 4), elem(b"C", b"OO", 6, 5),
        elem(b"C", b"OO", 2, 6),
        elem(b"C", b"OP", 20, 1, b"Lcl Translation"), elem(b"C", b"OP", 21, 1, b"Lcl Rotation"),
        elem(b"C", b"OP", 22, 7, b"Lcl Translation"), elem(b"C", b"OP", 23, 8, b"Lcl Scaling"),
    ])
    return elem(b"", children=[objects, connections])


def test_a_moved_or_scaled_root_is_reported_in_poser_dials():
    # The conformed item (uuid 7), whose take matches its static Lcl, and the figure's
    # zero rotation channel aren't reported.
    assert rp.root_placement(placed_figures()) == {
        "near_me": ["yTran +39.3 mm"],   # named after the mesh its skeleton skins
        "Body": ["Scale 96%"],           # no mesh: the Root's own name
    }


def test_only_root_models_are_read():
    # A scaled mesh is a prop, placed by the bake (prop_frame0_values()), not BODY.
    tree_ = placed_figures()
    tree_.elems[0].elems[7] = elem(b"Model", 8, b"Ball\x00\x01Model", b"Mesh")
    assert rp.root_placement(tree_) == {"near_me": ["yTran +39.3 mm"]}


def test_a_non_uniform_root_scale_lists_each_axis():
    tree_ = placed_figures()
    tree_.elems[0].elems[11] = elem(b"AnimationCurveNode", 23, b"S", b"",
                                    children=[p70((b"d|X", [0.9]), (b"d|Y", [1.0]), (b"d|Z", [1.0]))])
    assert rp.root_placement(tree_)["Body"] == ["Scale x/y/z 90/100/100%"]


# --- Millennium 4 detection ------------------------------------------------------

def test_millennium4_skeleton_needs_eye_and_jaw_bones():
    mil4 = ["Hip", "Head", "lEye", "rEye", "upperJaw", "lowerJaw", "tongue01", "lToe"]
    assert rp.is_millennium4_skeleton(mil4)
    # AnimeDoll, Futapen and NearMe share Mil4's lToe but have no jaw; Mil3 names its eyes Left_Eye.
    assert not rp.is_millennium4_skeleton(["Hip", "Head", "lToe", "Left_Eye", "Right_Eye"])
    assert not rp.is_millennium4_skeleton(["Hip", "lEye", "rEye", "upperJaw"])
    assert not rp.is_millennium4_skeleton([])
