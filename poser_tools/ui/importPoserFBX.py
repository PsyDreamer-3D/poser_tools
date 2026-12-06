# SPDX-License-Identifier: GPL-3.0-or-later

import bpy

from ..core.utils import _TAB


class ImportPoserFBX_Panel(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_poser_import"
    bl_label = "Import"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        layout = self.layout

        if not hasattr(bpy.types, "POSER_OT_import_poser_fbx"):
            layout.label(text="FBX Importer unavailable", icon="ERROR")
            return

        # The import reads the CR2 and the pose OBJ from here: the import dialog can't host a
        # file field (see operators/importPoserFBX.py). The Shape Key Consolidation panel draws
        # the CR2 property too, for re-runs.
        layout.label(text="Figure CR2 (Millennium 4):")
        layout.prop(context.scene.poser_shapekeys_addon, "cr2_path", text="")
        layout.label(text="Poser Pose OBJ (if not beside the FBX):")
        row = layout.row(align=True)
        row.prop(context.scene.poser_shapekeys_addon, "posed_obj_path", text="")
        row.operator("poser.browse_posed_obj", text="", icon='FILEBROWSER')

        op_row = layout.row(align=True)
        op_row.scale_y = 1.5
        op_row.operator("poser.import_poser_fbx", icon="POSE_HLT")


def draw_file_import_menu(self, context):
    """File → Import entry, where people look for importers first.

    Deliberately no FileHandler for drag-and-drop: Blender's own FBX importer
    already registers one for .fbx, and with two Blender asks which to use on
    every FBX drop, Poser or not.
    """
    self.layout.operator("poser.import_poser_fbx", text="Poser FBX (.fbx)")
