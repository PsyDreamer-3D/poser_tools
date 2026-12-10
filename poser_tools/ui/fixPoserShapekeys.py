# SPDX-License-Identifier: GPL-3.0-or-later

import json

import bpy

from ..core.functionsShapeKeys import M4_CR2_PENDING_PROP
from ..core.jcm_drivers import JCM_DRIVERS_PROP
from ..core.morph_bake import prebake_copy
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

        layout.label(text="Figure CR2 (M4, JCM drivers):")
        _draw_file_field(layout, context, "cr2_path", 'CR2')
        obj = context.active_object
        if obj is not None and obj.get(M4_CR2_PENDING_PROP):
            box = layout.box()
            box.label(text="Needs its CR2 to finish:", icon='ERROR')
            box.label(text="set it above, then Consolidate")

        row = layout.row()
        row.scale_y = 1.5
        row.operator("poser.fix_poser_shapekeys")  # defined in operators/fixPoserShapekeys.py

        # Rigging or sculpting wants a plain mesh, and on a Millennium 4 figure a new rig drops the
        # eye/jaw drivers, so this bakes the chosen look in first. Buttons grey out via poll().
        layout.separator()
        layout.label(text="Before rigging or sculpting:")
        layout.operator("poser.bake_morphs", icon='LOCKED')
        layout.operator("poser.copy_prebake_shape_keys", icon='SHAPEKEY_DATA')
        if obj is not None and obj.type == 'MESH':
            backup = prebake_copy(obj)
            if backup is not None:
                layout.label(text=f"Pre-bake copy: {backup.name}", icon='DUPLICATE')


class JointCorrectives_Panel(bpy.types.Panel):
    """The dials JCM drivers read (core/jcm_drivers.py), on the active mesh's shape keys."""
    bl_idname = "VIEW3D_PT_poser_joint_correctives"
    bl_label = "Joint Correctives"
    bl_parent_id = "VIEW3D_PT_poser_shape_keys"
    bl_category = _TAB
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == 'MESH' and JCM_DRIVERS_PROP in obj.data

    def draw(self, context):
        layout = self.layout
        obj = context.active_object
        key = obj.data.shape_keys
        try:
            record = json.loads(obj.data[JCM_DRIVERS_PROP])
        except (TypeError, ValueError):
            layout.label(text="JCM driver record unreadable; re-import", icon='ERROR')
            return
        layout.label(text=f"{len(record.get('keys', {}))} JCM key(s) driven by the joints",
                     icon='DRIVER')
        if key is None:
            return
        dials = record.get("dials", {})
        if dials:
            layout.label(text="Poser dials:")
            col = layout.column(align=True)
            # The master switch first: it's the one most people want.
            for prop, label in sorted(dials.items(), key=lambda kv: ("Master" not in kv[0], kv[1])):
                if prop in key:
                    col.prop(key, f'["{bpy.utils.escape_identifier(prop)}"]', text=label)

        # The dials above are inputs and don't move when the figure is posed; the key values
        # are what the drivers compute, so they're listed here to watch a corrective come in.
        # Greyed because the driver overwrites anything typed into them.
        blocks = [key.key_blocks[name] for name in sorted(record.get("keys", {}))
                  if name in key.key_blocks]
        if blocks:
            layout.label(text="Driven keys:")
            col = layout.column(align=True)
            col.enabled = False
            for block in blocks:
                col.prop(block, "value", text=block.name, slider=True)


class POSER_UL_prebake_keys(bpy.types.UIList):
    """Shape keys on a pre-bake copy, each with a tick box, for Copy Shape Keys from Pre-Bake."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "selected", text="")
        row.label(text=item.name)
        if item.note:
            row.label(text=item.note)
