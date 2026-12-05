# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: .venv/bin/python -m pytest tests/

Shape-key names are real ones (Blender's .NNN suffix stripped) from the test FBXs:
Hiro 4 exported after poser_scripts/unhide_morphs_for_fbx.py
(H4_Morphs_Unhidden_H4Only-v2.fbx), and Aiko 3 / Hiro 3 / LaFemme exports. The CR2 cases
build parsed figures by hand, plus real ones from the Millennium 4 runtime when it's mounted.
"""

import pathlib

import pytest

from core import morph_names
from core.cr2.cr2_parser import Actor, Channel, Figure

# A cross-section of the Hiro 4 unhidden export's shape keys.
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


def _channel(name, label, kind="targetGeom", hidden=False, deltas=0):
    return Channel(internal_name=name, kind=kind, display_name=label, hidden=hidden, delta_count=deltas)


def _figure(actors):
    """actors: {actor name: [Channel, …]}"""
    return Figure(actors=[Actor(name=a, channels=chs) for a, chs in actors.items()])


# Hiro 4's layout, cut down: a PHM head morph, the character head morph, a body dial whose
# label the head morph's also uses, and a head morph whose label is its own.
HIRO4_FIGURE = {
    "BODY": [
        _channel("FBMH4HiroRealistic", "Realistic", kind="valueParm"),
        _channel("FBMH4HiroBody", "Hiro4", kind="valueParm"),
        _channel("Stylized1", "Stylized1", kind="valueParm"),
    ],
    "head": [
        _channel("PHMH4MouthLaugh", "MouthLaugh", deltas=812),
        _channel("FHMH4HiroBase", "Hiro4", deltas=11891),
        _channel("FHMH4Realistic", "Realistic", deltas=11891),
        _channel("PHMEyeCloseTopL", "EyeCloseTopL", deltas=300),  # no hidden pieces
        _channel("PHMHeadHairShort", "-", deltas=0),               # empty DAZ slot
    ],
    "neck": [
        _channel("PHMH4MouthLaugh", "PHMH4MouthLaugh", hidden=True, deltas=40),
        _channel("FHMH4HiroBase", "FHMH4HiroBase", hidden=True, deltas=900),
        _channel("FBMH4HiroRealistic", "FBMH4HiroRealistic", hidden=True, deltas=700),
    ],
    "rEye": [_channel("FHMH4HiroBase", "FHMH4HiroBase", hidden=True, deltas=600)],
}


def test_cr2_names_pair_head_morph_pieces():
    names = morph_names.millennium4_cr2_names(_figure(HIRO4_FIGURE))
    assert names.slice_targets == {"PHMH4MouthLaugh": "MouthLaugh", "FHMH4HiroBase": "Hiro4"}


def test_cr2_names_rename_only_shared_labels():
    names = morph_names.millennium4_cr2_names(_figure(HIRO4_FIGURE))
    # Stylized1 is a body dial and nothing else uses its label, so it keeps it.
    assert names.collision_renames == {"Hiro4": "FHMH4HiroBase", "Realistic": "FHMH4Realistic"}
    assert names.ambiguous_labels == {}


def test_cr2_names_ambiguous_when_both_dials_have_geometry():
    figure = _figure({
        "head": [_channel("FHMA", "Shared", deltas=10)],
        "chest": [_channel("PBMB", "Shared", deltas=10)],
    })
    names = morph_names.millennium4_cr2_names(figure)
    assert names.collision_renames == {}
    assert names.ambiguous_labels == {"Shared": ["FHMA", "PBMB"]}


def test_cr2_names_no_pair_without_hidden_pieces_elsewhere():
    # A hidden channel on the same actor as the visible one isn't a piece on another body part.
    figure = _figure({"head": [
        _channel("PHMX", "X", deltas=5),
    ], "neck": [
        _channel("PHMY", "Y", deltas=5),
        _channel("PHMY", "PHMY", hidden=True, deltas=5),
    ]})
    assert morph_names.millennium4_cr2_names(figure).slice_targets == {}


def test_cr2_names_known_names_skip_empty_slot_labels():
    names = morph_names.millennium4_cr2_names(_figure(HIRO4_FIGURE))
    assert {"PHMH4MouthLaugh", "MouthLaugh", "PHMHeadHairShort", "Stylized1"} <= names.known_names
    assert "-" not in names.known_names


# Real DAZ Millennium 4 runtime: a full content-library tree on an external drive, skipped
# when absent.
_MIL4_PEOPLE = pathlib.Path("/run/media/jess-green/236a91c9-2598-40dd-b968-9c0f0be8a903/Artwork/"
                            "Poser Content/Mil4_Figures/Runtime/Libraries/Character/DAZ People")


def _read_mil4(figure):
    path = _MIL4_PEOPLE / f"{figure}.cr2"
    if not path.is_file():
        pytest.skip("Mil4_Figures runtime not mounted")
    return morph_names.read_millennium4_cr2(str(path))


@pytest.mark.parametrize("figure, collisions", [
    ("Hiro 4", {"Hiro4": "FHMH4HiroBase", "Realistic": "FHMH4Realistic"}),
    ("Aiko 4", {"Aiko4": "FHMA4AikoBase", "Realistic": "FHMA4Realistic", "Stylized": "FHMA4Stylized"}),
    ("Michael 4", {}),
    ("Victoria 4.2", {}),
])
def test_mil4_label_collisions(figure, collisions):
    names = _read_mil4(figure)
    assert names.unresolved_scripts == []
    assert names.collision_renames == collisions
    assert names.ambiguous_labels == {}


def test_mil4_hiro4_head_morph_pieces():
    names = _read_mil4("Hiro 4")
    targets = names.slice_targets
    assert targets["FHMH4HiroBase"] == "Hiro4"
    assert targets["PHMH4MouthLaugh"] == "MouthLaugh"
    assert targets["FHMH4Stylized1"] == "Stylized1"
    # A separate corrective with a look-alike name, not a piece of EyeSquintL.
    assert "MCMH4EyeSquintL" not in targets
    assert sum(n.startswith("FHM") for n in targets) == 6


def test_read_millennium4_cr2_reports_unreadable_file(tmp_path):
    with pytest.raises(morph_names.CR2ReadError, match="couldn't read"):
        morph_names.read_millennium4_cr2(str(tmp_path / "missing.cr2"))


@pytest.mark.parametrize("name, expected", [
    ("JSMlFtBUp", True),
    ("JSMrThghBFw.001", True),
    ("JCMlKneeBend", False),
    ("EyeCorneaBulge", False),
])
def test_is_jsm_name(name, expected):
    assert morph_names.is_jsm_name(name) is expected
