# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from ..core.functionsWeightGroups import rename_vertex_groups, prefix_vertex_groups


class OT_RenameWeightGroups_Operator(bpy.types.Operator):
    bl_idname = "poser.rename_weight_groups"
    bl_label = "Add .L/.R Suffixes to Vertex Groups"
    bl_description = ("Rename the active mesh's left/right vertex groups to Blender's .L/.R "
                      "suffixes, to match bones renamed the same way")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'MESH':
            return False

        return True

    def execute(self, context):
        n = rename_vertex_groups(context.active_object)
        self.report({'INFO'}, f"Renamed {n} vertex group(s)")
        return {'FINISHED'}


class OT_PrefixWeightGroups_Operator(bpy.types.Operator):
    bl_idname = "poser.prefix_weight_groups"
    bl_label = "Add Prefix to Vertex Groups"
    bl_description = "Add the prefix to every vertex group name on the active mesh, except root groups"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'MESH':
            return False

        return True

    def execute(self, context):
        prefix = context.scene.poser_shapekeys_addon.weight_group_prefix
        if not prefix:
            self.report({'ERROR'}, "Enter a prefix first")
            return {'CANCELLED'}
        n = prefix_vertex_groups(context.active_object, prefix)
        self.report({'INFO'}, f"Added '{prefix}' to {n} vertex group(s)")
        return {'FINISHED'}
