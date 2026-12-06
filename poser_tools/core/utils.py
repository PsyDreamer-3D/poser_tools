# SPDX-License-Identifier: GPL-3.0-or-later

import bpy

# N-panel tab name shared by every Panel in ui/.
_TAB = "Poser"


def _draw_selection_hint(layout, context, obj_type: str, text: str) -> None:
    """Say why a button is greyed out.

    Panels stay visible whatever is selected (a panel that vanishes reads as
    "the tool is gone"), so the operator's poll() greys the button and this
    line names what to select.
    """
    obj = context.active_object
    if obj is None or obj.type != obj_type:
        layout.label(text=text, icon='INFO')


def _draw_file_field(layout, context, prop: str, target: str) -> None:
    """A scene path setting with a browse button that lists only its file type.

    The settings are plain strings, not FILE_PATH, whose own folder button can't be filtered;
    operators/browseFigureFile.py has the button.
    """
    row = layout.row(align=True)
    row.prop(context.scene.poser_shapekeys_addon, prop, text="")
    row.operator("poser.browse_figure_file", text="", icon='FILEBROWSER').target = target


def _write_report(context, text_name: str, lines: list[str]) -> None:
    """Write *lines* to a bpy.data.texts block and focus any open Text Editor on it.

    Use this instead of print() for anything a person needs to read — on
    Linux the Blender system console isn't reachable from the UI.
    """
    if text_name in bpy.data.texts:
        tb = bpy.data.texts[text_name]
        tb.clear()
    else:
        tb = bpy.data.texts.new(text_name)
    tb.write("\n".join(lines))
    # No screen when running headless (--background); the text block is enough.
    if context.screen is None:
        return
    for area in context.screen.areas:
        if area.type == 'TEXT_EDITOR':
            area.spaces.active.text = tb
            break
