# SPDX-License-Identifier: GPL-3.0-or-later

from .convertToUdim import ConvertToUdim_Panel
from .fixPoserShapekeys import (
    FixPoserShapekeys_Panel,
    JointCorrectives_Panel,
    POSER_UL_jcm_keys,
    POSER_UL_prebake_keys,
)
from .importPoserFBX import ImportPoserFBX_Panel, draw_file_import_menu
from .rigNaming import RigNaming_Panel, RigNamingBones_Panel, RigNamingVertexGroups_Panel

# Registration order is the order the panels appear in the sidebar tab, and a
# sub-panel must be registered after its parent.
classes = (
    POSER_UL_prebake_keys,
    POSER_UL_jcm_keys,
    ImportPoserFBX_Panel,
    FixPoserShapekeys_Panel,
    JointCorrectives_Panel,
    RigNaming_Panel,
    RigNamingBones_Panel,
    RigNamingVertexGroups_Panel,
    ConvertToUdim_Panel,
)


def register():
    import bpy
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(draw_file_import_menu)


def unregister():
    import bpy
    bpy.types.TOPBAR_MT_file_import.remove(draw_file_import_menu)
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
