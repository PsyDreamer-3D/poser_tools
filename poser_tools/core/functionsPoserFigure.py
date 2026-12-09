# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
import re
from mathutils import Matrix
from .functionsArmature import delete_body_bone
from .functionsWeightGroups import strip_trailing_digits


def get_top_level_bones(bones):
    top_level_bones = []

    for bone in bones:
        # Poser exports parent-level bones as Body
        if re.search('Body', bone.name):
            top_level_bones.append(bone.name)

    return top_level_bones


def suggest_primary_root(armature):
    """Return the name of the most likely primary root bone, or None."""
    bones = armature.data.bones
    body_roots = get_top_level_bones(bones)

    if not body_roots:
        return None
    if len(body_roots) == 1:
        return body_roots[0]

    # Heuristic 1: prefer the bone with no numeric suffix.
    # Blender appends .001, .002 to later duplicates, so the un-suffixed name
    # is almost always the first-imported (main) figure.
    no_suffix = [n for n in body_roots if not re.search(r'\.[0-9]{3}$', n)]
    if len(no_suffix) == 1:
        return no_suffix[0]

    # Heuristic 2: most descendants → most complex skeleton → main figure.
    return max(body_roots, key=lambda n: len(bones[n].children_recursive))


def select_bone(obj, name):
    obj.data.edit_bones[name].select = True
    obj.data.edit_bones[name].select_head = True
    obj.data.edit_bones[name].select_tail = True


def deselect_bone(_obj, name):
    _obj.data.edit_bones[name].select = False
    _obj.data.edit_bones[name].select_head = False
    _obj.data.edit_bones[name].select_tail = False


def separate_armatures(figure_name, _obj):
    # Caller must have _obj active and in Edit Mode.
    # Exits with _obj active in Edit Mode.
    #
    # bpy.ops.armature.separate() is kept as an operator: splitting an armature
    # (moving a bone subtree into a new armature object, migrating pose data,
    # vertex groups and modifier targets) has no bpy.data-level equivalent, and
    # edit_bones access requires Edit Mode either way.
    while True:
        bones = _obj.data.bones
        parents = get_top_level_bones(bones)
        remaining = [p for p in parents if p != figure_name]
        if not remaining:
            break

        target = remaining[0]

        for bone in list(_obj.data.edit_bones):
            deselect_bone(_obj, bone.name)

        select_bone(_obj, target)
        for child in _obj.data.bones[target].children_recursive:
            select_bone(_obj, child.name)

        bpy.ops.armature.separate()
        # After separate(): new armature is active, Object Mode.
        # Restore _obj in Edit Mode for the next iteration.
        bpy.context.view_layer.objects.active = _obj
        bpy.ops.object.mode_set(mode='EDIT')


def strip_trailing_digits_from_bones(obj):
    bones = obj.data.bones
    for bone in bones:
        new_name = strip_trailing_digits(bone.name)
        if new_name != "":
            obj.data.bones[bone.name].name = new_name


def detach_bone_parented(objects):
    """Unparent every object parented to a bone, keeping where it is. Returns [(object, armature, bone name)].

    Poser exports a prop attached to a body part (a hair prop on the head) as a mesh under that
    limb, and the FBX importer parents it to the bone. Bone parenting hangs the object off the
    bone's tail, so it moves whenever the bone's rest changes: applying the import's 0.01 scale
    put Aiko 4's hair 69 m from her head. Detached for the armature fixes, then re-parented to the
    same bone by reattach_to_bones().
    """
    # matrix_world is only current after a depsgraph update; straight after the FBX load it
    # still holds the pre-parenting value for bone children.
    bpy.context.view_layer.update()
    detached = []
    for obj in objects:
        if obj.parent is None or obj.parent_type != 'BONE':
            continue
        world = obj.matrix_world.copy()
        detached.append((obj, obj.parent, obj.parent_bone))
        obj.parent = None
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = world
    return detached


def apply_object_transforms(objects):
    """Bake each mesh's and armature's world transform into its data, leaving the object at identity.

    The data-API equivalent of Apply All Transforms on a fresh import (bpy.ops.object.
    transform_apply needs an operator context and a selection; see "Blender coding standards"
    in CLAUDE.md). Other object types keep their world transform. Shape keys move with the
    mesh. Objects parented to a bone aren't handled: detach them first (detach_bone_parented()).
    """
    objects = list(objects)
    bpy.context.view_layer.update()
    for obj in objects:
        if obj.parent is not None and obj.parent_type != 'OBJECT':
            raise ValueError(f"'{obj.name}' is parented to {obj.parent_type.lower()} "
                             f"'{obj.parent_bone or obj.parent.name}'; detach it before applying transforms")
    world = {obj: obj.matrix_world.copy() for obj in objects}

    applied = {}    # data block -> the matrix it was baked with
    for obj in objects:
        if obj.type not in ('MESH', 'ARMATURE'):
            continue
        if obj.data in applied:
            # Instanced data can only take one matrix.
            if applied[obj.data] != world[obj]:
                raise ValueError(f"'{obj.name}' shares its data with another object at a different "
                                 f"transform; can't apply both")
            continue
        if world[obj].determinant() < 0:
            # Mesh.transform() doesn't flip faces for a mirroring matrix; Poser's import never has one.
            raise ValueError(f"'{obj.name}' has a mirroring (negative-scale) transform")
        if obj.type == 'MESH':
            obj.data.transform(world[obj], shape_keys=True)
        else:
            obj.data.transform(world[obj])
        applied[obj.data] = world[obj]

    target = {obj: (Matrix.Identity(4) if obj.type in ('MESH', 'ARMATURE') else world[obj])
              for obj in objects}
    in_set = set(objects)

    def depth(obj):
        return 0 if obj.parent is None else 1 + depth(obj.parent)

    # Parents first, so each child is placed against its parent's final matrix.
    for obj in sorted(objects, key=depth):
        parent = obj.parent
        if parent is None:
            obj.matrix_basis = target[obj]
            continue
        if parent in in_set:
            obj.matrix_parent_inverse = Matrix.Identity(4)
            parent_matrix = target[parent]
        else:
            parent_matrix = parent.matrix_world @ obj.matrix_parent_inverse
        obj.matrix_basis = parent_matrix.inverted() @ target[obj]
    # Setting matrix_basis doesn't refresh matrix_world until the depsgraph runs, and the armature
    # fixes read it (compute_vertex_group_centroids(): stale, it threw the thumb tips 26 mm off).
    bpy.context.view_layer.update()


