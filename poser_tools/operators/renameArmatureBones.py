# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from ..core.functionsArmature import rename_all_bones, prefix_bones


class OT_RenameArmatureBones_Operator(bpy.types.Operator):
    bl_idname = "poser.rename_armature_bones"
    bl_label = "Add .L/.R Suffixes to Bones"
    bl_description = ("Rename Poser's left/right bones (Left_…, lShldr) to Blender's .L/.R "
                      "suffixes, which mirroring and Rigify rely on")

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'ARMATURE':
            return False

        return True

    def execute(self, context):
        rename_all_bones(context.active_object)
        return {'FINISHED'}


class OT_PrefixArmatureBones_Operator(bpy.types.Operator):
    bl_idname = "poser.prefix_armature_bones"
    bl_label = "Add Prefix to Bones"
    bl_description = "Add the prefix to every bone name in the active armature"

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'ARMATURE':
            return False

        return True

    def execute(self, context):
        prefix_bones(context.active_object)
        return {'FINISHED'}
