# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from bpy.props import StringProperty


class OT_BrowsePosedObj_Operator(bpy.types.Operator):
    """Pick the OBJ Poser exported in the same pose as the FBX"""
    bl_idname = "poser.browse_posed_obj"
    bl_label = "Browse Poser Pose OBJ"
    bl_options = {'UNDO', 'INTERNAL'}

    # A FILE_PATH property's own folder button runs buttons.file_browse with its defaults, which
    # can't be given a filter, so the field is drawn with this button instead.
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.obj", options={'HIDDEN'})

    def invoke(self, context, event):
        current = context.scene.poser_shapekeys_addon.posed_obj_path
        if current:
            self.filepath = bpy.path.abspath(current)
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        path = self.filepath
        # Store it the way Blender's own file fields do: relative to the .blend when it's saved
        # and the Relative Paths preference is on (the import resolves it with abspath).
        if bpy.data.filepath and context.preferences.filepaths.use_relative_paths:
            try:
                path = bpy.path.relpath(path)
            except ValueError:
                # Another drive on Windows: no relative form exists, keep it absolute.
                pass
        context.scene.poser_shapekeys_addon.posed_obj_path = path
        return {'FINISHED'}
