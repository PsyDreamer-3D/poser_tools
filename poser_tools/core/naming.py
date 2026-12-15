# SPDX-License-Identifier: GPL-3.0-or-later
"""Left/right naming for Poser bones and vertex groups. Pure Python, no bpy.

Bones and vertex groups go through the same functions so they can't disagree:
an Armature modifier binds a vertex group to the bone with the same name, so a
group renamed differently from its bone stops deforming.

Poser figures name their sides two ways, depending on where the name came from:

- Display names, which is what Poser's FBX export writes: ``Left_Shoulder``,
  ``Right_Lower_Cheek``. Every test figure's FBX uses these (Aiko 3, Hiro 3,
  LaFemme).
- Internal (CR2 actor) names: ``lShldr``, ``rCollar``, ``leftEye``, and
  LaFemme's face parts ``luLip`` / ``ldCheek``, where ``u``/``d`` are upper/lower
  (the CR2 names ``ldLip`` "Left Lower Lip").
- Third-party figures' own actor names, which reach the FBX as-is: ``LEye``,
  ``LEye_c`` and ``LeftHand`` (AnimeDoll, NearMe, Futapen Sera, next to
  ``Left_Collar`` and ``lIndex1`` on the same skeleton).

Both become Blender's ``.L``/``.R`` suffix, which mirroring and Rigify rely on.
Each keeps the source's own word style, so ``Left_Upper_Lip`` → ``Upper_Lip.L``
and ``luLip`` → ``UpperLip.L``.
"""

import re

# Order matters: the upper/lower form must be tried before the bare l/r form,
# and the bare l/r form requires a capital next so that ordinary lowercase
# names (``root``, ``lowerJaw``) aren't read as sided. The capital L/R form
# also needs a lowercase letter after the next capital, so ``LEye`` is sided
# but an initialism or a numbered bone (``LCD``, NearMe's ``L1``) isn't.
_SIDE_PATTERNS = (
    (re.compile(r'^Left_(?=.)'), 'L', ''),
    (re.compile(r'^Right_(?=.)'), 'R', ''),
    (re.compile(r'^[Ll]eft(?=[A-Z])'), 'L', ''),
    (re.compile(r'^[Rr]ight(?=[A-Z])'), 'R', ''),
    (re.compile(r'^L(?=[A-Z][a-z])'), 'L', ''),
    (re.compile(r'^R(?=[A-Z][a-z])'), 'R', ''),
    (re.compile(r'^lu(?=[A-Z])'), 'L', 'Upper'),
    (re.compile(r'^ld(?=[A-Z])'), 'L', 'Lower'),
    (re.compile(r'^ru(?=[A-Z])'), 'R', 'Upper'),
    (re.compile(r'^rd(?=[A-Z])'), 'R', 'Lower'),
    (re.compile(r'^l(?=[A-Z])'), 'L', ''),
    (re.compile(r'^r(?=[A-Z])'), 'R', ''),
)

# Blender's duplicate-name suffix (.001). The side goes before it, the way
# Blender itself names a duplicated "Shldr.L" ("Shldr.L.001").
_DUP_SUFFIX_RE = re.compile(r'(\.\d{3,})$')


def split_side(name: str) -> tuple[str | None, str]:
    """Return (side, base) for a Poser-style sided name, or (None, name).

    ``side`` is ``'L'`` or ``'R'``. A name that already ends in ``.L``/``.R``
    has no Poser side prefix, so it comes back unchanged with ``None``.
    """
    for pattern, side, word in _SIDE_PATTERNS:
        match = pattern.match(name)
        if match:
            return side, word + name[match.end():]
    return None, name


def to_blender_side_name(name: str) -> str:
    """``Left_Eye`` → ``Eye.L``, ``lShldr`` → ``Shldr.L``, ``luLip`` → ``UpperLip.L``.

    Unsided names (``Hip``, ``Upper_Lip``, ``Shldr.L``) are returned unchanged,
    so running it twice is harmless.
    """
    dup = _DUP_SUFFIX_RE.search(name)
    stem, dup_suffix = (name[:dup.start()], dup.group(1)) if dup else (name, '')
    side, base = split_side(stem)
    if side is None:
        return name
    return f"{base}.{side}{dup_suffix}"


def side_of(name: str) -> str | None:
    """``'L'``/``'R'`` for a Poser-sided or Blender-suffixed name, else None."""
    side, _ = split_side(name)
    if side is not None:
        return side
    stem = _DUP_SUFFIX_RE.sub('', name)
    if stem.endswith('.L'):
        return 'L'
    if stem.endswith('.R'):
        return 'R'
    return None


def add_prefix(name: str, prefix: str) -> str:
    """Prefix *name* unless it already starts with *prefix* (so re-runs don't stack)."""
    if not prefix or name.startswith(prefix):
        return name
    return prefix + name


def is_on_wrong_side(side: str, head_x: float, deform_x: float, tolerance: float = 1e-4) -> bool:
    """True if a bone sits across the midline from both its name and its weights.

    Blender's +X is the figure's left once the FBX is imported (figure facing
    -Y). LaFemme's lower cheek and lower lip bones come out of Poser mirrored:
    ``Left_Lower_Cheek``'s head is at x = -0.003 while the vertices it moves
    are centered at x = +0.054. Requiring the weights to agree with the name
    keeps a bone that's merely on the midline (LaFemme's inner brows, x = 0)
    from being touched.
    """
    expected = 1.0 if side == 'L' else -1.0
    return head_x * expected < -tolerance and deform_x * expected > tolerance


# Poser's FBX export names each bone after its actor's display name, spaces as underscores
# (`lThigh` -> `Left_Thigh`). Most CR2s don't spell the display name out: it's a
# GetStringRes lookup into Poser's own string table, which the parser skips. These are the
# abbreviations that table expands; every other word is kept (`lCollar` -> `Left_Collar`).
_ACTOR_WORDS = {"Shldr": "Shoulder", "ForeArm": "Forearm"}
# Millennium 3 eye actors spell the side out, which the l/r rule below can't read
# (checked in Aiko3.fbx and Hiro3_AllMorphs_Textured.fbx).
_ACTOR_NAMES = {"leftEye": "Left_Eye", "rightEye": "Right_Eye"}
_ACTOR_RE = re.compile(r'^(?:(l|r)(?=[A-Z]))?([A-Za-z]+?)(\d*)$')


def actor_bone_candidates(actor: str, display_name: str = "") -> list[str]:
    """Bone names a CR2 actor may carry in Poser's FBX, most likely first.

    ``lThigh`` → ``Left_Thigh``, ``rShldr`` → ``Right_Shoulder``, ``lThumb2`` →
    ``Left_Thumb_2``, ``hip`` → ``Hip``. The CR2's own display name (``Left Buttock``)
    and the actor name itself follow as fallbacks.
    """
    out = [_ACTOR_NAMES[actor]] if actor in _ACTOR_NAMES else []
    match = _ACTOR_RE.match(actor)
    if match and not out:
        side, word, digits = match.groups()
        word = _ACTOR_WORDS.get(word, word[:1].upper() + word[1:])
        parts = ({"l": ["Left"], "r": ["Right"]}.get(side, [])) + [word] + ([digits] if digits else [])
        out.append("_".join(parts))
    if display_name:
        out.append(display_name.replace(" ", "_"))
    out.append(actor)
    return list(dict.fromkeys(out))
