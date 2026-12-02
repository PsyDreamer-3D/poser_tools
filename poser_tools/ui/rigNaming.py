# SPDX-License-Identifier: GPL-3.0-or-later

import bpy

from ..core.utils import _TAB, _draw_selection_hint


def _draw_suffix_and_prefix(layout, context, obj_type, hint, suffix_op, prefix_prop, prefix_op):
    _draw_selection_hint(layout, context, obj_type, hint)

    row = layout.row()
    row.scale_y = 1.5
    # Button text is shorter than bl_label: the sub-panel header already says
    # whether it's bones or vertex groups, while bl_label has to stand alone
    # in tooltips and the Info log.
    row.operator(suffix_op, text="Add .L/.R Suffixes")

    row = layout.row(align=True)
    row.prop(context.scene.poser_shapekeys_addon, prefix_prop, text="")
    row.operator(prefix_op, text="Add Prefix")


class RigNaming_Panel(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_poser_rig_naming"
    bl_label = "Rig Naming"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        self.layout.label(text="Blender names, for mirroring and Rigify")


class RigNamingBones_Panel(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_poser_rig_naming_bones"
    bl_parent_id = "VIEW3D_PT_poser_rig_naming"
    bl_label = "Bones"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        _draw_suffix_and_prefix(
            self.layout, context, 'ARMATURE', "Select an armature",
            "poser.rename_armature_bones", "bone_prefix", "poser.prefix_armature_bones",
        )


class RigNamingVertexGroups_Panel(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_poser_rig_naming_vertex_groups"
    bl_parent_id = "VIEW3D_PT_poser_rig_naming"
    bl_label = "Vertex Groups"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        _draw_suffix_and_prefix(
            self.layout, context, 'MESH', "Select a mesh",
            "poser.rename_weight_groups", "weight_group_prefix", "poser.prefix_weight_groups",
        )
