# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for core/erc_chain.py: Poser ERC links as driver expressions."""

import pytest

from core import erc_chain as ec
from core.cr2.cr2_parser import CR2Parser


@pytest.mark.parametrize("knots, points", [
    ([(0, 0), (89, 1)], {-10: 0, 0: 0, 44.5: 0.5, 89: 1, 120: 1}),
    ([(0, 1), (1, 0)], {-1: 1, 0: 1, 0.25: 0.75, 1: 0, 2: 0}),
    ([(-1, -1), (0, 0), (1, 1)], {-5: -1, -0.5: -0.5, 0.3: 0.3, 5: 1}),
    ([(0, 0), (89, 0.99), (90, 1), (91, 0.99), (160, 0)],
     {0: 0, 44.5: 0.495, 89: 0.99, 90: 1, 91: 0.99, 125.5: 0.495, 160: 0, 200: 0}),
])
def test_piecewise_matches_the_table_and_holds_past_the_ends(knots, points):
    expr = ec.piecewise("v", knots)
    for x, y in points.items():
        assert ec.evaluate(expr, {"v": x}) == pytest.approx(y, abs=1e-9), (expr, x)


def test_piecewise_merges_collinear_segments():
    assert ec.piecewise("v", [(-1, -1), (0, 0), (1, 1)]) == "clamp(v,-1,1)"
    assert ec.piecewise("m", [(0, 1), (1, 0)]) == "1-clamp(m,0,1)"


_CR2 = """
actor BODY:1
	{
	channels
		{
		valueParm Master
			{
			name Use JCM
			forceLimits 1
			min 0
			max 1
			}
		}
	}
actor lThigh:1
	{
	channels
		{
		rotateX xrot { }
		targetGeom JCMa
			{
			indexes 1
			valueOpDeltaAdd
				Figure 1
				lThigh:1
				xrot
			deltaAddDelta 0.5
			valueOpPlus
				Figure 1
				BODY:1
				Master
			valueOpMinus
				Figure 1
				BODY:1
				Master
			valueOpTimes
				Figure 1
				BODY:1
				Master
			strength 2
			}
		targetGeom JCMb
			{
			indexes 1
			valueOpDeltaAdd
				Figure 1
				lThigh:1
				xtran
			deltaAddDelta 1
			}
		}
	}
"""


def test_ops_apply_in_file_order_with_strength():
    fig = CR2Parser.parse_text(_CR2)
    chain = ec.chain_for(fig, fig.get_actor("lThigh").channel_map["JCMa"])
    names = {inp: var for var, inp in chain.inputs.items()}
    angle = names[ec.AngleInput("lThigh", "x")]
    dial = names[ec.DialInput("BODY", "Master", "Use JCM", 0.0, 0.0, 1.0)]
    # ((0.5 * x) + m - m) * (2 * m)
    assert ec.evaluate(chain.expression, {angle: 10, dial: 0.25}) == pytest.approx(2.5)


def test_a_link_to_a_translation_is_refused():
    fig = CR2Parser.parse_text(_CR2)
    correctives, refused = ec.corrective_chains(fig)
    assert [c.name for c in correctives] == ["JCMa"]
    assert refused and refused[0][:2] == ("JCMb", "lThigh") and "xtran" in refused[0][2]



# A CR2 saved by a newer Poser writes a deltaAdd's factor as both strength and deltaAddDelta
# (Hiro 4's saved JSMlFtBUp: strength -0.022222, deltaAddDelta -0.022222). It's one factor.
_SAVED = """
actor lFoot:1
	{
	channels
		{
		rotateX xrot { }
		targetGeom JSMa
			{
			indexes 1
			valueOpDeltaAdd
				Figure 1
				lFoot:1
				xrot
				strength -0.022222
				deltaAddDelta -0.022222
			}
		targetGeom JSMb
			{
			indexes 1
			valueOpDeltaAdd
				Figure 1
				lFoot:1
				xrot
				strength 0.5
				deltaAddDelta -0.022222
			}
		}
	}
"""


