# SPDX-License-Identifier: GPL-3.0-or-later

import bpy

from ..core.utils import _TAB


class ConvertToUdim_Panel(bpy.types.Panel):
    bl_idname = "VIEW_3D_PT_ConvertToUdim"
    bl_label = "UDIM Conversion"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        layout = self.layout
        layout.label(text="Dry run is on by default; check the report first", icon='INFO')
        row = layout.row()
        row.scale_y = 1.5
        row.operator("poser.convert_to_udim", icon='UV')  # defined in operators/convertToUdim.py