def reattach_to_bones(detached, armatures):
    """Parent each object from detach_bone_parented() back to its bone, keeping where it is.

    Looks in *armatures* in order (the figure's main armature first: a conformed item's bones
    repeat the figure's names, and the main armature is the one that gets posed), under the
    bone's name or its name without a .NNN suffix, which the import strips. Returns
    (reattached, missing): (object, bone) pairs, and objects whose bone is gone (parented to
    the original armature as an object instead).
    """
    bpy.context.view_layer.update()
    reattached, missing = [], []
    for obj, original, bone_name in detached:
        candidates = list(dict.fromkeys([*armatures, original]))
        found = next(((arm, name) for arm in candidates
                      for name in dict.fromkeys((bone_name, strip_trailing_digits(bone_name)))
                      if arm.data.bones.get(name) is not None), None)
        world = obj.matrix_world.copy()
        if found is None:
            obj.parent = original
            obj.matrix_parent_inverse = original.matrix_world.inverted()
            obj.matrix_world = world
            missing.append(obj)
            continue
        arm, name = found
        pose_bone = arm.pose.bones[name]
        # Blender parents to the bone's tail: the pose bone's matrix moved along its length.
        parent_matrix = arm.matrix_world @ pose_bone.matrix @ Matrix.Translation((0.0, pose_bone.bone.length, 0.0))
        obj.parent = arm
        obj.parent_type = 'BONE'
        obj.parent_bone = name
        obj.matrix_parent_inverse = parent_matrix.inverted() @ world @ obj.matrix_basis.inverted()
        reattached.append((obj, name))
    return reattached, missing


def name_conforming_armatures(conforming_armatures):
    """Name each separated armature after its conforming figure: Skirt's becomes Skirt_Armature.

    The FBX names a conforming figure only through its mesh (every figure's root bone is
    "Body"), so the armature takes the name of the mesh it deforms, or, with several, the one
    with the most vertices. An object can't share the mesh's name, hence the suffix (owner,
    2026-12-07). Run before reparent_conforming_meshes(), which points those meshes at the
    main armature. An armature with no mesh keeps its name. Returns {old name: new name}.
    """
    renamed = {}
    for arm in conforming_armatures:
        meshes = [obj for obj in bpy.data.objects if obj.type == 'MESH' and (
            obj.parent is arm
            or any(mod.type == 'ARMATURE' and mod.object is arm for mod in obj.modifiers))]
        if not meshes:
            continue
        figure = max(meshes, key=lambda obj: len(obj.data.vertices)).name
        old = arm.name
        arm.name = f"{figure}_Armature"
        arm.data.name = arm.name
        renamed[old] = arm.name
    return renamed


def reparent_conforming_meshes(main_armature, conforming_armatures):
    """Re-parent conforming-figure meshes to the main armature; returns the meshes it moved.

    Searches all scene objects rather than relying on obj.parent being
    set correctly after armature.separate(), which varies by Blender version.
    """
    conf_arm_set = set(conforming_armatures)
    moved = []
    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue
        was_conforming = False
        if obj.parent in conf_arm_set:
            world_matrix = obj.matrix_world.copy()
            obj.parent = main_armature
            obj.matrix_parent_inverse = main_armature.matrix_world.inverted()
            obj.matrix_world = world_matrix
            was_conforming = True
        for mod in obj.modifiers:
            if mod.type == 'ARMATURE' and mod.object in conf_arm_set:
                mod.object = main_armature
                was_conforming = True
        if was_conforming:
            moved.append(obj)
    return moved


def rename_conforming_vertex_groups(conforming_armatures, scene_objects):
    """
    For each separated conforming armature:
      - Strip trailing numeric suffixes from all mesh vertex groups in the scene.
        Primary meshes are unaffected (their groups have no suffix).
      - Strip suffixes from the conforming armature's bone names.
      - Delete the non-deforming Body root bone from the conforming armature.
    Conforming armature objects are kept in the scene.
    """
    for obj in scene_objects:
        if obj.type != 'MESH':
            continue
        for vg in obj.vertex_groups:
            new_name = strip_trailing_digits(vg.name)
            if new_name != vg.name:
                vg.name = new_name

    for arm_obj in conforming_armatures:
        strip_trailing_digits_from_bones(arm_obj)

        # delete_body_bone() requires Edit Mode with arm_obj as active.
        # Temporarily unhide in case it was hidden before processing.
        was_hidden = arm_obj.hide_viewport
        arm_obj.hide_viewport = False
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode='EDIT')
        delete_body_bone(arm_obj)
        bpy.ops.object.mode_set(mode='OBJECT')
        arm_obj.hide_viewport = was_hidden



