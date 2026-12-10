# SPDX-License-Identifier: GPL-3.0-or-later
"""Poser ERC links as Blender driver expressions. Pure Python, no bpy.

Poser drives a joint-corrective morph (JCM) through value operations on its channel: each
op reads another channel (a joint's rotation, a dial, or a hidden channel with links of its
own) and folds it into the value, in file order, starting from the channel's own value:

    deltaAdd   v += delta * src           key      v += table(src)
    plus/minus v += src / v -= src        times    v *= src
    divideBy   v /= src                   divideInto  v = src / v

`strength` scales the source first (LaFemme: `times lThigh xrot strength -0.009`), except on
deltaAdd: a CR2 saved by a newer Poser writes a deltaAdd's factor twice, as `strength` and as
`deltaAddDelta` (`strength -0.022222` / `deltaAddDelta -0.022222` on Hiro 4's saved JSMlFtBUp;
all 466 pairs in LaFemme's CR2 agree), and DAZ's own files write only `deltaAddDelta`. So the
factor is deltaAddDelta, and a strength that differs from it is refused rather than guessed at.
A channel with forceLimits set is clamped to its min/max afterwards (Aiko 3's collar JCM, 0..1).
That reading reproduces Poser's exported values on LaFemme and Aiko 3 (JCM driver spike,
"Spike result (2026-12-08)" in the developer docs).

A `valueOpKey` table becomes a piecewise-linear expression. Whether Poser interpolates a
table of more than two keys linearly or with a spline is unsettled (LaFemme's
JCMlThighFwd80 hints at a spline); linear until an export settles it (owner, 2026-12-09).

Expressions use only what Blender's simple-expression evaluator handles (`clamp`, + - * /),
so they run without Auto Run Python Scripts, and must fit Blender's 255-character limit:
a longer one is refused here rather than cut by Blender.
"""

from dataclasses import dataclass, field

MAX_EXPRESSION = 255
_ROTATIONS = {"xrot": "x", "yrot": "y", "zrot": "z"}
# Channels a chain may read as a plain dial value. Anything else that isn't a rotation
# (translations, scales) would need a driver variable this module doesn't build.
_DIAL_KINDS = {"targetGeom", "valueParm"}
# LaFemme's actor pieces carry limits of +-100000: no clamp worth writing.
_NO_LIMIT = 1e4
_MAX_DEPTH = 4


class ChainError(Exception):
    """A link this module can't turn into an expression; the message says which."""


@dataclass(frozen=True)
class AngleInput:
    """A joint's rotation in degrees, about one of Poser's actor axes."""
    actor: str
    axis: str  # 'x', 'y' or 'z'


@dataclass(frozen=True)
class DialInput:
    """A channel with no links of its own (a user dial such as `ON <- Use JCM -> OFF`)."""
    actor: str
    channel: str
    label: str
    value: float
    min: float | None = None
    max: float | None = None


@dataclass
class Chain:
    expression: str
    inputs: dict  # variable name -> AngleInput | DialInput

    def signature(self):
        """Equal for two chains that compute the same thing from the same inputs."""
        return self.expression, tuple(sorted(self.inputs.items()))


@dataclass
class Corrective:
    name: str           # the channel name the FBX's shape-key slices carry
    key_name: str       # the shape key it becomes (`name`, unless split, see below)
    actors: list = field(default_factory=list)
    chain: Chain | None = None


def _num(x: float) -> str:
    if x == int(x):
        return str(int(x))
    return f"{x:.10f}".rstrip("0").rstrip(".")


def _is_atom(expr: str) -> bool:
    """True for a name, a number or one call (`clamp(...)`), which need no parentheses."""
    if expr.replace(".", "").replace("_", "").isalnum():
        return True
    if not expr.endswith(")") or "(" not in expr:
        return False
    depth = 0
    for i, ch in enumerate(expr):
        depth += ch == "("
        depth -= ch == ")"
        if depth == 0 and ch == ")" and i != len(expr) - 1:
            return False
    return expr[:expr.index("(")].isidentifier()


def _paren(expr: str) -> str:
    return expr if _is_atom(expr) else f"({expr})"


def _add(expr: str, term: str) -> str:
    if not expr:
        return term
    return f"{expr}{term}" if term.startswith("-") else f"{expr}+{term}"


