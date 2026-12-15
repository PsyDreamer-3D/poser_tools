# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: .venv/bin/python -m pytest tests/

Name lists are the real bone (= vertex group) names from the test figures:
FBX names as imported by the add-on, CR2 names from the figures' .cr2 actors.
"""

import importlib.util
import pathlib

import pytest

_path = pathlib.Path(__file__).parents[1] / "poser_tools" / "core" / "naming.py"
_spec = importlib.util.spec_from_file_location("naming", _path)
naming = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(naming)

# Aiko 3 and Hiro 3 FBX exports share one skeleton.
M3_FBX = """Abdomen Chest Head Hip Left_Buttock Left_Collar Left_Eye Left_Foot Left_Forearm Left_Hand
Left_Index_1 Left_Index_2 Left_Index_3 Left_Mid_1 Left_Mid_2 Left_Mid_3 Left_Pinky_1 Left_Pinky_2
Left_Pinky_3 Left_Ring_1 Left_Ring_2 Left_Ring_3 Left_Shin Left_Shoulder Left_Thigh Left_Thumb_1
Left_Thumb_2 Left_Thumb_3 Left_Toe Neck Right_Buttock Right_Collar Right_Eye Right_Foot Right_Forearm
Right_Hand Right_Index_1 Right_Index_2 Right_Index_3 Right_Mid_1 Right_Mid_2 Right_Mid_3 Right_Pinky_1
Right_Pinky_2 Right_Pinky_3 Right_Ring_1 Right_Ring_2 Right_Ring_3 Right_Shin Right_Shoulder
Right_Thigh Right_Thumb_1 Right_Thumb_2 Right_Thumb_3 Right_Toe""".split()

LAFEMME_FBX = """Abdomen Chest Head Hip Jaw Left_Big_Toe_1 Left_Big_Toe_2 Left_Breast Left_Collar Left_Ear
Left_Earlobe Left_Eye Left_Foot Left_Forearm Left_Glute Left_Hand Left_Index_0 Left_Index_1
Left_Index_2 Left_Index_3 Left_Index_Toe_1 Left_Index_Toe_2 Left_Inner_Brow Left_Labia Left_Lip
Left_Lower_Cheek Left_Lower_Eyelid Left_Lower_Lip Left_Metatarsal Left_Mid_0 Left_Mid_1 Left_Mid_2
Left_Mid_3 Left_Mid_Toe_1 Left_Mid_Toe_2 Left_Nostril Left_Outer_Brow Left_Pinky_0 Left_Pinky_1
Left_Pinky_2 Left_Pinky_3 Left_Pinky_Toe_1 Left_Pinky_Toe_2 Left_Ring_0 Left_Ring_1 Left_Ring_2
Left_Ring_3 Left_Ring_Toe_1 Left_Ring_Toe_2 Left_Shin Left_Shoulder Left_Thigh Left_Thumb_0
Left_Thumb_1 Left_Thumb_2 Left_Thumb_3 Left_Toes Left_Upper_Cheek Left_Upper_Eyelid Left_Upper_Lip
Lower_Lip Lower_Teeth Mid_Brow Mons_Pubis Neck Nose Right_Big_Toe_1 Right_Big_Toe_2 Right_Breast
Right_Collar Right_Ear Right_Earlobe Right_Eye Right_Foot Right_Forearm Right_Glute Right_Hand
Right_Index_0 Right_Index_1 Right_Index_2 Right_Index_3 Right_Index_Toe_1 Right_Index_Toe_2
Right_Inner_Brow Right_Labia Right_Lip Right_Lower_Cheek Right_Lower_Eyelid Right_Lower_Lip
Right_Metatarsal Right_Mid_0 Right_Mid_1 Right_Mid_2 Right_Mid_3 Right_Mid_Toe_1 Right_Mid_Toe_2
Right_Nostril Right_Outer_Brow Right_Pinky_0 Right_Pinky_1 Right_Pinky_2 Right_Pinky_3
Right_Pinky_Toe_1 Right_Pinky_Toe_2 Right_Ring_0 Right_Ring_1 Right_Ring_2 Right_Ring_3
Right_Ring_Toe_1 Right_Ring_Toe_2 Right_Shin Right_Shoulder Right_Thigh Right_Thumb_0 Right_Thumb_1
Right_Thumb_2 Right_Thumb_3 Right_Toes Right_Upper_Cheek Right_Upper_Eyelid Right_Upper_Lip Tongue1
Tongue2 Tongue3 Tongue4 Tongue5 Upper_Brow Upper_Lip Upper_Teeth Waist""".split()

# Third-party figures mixing three conventions on one skeleton (AnimeDoll, NearMe,
# Futapen Sera). L1/L2/R1/R2 are NearMe's, and nothing says they're sided.
THIRD_PARTY_FBX = """Abdomen Chest Head Hip LEye LEye_c LeftHand Left_Arm Left_Buttock Left_Collar
Left_Foot Left_Forearm Left_Ring_3 Left_Shin Left_Thigh Left_Thumb_3 Neck REye REye_c RightHand
Right_Arm Right_Buttock Right_Collar Right_Foot Right_Forearm Right_Ring_3 Right_Shin Right_Thigh
Right_Thumb_3 lIndex1 lMid1 lPinky1 lRing1 lThumb1 lToe lUpArm lCP lCShin rIndex1 rMid1 rPinky1
rRing1 rThumb1 rToe rUpArm rCP rCShin A1 L1 L2 R1 R2 bCP cCP fCP""".split()

UNSIDED = {"Abdomen", "Chest", "Head", "Hip", "Jaw", "Lower_Lip", "Lower_Teeth", "Mid_Brow",
           "Mons_Pubis", "Neck", "Nose", "Tongue1", "Tongue2", "Tongue3", "Tongue4", "Tongue5",
           "Upper_Brow", "Upper_Lip", "Upper_Teeth", "Waist"}


@pytest.mark.parametrize("names", [M3_FBX, LAFEMME_FBX], ids=["m3", "lafemme"])
def test_fbx_names(names):
    for name in names:
        out = naming.to_blender_side_name(name)
        if name in UNSIDED:
            assert out == name
        elif name.startswith("Left_"):
            assert out == name[len("Left_"):] + ".L"
        else:
            assert out == name[len("Right_"):] + ".R"


@pytest.mark.parametrize("names", [M3_FBX, LAFEMME_FBX, THIRD_PARTY_FBX],
                         ids=["m3", "lafemme", "third_party"])
def test_every_left_has_its_right(names):
    """A .L with no matching .R breaks mirroring; LaFemme's face is where that would show."""
    out = {naming.to_blender_side_name(n) for n in names}
    for n in out:
        if n.endswith(".L"):
            assert n[:-2] + ".R" in out, n


