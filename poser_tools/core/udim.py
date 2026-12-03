# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender-side helpers for converting a figure's overlapping per-texture UV
layout (e.g. Aiko 3 / V3 UVs) into a UDIM layout.

Model:
  * A *tile group* is every material slot whose base-color image is the same
    file. Aiko's many skin zones (torso, hip, neck...) share the body map, so
    they share one tile. A slot with no base-color map (lashes, brows,
    corneas: transparency only) is grouped by its transparency map instead,
    and a material with no images at all gets a tile of its own, so no
    slot's UVs are left on top of another group's tile.
  * Each group gets one UDIM tile; its faces are shifted by whole units on a
    NEW UV map. The source UV map, vertex count/order and topology are never
    touched, so the mesh stays round-trip safe.
  * Every image channel (base color, bump, alpha...) is copied out as its own
    UDIM set: <prefix>_<channel>.<tile>.<ext>.
  * Materials are NOT merged: lashes/eyes keep their own shader and blend
    settings, they just sample the shared tiled image.
"""

import os
import shutil
from dataclasses import dataclass, field

import bpy
import numpy as np

from . import udim_math as um

PRIMARY_CHANNEL = "base_color"

# Channels tried, in order, for the image a slot is grouped by. Without the
# fallbacks, transparency-only slots kept their 0–1 UVs on top of tile 1001,
# and a Texture Paint stroke on the lashes wrote into the body map there.
_KEY_CHANNEL_ORDER = (PRIMARY_CHANNEL, "alpha", "mask")
REPORT_TEXT = "Poser UDIM Report"

# Extension for an image whose path has none (e.g. packed), from its file format
_EXT_FORMAT = {
    ".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".tif": "TIFF",
    ".tiff": "TIFF", ".bmp": "BMP", ".tga": "TARGA", ".exr": "OPEN_EXR",
}

# Spellings of one format. A UDIM set shares one extension across its tiles,
# so 'skin.jpeg' + 'face.jpg' must count as one format, not a mix.
_EXT_ALIASES = {".jpeg": ".jpg", ".tiff": ".tif"}


# ---------------------------------------------------------------- data model

@dataclass
class ChannelImage:
    image: bpy.types.Image
    # (ShaderNodeTexImage, path): path is the chain of Group nodes, outermost
    # first, the node sits inside; () for a node in the material's own tree.
    nodes: list = field(default_factory=list)


@dataclass
class TileGroup:
    tile: int
    key: str                                     # abs path of the key image
    key_channel: str | None = PRIMARY_CHANNEL    # channel the group is keyed by; None = untextured
    slots: list = field(default_factory=list)
    materials: list = field(default_factory=list)            # bpy.types.Material
    channels: dict = field(default_factory=dict)             # channel -> Image


@dataclass
class UdimPlan:
    groups: list = field(default_factory=list)
    slot_tiles: dict = field(default_factory=dict)           # slot index -> tile
    skipped: list = field(default_factory=list)              # (slot, name, reason)
    material_channels: dict = field(default_factory=dict)    # mat name -> {ch: ChannelImage}
    # (Material, node, path) for each UV Map node, or Attribute node naming a
    # UV map, that feeds a converted image's Vector input
    uv_reads: list = field(default_factory=list)
    ucupaint: list = field(default_factory=list)             # (material name, tree name)
    # Errors that only matter when the operator rewires materials (Export
    # Textures on): shared node groups it would change for other materials
    rewire_errors: list = field(default_factory=list)
    head_material: str | None = None                         # material that put its map first
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def channels(self) -> list[str]:
        out = set()
        for g in self.groups:
            out.update(g.channels)
        return sorted(out)


# ------------------------------------------------------- material inspection
#
# Images are found by walking upstream from the material's active output, so
# only images that actually render count: a material can carry a dead branch
# (a second Material Output, an unconnected node), and one node group can
# serve several materials through different outputs (an eye group with
# Cornea / Eyes / Lacrimal outputs, each material wiring up one). Walks cross
# node-group boundaries both ways, carrying the chain of Group nodes they're
# inside as a *path*, since one group tree can sit in many places.

def _is_shader_node(node) -> bool:
    return any(s.type == 'SHADER' for s in node.outputs)


def _socket(sockets, identifier: str):
    return next((s for s in sockets if s.identifier == identifier), None)


def _group_output(tree):
    outs = [n for n in tree.nodes if n.type == 'GROUP_OUTPUT']
    return next((n for n in outs if n.is_active_output), outs[0] if outs else None)


def is_ucupaint_tree(tree) -> bool:
    """True for the root tree of a Ucupaint layer stack.

    Ucupaint keeps its layers as `yp` properties on that tree and rebuilds the
    nodes inside from them, so its image nodes and UV reads aren't ours to
    rewire. Read through RNA when Ucupaint is enabled; otherwise through the
    system properties, which keep the data while the add-on is off (a plain
    `tree.get('yp')` doesn't see it on trees saved by Blender 5.x).
    """
    yp = getattr(tree, "yp", None)
    if yp is not None:
        return bool(getattr(yp, "is_ypaint_node", False))
    props = tree.bl_system_properties_get()
    yp = props.get("yp") if props is not None else None
    return bool(yp is not None and yp.get("is_ypaint_node"))


def _walk_upstream(sockets, path: tuple = (), max_hops: int | None = None):
    """Yield (node, path) for each node feeding *sockets*, nearest first.

    Follows links into node groups (through the group's active Group Output)
    and back out (Group Input → the Group node's matching input); crossing a
    boundary or a reroute doesn't count as a hop. Group nodes are yielded
    too. Image Texture nodes and Ucupaint trees are yielded but not walked
    past.
    """
    seen = set()
    frontier = [(s, path) for s in sockets]
    hops = 0
    while frontier and (max_hops is None or hops < max_hops):
        nxt = []
        i = 0
        while i < len(frontier):   # boundary crossings append to this same hop
            sock, p = frontier[i]
            i += 1
            for link in sock.links:
                if not link.is_valid or link.is_muted:
                    continue
                node, out = link.from_node, link.from_socket
                key = (tuple(g.as_pointer() for g in p), node.as_pointer(), out.identifier)
                if key in seen:
                    continue
                seen.add(key)
                if node.type == 'GROUP_INPUT':
                    parent_in = _socket(p[-1].inputs, out.identifier) if p else None
                    if parent_in is not None:
                        frontier.append((parent_in, p[:-1]))
                    continue
                if node.type == 'REROUTE':
                    frontier.extend((s, p) for s in node.inputs)
                    continue
                yield node, p
                if node.type == 'TEX_IMAGE':
                    continue
                if node.type == 'GROUP':
                    tree = node.node_tree
                    if tree is None or is_ucupaint_tree(tree):
                        continue
                    gout = _group_output(tree)
                    inner = _socket(gout.inputs, out.identifier) if gout else None
                    if inner is not None:
                        frontier.append((inner, p + (node,)))
                    continue
                nxt.extend((s, p) for s in node.inputs if s.is_linked)
        frontier = nxt
        hops += 1


def classify_image_node(node, path: tuple = (), max_hops: int = 4) -> str:
    """Name the channel an Image Texture feeds by walking its links downstream.

    Stops at the first shader input it reaches ('base_color', 'alpha',
    'roughness', ...), or at Bump / Normal Map / Displacement nodes. Leaves a
    group through its active Group Output into the parent (*path* says which
    Group node that is) and enters groups it feeds; neither counts as a hop.
    Returns 'misc' when nothing recognizable is reached.
    """
    frontier = [(s, path) for s in node.outputs if s.is_linked]
    for _ in range(max_hops):
        nxt = []
        i = 0
        while i < len(frontier):
            sock, p = frontier[i]
            i += 1
            for link in sock.links:
                if not link.is_valid or link.is_muted:
                    continue
                to = link.to_node
                if to.type == 'GROUP_OUTPUT':
                    if p and to.is_active_output:
                        out = _socket(p[-1].outputs, link.to_socket.identifier)
                        if out is not None:
                            frontier.append((out, p[:-1]))
                    continue
                if to.type == 'GROUP':
                    if to.node_tree is not None and not is_ucupaint_tree(to.node_tree):
                        for gin in (n for n in to.node_tree.nodes if n.type == 'GROUP_INPUT'):
                            inner = _socket(gin.outputs, link.to_socket.identifier)
                            if inner is not None:
                                frontier.append((inner, p + (to,)))
                    continue
                if to.type == 'BUMP':
                    return "bump"
                if to.type == 'NORMAL_MAP':
                    return "normal"
                if to.type == 'DISPLACEMENT':
                    return "displacement"
                if to.type == 'MIX_SHADER' and link.to_socket.identifier == "Fac":
                    return "mask"            # Poser-style transparent/BSDF mix
                if _is_shader_node(to):
                    if to.type == 'EMISSION':
                        return "emission"
                    ch = um.sanitize(link.to_socket.name)
                    return PRIMARY_CHANNEL if ch == "color" else ch
                nxt.extend((s, p) for s in to.outputs if s.is_linked)
        if not nxt:
            break
        frontier = nxt
    return "misc"


def _material_outputs(tree) -> list:
    """The active Material Output for each render engine (one node, or one per
    engine when a material keeps separate EEVEE and Cycles outputs)."""
    outs = []
    for target in ('EEVEE', 'CYCLES'):
        node = tree.get_output_node(target)
        if node is not None and node not in outs:
            outs.append(node)
    return outs


def collect_material_images(mat, plan: "UdimPlan") -> dict[str, ChannelImage]:
    """Map channel -> ChannelImage for every Image Texture that reaches *mat*'s
    active output, including ones inside node groups."""
    result: dict[str, ChannelImage] = {}
    # Material.use_nodes is deprecated in 5.x (slated for removal in 6.0)
    if mat is None or mat.node_tree is None:
        return result
    found = []
    for out in _material_outputs(mat.node_tree):
        for node, path in _walk_upstream(out.inputs):
            if node.type == 'GROUP' and node.node_tree and is_ucupaint_tree(node.node_tree):
                if (mat.name, node.node_tree.name) not in plan.ucupaint:
                    plan.ucupaint.append((mat.name, node.node_tree.name))
            elif node.type == 'TEX_IMAGE' and node.image is not None:
                found.append((node, path))

    # Walk order depends on link order; sort by where each node sits so the
    # `_2` channel suffixes below come out the same on every run.
    order = {}

    def position(item):
        node, path = item
        tree = node.id_data
        if tree.as_pointer() not in order:
            order[tree.as_pointer()] = {n.as_pointer(): i for i, n in enumerate(tree.nodes)}
        return (len(path), tuple(g.name for g in path), order[tree.as_pointer()][node.as_pointer()])

    seen = set()
    for node, path in sorted(found, key=position):
        key = (tuple(g.as_pointer() for g in path), node.as_pointer())
        if key in seen:     # reached through two outputs (EEVEE and Cycles)
            continue
        seen.add(key)
        ch = classify_image_node(node, path)
        existing = result.get(ch)
        if existing is None:
            result[ch] = ChannelImage(node.image, [(node, path)])
        elif image_key(existing.image) == image_key(node.image):
            # Same file, possibly a second datablock for it: one channel,
            # and both nodes get rewired to the same tiled image.
            existing.nodes.append((node, path))
        else:
            # Second distinct image on the same channel (e.g. layered via Mix)
            n = 2
            while f"{ch}_{n}" in result:
                n += 1
            result[f"{ch}_{n}"] = ChannelImage(node.image, [(node, path)])
            # Labeled by the group, not the material, so a group shared by a
            # dozen skin materials gives one line, not twelve.
            msg = (f"{node_label(mat, node, path)}: two images feed '{ch}'; "
                   f"'{node.image.name}' exported as '{ch}_{n}'")
            if msg not in plan.warnings:
                plan.warnings.append(msg)
    return result


def image_key(img) -> str:
    if img.filepath:
        return os.path.normcase(os.path.abspath(
            bpy.path.abspath(img.filepath, library=img.library)))
    return f"<packed:{img.name}>"


def image_ext(img) -> str:
    ext = os.path.splitext(img.filepath or img.name)[1].lower()
    if not ext:
        fmt_ext = {v: k for k, v in _EXT_FORMAT.items()}
        ext = fmt_ext.get(img.file_format, "")
    return _EXT_ALIASES.get(ext, ext)


def _mapping_is_identity(node) -> bool:
    for name, identity in (("Location", 0.0), ("Rotation", 0.0), ("Scale", 1.0)):
        sock = node.inputs.get(name)
        if sock is None:
            continue
        if sock.is_linked or any(abs(v - identity) > 1e-6 for v in sock.default_value):
            return False
    return True


def node_label(mat, node, path: tuple) -> str:
    """'<material or group tree> / <node>' for the report."""
    return f"{path[-1].node_tree.name if path else mat.name} / {node.name}"


def inspect_texture_coordinates(mat, chans: dict, plan: "UdimPlan", uv_names) -> None:
    """Find what feeds each converted image's Vector input.

    UV reads (a UV Map node, or an Attribute node naming one of *uv_names*)
    are recorded so the operator can repoint them to the UDIM map: the image
    becomes tiled, and any other map still holds the overlapping 0–1 layout.
    A Mapping node gets a warning: it transforms the tile offset along with
    the UVs, so a scaled or moved texture can land on the wrong tile.
    """
    seen = set()
    for ci in chans.values():
        for tex, tex_path in ci.nodes:
            vec = tex.inputs.get("Vector")
            if vec is None or not vec.is_linked:
                continue
            for up, path in _walk_upstream([vec], tex_path, max_hops=4):
                key = (tuple(g.as_pointer() for g in path), up.as_pointer())
                if key in seen:
                    continue
                seen.add(key)
                if up.type == 'UVMAP':
                    plan.uv_reads.append((mat, up, path))
                elif up.type == 'ATTRIBUTE' and up.attribute_type == 'GEOMETRY':
                    if up.attribute_name in uv_names:
                        plan.uv_reads.append((mat, up, path))
                    else:
                        plan.warnings.append(
                            f"{node_label(mat, up, path)}: Attribute node reads "
                            f"'{up.attribute_name}', which isn't a UV map on this mesh; left as is")
                elif up.type == 'MAPPING' and not _mapping_is_identity(up):
                    plan.warnings.append(
                        f"{node_label(mat, up, path)}: Mapping node transforms the UVs; "
                        f"the UDIM offset is transformed too, so check this material's tile")


# ------------------------------------------------------------------ planning

def key_channel(chans: dict) -> str | None:
    """The channel whose image decides a slot's tile group (see _KEY_CHANNEL_ORDER)."""
    for ch in _KEY_CHANNEL_ORDER:
        if ch in chans:
            return ch
    return min(chans) if chans else None


def _material_channels(mat, plan: "UdimPlan") -> dict:
    chans = plan.material_channels.get(mat.name)
    if chans is None:
        chans = collect_material_images(mat, plan)
        plan.material_channels[mat.name] = chans
    return chans


def _head_key(obj, plan: "UdimPlan") -> str | None:
    """Key image of the first slot whose material reads as the head's skin.

    The head's map goes on the first tile by convention. Slot order alone
    doesn't give that: the importer sorts slots by first face, and on Aiko 3
    the torso comes first.
    """
    for slot in obj.material_slots:
        mat = slot.material
        if mat is None or not um.is_head_material(mat.name):
            continue
        primary = _material_channels(mat, plan).get(PRIMARY_CHANNEL)
        if primary is not None and primary.image.source != 'TILED':
            plan.head_material = mat.name
            return image_key(primary.image)
    return None


def _nested_trees(tree, cache: dict) -> set:
    """Pointers of every node-group tree used inside *tree*, at any depth."""
    ptr = tree.as_pointer()
    if ptr not in cache:
        cache[ptr] = set()   # placed first so a self-referencing group can't recurse forever
        found = set()
        for node in tree.nodes:
            if node.type == 'GROUP' and node.node_tree is not None:
                found.add(node.node_tree.as_pointer())
                found |= _nested_trees(node.node_tree, cache)
        cache[ptr] = found
    return cache[ptr]


def _check_shared_nodes(plan: UdimPlan) -> None:
    """Find group nodes the conversion would rewire for more than this figure.

    A node group is one datablock however many materials use it, so swapping
    an image or repointing a UV read inside it changes every user. That's fine
    when all users are converted together; any other user (another object's
    material, like a tongue sharing the head group) would sample the tiled
    image without having its UVs shifted. Recorded in plan.rewire_errors,
    since nothing inside a group changes unless the operator rewires.

    Also errors when one shared image node classifies to different channels
    in different materials: it can only be pointed at one tiled image.
    """
    converted = {m.name for g in plan.groups for m in g.materials}
    mutated = {}                           # tree pointer -> tree
    channel_of = {}                        # node pointer -> (channel, material name)
    for name in converted:
        for ch, ci in plan.material_channels.get(name, {}).items():
            for node, path in ci.nodes:
                if path:
                    mutated[path[-1].node_tree.as_pointer()] = path[-1].node_tree
                prev = channel_of.setdefault(node.as_pointer(), (ch, name))
                if prev[0] != ch and path:     # only a group node can be in two materials
                    plan.rewire_errors.append(
                        f"image node '{node.name}' in group '{path[-1].node_tree.name}' feeds "
                        f"'{prev[0]}' in '{prev[1]}' but '{ch}' in '{name}'; it can only be "
                        f"rewired to one tiled image (give one material its own copy of the group)")
    for _mat, _node, path in plan.uv_reads:
        if path:
            mutated[path[-1].node_tree.as_pointer()] = path[-1].node_tree
    if not mutated:
        return

    cache: dict = {}
    users = {ptr: [] for ptr in mutated}
    for mat in bpy.data.materials:
        if mat.node_tree is None or mat.name in converted:
            continue
        for ptr in _nested_trees(mat.node_tree, cache) & users.keys():
            users[ptr].append(mat.name)
    for ptr, others in users.items():
        if others:
            plan.rewire_errors.append(
                f"node group '{mutated[ptr].name}' is also used by {', '.join(sorted(others))}, "
                f"which this conversion doesn't shift; rewiring the group would break "
                f"their texturing (make the group single-user in those materials first)")


def build_plan(obj, start_tile: int = um.UDIM_BASE) -> UdimPlan:
    """Group material slots by key image (base color first) and assign tiles:
    the head's map first, then the rest in slot order."""
    plan = UdimPlan()
    by_key: dict[str, TileGroup] = {}
    head_key = _head_key(obj, plan)
    n_other = 0

    for slot_idx, slot in enumerate(obj.material_slots):
        mat = slot.material
        if mat is None:
            plan.skipped.append((slot_idx, "<empty>", "no material"))
            continue
        chans = _material_channels(mat, plan)
        kch = key_channel(chans)
        if kch is not None and chans[kch].image.source == 'TILED':
            plan.skipped.append((slot_idx, mat.name, "already uses a UDIM image"))
            continue

        # A material with no images (Aiko 3's PubicHair) still gets a tile:
        # left at 0–1 it sat on top of the first tile, so a Texture Paint
        # stroke on it wrote into the head map. Keyed by material, since
        # there's no image to share.
        key = image_key(chans[kch].image) if kch else f"<untextured:{mat.name}>"
        group = by_key.get(key)
        if group is None:
            if key == head_key:
                tile = start_tile
            else:
                tile = start_tile + (head_key is not None) + n_other
                n_other += 1
            if tile > um.UDIM_MAX:
                plan.errors.append(f"ran past tile {um.UDIM_MAX}; lower the start tile")
                break
            group = TileGroup(tile=tile, key=key, key_channel=kch)
            by_key[key] = group
            plan.groups.append(group)

        group.slots.append(slot_idx)
        if mat not in group.materials:
            group.materials.append(mat)
        plan.slot_tiles[slot_idx] = group.tile

        for ch, ci in chans.items():
            have = group.channels.get(ch)
            if have is None:
                group.channels[ch] = ci.image
            elif image_key(have) != image_key(ci.image):
                # Compared by file, not datablock: the FBX importer and MAT
                # loading can each create their own datablock for one file.
                plan.errors.append(
                    f"tile {group.tile}: channel '{ch}' is '{have.name}' in one material "
                    f"but '{ci.image.name}' in '{mat.name}'; one tile can hold one image per channel")

    plan.groups.sort(key=lambda g: g.tile)   # head group first even if its slot came later

    uv_names = {l.name for l in obj.data.uv_layers}
    for group in plan.groups:
        for mat in group.materials:
            inspect_texture_coordinates(mat, plan.material_channels[mat.name], plan, uv_names)

    _check_shared_nodes(plan)

    # Materials also used by other objects would be rewired for them too,
    # but their UVs would not be shifted.
    for group in plan.groups:
        for mat in group.materials:
            others = [o.name for o in bpy.data.objects
                      if o is not obj and o.type == 'MESH'
                      and any(s.material == mat for s in o.material_slots)]
            if others:
                plan.warnings.append(
                    f"'{mat.name}' is also used by {', '.join(others)}; rewiring it "
                    f"will break their texturing (duplicate the material first)")

    empty = sum(1 for _, _, why in plan.skipped if why == "no material")
    if empty and any(g.tile == um.UDIM_BASE for g in plan.groups):
        plan.warnings.append(
            f"{empty} slot(s) with no material keep their 0–1 UVs and overlap tile {um.UDIM_BASE}")
    return plan


# Targets for the operator's Texture Format option: (extension, Image.file_format).
TEXTURE_FORMATS = {
    "PNG": (".png", "PNG"),
    "JPEG": (".jpg", "JPEG"),
    "TIFF": (".tif", "TIFF"),
}
# Only used when a non-JPEG source is re-encoded as JPEG; a JPEG source with a
# JPEG target is copied as is, since every JPEG save loses detail again.
_JPEG_QUALITY = 95


def channel_extensions(plan: UdimPlan, target: str) -> dict[str, str]:
    """{channel: ext} for the export. 'SOURCE' keeps each file's own format.

    With a target format, mixed source formats are fine: they're converted.
    Lossy or unverified conversions are added to plan.warnings.
    """
    if target == "SOURCE":
        return check_channel_extensions(plan)
    ext = TEXTURE_FORMATS[target][0]
    for g in plan.groups:
        for ch, img in g.channels.items():
            if image_ext(img) == ext:
                continue
            if target == "JPEG":
                plan.warnings.append(f"tile {g.tile} '{ch}': '{img.name}' re-encoded as JPEG "
                                     f"(lossy; any alpha channel is dropped)")
            if img.is_float:
                # 8-bit-to-8-bit conversion is checked pixel-identical; a float
                # (EXR, 16-bit) source going to an 8-bit file hasn't been.
                plan.warnings.append(f"tile {g.tile} '{ch}': '{img.name}' is a high-bit-depth "
                                     f"image; check the converted tile")
    return {ch: ext for ch in plan.channels}


def check_channel_extensions(plan: UdimPlan) -> dict[str, str]:
    """One file extension per channel (Blender's tiled images need that).

    Returns {channel: ext}; mismatched channels are added to plan.errors.
    """
    out = {}
    for ch in plan.channels:
        exts = {image_ext(g.channels[ch]) for g in plan.groups if ch in g.channels}
        exts.discard("")
        if len(exts) == 1:
            out[ch] = exts.pop()
        elif not exts:
            plan.errors.append(f"channel '{ch}': can't determine a file extension")
        else:
            plan.errors.append(
                f"channel '{ch}' mixes formats {sorted(exts)}; pick a Texture Format (e.g. PNG) "
                f"to convert them")
    return out


# ------------------------------------------------------------------- UV data

def read_mesh_arrays(me, uv_name: str):
    """Return (uv (n,2) float32, loop_slots (n,) int32) for *uv_name*."""
    n = len(me.loops)
    uv = np.empty(n * 2, dtype=np.float32)
    me.attributes[uv_name].data.foreach_get("vector", uv)

    npoly = len(me.polygons)
    mat_idx = np.empty(npoly, dtype=np.int32)
    loop_start = np.empty(npoly, dtype=np.int32)
    loop_total = np.empty(npoly, dtype=np.int32)
    me.polygons.foreach_get("material_index", mat_idx)
    me.polygons.foreach_get("loop_start", loop_start)
    me.polygons.foreach_get("loop_total", loop_total)
    return uv.reshape(-1, 2), um.per_loop_slots(mat_idx, loop_start, loop_total)


def write_udim_uv_map(me, uv_name: str, uv: np.ndarray, overwrite: bool) -> None:
    """Create (or overwrite) *uv_name* and fill it with *uv*.

    NOTE: adding a UV layer reallocates corner data, so any UVLoopLayer /
    attribute reference taken before uv_layers.new() is invalid afterwards.
    Always re-fetch by name.
    """
    if uv_name not in me.uv_layers:
        if me.uv_layers.new(name=uv_name, do_init=False) is None:
            raise RuntimeError("mesh already has the maximum number of UV maps")
    elif not overwrite:
        raise RuntimeError(f"UV map '{uv_name}' already exists")
    me.attributes[uv_name].data.foreach_set(
        "vector", np.ascontiguousarray(uv, dtype=np.float32).ravel())
    me.update()


# ------------------------------------------------------------------ textures

def _copy_image_file(img, dst: str) -> None:
    if img.packed_file is not None:
        with open(dst, "wb") as fh:
            fh.write(img.packed_file.data)
        return
    src = bpy.path.abspath(img.filepath, library=img.library)
    if not os.path.isfile(src):
        raise FileNotFoundError(f"'{img.name}': source file not found at {src}")
    shutil.copy2(src, dst)


def _save_as(img, dst: str, file_format: str) -> None:
    old = img.file_format
    img.file_format = file_format
    try:
        img.save(filepath=dst, quality=_JPEG_QUALITY, save_copy=True)
    finally:
        img.file_format = old


def _convert_image_file(img, dst: str, file_format: str) -> None:
    """Write *img* to *dst* re-encoded as *file_format*, leaving *img* as it was.

    save_copy writes the pixel buffer without repointing the image. From an
    8-bit JPEG or PNG, PNG and TIFF come out pixel-identical (checked on 5.2.5
    and 5.3). A packed image ignores file_format and writes its packed bytes,
    so it's staged through a temporary file and loaded fresh.
    """
    if img.packed_file is None:
        src = bpy.path.abspath(img.filepath, library=img.library)
        if not os.path.isfile(src):
            raise FileNotFoundError(f"'{img.name}': source file not found at {src}")
        _save_as(img, dst, file_format)
        return
    staged = f"{dst}.staged{image_ext(img)}"
    with open(staged, "wb") as fh:
        fh.write(img.packed_file.data)
    tmp = bpy.data.images.load(staged, check_existing=False)
    try:
        _save_as(tmp, dst, file_format)
    finally:
        bpy.data.images.remove(tmp)
        os.remove(staged)


def export_textures(plan: UdimPlan, channel_ext: dict[str, str], out_dir: str,
                    prefix: str, lines: list, target: str = "SOURCE") -> dict[str, str]:
    """Copy every channel's images out as UDIM tiles, converting them when
    *target* names one of TEXTURE_FORMATS and the source is in another format.

    A channel only gets the tiles whose materials have a map for it (an alpha
    set may be just the lashes tile); materials aren't merged, so no material
    samples a tile its own maps don't cover.

    Returns {channel: '<abs dir>/<prefix>_<channel>.<UDIM><ext>'}.
    """
    os.makedirs(out_dir, exist_ok=True)
    udim_paths = {}
    for ch, ext in channel_ext.items():
        for g in plan.groups:
            dst = os.path.join(out_dir, um.udim_filename(prefix, ch, g.tile, ext))
            note = "  (overwrote)" if os.path.exists(dst) else ""
            img = g.channels.get(ch)
            if img is None:
                continue
            if target == "SOURCE" or image_ext(img) == ext:
                _copy_image_file(img, dst)
            else:
                _convert_image_file(img, dst, TEXTURE_FORMATS[target][1])
                note = f"  (converted from {image_ext(img) or img.file_format}){note}"
            lines.append(f"  {os.path.basename(dst)}  <-  {img.name}{note}")
        udim_paths[ch] = os.path.join(out_dir, um.udim_filename(prefix, ch, "<UDIM>", ext))
    return udim_paths


def load_tiled_image(udim_path: str, tiles: list[int], name: str, colorspace: str,
                     warnings: list):
    """Load an exported UDIM set as one tiled Image datablock.

    Raises RuntimeError if Blender can't read the first tile.
    """
    # Loading the '<UDIM>' path directly gives a plain FILE image; loading a
    # real tile and switching to TILED makes Blender scan the folder for the
    # rest (checked on 5.2.5 and 5.3, including sets that don't start at 1001).
    first = udim_path.replace("<UDIM>", str(tiles[0]))
    img = bpy.data.images.load(first, check_existing=False)
    img.name = name
    img.source = 'TILED'
    img.filepath = bpy.path.relpath(udim_path) if bpy.data.filepath else udim_path
    # Register every tile explicitly instead of relying on on-disk detection
    for t in tiles:
        if img.tiles.get(t) is None:
            img.tiles.new(tile_number=t)
    img.reload()
    # The folder scan also picks up tiles left by an earlier conversion with
    # a different layout. reload() rescans the folder (5.2.5 and 5.3), so
    # this has to run after it, and a later Reload in the Image Editor will
    # bring the tile back; the file itself is the user's to delete.
    for t in [t for t in img.tiles if t.number not in tiles]:
        warnings.append(f"'{name}': tile {t.number} on disk isn't part of this conversion; "
                        f"removed from the image, but delete the file or it returns on Reload")
        img.tiles.remove(t)
    try:
        img.colorspace_settings.name = colorspace
    except TypeError:
        # Colorspace missing from this OCIO config (e.g. a custom one).
        warnings.append(f"'{name}': colorspace '{colorspace}' not available here; "
                        f"left at '{img.colorspace_settings.name}'. Check it before painting.")
    return img


def tiled_tiles_for_channel(plan: UdimPlan, channel: str) -> list[int]:
    return [g.tile for g in plan.groups if channel in g.channels]


def check_channel_colorspaces(plan: UdimPlan) -> None:
    """Warn when one channel's tiles come from images in different colorspaces.

    A tiled image has one colorspace for every tile (channel_colorspace takes
    the first). Layered shaders make this likely: the `_2`, `_3` sets collect
    whatever second image each tile has, say body shadows (sRGB) on one tile
    and a lip mask (Non-Color) on another.
    """
    for ch in plan.channels:
        spaces = {}
        for g in plan.groups:
            img = g.channels.get(ch)
            if img is not None:
                spaces.setdefault(img.colorspace_settings.name, []).append(img.name)
        if len(spaces) > 1:
            plan.warnings.append(
                f"channel '{ch}' mixes colorspaces "
                + "; ".join(f"{cs}: {', '.join(names)}" for cs, names in sorted(spaces.items()))
                + f"; the tiled image uses '{channel_colorspace(plan, ch)}' for all its tiles")


def channel_colorspace(plan: UdimPlan, channel: str) -> str:
    for g in plan.groups:
        img = g.channels.get(channel)
        if img is not None:
            return img.colorspace_settings.name
    return "Non-Color"


def rewire_materials(plan: UdimPlan, tiled: dict[str, bpy.types.Image]) -> int:
    """Point every converted Image Texture node at its channel's tiled image.

    Returns the number of distinct nodes changed; a node inside a group that
    several materials share is counted once.
    """
    done_mats = set()
    done_nodes = set()
    for g in plan.groups:
        for mat in g.materials:
            if mat.name in done_mats:
                continue
            done_mats.add(mat.name)
            for ch, ci in plan.material_channels.get(mat.name, {}).items():
                img = tiled.get(ch)
                if img is None:
                    continue
                for node, _path in ci.nodes:
                    node.image = img
                    done_nodes.add(node.as_pointer())
    return len(done_nodes)
