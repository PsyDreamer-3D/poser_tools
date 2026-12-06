# SPDX-License-Identifier: GPL-3.0-or-later

import bpy

from ..core.functionsShapeKeys import M4_CR2_PENDING_PROP
from ..core.utils import _TAB, _draw_file_field, _draw_selection_hint


class FixPoserShapekeys_Panel(bpy.types.Panel):
    bl_idname = "VIEW3D_PT_poser_shape_keys"
    bl_label = "Shape Key Consolidation"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    # Consolidation already runs on import; this panel is for re-runs and
    # meshes imported some other way, so it shouldn't take up room by default.
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        options = context.scene.poser_shapekeys_addon

        layout.label(text="Runs on import; use this to re-run it", icon='INFO')
        _draw_selection_hint(layout, context, 'MESH', "Select a figure mesh")

        # Label on its own line: beside the dropdown it truncates to "Legacy D…"
        # at the sidebar's default width.
        layout.label(text="Legacy Daz3D Figure:")
        layout.prop(options, "legacy_daz_mode", text="")

        layout.label(text="Figure CR2 (Millennium 4):")
        _draw_file_field(layout, context, "cr2_path", 'CR2')
        obj = context.active_object
        if obj is not None and obj.get(M4_CR2_PENDING_PROP):
            box = layout.box()
            box.label(text="Needs its CR2 to finish:", icon='ERROR')
            box.label(text="set it above, then Consolidate")

        row = layout.row()
        row.scale_y = 1.5
        row.operator("poser.fix_poser_shapekeys")  # defined in operators/fixPoserShapekeys.py
