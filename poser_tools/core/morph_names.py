# SPDX-License-Identifier: GPL-3.0-or-later
"""Daz3D Millennium 4 morph-name rules for shape-key consolidation. Pure Python, no bpy.

Millennium 4 figures (Victoria 4, Michael 4, Aiko 4, Hiro 4) prefix their morph channels by
kind: FBM, FHM, PBM, PHM, MCM, JSM. JSM channels are joint-driven correctives (the Hiro 4 CR2
drives them from joint rotations, like JCMs on other figures). Only an export made after
poser_scripts/unhide_morphs_for_fbx.py carries most of these names, because Poser leaves
hidden channels out of the FBX.

Two rules here come from that export (Test_Poser_Assets/H4_Morphs_Unhidden_H4Only-v2.fbx):

- A head morph is one visible channel on the head, labelled with the plain name ("MouthLaugh"),
  plus hidden channels on other body parts labelled with the internal name ("PHMH4MouthLaugh").
  The FBX carries them as two shape keys for one Poser dial. Hiro 4 has 20 PHM and 5 FHM pairs.
  MCM keys are left alone: "MCMH4EyeSquintL" beside "EyeSquintL" is a separate corrective
  (3,305 vs 2,891 verts moved), not a slice of it.
- The Millennium 3 "p"/"PBM" child-prefix convention doesn't apply. M4's PBM names
  ("PBMH4HandsSmooth") are whole morphs, and the unhidden export has 66 such keys, enough to
  trip legacy Daz3D detection, which then stripped "PBM" off them. None of the M3 test FBXs
  (Aiko 3, Aiko 3 SP, Hiro 3) has a name with an M4 marker prefix.
"""

import re

# The figure code DAZ puts after the kind prefix on figure-specific morphs ("PHMH4MouthLaugh");
# base Millennium 4 morphs have none ("PHMJawIn-Out").
_SLICE_PREFIX_RE = re.compile(r'^(?:PHM|FHM)(?:[VMAH]4)?')

_M4_MARKER_RE = re.compile(r'^(?:PHM|FHM|FBM|JSM|MCM)')


def has_millennium4_names(names):
    """True if any name carries a Millennium 4 morph-kind prefix."""
    return any(_M4_MARKER_RE.match(name) for name in names)


def is_jsm_name(name):
    """True for a Millennium 4 joint-driven corrective ("JSMlFtBUp", "JSMAbdBFw.001")."""
    return name.startswith('JSM')


def slice_target(name, names):
    """The visible head key a PHM/FHM slice key belongs to, or None.

    `name` is a key left after the ordinary parent/child pass ("PHMH4MouthLaugh");
    `names` holds every key on the mesh. The target is the name with the prefix and
    optional figure code stripped ("MouthLaugh"), and only when that key exists:
    many PHM morphs have no plain-named partner ("PHMEyeCloseTopL") and stay as they are.
    """
    match = _SLICE_PREFIX_RE.match(name)
    if not match:
        return None
    target = name[match.end():]
    if not target or target == name or target not in names:
        return None
    return target
