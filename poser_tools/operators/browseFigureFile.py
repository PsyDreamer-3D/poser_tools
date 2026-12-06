# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from bpy.props import EnumProperty, StringProperty

# target → (scene setting it writes, file pattern, what to pick)
_TARGETS = {
    'CR2': ("cr2_path", "*.cr2", "the figure's .cr2, in its Runtime folder"),
    'OBJ': ("posed_obj_path", "*.obj", "the OBJ Poser exported in the same pose as the FBX"),
}


class OT_BrowseFigureFile_Operator(bpy.types.Operator):
    bl_idname = "poser.browse_figure_file"
    bl_label = "Browse"
    bl_options = {'UNDO', 'INTERNAL'}

    # A FILE_PATH property's own folder button runs buttons.file_browse with its defaults, which
    # can't be given a filter, so the CR2 and OBJ fields are plain strings drawn with this button.
    target: EnumProperty(items=[(k, k, "") for k in _TARGETS], options={'HIDDEN'})
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="", options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return f"Pick {_TARGETS[properties.target][2]}"

    def invoke(self, context, event):
        prop, pattern, _ = _TARGETS[self.target]
        self.filter_glob = pattern
        current = getattr(context.scene.poser_shapekeys_addon, prop)
        if current:
            self.filepath = bpy.path.abspath(current)
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        path = self.filepath
        # Store it the way Blender's own file fields do: relative to the .blend when it's saved
        # and the Relative Paths preference is on (every reader resolves it with abspath).
        if bpy.data.filepath and context.preferences.filepaths.use_relative_paths:
            try:
                path = bpy.path.relpath(path)
            except ValueError:
                # Another drive on Windows: no relative form exists, keep it absolute.
                pass
        setattr(context.scene.poser_shapekeys_addon, _TARGETS[self.target][0], path)
        return {'FINISHED'}
