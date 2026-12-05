# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: .venv/bin/python -m pytest tests/

Names are real shape-key names (Blender's .NNN suffix stripped) from the test FBXs:
Hiro 4 exported after poser_scripts/unhide_morphs_for_fbx.py
(H4_Morphs_Unhidden_H4Only-v2.fbx), and Aiko 3 / Hiro 3 / LaFemme exports.
"""

import importlib.util
import pathlib

import pytest

_path = pathlib.Path(__file__).parents[1] / "poser_tools" / "core" / "morph_names.py"
_spec = importlib.util.spec_from_file_location("morph_names", _path)
morph_names = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(morph_names)

# A cross-section of the Hiro 4 unhidden export's shape keys, after the parent/child pass.
HIRO4 = """Hiro4 FBMH4HiroBody FBMH4HiroStylized FHMH4HiroBase FHMH4Stylized1 Stylized1 FHMH4American2
American2 PHMH4MouthLaugh MouthLaugh PHMH4MouthFurious MouthFurious PHMJawIn-Out JawIn-Out
PHMHeadHairShort HeadHairShort PHMEyeCloseTopL PHMEyeSquintL MCMH4EyeSquintL EyeSquintL
PBMH4HandsSmooth JSMlFtBUp JSMAbdBFw EyeCorneaBulge""".split()

# Every M3 / LaFemme name starting with a letter pair an M4 marker could match, plus a
# sample of the p-prefixed children legacy Daz3D detection exists for.
MILLENNIUM3_AND_OTHERS = """JCMlCollarBend JCMrThighBend pAnkleSpandex pAreolaBig pArmGlove pArmsThin
pBicepFlexL PBMTone PBMMuscular""".split() + ["JCM Left Arm Down 85", "ON <- Use JCM -> OFF"]


def test_millennium4_names_detected():
    assert morph_names.has_millennium4_names(HIRO4)


def test_millennium3_names_not_mistaken_for_millennium4():
    assert not morph_names.has_millennium4_names(MILLENNIUM3_AND_OTHERS)


def test_ordinary_hiro4_export_has_few_markers_but_still_counts():
    # Without the unhide script, Hiro 4's FBX carries one PHM name among 178 plain ones.
    assert morph_names.has_millennium4_names(["Hiro4", "EyeCorneaBulge", "PHMH4IrisHuge"])


@pytest.mark.parametrize("name, target", [
    ("PHMH4MouthLaugh", "MouthLaugh"),
    ("PHMH4MouthFurious", "MouthFurious"),
    ("PHMJawIn-Out", "JawIn-Out"),          # base M4 morph, no figure code
    ("PHMHeadHairShort", "HeadHairShort"),
    ("FHMH4Stylized1", "Stylized1"),
    ("FHMH4American2", "American2"),
])
def test_slice_target_pairs(name, target):
    assert morph_names.slice_target(name, set(HIRO4)) == target


@pytest.mark.parametrize("name", [
    "FHMH4HiroBase",     # its visible part is labelled "Hiro4", not "HiroBase"
    "PHMEyeCloseTopL",   # no plain-named partner on the mesh
    "MCMH4EyeSquintL",   # a separate corrective, even though "EyeSquintL" exists
    "PBMH4HandsSmooth",  # whole morph; its "HandsSmooth" dial arrives empty and is removed
    "FBMH4HiroBody",
    "MouthLaugh",
    "JSMlFtBUp",
])
def test_slice_target_none(name):
    assert morph_names.slice_target(name, set(HIRO4) | {"HandsSmooth", "HiroBody"}) is None


def test_slice_target_needs_partner_on_mesh():
    assert morph_names.slice_target("PHMH4MouthLaugh", {"PHMH4MouthLaugh"}) is None


def test_slice_target_bare_prefix():
    assert morph_names.slice_target("PHM", {"PHM", ""}) is None


@pytest.mark.parametrize("name, expected", [
    ("JSMlFtBUp", True),
    ("JSMrThghBFw.001", True),
    ("JCMlKneeBend", False),
    ("EyeCorneaBulge", False),
])
def test_is_jsm_name(name, expected):
    assert morph_names.is_jsm_name(name) is expected
