# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for core/cr2/cr2_parser.py — pure Python, no bpy, no Blender needed.

Covers the internal_name space-token fix (developer docs, "Shape-Key Consolidation",
Phase 5): CR2Parser._parse_channel() used to truncate and drop the body of any
targetGeom channel whose internal_name contains a space. And, for Phase 7, DAZ
Millennium 4 readScript chains: spliced files, channels merged across files,
bare `Figure` link lines, Times/Minus links and skip_deltas.
"""

import os

import pytest

from core.cr2.cr2_parser import CR2Parser, resolve_geom_file


def _actor(text, name="BODY"):
    fig = CR2Parser.parse_text(text)
    actor = fig.get_actor(name)
    assert actor is not None, f"actor {name!r} not found"
    return actor


def _wrap_channels(body: str) -> str:
    return f"""
{{
actor BODY
    {{
    channels
        {{
{body}
        }}
    }}
}}
"""


def test_space_in_internal_name_is_not_truncated():
    """The core regression case: a two-word internal_name with an inline delta."""
    actor = _actor(_wrap_channels("""
        targetGeom Blink Right
            {
            name Blink Right
            initValue 0
            deltas
                {
                numbDeltas 2
                d 0 0.1 0.0 0.0
                d 1 0.0 0.2 0.0
                }
            }
    """))
    ch = next(c for c in actor.channels if c.kind == "targetGeom")
    assert ch.internal_name == "Blink Right"
    assert ch.display_name == "Blink Right"
    assert len(ch.deltas) == 2


def test_three_word_internal_name():
    actor = _actor(_wrap_channels("""
        targetGeom Eyes Blink Right
            {
            initValue 0
            }
    """))
    ch = next(c for c in actor.channels if c.kind == "targetGeom")
    assert ch.internal_name == "Eyes Blink Right"


def test_single_word_internal_name_unaffected():
    """The common case — must not regress."""
    actor = _actor(_wrap_channels("""
        targetGeom BreastSize
            {
            initValue 0
            }
    """))
    ch = next(c for c in actor.channels if c.kind == "targetGeom")
    assert ch.internal_name == "BreastSize"


def test_bare_channel_with_no_name_token():
    """scale/rotate/etc. channels have no internal-name token at all —
    the immediate '{' case the fix must not break."""
    actor = _actor(_wrap_channels("""
        scale
            {
            initValue 1
            }
    """))
    ch = next(c for c in actor.channels if c.kind == "scale")
    assert ch.internal_name == ""


def test_channel_after_a_space_named_one_still_parses():
    """A space-named channel must not swallow the next channel in the block."""
    actor = _actor(_wrap_channels("""
        targetGeom Toes Grasp
            {
            initValue 0
            }
        targetGeom NavelGone
            {
            initValue 0
            }
    """))
    names = [c.internal_name for c in actor.channels if c.kind == "targetGeom"]
    assert names == ["Toes Grasp", "NavelGone"]


# --- fixture-backed: real CR2 files (skipped if Test_Poser_Assets/ absent) ---

def test_aiko3_full_cr2_recovers_known_space_names(asset_path):
    path = asset_path("!Aiko 3.cr2")
    fig = CR2Parser.parse_file(str(path))
    names = {
        ch.internal_name
        for actor in fig.actors
        for ch in actor.channels
        if ch.kind == "targetGeom"
    }
    for expected in ("Blink Right", "Blink Left", "Mouth F", "Tongue L"):
        assert expected in names, f"{expected!r} missing — space-in-name regression"


def test_aiko3_sp_cr2_recovers_known_space_names(asset_path):
    path = asset_path("Aiko3 All SP Morphs.cr2")
    fig = CR2Parser.parse_file(str(path))
    names = {
        ch.internal_name
        for actor in fig.actors
        for ch in actor.channels
        if ch.kind == "targetGeom"
    }
    for expected in ("Blink Right", "Smile Right", "Mouth CH"):
        assert expected in names, f"{expected!r} missing — space-in-name regression"


def test_lafemme_cr2_recovers_known_space_names(asset_path):
    path = asset_path("LaFemme Pro tmp.cr2")
    fig = CR2Parser.parse_file(str(path))
    names = {
        ch.internal_name
        for actor in fig.actors
        for ch in actor.channels
        if ch.kind == "targetGeom"
    }
    for expected in ("Arms Up-Down", "Eyes Blink", "Toes Grasp", "Thumb Morph"):
        assert expected in names, f"{expected!r} missing — space-in-name regression"


def test_use_binary_morph_flag_distinguishes_pmd_referenced_channels():
    """A channel with `useBinaryMorph 1` and no inline deltas{} block has real
    deltas -- just stored externally in a .pmd (docs/handoff-morph-injection.md
    Phase 4, not built yet) -- unlike a plain dial channel with genuinely no
    deltas at all. Both have `ch.deltas == []`; only this flag tells them apart."""
    actor = _actor(_wrap_channels("""
        targetGeom Shldr_Gap_ADJ_R
            {
            numbDeltas 25892
            useBinaryMorph 1
            }
        targetGeom PlainDial
            {
            initValue 0
            }
    """))
    by_name = {ch.internal_name: ch for ch in actor.channels}
    assert by_name["Shldr_Gap_ADJ_R"].uses_binary_morph is True
    assert by_name["Shldr_Gap_ADJ_R"].deltas == []
    assert by_name["PlainDial"].uses_binary_morph is False


def test_resolve_geom_file_resolves_figureresfile_to_real_obj(tmp_path):
    """resolve_geom_file() (core/cr2/runtime_index.py-adjacent morph-injection
    UX: pick a figure's CR2, derive its reference OBJ automatically) used to
    silently no-op -- it imported a PoserPathResolver from a core/cr2/obj_loader.py
    module that doesn't exist in poser_tools (only cr2_importer has that file).
    Confirms the fix (routing through poser_paths.resolve_poser_path instead)
    actually resolves a real path."""
    root = tmp_path / "MyPoserLib"
    cr2_path = root / "Runtime" / "libraries" / "Character" / "MyFigure.cr2"
    cr2_path.parent.mkdir(parents=True)

    obj_path = root / "Runtime" / "Geometries" / "MyFigure" / "MyFigure.obj"
    obj_path.parent.mkdir(parents=True)
    obj_path.write_text("")

    figure = CR2Parser.parse_text(
        "{ figureResFile :Runtime:Geometries:MyFigure:MyFigure.obj }",
        source_file=str(cr2_path),
    )
    assert figure.geom_file == ":Runtime:Geometries:MyFigure:MyFigure.obj"

    resolve_geom_file(figure, str(cr2_path))
    assert figure.geom_file == str(obj_path.resolve())


def test_resolve_geom_file_leaves_unresolvable_path_untouched(tmp_path):
    cr2_path = tmp_path / "MyPoserLib" / "Runtime" / "libraries" / "MyFigure.cr2"
    cr2_path.parent.mkdir(parents=True)

    figure = CR2Parser.parse_text(
        "{ figureResFile :Runtime:Geometries:Missing.obj }",
        source_file=str(cr2_path),
    )
    resolve_geom_file(figure, str(cr2_path))
    assert figure.geom_file == ":Runtime:Geometries:Missing.obj"


# ---- material names with spaces (Phase 8: 41 of the owner's MAT files read nothing) --------

def _mat_file(*blocks):
    return "{\nversion\n\t{\n\tnumber 4.01\n\t}\nfigure\n\t{\n" + "".join(blocks) + "\t}\n}\n"


def _mat(name, kd="0.5 0.25 0.125 1"):
    return f"\tmaterial {name}\n\t\t{{\n\t\tKdColor {kd}\n\t\ttextureMap NO_MAP\n\t\t}}\n"


def test_material_name_with_spaces_is_read_whole():
    figure = CR2Parser.parse_text(_mat_file(_mat("Quilt Trim"), _mat("Skin Torso Main")))
    assert list(figure.materials) == ["Quilt Trim", "Skin Torso Main"]
    assert figure.materials["Quilt Trim"].diffuse_color[:3] == (0.5, 0.25, 0.125)


def test_single_word_material_names_are_unchanged():
    figure = CR2Parser.parse_text(_mat_file(_mat("SkinTorso"), _mat("Lips")))
    assert list(figure.materials) == ["SkinTorso", "Lips"]


def test_a_material_line_without_a_block_does_not_swallow_the_next_material():
    text = _mat_file("\tmaterial Orphan\n", _mat("SkinTorso"))
    assert "SkinTorso" in CR2Parser.parse_text(text).materials


_BED_MATS = ("/run/media/jess-green/236a91c9-2598-40dd-b968-9c0f0be8a903/Artwork/Poser Content/"
             "Scenes, Props and Objects/Runtime/libraries/Pose/Bed Mats/Quilt Trim 04.pz2")


@pytest.mark.skipif(not os.path.isfile(_BED_MATS), reason="Poser content drive not mounted")
def test_real_prop_mat_with_a_spaced_material_name():
    from core.cr2.poser_io import read_poser_file
    assert list(CR2Parser.parse_text(read_poser_file(_BED_MATS)).materials) == ["Quilt Trim"]


def test_a_bare_file_line_in_a_shader_node_does_not_end_the_material_early():
    node_input = ('\t\t\t\tnodeInput "Quality"\n\t\t\t\t\t{\n\t\t\t\t\tname "Quality"\n'
                  '\t\t\t\t\tvalue 0.2 0 1\n\t\t\t\t\tnode NO_NODE\n\t\t\t\t\tfile\n\t\t\t\t\t}\n')
    first = ('\tmaterial scope\n\t\t{\n\t\tKdColor 1 1 1 1\n\t\tshaderTree\n\t\t\t{\n'
             '\t\t\tnode "poser" "PoserSurface"\n\t\t\t\t{\n' + node_input + '\t\t\t\t}\n\t\t\t}\n\t\t}\n')
    figure = CR2Parser.parse_text(_mat_file(first, _mat("barrel")))
    assert list(figure.materials) == ["scope", "barrel"]
    assert figure.materials["scope"].shader_tree.nodes


# --- Millennium 4 readScript chains ("Shape-Key Consolidation" developer docs, Phase 7) ---

def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _pz2(body: str) -> str:
    # The wrapper every DAZ readScript target has: outer braces plus a version block.
    return f"{{\nversion\n\t{{\n\tnumber 6\n\t}}\n{body}\n}}\n"


@pytest.fixture
def mini_runtime(tmp_path):
    """A CR2 whose head channel slot, links and injected deltas each live in their own
    readScript file, laid out like DAZ's !DAZ/Michael 4/ tree (folder case differs from
    the colon-paths on purpose)."""
    rt = tmp_path / "Content" / "Runtime"
    _write(rt / "libraries" / "!DAZ" / "Fig" / "headChnnls.pz2", _pz2("""
