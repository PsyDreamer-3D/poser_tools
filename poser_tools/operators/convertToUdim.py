# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert a figure's overlapping per-texture UVs (Aiko 3 / V3 style) to UDIM.

Non-destructive to the mesh: adds a new UV map, never edits the source map,
vertex order or topology. File writes (texture export) are NOT covered by
undo — the report lists everything written.
"""

import os

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Operator

from ..core import udim
from ..core import udim_math as um
from ..core.utils import _write_report


class OT_ConvertToUdim_Operator(Operator):
    """Move each texture's UV island set onto its own UDIM tile (new UV map),
    export the textures as UDIM sets, and point the materials at them"""

    bl_idname = "poser.convert_to_udim"
    bl_label = "Convert UVs to UDIM"
    # No REGISTER: its redo panel would re-run execute() on every tweak,
    # exporting the textures again each time. The invoke dialog is the only
    # place to set options.
    bl_options = {'UNDO'}

    dry_run: BoolProperty(
        name="Dry Run",
        description="Only write the tile plan to the report text block; change nothing",
        default=True,
    )
    source_uv_map: StringProperty(
        name="Source UV Map",
        description="UV map to read from (empty = active UV map)",
        default="",
    )
    uv_map_name: StringProperty(
        name="UDIM UV Map",
        description="Name of the new UV map that receives the UDIM layout",
        default="UDIM",
    )
    overwrite_uv_map: BoolProperty(
        name="Overwrite Existing",
        description="Reuse the UDIM UV map if it already exists",
        default=False,
    )
    start_tile: IntProperty(
        name="Start Tile",
        min=um.UDIM_BASE, max=um.UDIM_MAX, default=um.UDIM_BASE,
    )
    ignore_bounds: BoolProperty(
        name="Ignore Out-of-Bounds UVs",
        description="Convert even if some faces' UVs leave 0–1 (they will spill into the next tile)",
        default=False,
    )
    export_textures: BoolProperty(
        name="Export Textures",
        description="Copy every texture channel out as a UDIM set and rewire materials",
        default=True,
    )
    output_dir: StringProperty(
        name="Output Folder",
        subtype='DIR_PATH',
        default="//textures_udim/",
    )
    texture_format: EnumProperty(
        name="Texture Format",
        description="File format of the exported UDIM tiles",
        items=(
            ('SOURCE', "Same as Source", "Copy each texture file unchanged, byte for byte. "
                                         "Every texture in a channel must share one format"),
            ('PNG', "PNG", "Lossless; a good choice for painting, since saving a painted "
                           "JPEG loses detail every time"),
            ('JPEG', "JPEG", "Smallest files; re-encoding a non-JPEG source is lossy"),
            ('TIFF', "TIFF", "Lossless"),
        ),
        # PNG, not Same as Source: Blender saves painted tiles back in their own
        # format, and a JPEG tile loses detail on every save (owner, 2026-11-30).
        default='PNG',
    )
    file_prefix: StringProperty(
        name="File Prefix",
        description="Texture file prefix (empty = object name)",
        default="",
    )
    set_render_uv: BoolProperty(
        name="Make Active for Render",
        description="Make the UDIM UV map the active and render UV map, so image "
                    "nodes without an explicit UV Map node use it",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return (obj is not None and obj.type == 'MESH' and obj.mode == 'OBJECT'
                and len(obj.data.uv_layers) > 0)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "dry_run")
        col.separator()
        col.prop_search(self, "source_uv_map", context.active_object.data, "uv_layers")
        col.prop(self, "uv_map_name")
        col.prop(self, "overwrite_uv_map")
        col.prop(self, "start_tile")
        col.prop(self, "ignore_bounds")
        col.prop(self, "set_render_uv")
        col.separator()
        col.prop(self, "export_textures")
        sub = col.column()
        sub.enabled = self.export_textures
        sub.prop(self, "output_dir")
        sub.prop(self, "texture_format")
        sub.prop(self, "file_prefix")

    # ------------------------------------------------------------------ run

    def execute(self, context):
        obj = context.active_object
        me = obj.data
        lines = [f"UDIM conversion — {obj.name}",
                 "DRY RUN: nothing changed" if self.dry_run else "APPLIED", ""]

        src_name = self.source_uv_map or me.uv_layers.active.name
        if not self.source_uv_map and src_name == self.uv_map_name:
            # Re-run after a previous conversion made the UDIM map active:
            # fall back to the first non-UDIM map rather than reading our own output.
            others = [l.name for l in me.uv_layers if l.name != self.uv_map_name]
            if others:
                src_name = others[0]
        lines.insert(2, f"Source UV map: {src_name}")
        if src_name not in me.uv_layers:
            self.report({'ERROR'}, f"UV map '{src_name}' not found")
            return {'CANCELLED'}
        if src_name == self.uv_map_name:
            self.report({'ERROR'}, "Source and UDIM UV map must differ")
            return {'CANCELLED'}

        # --- plan
        plan = udim.build_plan(obj, self.start_tile)
        channel_ext = (udim.channel_extensions(plan, self.texture_format)
                       if self.export_textures else {})
        if self.export_textures:
            udim.check_channel_colorspaces(plan)

        uv, loop_slots = udim.read_mesh_arrays(me, src_name)
        n_slots = len(obj.material_slots)
        loop_slots = um.clamp_slots(loop_slots, n_slots)
        bad = um.out_of_bounds_slots(uv, loop_slots, plan.slot_tiles.keys())

        self._describe_plan(plan, bad, n_slots, lines)

        # Every UV read feeding a converted image moves to the UDIM map, whatever
        # it read before: the image becomes tiled, and every other map still
        # holds the overlapping 0–1 layout. That includes copies of the source
        # map (a hand-split UVMap_Body / UVMap_Head reading the same layout)
        # and an empty UV Map node, which follows the render-active map and so
        # breaks with Make Active for Render off (owner, 2026-12-02).
        repoint = []
        if self.export_textures:
            seen = set()
            for mat, node, path in plan.uv_reads:
                current = node.uv_map if node.type == 'UVMAP' else node.attribute_name
                if node.as_pointer() in seen or current == self.uv_map_name:
                    continue
                seen.add(node.as_pointer())
                repoint.append((node, f"{udim.node_label(mat, node, path)}  (was '{current}')"))
            if repoint:
                lines += ["", f"UV reads to repoint to '{self.uv_map_name}':"]
                lines += [f"  {label}" for _node, label in repoint]

        out_dir = ""
        if self.export_textures:
            if self.output_dir.startswith("//") and not bpy.data.filepath:
                plan.errors.append("save the .blend first, or use an absolute output folder")
            out_dir = os.path.abspath(bpy.path.abspath(self.output_dir))
            prefix = um.sanitize(self.file_prefix or obj.name)
            lines += ["", f"Output: {out_dir}", "Texture sets:"]
            for ch, ext in channel_ext.items():
                lines.append(f"  {um.udim_filename(prefix, ch, '<UDIM>', ext)}")

        converted = sum(1 for _, _, why in plan.skipped if why == "already uses a UDIM image")
        if converted:
            # Any converted slot refuses the whole run, not just that slot. The
            # plan only covers the unconverted slots, and the UDIM map is
            # rewritten whole, so a partial re-run reset every converted slot
            # back to 0–1 on tile 1001 and renumbered the rest from 1001 on top
            # of the head (seen after swapping the cornea maps back by hand).
            plan.errors.append(
                f"{converted} slot(s) already use UDIM images, so this figure is already converted "
                f"(fully or partly). To change a texture now, edit its tile file and Reload the image; "
                f"to convert again, Ctrl+Z or restore the original materials first")
        elif not any(g.channels for g in plan.groups):   # untextured-only groups carry nothing to convert
            plan.errors.append("no material slot has an image texture")
        if plan.ucupaint:
            # Refused outright, not skipped per material: a skipped slot would sit
            # on top of another tile, and rewiring inside the Ucupaint tree would
            # be undone the next time Ucupaint rebuilds it from its layer data
            # (owner, 2026-12-02). Ucupaint has its own UDIM support.
            mats = sorted({m for m, _ in plan.ucupaint})
            plan.errors.append(
                f"{len(mats)} material(s) render through a Ucupaint layer stack, which manages its "
                f"own nodes: {', '.join(mats)}. Bake them, switch their active output to a plain "
                f"shader, or use Ucupaint's own UDIM tools")
        if self.export_textures:
            plan.errors += plan.rewire_errors
        if self.uv_map_name in me.uv_layers and not self.overwrite_uv_map:
            # Caught here, not only in write_udim_uv_map, so no textures get
            # exported for a conversion that can't finish.
            plan.errors.append(f"UV map '{self.uv_map_name}' already exists; "
                               f"enable 'Overwrite Existing' or pick another name")
        # Untextured groups have no maps to misplace, so they don't count
        # toward whether the textures already sit on their own tiles.
        textured = [g for g in plan.groups if g.channels]
        layout = um.existing_tile_layout(uv, loop_slots, [g.slots for g in textured]) if bad else None
        if layout:
            # Refused even with Ignore Out-of-Bounds UVs on: shifting groups that
            # already sit on their own tiles exports maps under the wrong tile
            # numbers. Supporting this layout is an open question in
            # the developer docs' "UDIM Conversion" page (CLAUDE.md links it).
            lines += ["", "Current UV tiles:"]
            lines += [f"  {t}  {self._group_label(g)}"
                      for g, t in zip(textured, layout) if t is not None]
            plan.errors.append("this figure's UVs already use a UDIM layout (each texture on its own "
                               "tile); only the textures aren't tiled, which this version doesn't convert")
        elif bad and not self.ignore_bounds:
            plan.errors.append("UVs outside 0–1 (see above); enable 'Ignore Out-of-Bounds UVs' to proceed")

        if plan.errors:
            lines += ["", "ERRORS:"] + [f"  {e}" for e in plan.errors]
        if plan.warnings:
            lines += ["", "Warnings:"] + [f"  {w}" for w in plan.warnings]

        if self.dry_run or plan.errors:
            _write_report(context, udim.REPORT_TEXT, lines)
            if plan.errors:
                self.report({'ERROR'}, f"{len(plan.errors)} error(s); see '{udim.REPORT_TEXT}'")
                return {'CANCELLED'}
            self.report({'INFO'}, f"Dry run: {len(plan.groups)} tile(s) planned; "
                                  f"see '{udim.REPORT_TEXT}'")
            return {'FINISHED'}

        # --- apply. Everything that can fail (file copies, loading the tiled
        # images, adding the UV map) runs before the mesh or any material is
        # changed, so a failure leaves the .blend as it was. Files already on
        # disk can't be rolled back; the report lists them under "Written:".
        tiled = {}
        apply_warnings = []
        if self.export_textures:
            lines += ["", "Written:"]
            try:
                udim_paths = udim.export_textures(
                    plan, channel_ext, out_dir, prefix, lines, self.texture_format)
                for ch, path in udim_paths.items():
                    tiles = udim.tiled_tiles_for_channel(plan, ch)
                    tiled[ch] = udim.load_tiled_image(
                        path, tiles, f"{prefix}_{ch}.<UDIM>",
                        udim.channel_colorspace(plan, ch), apply_warnings)
            except (OSError, ValueError, RuntimeError) as exc:
                return self._abort(context, lines, apply_warnings, tiled,
                                   f"exporting or loading textures: {exc}")

        table = um.build_offset_table(plan.slot_tiles, n_slots)
        new_uv = um.apply_offsets(uv, loop_slots, table)
        try:
            udim.write_udim_uv_map(me, self.uv_map_name, new_uv, self.overwrite_uv_map)
        except RuntimeError as exc:
            return self._abort(context, lines, apply_warnings, tiled,
                               f"writing the UV map: {exc}")

        if self.set_render_uv:
            layer = me.uv_layers[self.uv_map_name]
            me.uv_layers.active = layer
            layer.active_render = True

        if self.export_textures:
            n_nodes = udim.rewire_materials(plan, tiled)
            for node, _label in repoint:
                if node.type == 'UVMAP':
                    node.uv_map = self.uv_map_name
                else:
                    node.attribute_name = self.uv_map_name
            lines += ["", f"Rewired {n_nodes} image node(s) across "
                          f"{sum(len(g.materials) for g in plan.groups)} material(s)"]
            if repoint:
                lines.append(f"Repointed {len(repoint)} UV read(s) to '{self.uv_map_name}'")

        if apply_warnings:
            lines += ["", "Warnings while applying:"] + [f"  {w}" for w in apply_warnings]
        _write_report(context, udim.REPORT_TEXT, lines)
        self.report({'WARNING'} if apply_warnings else {'INFO'},
                    f"UDIM layout written to '{self.uv_map_name}' ({len(plan.groups)} tiles)"
                    + (f"; {len(apply_warnings)} warning(s)" if apply_warnings else ""))
        return {'FINISHED'}

    def _abort(self, context, lines, apply_warnings, tiled, reason):
        """Report a failed apply. Tiled images loaded so far have no users
        yet, so they're removed rather than left behind as orphans."""
        for img in tiled.values():
            bpy.data.images.remove(img)
        if apply_warnings:
            lines += ["", "Warnings while applying:"] + [f"  {w}" for w in apply_warnings]
        lines += ["", f"ABORTED {reason}", "Mesh and materials unchanged."]
        if self.export_textures:
            lines.append("Files listed under 'Written:' remain on disk.")
        _write_report(context, udim.REPORT_TEXT, lines)
        self.report({'ERROR'}, f"UDIM conversion aborted {reason}")
        return {'CANCELLED'}

    # -------------------------------------------------------------- report

    @staticmethod
    def _group_label(group):
        if group.key_channel is None:
            return f"{', '.join(m.name for m in group.materials)}  (no textures; UVs only)"
        label = group.channels[group.key_channel].name
        if group.key_channel != udim.PRIMARY_CHANNEL:
            label += f"  (no base color; grouped by {group.key_channel})"
        return label

    @staticmethod
    def _describe_plan(plan, bad, n_slots, lines):
        if plan.head_material:
            lines.append(f"Head map first: '{plan.head_material}'")
        else:
            lines.append("No head material recognized by name; tiles follow slot order")
        lines.append("Tiles:")
        for g in plan.groups:
            lines.append(f"  {g.tile}  {OT_ConvertToUdim_Operator._group_label(g)}")
            lines.append(f"        materials: {', '.join(m.name for m in g.materials)}")
            lines.append(f"        channels:  {', '.join(sorted(g.channels))}")
            for slot in g.slots:
                if slot in bad:
                    u0, v0, u1, v1 = bad[slot]
                    lines.append(f"        ! slot {slot} UVs out of bounds: "
                                 f"u {u0:.3f}–{u1:.3f}, v {v0:.3f}–{v1:.3f}")
        if plan.skipped:
            lines += ["", "Skipped slots:"]
            lines += [f"  [{s}] {name}: {why}" for s, name, why in plan.skipped]
        lines.append(f"\n{n_slots} slot(s), {len(plan.groups)} tile(s)")