def _slope(dy: float, dx: float) -> str:
    s = dy / dx
    if abs(s - round(s, 6)) < 1e-12:
        return _num(round(s, 6))
    return f"{_num(dy)}/{_num(dx)}"


def piecewise(src: str, knots) -> str:
    """Linear interpolation through `knots` [(x, y), ...], constant past both ends.

    Written as c + sum(slope_i * clamp(src, x_i, x_i+1)), each clamp covering one segment.
    """
    pts = sorted(dict(knots).items())
    if not pts:
        return "0"
    if len(pts) == 1:
        return _num(pts[0][1])
    segments = []  # (x0, x1, dy, dx), collinear neighbors merged
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        dy, dx = y1 - y0, x1 - x0
        if segments and abs(segments[-1][2] * dx - dy * segments[-1][3]) < 1e-12:
            px0, _, pdy, pdx = segments[-1]
            segments[-1] = (px0, x1, pdy + dy, pdx + dx)
        else:
            segments.append((x0, x1, dy, dx))
    c = pts[0][1] - sum(dy / dx * x0 for x0, _, dy, dx in segments if dy)
    expr = _num(round(c, 10)) if abs(c) > 1e-10 else ""
    for x0, x1, dy, dx in segments:
        if not dy:
            continue
        slope = _slope(dy, dx)
        clamp = f"clamp({src},{_num(x0)},{_num(x1)})"
        term = clamp if slope == "1" else f"-{clamp}" if slope == "-1" else f"{slope}*{clamp}"
        expr = _add(expr, term)
    return expr or "0"


def _limits(ch):
    if not ch.force_limits or ch.min_val is None or ch.max_val is None:
        return None
    if ch.min_val <= -_NO_LIMIT and ch.max_val >= _NO_LIMIT:
        return None
    return ch.min_val, ch.max_val


def _own_value(ch) -> float:
    return ch.keyed_val if ch.keyed_val is not None else ch.default_val


class _Builder:
    def __init__(self, figure):
        self.figure = figure
        self.inputs = {}
        self._names = {}

    def var(self, inp) -> str:
        if inp not in self._names:
            prefix = "a" if isinstance(inp, AngleInput) else "d"
            n = sum(1 for name in self.inputs if name[0] == prefix)
            self._names[inp] = f"{prefix}{n}"
            self.inputs[self._names[inp]] = inp
        return self._names[inp]

    def channel(self, ch, depth=0) -> str:
        value = _own_value(ch)
        expr = _num(value) if value else ""
        for op in ch.value_operations:
            src = self.source(op, depth)
            scaled = src if op.strength == 1 else f"{_num(op.strength)}*{_paren(src)}"
            if op.op_type == "deltaAdd":
                if op.strength not in (1, op.delta):
                    raise ChainError(f"deltaAdd from {op.target_actor} {op.target_channel} has "
                                     f"strength {op.strength:g} but deltaAddDelta {op.delta:g}")
                if op.delta:
                    expr = _add(expr, f"{_num(op.delta)}*{_paren(src)}")
            elif op.op_type == "key":
                table = piecewise(src, op.k)
                term = table if op.strength == 1 else f"{_num(op.strength)}*{_paren(table)}"
                if term != "0":
                    expr = _add(expr, term)
            elif op.op_type == "plus":
                expr = _add(expr, scaled)
            elif op.op_type == "minus":
                expr = f"{expr}-{_paren(scaled)}" if expr else f"-{_paren(scaled)}"
            elif op.op_type == "times":
                expr = f"{_paren(expr)}*{_paren(scaled)}" if expr else ""
            elif op.op_type == "divideBy":
                expr = f"{_paren(expr)}/{_paren(scaled)}" if expr else ""
            elif op.op_type == "divideInto":
                expr = f"{_paren(scaled)}/{_paren(expr or '0')}"
            else:
                raise ChainError(f"unsupported link {op.op_type!r}")
        expr = expr or "0"
        limits = _limits(ch)
        if limits:
            expr = f"clamp({expr},{_num(limits[0])},{_num(limits[1])})"
        return expr

    def source(self, op, depth) -> str:
        actor = self.figure.get_actor(op.target_actor)
        if actor is None:
            raise ChainError(f"reads actor {op.target_actor!r}, which the CR2 doesn't have")
        if op.target_channel in _ROTATIONS:
            return self.var(AngleInput(actor.name, _ROTATIONS[op.target_channel]))
        ch = actor.channel_map.get(op.target_channel)
        if ch is None:
            raise ChainError(f"reads {actor.name}:{op.target_channel}, which the CR2 doesn't have")
        if ch.value_operations:
            if depth >= _MAX_DEPTH:
                raise ChainError(f"links nested more than {_MAX_DEPTH} deep")
            return _paren(self.channel(ch, depth + 1))
        if ch.kind not in _DIAL_KINDS:
            raise ChainError(f"reads {actor.name}:{ch.internal_name} ({ch.kind}), "
                             "which isn't a joint rotation or a dial")
        limits = (ch.min_val, ch.max_val) if ch.force_limits else (None, None)
        return self.var(DialInput(actor.name, ch.internal_name,
                                  ch.display_name or ch.internal_name, _own_value(ch), *limits))


