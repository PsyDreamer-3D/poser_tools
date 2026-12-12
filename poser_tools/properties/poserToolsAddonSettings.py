# SPDX-License-Identifier: GPL-3.0-or-later

import bpy
from bpy.props import (BoolProperty, EnumProperty, StringProperty)

_LEGACY_DAZ_MODE_ITEMS = (
    ('AUTO', "Auto-Detect", "Sniff the raw shape-key names for the Mil3/Mil4 'p'/'PBM' prefix convention"),
    ('ON', "Force On", "Treat as a legacy Daz3D figure (Millennium 3/4) regardless of detection"),
    ('OFF', "Force Off", "Treat as a modern figure (Genesis or newer) regardless of detection"),
)

# What consolidation does with joint-corrective morphs (JCMs, and Millennium 4's JSMs);
# core/functionsShapeKeys.py.
_JCM_MODE_ITEMS = (
    ('AUTO', "Drive with CR2",
     "With the Figure CR2, the joints drive the JCMs and JSMs as in Poser; without it they're "
     "baked into the mesh at their Poser values and removed"),
    ('KEEP', "Keep Without Drivers",
     "Keep every JCM and JSM as a plain shape key at its Poser value, for driving it yourself or "
     "from a rig"),
    ('BAKE', "Bake and Remove",
     "Bake the JCMs and JSMs into the mesh at their Poser values and remove them, even with the "
     "Figure CR2 set"),
)


class PoserShapeKeysAddon_Settings(bpy.types.PropertyGroup):
    legacy_daz_mode: EnumProperty(
        name="Legacy Daz3D Figure",
        description="Millennium 3/4 figures (Michael 4, Victoria 4, Aiko 3, …) use a 'p'/'PBM' "
                    "name prefix instead of Blender's numeric suffix",
        items=_LEGACY_DAZ_MODE_ITEMS,
        default='AUTO',
    )

    jcm_mode: EnumProperty(
        name="Joint Correctives",
        description="What Consolidate Shape Keys does with joint-corrective morphs (JCMs and JSMs)",
        items=_JCM_MODE_ITEMS,
        default='AUTO',
    )

    cr2_path: StringProperty(
        name="Figure CR2",
        description="The figure's .cr2, in its Runtime folder. Required for Daz3D Millennium 4 "
                    "figures (V4/M4/A4/H4); on any figure with JCMs it lets the joints drive them "
                    "(without it they're baked in). Used by Import Poser FBX and by Consolidate "
                    "Shape Keys (where empty means the CR2 the mesh was imported with). Change it "
                    "when importing a different figure. With an injected morph pack (Morphs++, …), "
                    "use a .cr2 saved to Poser's library after injecting",
        # Not FILE_PATH: its built-in browser can't be limited to .cr2 files, so the panels draw
        # poser.browse_figure_file beside the field instead.
        subtype='NONE',
        default="",
    )

    posed_obj_path: StringProperty(
        name="Poser Pose OBJ",
        description="Optional: a Wavefront OBJ exported from Poser in the same pose as the FBX. "
                    "Only needed when it isn't saved beside the FBX under the same name, which is "
                    "found without this. Use Poser Pose as Rest then takes the rest shape from it "
                    "instead of estimating it from the FBX's skin weights, which pinch the groin and "
                    "miss the upper jaw on Daz3D Millennium 4 figures",
        # Not FILE_PATH: its built-in browser can't be limited to .obj files, so the Import panel
        # draws poser.browse_figure_file beside the field instead.
        subtype='NONE',
        default="",
    )

    weight_group_prefix: StringProperty(
        name="Vertex Group Prefix",
        description="Prefix to add to every vertex group name",
        default="DEF-"
    )

    bone_prefix: StringProperty(
        name="Bone Prefix",
        description="Prefix to add to every bone name",
        default="DEF-"
    )


class PoserPrebakeKey_Item(bpy.types.PropertyGroup):
    """One row in Copy Shape Keys from Pre-Bake's list; `name` is the shape key's."""
    selected: BoolProperty(name="Copy", default=False)
    note: StringProperty(default="")
