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
from core.cr2.cr2_parser import Actor, Channel, Figure, ValueOperation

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


def _channel(name, label, kind="targetGeom", hidden=False, deltas=0, delta_add_from=None):
    ops = [ValueOperation(op_type="deltaAdd", target_actor=delta_add_from, target_channel=name)] \
        if delta_add_from else []
    return Channel(internal_name=name, kind=kind, display_name=label, hidden=hidden, delta_count=deltas,
                   value_operations=ops)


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


# Victoria 4 with Morphs++ injected, cut down from the pz3 the owner exported it from: body
# morphs split like Hiro 4's head morphs (a visible piece under the label, hidden pieces under
# the internal name), and "Young" used by a full-body morph with no visible geometry and a
# head morph with some.
V4_MORPHSPP_FIGURE = {
    "BODY": [
        _channel("PBMWaistWidth", "WaistWidth", kind="valueParm"),
        _channel("PBMHipsCrest", "HipsCrest", kind="valueParm"),
        _channel("FBMYoung", "Young"),
    ],
    "abdomen": [
        _channel("PBMWaistWidth", "WaistWidth", deltas=2232),
        _channel("PBMHipsCrest", "PBMHipsCrest", hidden=True, deltas=82),
        _channel("FBMYoung", "FBMYoung", hidden=True, deltas=2362),
    ],
    "hip": [
        _channel("PBMWaistWidth", "PBMWaistWidth", hidden=True, deltas=993),
        _channel("PBMHipsCrest", "HipsCrest", deltas=380),
        _channel("FBMYoung", "FBMYoung", hidden=True, deltas=1279),
    ],
    "head": [_channel("PHMHeadYoung", "Young", deltas=6958)],
    "neck": [_channel("PHMHeadYoung", "PHMHeadYoung", hidden=True, deltas=200)],
    "bodyMorphs": [_channel("FBMYoung", "Young")],
}


def test_cr2_names_pair_body_morph_pieces():
    names = morph_names.millennium4_cr2_names(_figure(V4_MORPHSPP_FIGURE))
    assert names.slice_targets == {
        "PBMWaistWidth": "WaistWidth",
        "PBMHipsCrest": "HipsCrest",
        "PHMHeadYoung": "Young",
    }
    # Only the head morph has visible geometry, so "Young" is the head morph and FBMYoung
    # stays its own key: a prefix rule would have merged the body morph into the head's.
    assert names.collision_renames == {"Young": "PHMHeadYoung"}
    assert names.key_name("PHMHeadYoung") == "PHMHeadYoung"
    assert names.key_name("FBMYoung") == "FBMYoung"


# Michael 4 with Morphs++, saved after injecting and after the unhide script, cut down: the same
# split as Victoria 4's, but the pieces are visible, each following the carrier's channel through
# a deltaAdd. DAZ also gave
# a scaling dial (SCLChestSize, no deltas) the label ChestSize.
M4_MORPHSPP_FIGURE = {
    "BODY": [
        _channel("PBMWaistWidth", "WaistWidth", kind="valueParm"),
        _channel("PBMChestSize", "ChestSize", kind="valueParm"),
        _channel("SCLChestSize", "ChestSize", kind="valueParm"),
    ],
    "abdomen": [
        _channel("PBMWaistWidth", "WaistWidth", deltas=2232),
        _channel("PBMChestSize", "PBMChestSize", deltas=58, delta_add_from="chest"),
    ],
    "chest": [
        _channel("PBMWaistWidth", "PBMWaistWidth", deltas=500, delta_add_from="abdomen"),
        _channel("PBMChestSize", "ChestSize", deltas=2238),
        _channel("SCLChestSize", "ChestSize"),
    ],
    "hip": [_channel("PBMWaistWidth", "PBMWaistWidth", deltas=993, delta_add_from="abdomen")],
    # Same internal name as a carrier, visible, with deltas, but nothing links it: not a piece.
    "head": [_channel("PHMNoseTip", "NoseTip", deltas=400)],
    "neck": [_channel("PHMNoseTip", "PHMNoseTip", deltas=20)],
}


def test_cr2_names_pair_visible_linked_pieces():
    names = morph_names.millennium4_cr2_names(_figure(M4_MORPHSPP_FIGURE))
    assert names.slice_targets == {"PBMWaistWidth": "WaistWidth", "PBMChestSize": "ChestSize"}
    # The pieces merge into ChestSize first, then the label goes to the dial with geometry.
    assert names.collision_renames == {"ChestSize": "PBMChestSize"}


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


def test_mil4_poser_saved_cr2_pairs_injected_body_morphs():
    # DAZ's V4 Dev Example.cr2 is a Victoria 4 with Morphs++ body morphs in it, in the layout
    # Poser writes when it saves a figure to the library (controlProp blocks, no readScript
    # lines, every channel inline). A user's CR2 saved after injecting has that layout too,
    # so the injected morphs pair from it.
    names = _read_mil4("V4 Dev Example")
    assert names.unresolved_scripts == []
    assert names.slice_targets["PBMWaistWidth"] == "WaistWidth"
    assert names.slice_targets["PBMHipsCrest"] == "HipsCrest"


