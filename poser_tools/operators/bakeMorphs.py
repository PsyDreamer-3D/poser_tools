# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty

from ..core.morph_bake import (
    BAKE_RECORD_PROP,
    PREBAKE_COLLECTION,
    BakeError,
    bake_morphs,
    copy_prebake_shape_keys,
    prebake_copy,
)
from ..core.utils import _write_report
from ..properties.poserToolsAddonSettings import PoserPrebakeKey_Item

_REPORT_TEXT = "Poser Morph Bake Report"


class OT_BakeMorphs_Operator(bpy.types.Operator):
    bl_idname = "poser.bake_morphs"
    bl_label = "Bake Morphs"
    bl_description = ("Fold the dialed shape keys into the mesh, e.g. before rigging or sculpting. "
                      "On a Millennium 4 figure the eye/jaw drivers are baked into the bones' rest "
                      "and removed. A dialable copy of the figure is kept in a hidden collection")
    bl_options = {'REGISTER', 'UNDO'}

    keep_undialed: BoolProperty(
        name="Keep Undialed Shape Keys",
        description="Keep shape keys at 0 as working sliders. Off: every shape key is folded in "
                    "and removed, and Copy Shape Keys from Pre-Bake brings back the ones you want",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if obj is None or obj.type != 'MESH' or obj.mode != 'OBJECT':
            return False
        key = obj.data.shape_keys
        return key is not None and len(key.key_blocks) > 1

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420, confirm_text="Bake")

    def draw(self, context):
        col = self.layout.column()
        col.label(text="Dialed shape keys become part of the mesh.")
        col.label(text=f"A copy goes into the hidden '{PREBAKE_COLLECTION}' collection.")
        col.separator()
        col.prop(self, "keep_undialed")

    def execute(self, context):
        obj = context.active_object
        try:
            out = bake_morphs(context, obj, self.keep_undialed)
        except BakeError as exc:
            self.report({'ERROR'}, f"Not baked: {exc}")
            return {'CANCELLED'}
        summary = (f"Morphs baked: {out['dialed']} dialed key(s) in the mesh, "
                   f"{out['removed']} removed, {out['kept']} kept")
        if out["drivers"]:
            summary += (f"; {out['drivers']} eye/jaw driver(s) removed, rest moved for "
                        f"{', '.join(out['bones']) or 'no bones'}")
        self.report({'INFO'}, f"{summary}. Copy saved as '{out['backup'].name}'")
        _write_report(context, _REPORT_TEXT, [summary, "", *out["log"]])
        return {'FINISHED'}


class OT_CopyPrebakeShapeKeys_Operator(bpy.types.Operator):
    bl_idname = "poser.copy_prebake_shape_keys"
    bl_label = "Copy Shape Keys from Pre-Bake"
    bl_description = ("Bring chosen shape keys (expressions) back from the figure's pre-bake copy, "
                      "(on a Millennium 4 figure, fitted to the baked eyes and jaw). They come in at 0")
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
