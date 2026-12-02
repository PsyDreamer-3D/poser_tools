# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from ..core.functionsArmature import rename_all_bones, prefix_bones


class OT_RenameArmatureBones_Operator(bpy.types.Operator):
    bl_idname = "poser.rename_armature_bones"
    bl_label = "Add .L/.R Suffixes to Bones"
    bl_description = ("Rename Poser's left/right bones (Left_…, lShldr) to Blender's .L/.R "
                      "suffixes, which mirroring and Rigify rely on")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'ARMATURE':
            return False

        return True

    def execute(self, context):
        n = rename_all_bones(context.active_object)
        self.report({'INFO'}, f"Renamed {n} bone(s)")
        return {'FINISHED'}


class OT_PrefixArmatureBones_Operator(bpy.types.Operator):
    bl_idname = "poser.prefix_armature_bones"
    bl_label = "Add Prefix to Bones"
    bl_description = "Add the prefix to every bone name in the active armature, except root bones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'ARMATURE':
            return False

        return True

    def execute(self, context):
        prefix = context.scene.poser_shapekeys_addon.bone_prefix
        if not prefix:
            self.report({'ERROR'}, "Enter a prefix first")
            return {'CANCELLED'}
        n = prefix_bones(context.active_object, prefix)
        self.report({'INFO'}, f"Added '{prefix}' to {n} bone(s)")
        return {'FINISHED'}
