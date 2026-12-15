# SPDX-License-Identifier: GPL-3.0-or-later
"""Run outside Blender: .venv/bin/python -m pytest tests/

Link values are Hiro 4's (Runtime/Libraries/Character/DAZ People/Hiro 4.cr2 and its readScript
chain); the runtime-backed cases skip when the Mil4_Figures drive isn't mounted.
"""

import pathlib

import pytest

from core import dial_transforms as dt
from core import morph_names
from core.cr2.cr2_parser import Actor, Channel, Figure, ValueOperation


def _link(dial, delta, op="deltaAdd"):
    return ValueOperation(op_type=op, target_actor="head", target_channel=dial, delta=delta)


def _transform(name, *links):
    return Channel(internal_name=name, kind="transform", value_operations=list(links))


def _figure(actors):
    return Figure(actors=[Actor(name=a, channels=chs) for a, chs in actors.items()])


FIGURE = _figure({
    "lEye:1": [
        _transform("Scale", _link("FHMH4HiroBase", 0.75), _link("FHMH4Realistic", 0.05),
                   _link("PHMEyesLarge", 0.2)),
        _transform("ztran", _link("FHMH4HiroBase", 0.00164042)),
        _transform("xtran", _link("FHMH4HiroBase", 0.00381398)),
        _transform("xrot", _link("FHMH4HiroBase", 1.0)),
    ],
    "lowerJaw:1": [
        _transform("ztran", _link("FHMH4HiroBase", 0.00447014)),
        _transform("scale", _link("FHMH4HiroBase", 0.1)),
        _transform("ytran", _link("FHMH4HiroBase", 0.5, op="times")),
    ],
    "chest:1": [_transform("scale", _link("FHMH4HiroBase", 0.02))],
})


def test_collect_keeps_fhm_eye_scale_and_translations():
    links = dt.collect_dial_transforms(FIGURE)
    # "Scale" is Aiko 4 / Victoria 4's spelling; PHM sources aren't collected.
    assert links.scale == {"lEye": {"FHMH4HiroBase": 0.75, "FHMH4Realistic": 0.05}}
    assert links.translate == {
        "lEye": {"FHMH4HiroBase": [0.00381398, 0.0, 0.00164042]},
        "lowerJaw": {"FHMH4HiroBase": [0.0, 0.0, 0.00447014]},
    }


def test_collect_lists_what_it_does_not_drive():
    assert dt.collect_dial_transforms(FIGURE).skipped == {
        "lEye.xrot (deltaAdd)": 1,
        "lowerJaw.scale (deltaAdd)": 1,
        "lowerJaw.ytran (times)": 1,
        "chest.scale (deltaAdd)": 1,
    }


def test_poser_axes_to_blender_metres():
    assert dt.poser_to_blender_m([1.0, 2.0, 3.0]) == pytest.approx((2.62128, -7.86384, 5.24256))


def _eval(expr, values):
    return eval(expr, {}, {f"v{i}": v for i, v in enumerate(values)})


def test_scale_expression_is_identity_at_rest_values():
    expr = dt.scale_expression([0.75, 0.05], [1.0, 0.0])
    assert expr == "(1+0.75*v0+0.05*v1)/1.75"
    assert _eval(expr, [1.0, 0.0]) == pytest.approx(1.0)
    # Realistic instead of Hiro4: Poser's eyes end at 1.05, the rest holds 1.75.
    assert _eval(expr, [0.0, 1.0]) == pytest.approx(1.05 / 1.75)


def test_scale_expression_from_zero_pose_rest():
    assert _eval(dt.scale_expression([0.75], [0.0]), [1.0]) == pytest.approx(1.75)


def test_linear_expression_offsets_by_rest_values():
    expr = dt.linear_expression([0.004, -0.002, 0.0], [1.0, 0.5, 1.0])
    assert expr == "0.004*v0-0.002*v1-0.003"
    assert _eval(expr, [1.0, 0.5, 7.0]) == pytest.approx(0.0)
    assert _eval(expr, [0.0, 1.0, 0.0]) == pytest.approx(-0.004 - 0.001)
    assert dt.linear_expression([0.0], [1.0]) == ""


