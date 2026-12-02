# SPDX-License-Identifier: GPL-3.0-or-later

from .convertToUdim import ConvertToUdim_Panel
from .fixPoserShapekeys import FixPoserShapekeys_Panel
from .importPoserFBX import ImportPoserFBX_Panel
from .rigNaming import RigNaming_Panel, RigNamingBones_Panel, RigNamingVertexGroups_Panel

# Registration order is the order the panels appear in the sidebar tab, and a
# sub-panel must be registered after its parent.
classes = (
    ImportPoserFBX_Panel,
    FixPoserShapekeys_Panel,
    RigNaming_Panel,
    RigNamingBones_Panel,
    RigNamingVertexGroups_Panel,
    ConvertToUdim_Panel,
)


def register():
    import bpy
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    import bpy
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
