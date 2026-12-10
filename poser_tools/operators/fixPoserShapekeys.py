# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from ..core.functionsShapeKeys import (
    CR2_PATH_PROP,
    M4_CR2_PENDING_PROP,
    consolidate_poser_shapekeys,
    finish_millennium4_names,
    format_consolidation_summary,
    is_conforming,
    is_jcm_shapekey,
)
from ..core.jcm_drivers import MILLENNIUM4_JCM_NOTE, build_jcm_drivers, plan_jcm_drivers
from ..core.m4_dial_drivers import add_dial_drivers
from ..core.morph_names import (
    CR2ReadError,
    has_millennium4_names,
    millennium4_cr2_names,
    read_figure_cr2,
    read_millennium4_cr2,
)
from ..core.utils import _write_report

_REPORT_TEXT = "Poser Shapekey Report"


class OT_FixPoserShapekeys_Operator(bpy.types.Operator):
    bl_idname = "poser.fix_poser_shapekeys"
    bl_label = "Consolidate Shape Keys"
    bl_description = ("Merge Poser's split parent/child morphs into single shape keys, and drive, "
                      "keep or bake joint-corrective (JCM) morphs as Joint Correctives says (driving "
                      "needs the figure's CR2). Runs on import; use this to re-run it, for a mesh imported another "
                      "way, or to finish a Millennium 4 figure once its CR2 is set")
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.active_object is None or context.active_object.type != 'MESH':
            return False

        return True

    def _read_cr2(self, path):
        """Millennium4Names for `path`, or None after reporting why it couldn't be read."""
        try:
            return read_millennium4_cr2(path)
        except CR2ReadError as exc:
            self.report({'ERROR'}, f"Figure CR2 not used: {exc}")
            return None

    def execute(self, context):
        obj = context.active_object
        options = context.scene.poser_shapekeys_addon
        cr2_path = bpy.path.abspath(options.cr2_path) if options.cr2_path else obj.data.get(CR2_PATH_PROP, "")

        if obj.get("morphs_consolidated") is True:
            if not obj.get(M4_CR2_PENDING_PROP):
                self.report({'INFO'}, "Morphs already consolidated on this mesh.")
                return {'CANCELLED'}
            return self._finish_millennium4(context, obj, cr2_path)

        if obj.data.shape_keys is None:
            self.report({'ERROR'}, "Active mesh has no shape keys.")
            return {'CANCELLED'}

        shapekeys = obj.data.shape_keys.key_blocks
        m4_names = None
        jcm_plan = None
        drv_lines = []
        is_m4 = has_millennium4_names(sh.name for sh in shapekeys)
        has_jcm = any(is_jcm_shapekey(sh.name) for sh in shapekeys)
        drive_jcm = has_jcm and options.jcm_mode == 'AUTO'
        if cr2_path and not is_conforming(obj) and (is_m4 or drive_jcm):
            try:
                figure = read_figure_cr2(cr2_path)
            except CR2ReadError as exc:
                self.report({'ERROR'}, f"Figure CR2 not used: {exc}")
                return {'CANCELLED'}
            if is_m4:
                m4_names = millennium4_cr2_names(figure)
            if drive_jcm and is_m4:
                drv_lines.append(MILLENNIUM4_JCM_NOTE)
            elif drive_jcm:
                jcm_plan = plan_jcm_drivers(obj, figure, drv_lines)

        report = consolidate_poser_shapekeys(obj, shapekeys, options.legacy_daz_mode, m4_names, jcm_plan,
                                             keep_jcm=options.jcm_mode == 'KEEP')
        obj["morphs_consolidated"] = True
        if report["m4_cr2"] == "applied" or report["jcm_driven"]:
            obj.data[CR2_PATH_PROP] = cr2_path
        if report["m4_cr2"] == "applied":
            drv_lines += add_dial_drivers(obj, m4_names)["log"]
        if report["jcm_driven"]:
            jcm_plan["correctives"] = [c for c in jcm_plan["correctives"]
                                       if c.key_name in report["jcm_driven"]]
            build_jcm_drivers(obj, jcm_plan, drv_lines)

        summary = format_consolidation_summary(report)

        header = [summary]
        if report['overlaps']:
            n_ov = len(report['overlaps'])
            header.append(f"{n_ov} morph(s) had overlapping child deltas (summed, may over-shoot) — details below")
            self.report(
                {'WARNING'},
                f"{summary}. {n_ov} morph(s) with overlapping child deltas — see the '{_REPORT_TEXT}' text block.",
            )
        elif report["m4_cr2"] == "pending":
            self.report({'WARNING'}, f"{summary}. Set the Figure CR2 field and press this again.")
        else:
            self.report({'INFO'}, summary)

        _write_report(context, _REPORT_TEXT, header + ["", *drv_lines, *report['log']])
        return {'FINISHED'}

    def _finish_millennium4(self, context, obj, cr2_path):
        """Second run on a Millennium 4 mesh consolidated without its CR2."""
        if not cr2_path:
            self.report({'ERROR'}, "This Millennium 4 figure needs its CR2: set the Figure CR2 field.")
            return {'CANCELLED'}
        if obj.data.shape_keys is None:
            self.report({'ERROR'}, "Active mesh has no shape keys.")
            return {'CANCELLED'}
        m4_names = self._read_cr2(cr2_path)
        if m4_names is None:
            return {'CANCELLED'}

        out = finish_millennium4_names(obj, m4_names)
        obj.data[CR2_PATH_PROP] = cr2_path
        drivers = add_dial_drivers(obj, m4_names)
        summary = (f"Millennium 4 names applied from the CR2: merged {len(out['slices_merged'])} "
                   f"morph piece(s), renamed {len(out['collision_renamed'])} label collision(s)")
        if drivers["bones"]:
            summary += f"; head dials now drive {', '.join(drivers['bones'])}"
        if out["overlaps"]:
            self.report({'WARNING'}, f"{summary}; {len(out['overlaps'])} with overlapping deltas — "
                                     f"see the '{_REPORT_TEXT}' text block.")
        else:
            self.report({'INFO'}, summary)
        _write_report(context, _REPORT_TEXT, [summary, "", *drivers["log"], *out["log"]])
        return {'FINISHED'}