def test_a_saved_deltaadd_applies_its_factor_once():
    fig = CR2Parser.parse_text(_SAVED)
    chain = ec.chain_for(fig, fig.get_actor("lFoot").channel_map["JSMa"])
    (var,) = chain.inputs
    assert ec.evaluate(chain.expression, {var: -20}) == pytest.approx(0.44444, abs=1e-5)


def test_a_deltaadd_whose_strength_disagrees_is_refused():
    correctives, refused = ec.corrective_chains(CR2Parser.parse_text(_SAVED), ("JSM",))
    assert [c.name for c in correctives] == ["JSMa"]
    assert refused[0][:2] == ("JSMb", "lFoot") and "strength" in refused[0][2]


@pytest.fixture(scope="module")
def lafemme():
    from conftest import TEST_ASSETS_DIR
    path = TEST_ASSETS_DIR / "LaFemme Pro tmp.cr2"
    if not path.is_file():
        pytest.skip("LaFemme Pro tmp.cr2 not available")
    return ec.corrective_chains(CR2Parser.parse_file(str(path), follow_scripts=True,
                                                     skip_deltas=True))


@pytest.fixture(scope="module")
def aiko3():
    from conftest import TEST_ASSETS_DIR
    path = TEST_ASSETS_DIR / "!Aiko 3.cr2"
    if not path.is_file():
        pytest.skip("!Aiko 3.cr2 not available")
    return ec.corrective_chains(CR2Parser.parse_file(str(path), follow_scripts=True,
                                                     skip_deltas=True))


def _values(chain, angles, dials=None):
    out = {}
    for var, inp in chain.inputs.items():
        if isinstance(inp, ec.AngleInput):
            out[var] = angles.get((inp.actor, inp.axis), 0.0)
        else:
            out[var] = (dials or {}).get(inp.channel, inp.value)
    return out


# Poser's exported values (FBX DeformPercent) from the JCM spike, 2026-12-08.
@pytest.mark.parametrize("angles, master, side89, bend_side", [
    ({("lThigh", "z"): 45, ("lThigh", "x"): -5}, 0, 0.5056, 0.0228),
    ({("lThigh", "z"): 89, ("lThigh", "x"): -5}, 0, 1.0, 0.0450),
    ({("lThigh", "z"): 89, ("lThigh", "x"): -5}, 1, 0.0, 0.0),
])
def test_lafemme_thigh_jcms_give_poser_values(lafemme, angles, master, side89, bend_side):
    correctives, refused = lafemme
    assert not refused
    by_key = {c.key_name: c for c in correctives}
    for key, expected in (("JCMlThighSide89", side89), ("JCMlThighBendSide", bend_side)):
        chain = by_key[key].chain
        got = ec.evaluate(chain.expression, _values(chain, angles, {"JCMMasterDial": master}))
        assert got == pytest.approx(expected, abs=1e-4), key


def test_lafemme_knee_jcm_is_split_by_leg(lafemme):
    correctives, _ = lafemme
    knee = {c.key_name: c.actors for c in correctives if c.name == "JCMKneeBend90"}
    assert knee == {"JCMrKneeBend90": ["rThigh", "rShin"], "JCMlKneeBend90": ["lThigh", "lShin"]}


@pytest.mark.parametrize("zrot, expected", [(50, 1.0), (25, 0.5), (-50, 0.0)])
def test_aiko3_collar_jcm(aiko3, zrot, expected):
    correctives, refused = aiko3
    assert not refused
    chain = next(c.chain for c in correctives if c.key_name == "JCMlCollarBend")
    assert ec.evaluate(chain.expression, _values(chain, {("lCollar", "z"): zrot})) == pytest.approx(expected)


def test_every_expression_fits_blender(lafemme, aiko3):
    for correctives, _ in (lafemme, aiko3):
        for c in correctives:
            assert len(c.chain.expression) <= ec.MAX_EXPRESSION
            assert "**" not in c.chain.expression


def test_lafemme_pieces_that_differ_otherwise_are_named_by_actor(lafemme):
    correctives, _ = lafemme
    names = sorted(c.key_name for c in correctives if c.name == "JCMlArmUpBack")
    assert names == ["JCMlArmUpBack.chest", "JCMlArmUpBack.neck"]
    assert len({c.key_name for c in correctives}) == len(correctives)
