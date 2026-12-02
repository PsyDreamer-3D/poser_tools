# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from ..core.functionsWeightGroups import rename_vertex_groups, prefix_vertex_groups


class OT_RenameWeightGroups_Operator(bpy.types.Operator):
    bl_idname = "poser.rename_weight_groups"
    bl_label = "Add .L/.R Suffixes to Vertex Groups"
    bl_description = ("Rename the active mesh's left/right vertex groups to Blender's .L/.R "
                      "suffixes, to match bones renamed the same way")

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'MESH':
            return False

        return True

    def execute(self, context):
        rename_vertex_groups(context.active_object)
        return {'FINISHED'}


class OT_PrefixWeightGroups_Operator(bpy.types.Operator):
    bl_idname = "poser.prefix_weight_groups"
    bl_label = "Add Prefix to Vertex Groups"
    bl_description = "Add the prefix to every vertex group name on the active mesh"

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'MESH':
            return False

        return True

    def execute(self, context):
        prefix_vertex_groups(context.active_object)
        return {'FINISHED'}