\t{
\t// This file calls all _Chnnls poses in the 'head' sub-directory.
\t}
\t\ttargetGeom FHMRealistic
\t\t\t{
\t\t\tname EMPTY-FHMRealistic
\t\t\thidden 1
\t\t\tindexes 0
\t\t\tnumbDeltas 0
\t\t\tdeltas
\t\t\t\t{
\t\t\t\t}
\t\t\t}
"""))
    _write(rt / "libraries" / "!DAZ" / "Fig" / "FigERC.pz2", _pz2("""
actor neck:1
\t{
\tchannels
\t\t{
\t\ttargetGeom FHMRealistic
\t\t\t{
\t\t\tvalueOpDeltaAdd
\t\t\t\tFigure
\t\t\t\thead:1
\t\t\t\tFHMRealistic
\t\t\tdeltaAddDelta 1
\t\t\t}
\t\ttargetGeom JSMNeckBend
\t\t\t{
\t\t\tvalueOpDeltaAdd
\t\t\t\tFigure 1
\t\t\t\tneck:1
\t\t\t\txrot
\t\t\tdeltaAddDelta -0.0222222
\t\t\tvalueOpTimes
\t\t\t\tFigure
\t\t\t\tneck:1
\t\t\t\tJSMOther
\t\t\tvalueOpMinus
\t\t\t\tFigure
\t\t\t\tneck:1
\t\t\t\tToes Grasp
\t\t\t}
\t\t}
\t}
"""))
    _write(rt / "libraries" / "!DAZ" / "Fig" / "Deltas" / "InjDeltas.FHMRealistic.pz2", _pz2("""
