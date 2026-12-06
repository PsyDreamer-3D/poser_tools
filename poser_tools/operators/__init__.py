# SPDX-License-Identifier: GPL-3.0-or-later

from .convertToUdim import OT_ConvertToUdim_Operator
from .fixPoserShapekeys import OT_FixPoserShapekeys_Operator
from .headDialBake import OT_BakeHeadDials_Operator, OT_CopyPrebakeShapeKeys_Operator
from .importPoserFBX import OT_ImportPoserFBX
from .renameArmatureBones import OT_RenameArmatureBones_Operator, OT_PrefixArmatureBones_Operator
from .renameWeightGroups import OT_RenameWeightGroups_Operator, OT_PrefixWeightGroups_Operator

classes = (
    OT_ImportPoserFBX,
    OT_FixPoserShapekeys_Operator,
    OT_BakeHeadDials_Operator,
    OT_CopyPrebakeShapeKeys_Operator,
    OT_ConvertToUdim_Operator,
    OT_RenameArmatureBones_Operator,
    OT_PrefixArmatureBones_Operator,
    OT_RenameWeightGroups_Operator,
    OT_PrefixWeightGroups_Operator,
)


def register():
    import bpy
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    import bpy
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