@pytest.mark.parametrize("name, expected", [
    ("Left_Upper_Lip", "Upper_Lip.L"),
    ("Right_Lower_Cheek", "Lower_Cheek.R"),
    ("Left_Eye", "Eye.L"),
    # CR2 internal names.
    ("lShldr", "Shldr.L"),
    ("rThumb1", "Thumb1.R"),
    ("leftEye", "Eye.L"),
    ("rightEye", "Eye.R"),
    ("luLip", "UpperLip.L"),
    ("ldLip", "LowerLip.L"),
    ("ruCheek", "UpperCheek.R"),
    ("rdCheek", "LowerCheek.R"),
    ("lLip", "Lip.L"),
    ("lEyelidLower", "EyelidLower.L"),
    # Third-party actor names.
    ("LEye", "Eye.L"),
    ("REye", "Eye.R"),
    ("LEye_c", "Eye_c.L"),
    ("LeftHand", "Hand.L"),
    ("RightHand", "Hand.R"),
    # Unsided: lowercase after the l/r, no prefix at all, or already converted.
    ("root", "root"),
    ("lowerJaw", "lowerJaw"),
    ("rightness", "rightness"),
    ("hip", "hip"),
    ("L1", "L1"),
    ("R2", "R2"),
    ("LCD", "LCD"),
    ("Leftover", "Leftover"),
    ("Upper_Lip", "Upper_Lip"),
    ("Shldr.L", "Shldr.L"),
    # Left_ only counts at the start.
    ("Upper_Left_Lip", "Upper_Left_Lip"),
    # Blender's duplicate suffix stays last.
    ("lShldr.001", "Shldr.L.001"),
    ("Left_Hand.002", "Hand.L.002"),
])
def test_to_blender_side_name(name, expected):
    assert naming.to_blender_side_name(name) == expected