actor head:1
{
channels
\t{
\ttargetGeom FHMRealistic
\t\t{
\t\tname Realistic
\t\thidden 0
\t\tindexes 2
\t\tnumbDeltas 15078
\t\tdeltas
\t\t\t{
\t\t\td 3 0 9.0e-06 0
\t\t\td 4 0 7.0e-06 0
\t\t\t}
\t\t}
\t}
}
"""))
    cr2 = _write(rt / "Libraries" / "Character" / "Fig.cr2", """{
version
\t{
\tnumber 6
\t}
actor head:1
\t{
\tchannels
\t\t{
\t\treadScript ":Runtime:libraries:!DAZ:Fig:headChnnls.pz2"
\t\t}
\t}
actor neck:1
\t{
\tchannels
\t\t{
\t\ttargetGeom FHMRealistic
\t\t\t{
\t\t\tname FHMRealistic
\t\t\thidden 1
\t\t\t}
\t\t}
\t}
readScript ":Runtime:libraries:!DAZ:Fig:FigERC.pz2"
readScript ":Runtime:libraries:!DAZ:Fig:Deltas:InjDeltas.FHMRealistic.pz2"
readScript ":Runtime:libraries:!DAZ:Fig:Missing.pz2"
}
""")
    return cr2


def test_read_script_chain_merges_one_channel_across_files(mini_runtime):
    fig = CR2Parser.parse_file(str(mini_runtime), follow_scripts=True)
    head = fig.get_actor("head")
    assert [c.internal_name for c in head.channels] == ["FHMRealistic"]
    ch = head.channel_map["FHMRealistic"]
    # The slot said EMPTY/hidden/0 deltas; the later injection's label, flag and deltas win.
    assert (ch.display_name, ch.hidden, ch.delta_count) == ("Realistic", False, 2)
    assert len(ch.deltas) == 2
    assert len(fig.scripts_read) == 3
    assert [p for p, _ in fig.unresolved_scripts] == [":Runtime:libraries:!DAZ:Fig:Missing.pz2"]


def test_read_script_links_parse_bare_and_numbered_figure_lines(mini_runtime):
    fig = CR2Parser.parse_file(str(mini_runtime), follow_scripts=True)
    neck = fig.get_actor("neck")
    slice_ops = neck.channel_map["FHMRealistic"].value_operations
    assert [(o.op_type, o.target_figure, o.target_actor, o.target_channel, o.delta)
            for o in slice_ops] == [("deltaAdd", "Figure", "head", "FHMRealistic", 1.0)]
    # The neck's own block (label, hidden) and the ERC block (links) merged into one channel.
    assert neck.channel_map["FHMRealistic"].hidden is True
    jsm = neck.channel_map["JSMNeckBend"].value_operations
    assert [(o.op_type, o.target_figure, o.target_actor, o.target_channel) for o in jsm] == [
        ("deltaAdd", "Figure 1", "neck", "xrot"),
        ("times", "Figure", "neck", "JSMOther"),
        ("minus", "Figure", "neck", "Toes Grasp"),
    ]
    assert jsm[0].delta == pytest.approx(-0.0222222)


def test_skip_deltas_keeps_counts_but_not_deltas(mini_runtime):
    fig = CR2Parser.parse_file(str(mini_runtime), follow_scripts=True, skip_deltas=True)
    ch = fig.get_actor("head").channel_map["FHMRealistic"]
    assert ch.deltas == []
    assert ch.delta_count == 2


def test_without_follow_scripts_read_script_lines_are_ignored(mini_runtime):
    fig = CR2Parser.parse_file(str(mini_runtime))
    assert fig.get_actor("head").channels == []
    assert fig.scripts_read == [] and fig.unresolved_scripts == []


def test_read_script_cycle_is_reported_not_followed(tmp_path):
    rt = tmp_path / "Runtime"
    _write(rt / "libraries" / "a.pz2", _pz2('readScript ":Runtime:libraries:a.pz2"'))
    cr2 = _write(rt / "fig.cr2", '{\nreadScript ":Runtime:libraries:a.pz2"\n}\n')
    fig = CR2Parser.parse_file(str(cr2), follow_scripts=True)
    assert len(fig.scripts_read) == 1
    assert [p for p, _ in fig.unresolved_scripts] == [":Runtime:libraries:a.pz2"]


# Real DAZ Millennium 4 runtime: not in Test_Poser_Assets/ (a full content-library tree on an
# external drive); skipped when absent.
MIL4_HIRO4 = ("/run/media/jess-green/236a91c9-2598-40dd-b968-9c0f0be8a903/Artwork/Poser Content/"
              "Mil4_Figures/Runtime/Libraries/Character/DAZ People/Hiro 4.cr2")


@pytest.fixture(scope="module")
def hiro4():
    if not os.path.isfile(MIL4_HIRO4):
        pytest.skip("Mil4_Figures runtime not mounted")
    return CR2Parser.parse_file(MIL4_HIRO4, follow_scripts=True, skip_deltas=True)


def test_hiro4_chain_resolves_completely(hiro4):
    assert hiro4.unresolved_scripts == []
    assert len(hiro4.scripts_read) > 900


def test_hiro4_body_and_head_dials_share_the_realistic_label(hiro4):
    head = hiro4.get_actor("head").channel_map["FHMH4Realistic"]
    body = hiro4.get_actor("BODY").channel_map["FBMH4HiroRealistic"]
    assert (head.display_name, head.hidden, head.delta_count) == ("Realistic", False, 11891)
    assert (body.kind, body.display_name, body.delta_count) == ("valueParm", "Realistic", 0)


def test_hiro4_foot_corrective_link(hiro4):
    ops = hiro4.get_actor("lFoot").channel_map["JSMlFtBUp"].value_operations
    assert [(o.op_type, o.target_actor, o.target_channel) for o in ops] == [("deltaAdd", "lFoot", "xrot")]
    assert ops[0].delta == pytest.approx(-0.0222222)


# --- Joint-corrective links: strength and limits (JCM drivers) ---

_JCM_CHANNEL = """
actor lThigh:1
	{
	channels
		{
		targetGeom JCMlThighBendSide
			{
			name JCMlThighBendSide
			hidden 0
			forceLimits 4
			min -1
			max 1
			valueOpKey
				Figure 3
				lThigh:3
				zrot
			beginValueKeys
				valueKey 0 0
				valueKey 89 1
			endValueKeys
			valueOpTimes
				Figure 3
				lThigh:3
				xrot
			strength -0.009
			}
		}
	}
