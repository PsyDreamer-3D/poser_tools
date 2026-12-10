# SPDX-License-Identifier: GPL-3.0-or-later
"""Daz3D Millennium 4 morph-name rules for shape-key consolidation. Pure Python, no bpy.

Millennium 4 figures (Victoria 4, Michael 4, Aiko 4, Hiro 4) prefix their morph channels by
kind: FBM/PBM (full/partial body), FHM/PHM (full/partial head), JCM/JSM (joint-driven
correctives), MCM (morph-controlled correctives), CTRL, VSM. Only an export made after
poser_scripts/unhide_morphs_for_fbx.py carries most of them, because Poser leaves hidden
channels out of the FBX.

Name prefixes alone are enough for two decisions (has_millennium4_names, is_jsm_name). Which
keys belong together, and what to call them, comes from the figure's CR2
(millennium4_cr2_names), because DAZ's labels don't follow a rule the FBX can show:

- A head morph is a visible head channel labelled with the dial's name ("MouthLaugh") plus
  hidden channels on other body parts labelled with the internal name ("PHMH4MouthLaugh"), so
  the FBX carries two keys for one Poser dial. The character's own head morph is labelled with
  the character's name ("Hiro4" for FHMH4HiroBase), which no prefix rule recovers. Body morphs
  from DAZ's add-on packs are built the same way: Victoria 4's Morphs++ "WaistWidth" is a
  visible abdomen channel plus "PBMWaistWidth" pieces on the hip, chest and thighs. Those
  packs are injected in Poser, so their channels are only in a CR2 saved from Poser's library
  after injecting, not in the figure's shipped CR2. A prefix rule would also get "Young"
  wrong there: FBMYoung (body) and PHMHeadYoung (head) are both labelled "Young".
- DAZ gave some body dials and head channels the same label: on Hiro 4 "Hiro4" and "Realistic"
  (FBMH4HiroRealistic on BODY, FHMH4Realistic on the head), on Aiko 4 also "Stylized". Only the
  head channel has geometry, so the FBX key "Realistic" is the head morph.

The developer docs' "Shape-Key Consolidation" page (CLAUDE.md links it), Phase 7, has the trace
these rules come from.
"""

import re
from dataclasses import dataclass, field

from .dial_transforms import DialTransforms, collect_dial_transforms

_M4_MARKER_RE = re.compile(r'^(?:PHM|FHM|FBM|JSM|MCM)')

# Labels DAZ gives an unused morph slot; never a real dial name.
_EMPTY_LABEL_RE = re.compile(r'^(?:-|EMPTY-.*)$')

_MORPH_KINDS = ('targetGeom', 'valueParm')


def has_millennium4_names(names):
    """True if any name carries a Millennium 4 morph-kind prefix."""
    return any(_M4_MARKER_RE.match(name) for name in names)


def is_jsm_name(name):
    """True for a Millennium 4 joint-driven corrective ("JSMlFtBUp", "JSMAbdBFw.001")."""
    return name.startswith('JSM')


@dataclass
class Millennium4Names:
    """What consolidation takes from a Millennium 4 figure's CR2.

    slice_targets      {internal name: label}. The hidden body-part pieces (key N) belong in
                       the visible key (key L): "PHMH4MouthLaugh" -> "MouthLaugh",
                       "FHMH4HiroBase" -> "Hiro4".
    collision_renames  {label: internal name}. A label more than one dial uses, where only one
                       of them has geometry: "Realistic" -> "FHMH4Realistic".
    ambiguous_labels   {label: [internal names]}. A shared label where several dials have
                       geometry; left as it is and reported.
    known_names        every channel's internal name and label, to report keys the CR2 doesn't
                       have (morphs injected from outside the figure's own chain).
    unresolved_scripts readScript targets the parser couldn't find, for the report.
    dial_transforms    head-dial links into the eyes' and jaws' transforms (core/dial_transforms.py),
                       rebuilt as drivers once the keys have their final names.
    """
    slice_targets: dict = field(default_factory=dict)
    collision_renames: dict = field(default_factory=dict)
    ambiguous_labels: dict = field(default_factory=dict)
    known_names: set = field(default_factory=set)
    unresolved_scripts: list = field(default_factory=list)
    dial_transforms: DialTransforms = field(default_factory=DialTransforms)

    def key_name(self, internal_name):
        """The shape key a dial ends up as after the M4 pass: its pieces merge into the key named
        by its label, and a colliding label is renamed back ("FHMH4HiroBase" -> "Hiro4" ->
        "FHMH4HiroBase", "FHMH4American1" -> "American1")."""
        label = self.slice_targets.get(internal_name, internal_name)
        return self.collision_renames.get(label, label)


