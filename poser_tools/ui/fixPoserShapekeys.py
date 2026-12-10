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
        layout.label(text="Joint Correctives (JCMs):")
        layout.prop(options, "jcm_mode", text="")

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
        dials = {prop: label for prop, label in record.get("dials", {}).items() if prop in key}
        keys = {name: entry for name, entry in sorted(record.get("keys", {}).items())
                if name in key.key_blocks}

        # A dial only one key reads (LaFemme's per-JCM BODY dials) goes on that key's row; one
        # read by several (her ON/OFF switch) goes above the list. Dial labels nearly repeat
        # the key names, so two separate lists read as the same list twice.
        readers = {}
        for name, entry in keys.items():
            for prop in entry.get("dials", ()):
                readers.setdefault(prop, []).append(name)
        own = {readers[p][0]: p for p in dials if len(readers.get(p, ())) == 1}
        shared = [p for p in dials if p not in own.values()]

        def dial_path(prop):
            return f'["{bpy.utils.escape_identifier(prop)}"]'

        if shared:
            col = layout.column(align=True)
            # The master switch first: it's the one most people want.
            for prop in sorted(shared, key=lambda p: ("Master" not in p, dials[p])):
                col.prop(key, dial_path(prop), text=dials[prop])

        if keys:
            layout.label(text="Value (set by the joints) | Poser dial" if own else
                         "Value (set by the joints)")
            col = layout.column(align=True)
            for name in keys:
                row = col.row(align=True)
                value = row.row(align=True)
                # Greyed: the driver overwrites anything typed into it. It moves as the figure
                # is posed, which is the point of listing it here.
                value.enabled = False
                value.prop(key.key_blocks[name], "value", text=name, slider=True)
                if name in own:
                    dial = row.row(align=True)
                    dial.ui_units_x = 3
                    dial.prop(key, dial_path(own[name]), text="")


class POSER_UL_prebake_keys(bpy.types.UIList):
    """Shape keys on a pre-bake copy, each with a tick box, for Copy Shape Keys from Pre-Bake."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "selected", text="")
        row.label(text=item.name)
        if item.note:
            row.label(text=item.note)