def chain_for(figure, ch) -> Chain:
    """The driver expression for channel `ch`. Raises ChainError for a link it can't express,
    or an expression over Blender's 255-character limit."""
    builder = _Builder(figure)
    expr = builder.channel(ch)
    if len(expr) > MAX_EXPRESSION:
        raise ChainError(f"expression is {len(expr)} characters, over Blender's {MAX_EXPRESSION}")
    return Chain(expr, builder.inputs)


def _has_geometry(ch) -> bool:
    return ch.delta_count > 0 or ch.uses_binary_morph


def corrective_chains(figure, prefixes=("JCM",)):
    """Every linked morph whose name starts with one of `prefixes`, as Correctives.

    Poser splits a corrective into one channel per actor it moves, and the FBX gives each a
    shape-key slice of the same name. Actors whose chains agree share one Corrective (one
    key); when they disagree the morph is split, each part named after the prefixed dial its
    chain reads: LaFemme's `JCMKneeBend90` sits on both legs, its left pieces reading the
    BODY dial `JCMlKneeBend90` and its right ones `JCMrKneeBend90` (owner, 2026-12-09).

    Returns (correctives, refused), refused being [(name, actor, reason)].
    """
    by_name = {}
    refused = []
    for actor in figure.actors:
        for ch in actor.channels:
            if (ch.kind != "targetGeom" or not ch.internal_name.startswith(prefixes)
                    or not ch.value_operations or not _has_geometry(ch)):
                continue
            try:
                chain = chain_for(figure, ch)
            except ChainError as exc:
                refused.append((ch.internal_name, actor.name, str(exc)))
                continue
            groups = by_name.setdefault(ch.internal_name, {})
            group = groups.setdefault(chain.signature(), Corrective(ch.internal_name, ch.internal_name,
                                                                    chain=chain))
            group.actors.append(actor.name)

    # Which morphs read each dial: a dial only one morph reads is that morph's own (the
    # knee's `JCMlKneeBend90`); the master switch is read by all of them.
    readers = {}
    for name, groups in by_name.items():
        for part in groups.values():
            for inp in part.chain.inputs.values():
                if isinstance(inp, DialInput):
                    readers.setdefault(inp.channel, set()).add(name)

    out = []
    for name, groups in by_name.items():
        parts = list(groups.values())
        if len(parts) > 1:
            owns = [sorted({inp.channel for inp in part.chain.inputs.values()
                            if isinstance(inp, DialInput) and readers[inp.channel] == {name}
                            and inp.channel != name and inp.channel.startswith(prefixes)})
                    for part in parts]
            by_dial = all(len(own) == 1 for own in owns) and len({o[0] for o in owns}) == len(parts)
            # Otherwise the pieces differ some other way (LaFemme's own CR2 gives one neck piece
            # of JCMlArmUpBack the JCMrArmFwd dial instead of the master switch), so they're
            # named after the first actor each covers.
            for part, own in zip(parts, owns):
                part.key_name = own[0] if by_dial else f"{name}.{part.actors[0]}"
        out.extend(parts)
    return out, refused


def evaluate(expression: str, values: dict) -> float:
    """Evaluate an expression as Blender's driver would. For tests and reports only."""
    env = {"clamp": lambda x, lo=0.0, hi=1.0: max(lo, min(hi, x))}
    return eval(expression, {"__builtins__": {}}, {**env, **values})  # noqa: S307