# Every split pair left in the owner's import of Victoria4_Morphs++.fbx with the shipped
# Victoria 4.2.cr2 set, which doesn't carry Morphs++.
V4_MORPHSPP_SPLIT_PIECES = """PBMAbsHeightL PBMAbsHeightR PBMBellySmooth PBMBellyThickness PBMBellyThin
PBMBicepFlex PBMBreastsCleavage PBMBreastsCleavageWidth PBMBreastsDiameter PBMBreastsDroop
PBMBreastsFlatten PBMBreastsHangForward PBMBreastsImplant PBMBreastsLarge PBMBreastsNatural
PBMBreastsPerk PBMBreastsSize PBMFootForShoe PBMForearmThickness PBMGluteCreaseL PBMGluteCreaseR
PBMGluteFlexL PBMGluteFlexR PBMGluteRaiseL PBMGluteRaiseR PBMGlutesDimpleDepth PBMGlutesSize
PBMHipsCrest PBMHipsSize PBMHipsSpandex PBMInhale PBMLatsSize PBMLoveHandleL PBMLoveHandleR
PBMNavelHeight PBMNavelHorizontal PBMNavelSize PBMNeckThickness PBMShinThickness PBMSternumHeight
PBMSternumWidth PBMStomachDepth PBMToeBigCurl PBMToePointed PBMTrapsSize PBMTummyOut PBMWaistWidth
PHMChinDepth PHMEarUp-DownL PHMEarUp-DownR PHMEarlobesSize PHMEarsFront-Back PHMFaceFull
PHMFaceHeart PHMFaceLong PHMFaceMidDepth PHMFaceSize PHMJawAngle PHMJawCornerWidth PHMJawCurve
PHMJawDefine PHMJawHeight PHMJawSize""".split()


# The owner's Victoria 4 saved to Poser 13's library after injecting Morphs++: what the manual
# tells users to set as Figure CR2 for an injected pack.
_MIL4_CUSTOM = _MIL4_PEOPLE.parent / "Custom"
_V4_MORPHSPP_SAVED_CR2 = _MIL4_CUSTOM / "Victoria 4 Morphs++.cr2"


@pytest.fixture(params=["saved cr2", "scene pz3"])
def v4_morphspp_source(request, asset_path):
    if request.param == "saved cr2":
        if not _V4_MORPHSPP_SAVED_CR2.is_file():
            pytest.skip("Mil4_Figures runtime not mounted")
        return _V4_MORPHSPP_SAVED_CR2
    # The pz3 the FBX came from holds the same inline figure block. It's only a cross-check
    # here: the add-on doesn't take a pz3 as input (owner, 2026-12-06).
    return asset_path("Victoria4_Morphs++.pz3")


def test_v4_morphspp_pairs_every_split_piece(v4_morphspp_source):
    names = morph_names.read_millennium4_cr2(str(v4_morphspp_source))
    assert names.unresolved_scripts == []
    assert len(V4_MORPHSPP_SPLIT_PIECES) == 63
    for piece in V4_MORPHSPP_SPLIT_PIECES:
        assert names.slice_targets.get(piece) == piece[3:]
    assert names.collision_renames == {"Young": "PHMHeadYoung"}
    assert "FBMYoung" not in names.slice_targets


# The owner's Michael 4, Aiko 4 and Hiro 4, each saved after injecting Morphs++ and after running
# the unhide script (Victoria 4's was saved before it). The save records the pieces as visible,
# so these pair only through the pieces' deltaAdd links. 49 body morphs each, against none from the shipped CR2s.
@pytest.mark.parametrize("figure, collisions", [
    ("Michael 4", {"ChestSize": "PBMChestSize", "Young": "PHMHeadYoung", "Jeremy": "PHMHeadJeremy"}),
    ("Aiko 4", {"Young": "PHMHeadYoung", "Aiko4": "FHMA4AikoBase", "Realistic": "FHMA4Realistic",
                "Stylized": "FHMA4Stylized"}),
    ("Hiro 4", {"ChestSize": "PBMChestSize", "Young": "PHMHeadYoung", "Jeremy": "PHMHeadJeremy",
                "Hiro4": "FHMH4HiroBase", "Realistic": "FHMH4Realistic"}),
])
def test_mil4_morphspp_saved_cr2_pairs_visible_pieces(figure, collisions):
    path = _MIL4_CUSTOM / f"{figure} Morphs++.cr2"
    if not path.is_file():
        pytest.skip("Mil4_Figures runtime not mounted")
    names = morph_names.read_millennium4_cr2(str(path))
    assert names.unresolved_scripts == []
    targets = names.slice_targets
    assert sum(n.startswith("PBM") for n in targets) == 49
    assert targets["PBMWaistWidth"] == "WaistWidth"
    assert targets["PBMHipsCrest"] == "HipsCrest"
    # DAZ labelled these two body morphs with a PHM prefix; the label is what the FBX key uses.
    assert targets["PBMLineaAlbaCrease"] == "PHMLineaAlbaCrease"
    assert names.collision_renames == collisions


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