def test_key_name_follows_pieces_and_collisions():
    names = morph_names.Millennium4Names(
        slice_targets={"FHMH4HiroBase": "Hiro4", "FHMH4American1": "American1"},
        collision_renames={"Hiro4": "FHMH4HiroBase", "Realistic": "FHMH4Realistic"},
    )
    assert names.key_name("FHMH4HiroBase") == "FHMH4HiroBase"
    assert names.key_name("FHMH4American1") == "American1"
    assert names.key_name("FHMH4Realistic") == "FHMH4Realistic"


_MIL4_PEOPLE = pathlib.Path("/run/media/jess-green/236a91c9-2598-40dd-b968-9c0f0be8a903/Artwork/"
                            "Poser Content/Mil4_Figures/Runtime/Libraries/Character/DAZ People")


def _read_mil4(figure):
    path = _MIL4_PEOPLE / f"{figure}.cr2"
    if not path.is_file():
        pytest.skip("Mil4_Figures runtime not mounted")
    return morph_names.read_millennium4_cr2(str(path))


def test_mil4_hiro4_dial_transforms():
    names = _read_mil4("Hiro 4")
    links = names.dial_transforms
    assert set(links.scale) == {"lEye", "rEye"}
    assert links.scale["lEye"]["FHMH4HiroBase"] == pytest.approx(0.75)
    assert set(links.translate) == {"lEye", "rEye", "upperJaw", "lowerJaw"}
    assert links.translate["upperJaw"]["FHMH4HiroBase"] == pytest.approx([0.0, -0.000615158, 0.00447014])
    assert links.skipped == {}
    # Every dial ends up under a key the M4 pass produces.
    keys = {names.key_name(d) for d in links.scale["lEye"]}
    assert keys == {"FHMH4HiroBase", "FHMH4Realistic", "American1", "American2", "Stylized1", "Stylized2"}


def test_mil4_aiko4_jaw_rotation_is_reported_not_driven():
    links = _read_mil4("Aiko 4").dial_transforms
    assert set(links.scale) == {"lEye", "rEye"}
    assert links.skipped == {"upperJaw.xrot (deltaAdd)": 1, "lowerJaw.xrot (deltaAdd)": 1}


# --- Millennium 3 eyes (Aiko 3's !Aiko 3.cr2 links) ------------------------------

def _body_link(channel):
    return ValueOperation(op_type="deltaAdd", target_actor="BODY", target_channel=channel, delta=1.0)


MIL3 = _figure({
    "BODY:1": [Channel(internal_name="PBMRealistic", kind="targetGeom", display_name="Realistic")],
    "head:1": [
        Channel(internal_name="PBMRealistic", kind="targetGeom", display_name="pRealistic",
                value_operations=[_body_link("PBMRealistic")]),
        Channel(internal_name="HdStylized", kind="targetGeom", display_name="HdStylized"),
        Channel(internal_name="EyeWidth", kind="targetGeom"),
    ],
    "leftEye:1": [
        _transform("xtran", _link("PBMRealistic", -0.003), _link("HdStylized", 0.0019),
                   _link("EyeWidth", -0.00125)),
        _transform("ytran", _link("HdStylized", -0.00125)),
        _transform("scale", _link("EyesSmall", -0.01)),
        _transform("zScale", _link("HdFaceCheeky", -0.07)),
    ],
})


def test_mil3_eyes_take_every_head_dial():
    out = dt.collect_dial_transforms(MIL3)
    assert out.translate["leftEye"] == {"PBMRealistic": [-0.003, 0.0, 0.0],
                                        "HdStylized": [0.0019, -0.00125, 0.0],
                                        "EyeWidth": [-0.00125, 0.0, 0.0]}
    assert out.scale["leftEye"] == {"EyesSmall": -0.01}
    # Per-axis scale isn't driven (Bake Morphs assumes uniform scale), only reported.
    assert out.skipped == {"leftEye.zScale (deltaAdd)": 1}


def test_mil3_eyes_ignore_links_from_other_actors():
    fig = _figure({"leftEye:1": [_transform("xtran", ValueOperation(
        op_type="deltaAdd", target_actor="BODY", target_channel="PBMRealistic", delta=0.1))]})
    assert dt.collect_dial_transforms(fig).translate == {}


def test_head_dial_key_names_follow_the_body_dial_the_head_piece_belongs_to():
    names = dt.head_dial_key_names(MIL3)
    # The head piece pRealistic is consolidated into the body dial's key.
    assert names == {"PBMRealistic": "Realistic", "HdStylized": "HdStylized", "EyeWidth": "EyeWidth"}