@pytest.mark.parametrize("names", [M3_FBX, LAFEMME_FBX, THIRD_PARTY_FBX],
                         ids=["m3", "lafemme", "third_party"])
def test_idempotent(names):
    for name in names:
        once = naming.to_blender_side_name(name)
        assert naming.to_blender_side_name(once) == once


@pytest.mark.parametrize("name, side", [
    ("Left_Lower_Cheek", "L"), ("rShldr", "R"), ("Eye.L", "L"), ("Eye.R.001", "R"),
    ("Upper_Lip", None), ("Hip", None),
])
def test_side_of(name, side):
    assert naming.side_of(name) == side


def test_add_prefix():
    assert naming.add_prefix("Shldr.L", "DEF-") == "DEF-Shldr.L"
    assert naming.add_prefix("DEF-Shldr.L", "DEF-") == "DEF-Shldr.L"
    assert naming.add_prefix("Shldr.L", "") == "Shldr.L"
    assert naming.add_prefix("ORG-Shldr.L", "DEF-") == "DEF-ORG-Shldr.L"


# Head x and vertex-group centroid x from the LaFemme import (armature space).
@pytest.mark.parametrize("side, head_x, deform_x, wrong", [
    ("L", -0.0031, +0.0540, True),    # Left_Lower_Cheek
    ("R", +0.0034, -0.0182, True),    # Right_Lower_Lip
    ("L", +0.0016, +0.0535, False),   # Left_Upper_Cheek, close to the midline but on its side
    ("L", -0.0000, +0.0291, False),   # Left_Inner_Brow, on the midline
    ("L", +0.0339, +0.0340, False),   # Left_Eye
    ("L", -0.0031, -0.0540, False),   # weights disagree with the name too: not ours to guess
])
def test_is_on_wrong_side(side, head_x, deform_x, wrong):
    assert naming.is_on_wrong_side(side, head_x, deform_x) is wrong


@pytest.mark.parametrize("actor, display, expected", [
    ("lThigh", "lThigh", "Left_Thigh"),
    ("rShldr", "", "Right_Shoulder"),
    ("lForeArm", "", "Left_Forearm"),
    ("rCollar", "", "Right_Collar"),
    ("hip", "", "Hip"),
    ("waist", "Waist", "Waist"),
    ("lThumb2", "", "Left_Thumb_2"),
    ("lButtock", "Left Buttock", "Left_Buttock"),
    # Millennium 3 eyes spell the side out; Millennium 4's lEye keeps its own name as fallback.
    ("leftEye", "", "Left_Eye"),
    ("rightEye", "", "Right_Eye"),
])
def test_actor_bone_candidates_put_the_fbx_name_first(actor, display, expected):
    assert naming.actor_bone_candidates(actor, display)[0] == expected


def test_actor_bone_candidates_fall_back_to_display_and_actor_name():
    assert naming.actor_bone_candidates("lHeel", "Left Heel Bone") == ["Left_Heel", "Left_Heel_Bone", "lHeel"]


def test_actor_bone_candidates_keep_mil4_eye_name_as_fallback():
    assert naming.actor_bone_candidates("lEye") == ["Left_Eye", "lEye"]
