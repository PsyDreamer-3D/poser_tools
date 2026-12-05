# SPDX-License-Identifier: GPL-3.0-or-later
"""
Unhide a figure's hidden morph dials so Poser's FBX export writes them.

Run in Poser (File > Run Python Script) with the figure selected, then export the FBX. Don't save
the scene afterwards unless you want the dials to stay visible.

Poser's FBX export skips every morph channel marked hidden. Daz3D's Millennium 4 figures (Victoria 4,
Michael 4, Aiko 4, Hiro 4) build most full-body and head morphs as a visible dial driving hidden
per-body-part channels that hold the actual deltas, so without this the shapes never reach the FBX
and Poser Tools removes their empty dials on import. Once unhidden, each body part's slice exports
with the value its dial gives it, and Poser Tools' shape-key consolidation merges the slices back
into one shape key per morph. Measured on Hiro 4 against Poser's own fully-morphed export: 0.15 mm
worst vertex error, against 41 mm without this (docs: manual/troubleshooting.md).

Two kinds of channel stay hidden:
- Daz3D's empty morph slots, named "-" or "EMPTY-...". A Millennium 4 figure carries thousands, and
  unhiding them made a 54 MB FBX with 8,578 shape keys, 7,617 of them empty.
- Channels on body parts that are switched off. The export leaves out a hidden part's geometry but
  still writes its unhidden morphs, onto another part's vertices: Hiro 4's eyebrow slice of the head
  morph landed on the right eye, 30 mm out.

Written for both Python 2 (Poser 11 and earlier) and Python 3 (Poser 12 and later).
"""

import poser

EMPTY_SLOT_NAMES = ("-",)
EMPTY_SLOT_PREFIX = "EMPTY"


def is_empty_slot(name):
    return name in EMPTY_SLOT_NAMES or name.startswith(EMPTY_SLOT_PREFIX)


def unhide_morphs(figure):
    """Unhide the figure's hidden morph dials. Returns (unhidden, skipped_off_parts)."""
    unhidden = 0
    skipped_off_parts = []
    for actor in figure.Actors():
        if not actor.Visible():
            skipped_off_parts.append(actor.Name())
            continue
        for parm in actor.Parameters():
            if not parm.IsMorphTarget() or not parm.Hidden():
                continue
            if is_empty_slot(parm.Name()):
                continue
            parm.SetHidden(0)
            unhidden += 1
    return unhidden, skipped_off_parts


def main():
    scene = poser.Scene()
    figure = scene.CurrentFigure()
    if figure is None:
        print("Unhide morphs: no figure selected. Select the figure and run the script again.")
        return
    unhidden, skipped = unhide_morphs(figure)
    print("Unhide morphs: %d morph dials unhidden on %s." % (unhidden, figure.Name()))
    if skipped:
        print("Left hidden, body parts switched off: %s" % ", ".join(skipped))
    scene.DrawAll()


main()