"""


def test_value_op_strength_and_channel_limits_are_stored():
    fig = CR2Parser.parse_text(_JCM_CHANNEL)
    ch = fig.get_actor("lThigh").channel_map["JCMlThighBendSide"]
    assert (ch.force_limits, ch.min_val, ch.max_val) == (4, -1.0, 1.0)
    key, times = ch.value_operations
    assert key.op_type == "key" and key.k == [(0.0, 0.0), (89.0, 1.0)] and key.strength == 1.0
    assert times.op_type == "times" and times.target_channel == "xrot"
    assert times.strength == -0.009


def test_channel_without_limits_reports_none():
    fig = CR2Parser.parse_text(_JCM_CHANNEL.replace("forceLimits 4\n\t\t\tmin -1\n\t\t\tmax 1\n", ""))
    ch = fig.get_actor("lThigh").channel_map["JCMlThighBendSide"]
    assert (ch.force_limits, ch.min_val, ch.max_val) == (0, None, None)


def test_lafemme_jcm_product_carries_its_strength(asset_path):
    fig = CR2Parser.parse_file(str(asset_path("LaFemme Pro tmp.cr2")), follow_scripts=True,
                               skip_deltas=True)
    ops = fig.get_actor("hip").channel_map["JCMlThighBendSide"].value_operations
    assert [(o.op_type, o.target_channel, o.strength) for o in ops[:2]] == [
        ("key", "zrot", 1.0), ("times", "xrot", -0.009)]


def test_aiko3_collar_jcm_limits(asset_path):
    fig = CR2Parser.parse_file(str(asset_path("!Aiko 3.cr2")), follow_scripts=True,
                               skip_deltas=True)
    ch = fig.get_actor("lCollar").channel_map["JCMlCollarBend"]
    assert (ch.force_limits, ch.min_val, ch.max_val) == (4, 0.0, 1.0)
