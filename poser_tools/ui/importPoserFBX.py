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