def _label(channel):
    label = channel.display_name or ''
    return '' if _EMPTY_LABEL_RE.match(label) else label


def millennium4_cr2_names(figure):
    """Work out slice pairs and label collisions from a parsed CR2 (core/cr2/cr2_parser.Figure,
    read with follow_scripts=True so DAZ's !DAZ channel and injection files are in it)."""
    names = Millennium4Names(unresolved_scripts=list(getattr(figure, 'unresolved_scripts', [])),
                             dial_transforms=collect_dial_transforms(figure))

    carrier_labels = {}      # N -> labels of visible targetGeoms N that have deltas
    carrier_actors = {}      # N -> actors those sit on
    hidden_pieces = {}       # N -> actors with a hidden targetGeom N that has deltas
    linked_pieces = {}       # N -> {(actor, source actor)} for visible targetGeoms N with deltas
                             #      that a deltaAdd ties to channel N on another actor
    dials_by_label = {}      # label -> internal names of visible dials with that label
    with_geometry = set()    # (label, N) where a visible targetGeom N labelled so has deltas

    for actor in figure.actors:
        for ch in actor.channels:
            if ch.kind not in _MORPH_KINDS or not ch.internal_name:
                continue
            n = ch.internal_name
            label = _label(ch)
            names.known_names.add(n)
            if label:
                names.known_names.add(label)
            has_deltas = ch.kind == 'targetGeom' and ch.delta_count > 0
            if ch.hidden:
                if has_deltas:
                    hidden_pieces.setdefault(n, set()).add(actor.name)
                continue
            if has_deltas:
                for op in ch.value_operations:
                    if op.op_type == 'deltaAdd' and op.target_channel == n and op.target_actor != actor.name:
                        linked_pieces.setdefault(n, set()).add((actor.name, op.target_actor))
            if not label:
                continue
            dials_by_label.setdefault(label, set()).add(n)
            if has_deltas:
                with_geometry.add((label, n))
                if label != n:
                    carrier_labels.setdefault(n, set()).add(label)
                    carrier_actors.setdefault(n, set()).add(actor.name)

    # DAZ ships the pieces hidden, but a CR2 the user saved after running the unhide script
    # (poser_scripts/unhide_morphs_for_fbx.py) records them visible under the internal name
    # (hip:PBMWaistWidth beside the abdomen's WaistWidth dial). A visible one counts only when it
    # follows the carrier's own channel N, so an unrelated dial that happens to share N isn't
    # swept in.
    for n, labels in carrier_labels.items():
        carriers = carrier_actors[n]
        linked = {a for a, source in linked_pieces.get(n, ()) if source in carriers}
        elsewhere = (hidden_pieces.get(n, set()) | linked) - carriers
        if len(labels) == 1 and elsewhere:
            names.slice_targets[n] = next(iter(labels))

    for label, internal_names in dials_by_label.items():
        if len(internal_names) < 2:
            continue
        carriers = sorted(n for n in internal_names if (label, n) in with_geometry)
        if len(carriers) == 1:
            names.collision_renames[label] = carriers[0]
        elif len(carriers) > 1:
            names.ambiguous_labels[label] = carriers

    return names


class CR2ReadError(Exception):
    """The CR2 couldn't be read or parsed; the message says which file and why."""


def read_millennium4_cr2(path):
    """Parse a Millennium 4 figure's CR2 and its readScript chain into Millennium4Names.

    Raises CR2ReadError; the caller reports it and carries on without the CR2. A readScript
    target that's missing isn't an error here: it lands in unresolved_scripts.
    """
    return millennium4_cr2_names(read_figure_cr2(path))


def read_figure_cr2(path):
    """Parse a figure's CR2 and its readScript chain, without morph deltas. Raises CR2ReadError."""
    from .cr2.cr2_parser import CR2Parser

    try:
        figure = CR2Parser.parse_file(path, follow_scripts=True, skip_deltas=True)
    except OSError as exc:
        raise CR2ReadError(f"couldn't read {path}: {exc}") from exc
    # The parser raises ValueError on an unexpected token and IndexError when a file
    # ends mid-block, so either means the file isn't a CR2 it can read.
    except (ValueError, IndexError) as exc:
        raise CR2ReadError(f"couldn't parse {path}: {exc}") from exc
    return figure
