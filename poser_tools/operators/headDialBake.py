# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from bpy.props import CollectionProperty, IntProperty

from ..core.head_dial_bake import (
    BAKE_RECORD_PROP,
    PREBAKE_COLLECTION,
    BakeError,
    bake_head_dials,
    copy_prebake_shape_keys,
    prebake_copy,
)
from ..core.m4_dial_drivers import _armature
from ..core.utils import _write_report
from ..properties.poserToolsAddonSettings import PoserPrebakeKey_Item

_REPORT_TEXT = "Poser Head Dial Bake Report"


def _has_dial_drivers(obj):
    arm = _armature(obj)
    key = obj.data.shape_keys
    if arm is None or key is None or arm.animation_data is None:
        return False
    return any(t.id == key for fc in arm.animation_data.drivers
               for v in fc.driver.variables for t in v.targets)


class OT_BakeHeadDials_Operator(bpy.types.Operator):
    bl_idname = "poser.bake_head_dials"
    bl_label = "Bake Head Dials"
    bl_description = ("Lock the current head-dial look into the mesh and the eye/jaw bones' rest "
                      "pose and remove the dial drivers, before rigging. Flattens every shape key "
                      "into the mesh; a copy of the figure is kept in a hidden collection")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH' or obj.mode != 'OBJECT':
            return False
        return _has_dial_drivers(obj)

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(
            self, event, title="Bake Head Dials",
            message=("Every shape key is folded into the mesh at its current value and removed. "
                     f"A copy of the figure goes into the hidden '{PREBAKE_COLLECTION}' collection, "
                     "and Copy Shape Keys from Pre-Bake brings keys back from it."),
            confirm_text="Bake")

    def execute(self, context):
        obj = context.active_object
        try:
            out = bake_head_dials(context, obj)
        except BakeError as exc:
            self.report({'ERROR'}, f"Not baked: {exc}")
            return {'CANCELLED'}
        summary = (f"Head dials baked: {out['dialed']} dialed key(s) in the mesh, "
                   f"{out['drivers']} driver(s) removed, rest moved for "
                   f"{', '.join(out['bones']) or 'no bones'}")
        self.report({'INFO'}, f"{summary}. Copy saved as '{out['backup'].name}'")
        _write_report(context, _REPORT_TEXT, [summary, "", *out["log"]])
        return {'FINISHED'}


class OT_CopyPrebakeShapeKeys_Operator(bpy.types.Operator):
    bl_idname = "poser.copy_prebake_shape_keys"
    bl_label = "Copy Shape Keys from Pre-Bake"
    bl_description = ("Bring chosen shape keys (expressions) back from the figure's pre-bake copy, "
                      "fitted to the baked eyes and jaw. They come in at 0")
    bl_options = {'REGISTER', 'UNDO'}

    items: CollectionProperty(type=PoserPrebakeKey_Item)
    active_index: IntProperty(default=0)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH' or obj.mode != 'OBJECT':
            return False
        return prebake_copy(obj) is not None

    def invoke(self, context, event):
        obj = context.active_object
        backup = prebake_copy(obj)
        if backup.data.shape_keys is None:
            self.report({'ERROR'}, f"{backup.name} has no shape keys")
            return {'CANCELLED'}
        record = obj.data[BAKE_RECORD_PROP]
        values = record.get("values", {})
        dials = set(record.get("dials", []))
        present = set(obj.data.shape_keys.key_blocks.keys()) if obj.data.shape_keys else set()
        self.items.clear()
        for kb in backup.data.shape_keys.key_blocks[1:]:
            item = self.items.add()
            item.name = kb.name
            notes = []
            if kb.name in present:
                notes.append("already here")
            if kb.name in values:
                notes.append(f"baked at {values[kb.name]:.2f}")
            if kb.name in dials:
                notes.append("head dial")
            item.note = ", ".join(notes)
        return context.window_manager.invoke_props_dialog(self, width=460, confirm_text="Copy")

    def draw(self, context):
        layout = self.layout
        layout.label(text="Tick the keys to copy; the filter is under the list")
        layout.template_list("POSER_UL_prebake_keys", "", self, "items", self, "active_index", rows=12)

    def execute(self, context):
        obj = context.active_object
        names = [item.name for item in self.items if item.selected]
        if not names:
            self.report({'WARNING'}, "No shape keys ticked; nothing copied")
            return {'CANCELLED'}
        try:
            out = copy_prebake_shape_keys(obj, names)
        except BakeError as exc:
            self.report({'ERROR'}, f"Not copied: {exc}")
            return {'CANCELLED'}
        _write_report(context, _REPORT_TEXT, out["log"])
        level = {'INFO'} if len(out["added"]) == len(names) else {'WARNING'}
        self.report(level, f"{out['log'][0]}; details in the '{_REPORT_TEXT}' text block")
        return {'FINISHED'} if out["added"] else {'CANCELLED'}
