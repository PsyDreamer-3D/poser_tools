# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from ..properties.poserToolsAddonSettings import _JCM_MODE_ITEMS, _LEGACY_DAZ_MODE_ITEMS


_BONE_AXES = (
    ('X',  "X Axis",  ""),
    ('Y',  "Y Axis",  ""),
    ('Z',  "Z Axis",  ""),
    ('-X', "-X Axis", ""),
    ('-Y', "-Y Axis", ""),
    ('-Z', "-Z Axis", ""),
)


class OT_ImportPoserFBX(bpy.types.Operator):
    """Import a Poser FBX file with settings pre-configured for Poser figures"""
    bl_idname = "poser.import_poser_fbx"
    bl_label = "Import Poser FBX"
    bl_options = {'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.fbx", options={'HIDDEN'})

    use_custom_normals: BoolProperty(
        name="Custom Normals",
        description="Import custom normals, if available (otherwise Blender will recompute them)",
        default=False,
    )
    ignore_leaf_bones: BoolProperty(
        name="Ignore Leaf Bones",
        description="Ignore the last bone at the end of each chain",
        default=False,
    )
    force_connect_children: BoolProperty(
        name="Force Connect Children",
        description="Force connection of children bones to their parent, "
                    "even if their computed head/tail positions do not match",
        default=True,
    )
    automatic_bone_orientation: BoolProperty(
        name="Automatic Bone Orientation",
        description="Try to align the major bone axis with the bone children",
        default=True,
    )
    primary_bone_axis: EnumProperty(
        name="Primary Bone Axis",
        items=_BONE_AXES,
        default='Y',
    )
    secondary_bone_axis: EnumProperty(
        name="Secondary Bone Axis",
        items=_BONE_AXES,
        default='X',
    )
    poser_pose_mode: EnumProperty(
        name="Use Poser Pose as Rest",
        description="Import the figure in the pose Poser shows instead of its zero pose",
        items=(
            ('AUTO', "Auto-Detect",
             "Millennium 4 figures (Victoria 4, Michael 4, Aiko 4, Hiro 4), and figures with props "
             "Poser moved for the pose (AnimeDoll's eyes), take the pose Poser shows: it flattens "
             "Mil4 feet and keeps Aiko 4 / Hiro 4 eyes and jaw. Other figures keep their zero pose"),
            ('ON', "Force On",
             "Every figure takes the pose Poser shows as its rest pose, such as LaFemme's stance, "
             "or a figure whose zero pose looks wrong"),
            ('OFF', "Force Off", "Every figure and prop keeps its zero pose"),
        ),
        default='AUTO',
    )
    separate_figures: BoolProperty(
        name="Separate Figures",
        description="Separate conforming figures (hair, clothing) into their own armatures "
                    "and rename vertex groups to match the primary armature",
        default=True,
    )
    consolidate_shapekeys: BoolProperty(
        name="Consolidate Shape Keys",
        description="Merge Poser's split parent/child morphs into single shape keys, right after "
                    "import, and drive, keep or bake joint-corrective (JCM) morphs as Joint "
                    "Correctives says",
        default=True,
    )
    legacy_daz_mode: EnumProperty(
        name="Legacy Daz3D Figure",
        description="Millennium 3/4 figures (Michael 4, Victoria 4, Aiko 3, …) use a 'p'/'PBM' "
                    "name prefix instead of Blender's numeric suffix -- auto-detected from the "
                    "imported shape-key names, override only if detection guessed wrong",
        items=_LEGACY_DAZ_MODE_ITEMS,
        default='AUTO',
    )
    jcm_mode: EnumProperty(
        name="Joint Correctives",
        description="What consolidation does with joint-corrective morphs (JCMs and JSMs)",
        items=_JCM_MODE_ITEMS,
        default='AUTO',
    )
    # No CR2 property here: this dialog is itself Blender's file browser, and a FILE_PATH
    # field drawn in it can't open a second one ("Cannot activate a file selector dialog,
    # one already open"). The CR2 is the scene's poser_shapekeys_addon.cr2_path, set in
    # the sidebar; the dialog only shows which file that is.

    def draw(self, context):
        # No property split: at the file browser's default width the split's
        # right column cut labels like "Automatic Bone Orientation" short.
        # Checkboxes carry their label in full; dropdowns get theirs above.
        layout = self.layout
        layout.use_property_split = False
        layout.use_property_decorate = False

        layout.prop(self, "use_custom_normals")

        header, body = layout.panel("POSER_FBX_import_armature", default_closed=False)
        header.label(text="Armature")
        if body:
            body.label(text="Use Poser Pose as Rest:")
            body.prop(self, "poser_pose_mode", text="")
            # The sidebar field overrides the same-name OBJ beside the FBX; it lives
            # there, like the CR2, because this dialog can't host a file field.
            obj_path = context.scene.poser_shapekeys_addon.posed_obj_path
            sub = body.column()
            sub.enabled = self.poser_pose_mode != 'OFF'
            if obj_path:
                sub.label(text=f"Pose OBJ: {bpy.path.basename(obj_path)}", icon='FILE')
            else:
                sub.label(text="Pose OBJ: same-name .obj beside the FBX", icon='INFO')
            body.prop(self, "ignore_leaf_bones")
            body.prop(self, "force_connect_children")
            body.prop(self, "automatic_bone_orientation")
            body.label(text="Primary / Secondary Bone Axis:")
            row = body.row(align=True)
            row.prop(self, "primary_bone_axis", text="")
            row.prop(self, "secondary_bone_axis", text="")
            body.prop(self, "separate_figures")

        header, body = layout.panel("POSER_FBX_import_shape_keys", default_closed=False)
        header.label(text="Shape Keys")
        if body:
            body.prop(self, "consolidate_shapekeys")
            sub = body.column()
            sub.enabled = self.consolidate_shapekeys
            sub.label(text="Legacy Daz3D Figure:")
            sub.prop(self, "legacy_daz_mode", text="")
            sub.label(text="Joint Correctives (JCMs):")
            sub.prop(self, "jcm_mode", text="")
            cr2_path = context.scene.poser_shapekeys_addon.cr2_path
            sub.label(text="Figure CR2 (Mil4, JCM drivers):")
            if cr2_path:
                sub.label(text=bpy.path.basename(cr2_path), icon='FILE')
            else:
                sub.label(text="None: set it in the Poser tab", icon='INFO')

    def _report_posed_obj(self, context, posed_obj, obj_file):
        """Status line plus a Poser Import Report listing how far Poser's OBJ was from the estimate."""
        from ..core.utils import _write_report
        status = posed_obj["status"]
        obj_name = bpy.path.basename(obj_file)
        if status == "used":
            msg = (f"Rest shape taken from Poser's OBJ ({obj_name}): {posed_obj['over_1mm']} vertices moved "
                   f"more than 1 mm from the skin-weight estimate, up to {posed_obj['max_mm']:.1f} mm")
            self.report({'INFO'}, msg)
        elif status == "unused":
            msg = f"Poser Pose OBJ ({obj_name}) not needed: {posed_obj['message']}"
            self.report({'INFO'}, msg)
        else:
            msg = (f"Poser Pose OBJ ({obj_name}) not used, rest shape estimated from skin weights: "
                   f"{posed_obj['message']}")
            self.report({'WARNING'}, f"{msg} (see the 'Poser Import Report' text block)")
        lines = [msg, ""]
        if posed_obj.get("parts"):
            # A small pose change between the OBJ and the FBX passes the match check;
            # this list is where it would show (one body part far off, the rest near 0).
            lines.append("Largest difference between the OBJ and the skin-weight estimate, by bone:")
            lines += [f"  {name}: {mm:.2f} mm" for name, mm in posed_obj["parts"] if mm >= 0.1]
        _write_report(context, "Poser Import Report", lines)

    def _report_pose_bake(self, context, pose_bake, obj_file):
        if pose_bake.error is None and pose_bake.posed_obj is not None:
            self._report_posed_obj(context, pose_bake.posed_obj, obj_file)
        if pose_bake.error is not None:
            from ..core.utils import _write_report
            _write_report(context, "Poser Import Report", [
                "Poser's pose was not applied to the rest pose; the figure was imported in its zero pose.",
                "",
                pose_bake.traceback,
            ])
            self.report({'WARNING'}, f"Poser pose not applied, so feet and eyes may not match Poser: "
                                     f"{pose_bake.error} (see the 'Poser Import Report' text block)")
            return
        summary = pose_bake.summary
        if pose_bake.auto_kept_zero:
            self.report({'INFO'}, "Kept the zero pose as rest: not a Millennium 4 figure and no props "
                                  "Poser moved (Use Poser Pose as Rest: Auto-Detect)")
            return
        if not summary or not summary["bones_moved"]:
            return
        msg = f"Applied Poser's pose to the rest pose: {len(summary['bones_moved'])} bone(s) moved"
        if summary["bones_scaled"]:
            msg += f", scale baked on {', '.join(summary['bones_scaled'])}"
        conformed = summary.get("conformed") or []
        if conformed:
            msg += f"; {len(conformed)} conformed item(s) posed to match the figure"
            skipped = sum(n for _, n in conformed)
            if skipped:
                msg += f" ({skipped} bone(s) left out: rotation order differs from the figure's)"
        if pose_bake.auto_reason == "props":
            msg += f" (Auto-Detect: Poser placed {', '.join(summary['props_placed'])} for this pose)"
        if summary["skipped"]:
            msg += f"; not adjusted: {'; '.join(summary['skipped'])}"
        self.report({'WARNING'} if summary["skipped"] else {'INFO'}, msg)

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        from ..vendor.io_scene_fbx import import_fbx
        from ..core.fbx_rest_pose import poser_pose_baked, sibling_obj_path
        from ..core.functionsArmature import (
            fix_camera_target_bones,
            center_neck_bone_tail,
            delete_body_bone,
            recalculate_bone_rolls,
            align_terminal_bones_to_parent,
            compute_vertex_group_centroids,
            mirror_wrong_side_bones,
        )
        from ..core.functionsMesh import (
            remove_loose_verts,
            remove_unused_material_slots,
            sort_material_slots_by_face_order,
        )
        from ..core.functionsPoserFigure import (
            suggest_primary_root,
            separate_armatures,
            strip_trailing_digits_from_bones,
            rename_conforming_vertex_groups,
            name_conforming_armatures,
            reparent_conforming_meshes,
            detach_bone_parented,
            apply_object_transforms,
            reattach_to_bones,
        )
        from ..core.functionsShapeKeys import CONFORMING_PROP

        wm = context.window_manager
        wm.progress_begin(0, 100)
        mirrored = []
        reattached, unattached = [], []

        try:
            wm.progress_update(0)
            # Bakes Poser's displayed pose into the parsed file before the importer
            # builds anything; see core/fbx_rest_pose.py for why it's needed.
            obj_path = context.scene.poser_shapekeys_addon.posed_obj_path
            obj_file = bpy.path.abspath(obj_path) if obj_path else sibling_obj_path(self.filepath)
            with poser_pose_baked(self.poser_pose_mode, obj_file) as pose_bake:
                result = import_fbx.load(
                    self, context,
                    filepath=self.filepath,
                    # Never on: the vendored animation path predates Blender 5's
                    # slotted actions, and the result wouldn't survive the fixes
                    # below anyway. See "Import Animation was removed" in CLAUDE.md.
                    use_anim=False,
                    use_custom_normals=self.use_custom_normals,
                    force_connect_children=self.force_connect_children,
                    automatic_bone_orientation=self.automatic_bone_orientation,
                    ignore_leaf_bones=self.ignore_leaf_bones,
                    primary_bone_axis=self.primary_bone_axis,
                    secondary_bone_axis=self.secondary_bone_axis,
                    axis_forward='-Z',
                    axis_up='Y',
                    use_image_search=True,
                    use_custom_props=True,
                    use_prepost_rot=True,
                )
            wm.progress_update(40)

            if 'FINISHED' not in result:
                return result

            imported = list(context.selected_objects)
            armature = next((obj for obj in imported if obj.type == 'ARMATURE'), None)
            mesh_objects = [obj for obj in imported if obj.type == 'MESH']

            # Props attached to a body part come in parented to its bone, which the scale
            # apply and the bone fixes below would carry far off; they go back on the same
            # bone at the end.
            detached = detach_bone_parented(imported)
            # Apply Poser's 1/100 scale and axis rotation.
            apply_object_transforms(imported)

            # --- Mesh corrections ---
            n_meshes = max(len(mesh_objects), 1)
            for i, obj in enumerate(mesh_objects):
                wm.progress_update(40 + int(20 * i / n_meshes))
                remove_loose_verts(obj)
                remove_unused_material_slots(obj)
                sort_material_slots_by_face_order(obj)
            wm.progress_update(60)

            # --- Armature corrections ---
            if armature is not None:
                armature.show_in_front = True
                armature.display_type = 'WIRE'

                # Hide any extra armatures that arrived directly from the FBX
                # (e.g. a conforming figure already stored as its own armature object).
                for obj in imported:
                    if obj.type == 'ARMATURE' and obj is not armature:
                        obj.hide_viewport = True

                # Detect primary root before entering Edit Mode so Body* bones are still present.
                figure_name = suggest_primary_root(armature)

                # Compute thumb-tip centroids while still in Object Mode (mesh data accessible).
                centroids = compute_vertex_group_centroids(armature, mesh_objects)
                wm.progress_update(70)

                context.view_layer.objects.active = armature
                # Edit-mode toggles stay as bpy.ops: armature.edit_bones only
                # exists in Edit Mode and has no bpy.data-level accessor.
                bpy.ops.object.mode_set(mode='EDIT')
                try:
                    # In a posed rest a joint off the midline is usually the pose, so the bake,
                    # which sees the zero pose, decides for both side fixes below.
                    baked = pose_bake.summary if pose_bake.summary and pose_bake.summary["bones_moved"] else None
                    fix_camera_target_bones(armature)
                    if not (baked and baked["neck_sideways"]):
                        center_neck_bone_tail(armature)
                    align_terminal_bones_to_parent(armature, centroids)
                    # Before the roll pass, so rolls are computed for the final positions.
                    # A baked file already has these bones back on their side.
                    mirrored = baked["mirrored"] if baked else mirror_wrong_side_bones(armature, centroids)
                    recalculate_bone_rolls(armature)
                    wm.progress_update(80)

                    armatures_before = {o.name for o in bpy.data.objects if o.type == 'ARMATURE'}

                    if figure_name is not None and self.separate_figures:
                        # separate_armatures() exits with armature active in Edit Mode.
                        separate_armatures(figure_name, armature)

                    # Delete non-deforming Body root from primary (still in Edit Mode).
                    delete_body_bone(armature)
                    strip_trailing_digits_from_bones(armature)
                finally:
                    # If a correction above raises, don't leave the user in Edit Mode on a
                    # half-corrected armature; the exception still propagates and Blender
                    # reports it. The mode check skips the switch if a step already left
                    # Edit Mode, so a second error can't mask the first.
                    if context.mode != 'OBJECT':
                        bpy.ops.object.mode_set(mode='OBJECT')
                wm.progress_update(90)

                # Armatures split out by separate_armatures().
                armatures_after = {o.name for o in bpy.data.objects if o.type == 'ARMATURE'}
                new_from_separate = [bpy.data.objects[n] for n in (armatures_after - armatures_before)]
                # Armatures that arrived as separate objects in the FBX (not the primary).
                fbx_conforming = [obj for obj in imported if obj.type == 'ARMATURE' and obj is not armature]
                seen = {arm.name for arm in new_from_separate}
                conforming_armatures = new_from_separate + [a for a in fbx_conforming if a.name not in seen]
                if conforming_armatures:
                    rename_conforming_vertex_groups(
                        conforming_armatures,
                        context.view_layer.objects,
                    )
                    name_conforming_armatures(conforming_armatures)
                    # Tagged so later steps can tell the figure from its hair and clothing
                    # (developer docs, "Conforming Hair & Clothing"); consolidation skips the
                    # M4 CR2 pass.
                    for conf in reparent_conforming_meshes(armature, conforming_armatures):
                        conf.data[CONFORMING_PROP] = True
                    for arm_obj in conforming_armatures:
                        arm_obj.hide_viewport = True
                    context.view_layer.objects.active = armature

                armature.name = "Armature"
                if pose_bake.joint_frames:
                    # For JCM drivers, now or from the re-run button (core/jcm_drivers.py).
                    from ..core.jcm_drivers import store_joint_frames
                    store_joint_frames(armature, pose_bake.joint_frames)
                reattached, unattached = reattach_to_bones(
                    detached, [armature, *conforming_armatures])

            wm.progress_update(100)

        finally:
            wm.progress_end()

        self._report_pose_bake(context, pose_bake, obj_file)
        if pose_bake.root_only_error:
            self.report({'WARNING'}, "Vertices weighted only to the figure's root got no bone, so they "
                        f"won't follow a pose: {pose_bake.root_only_error}")
        assigned = {name: n for name, (n, _) in pose_bake.root_only.items() if n}
        unreached = {name: n for name, (_, n) in pose_bake.root_only.items() if n}
        if assigned:
            # Named in full: it's a change to the FBX's own weights.
            self.report({'INFO'}, "Weighted vertices Poser weights only to the figure's root to their "
                        "neighbors' bone: " + ", ".join(f"{name} ({n})" for name, n in assigned.items()))
        if unreached:
            self.report({'WARNING'}, "Vertices weighted only to the figure's root, with no weighted "
                        "neighbor, are in no vertex group: "
                        + ", ".join(f"{name} ({n})" for name, n in unreached.items()))
        if pose_bake.root_placement_error:
            self.report({'WARNING'}, "Couldn't check whether Poser moved or scaled the whole figure: "
                        f"{pose_bake.root_placement_error}")
        if pose_bake.root_placement:
            # Grouped by what moved: a scaled figure's conformed items repeat its scale.
            groups = {}
            for name, dials in pose_bake.root_placement.items():
                groups.setdefault(", ".join(dials), []).append(name)
            self.report({'WARNING'}, "Poser's figure placement (BODY dials) isn't imported, so the "
                        "figure sits where BODY is at zero: "
                        + "; ".join(f"{', '.join(names)}: {dials}" for dials, names in groups.items())
                        + ". Zero BODY in Poser before exporting, or move or scale the armatures to match")
        if pose_bake.joint_frames_error:
            self.report({'WARNING'}, "Couldn't read the joints' rotation frames from the FBX, so JCMs "
                        f"can't be driven: {pose_bake.joint_frames_error}")
        if mirrored:
            self.report({'INFO'}, f"Moved {len(mirrored)} bone(s) back to their own side: {', '.join(mirrored)}")
        if reattached:
            self.report({'INFO'}, "Kept {} prop(s) on their bone: {}".format(
                len(reattached), ", ".join(f"{obj.name} ({bone})" for obj, bone in reattached)))
        if unattached:
            self.report({'WARNING'}, "Bone gone after the armature fixes; parented to the armature instead: "
                        + ", ".join(obj.name for obj in unattached))

        if 'FINISHED' in result:
            # What the eye/jaw drivers need to know about this import, kept on the mesh so the
            # re-run button can build them later too (core/m4_dial_drivers.py).
            from ..core.m4_dial_drivers import POSED_OBJ_PROP, REST_BAKED_PROP
            rest_baked = bool(pose_bake.baked and pose_bake.error is None)
            obj_used = obj_file if (pose_bake.posed_obj or {}).get("status") == "used" else ""
            for obj in mesh_objects:
                obj.data[REST_BAKED_PROP] = rest_baked
                if obj_used:
                    obj.data[POSED_OBJ_PROP] = obj_used

        # Shape-key consolidation runs outside the import's progress context
        # (consolidate_poser_shapekeys drives its own progress bar). The only
        # early return above ('FINISHED' not in result) exits before this point.
        if self.consolidate_shapekeys and 'FINISHED' in result:
            from ..core.m4_dial_drivers import add_dial_drivers, add_mil3_eye_drivers
            from ..core.jcm_drivers import build_jcm_drivers, is_jcm_name, plan_jcm_drivers
            from ..core.functionsShapeKeys import (
                CR2_PATH_PROP,
                consolidate_poser_shapekeys,
                format_consolidation_summary,
                is_conforming,
            )
            from ..core.morph_names import (
                CR2ReadError,
                has_millennium4_names,
                millennium4_cr2_names,
                read_figure_cr2,
            )
            from ..core.utils import _write_report

            report_lines = []
            done = 0
            any_warning = False
            pending = 0
            driven_bones = []
            driven_jcms = 0
            scene_cr2 = context.scene.poser_shapekeys_addon.cr2_path
            cr2_path = bpy.path.abspath(scene_cr2) if scene_cr2 else ""
            figure_cr2 = None
            m4_names = None
            cr2_tried = False
            for obj in mesh_objects:
                if obj.data.shape_keys is None or obj.get("morphs_consolidated"):
                    continue
                key_blocks = obj.data.shape_keys.key_blocks
                cr2_lines = []
                own_figure = not is_conforming(obj)
                is_m4 = has_millennium4_names(k.name for k in key_blocks)
                has_jcm = any(is_jcm_name(k.name) for k in key_blocks)  # JCMs and JSMs
                drive_jcm = has_jcm and self.jcm_mode == 'AUTO'
                # Reading a Millennium 4 CR2 follows ~1,000 readScript files (about a
                # second), so it's done once, for the figure's own mesh: it's needed for
                # Mil4 names, JCM drivers or Mil3 eye drivers.
                if cr2_path and not cr2_tried and own_figure:
                    cr2_tried = True
                    try:
                        figure_cr2 = read_figure_cr2(cr2_path)
                    except CR2ReadError as exc:
                        cr2_lines.append(f"WARNING: CR2 not used: {exc}")
                        self.report({'WARNING'}, f"Figure CR2 not used: {exc}")
                if figure_cr2 is not None and is_m4 and m4_names is None:
                    m4_names = millennium4_cr2_names(figure_cr2)
                jcm_lines = []
                jcm_plan = None
                if has_jcm and self.jcm_mode == 'BAKE':
                    jcm_lines.append("Joint Correctives: Bake and Remove, so JCMs and JSMs were "
                                     "baked at their Poser values and removed.")
                elif drive_jcm and own_figure:
                    if figure_cr2 is not None:
                        jcm_plan = plan_jcm_drivers(obj, figure_cr2, jcm_lines)
                    elif not cr2_path:
                        jcm_lines.append("No Figure CR2 set: JCMs and JSMs baked at their Poser "
                                         "values and removed. Set it before importing to keep "
                                         "them, driven by the joints.")
                rep = consolidate_poser_shapekeys(obj, key_blocks, self.legacy_daz_mode, m4_names,
                                                  jcm_plan, keep_jcm=self.jcm_mode == 'KEEP')
                obj["morphs_consolidated"] = True
                drv_lines = []
                drivers = None
                if rep["m4_cr2"] == "applied":
                    drivers = add_dial_drivers(obj, m4_names.dial_transforms, m4_names.key_name)
                elif figure_cr2 is not None and own_figure and not is_m4:
                    drivers = add_mil3_eye_drivers(obj, figure_cr2)
                if drivers is not None:
                    driven_bones += drivers["bones"]
                    drv_lines = drivers["log"]
                if rep["m4_cr2"] == "applied" or rep["jcm_driven"] or (drivers and drivers["bones"]):
                    obj.data[CR2_PATH_PROP] = cr2_path
                if rep["jcm_driven"]:
                    jcm_plan["correctives"] = [c for c in jcm_plan["correctives"]
                                               if c.key_name in rep["jcm_driven"]]
                    driven_jcms += len(build_jcm_drivers(obj, jcm_plan, jcm_lines)["keys"])
                done += 1
                pending += rep["m4_cr2"] == "pending"
                any_warning = (any_warning or bool(rep["overlaps"]) or rep["m4_cr2"] == "pending"
                               or any(line.startswith("WARNING") for line in jcm_lines))
                report_lines += [
                    f"=== {obj.name} ===",
                    format_consolidation_summary(rep),
                    *cr2_lines,
                    *drv_lines,
                    *jcm_lines,
                    *rep["log"],
                    "",
                ]
            if report_lines:
                _write_report(context, "Poser Shapekey Report", report_lines)
                msg = f"Consolidated shape keys on {done} mesh(es) — see the 'Poser Shapekey Report' text block"
                if driven_bones:
                    msg += f". Head dials now drive {', '.join(driven_bones)}"
                if driven_jcms:
                    msg += f". Joint rotations now drive {driven_jcms} JCM key(s)"
                if pending:
                    msg += (f". {pending} mesh(es) have Millennium 4 morphs and need the figure's CR2: "
                            "set it in the Shape Key Consolidation panel and press Consolidate Shape Keys")
                self.report({'WARNING'} if any_warning else {'INFO'}, msg)

        return result
