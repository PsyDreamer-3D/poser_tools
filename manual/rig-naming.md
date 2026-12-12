---
title: Rig naming
nav_order: 6
---

# Rig naming

Blender marks left and right with a `.L` / `.R` suffix. Mirrored posing, symmetric weight painting,
Rigify and CloudRig all depend on it. Poser puts the side at the front instead. The **Rig Naming**
panel converts the names, and can add a prefix to every one.

![The Rig Naming panel with its Bones and Vertex Groups sub-panels; an armature is selected, so the Vertex Groups buttons are greyed out with the hint Select a mesh](assets/rig-naming-panel.png)

## Add .L/.R Suffixes

- **Bones**: select the armature and click **Add .L/.R Suffixes**.
- **Vertex Groups**: select a mesh and click **Add .L/.R Suffixes**.

| Poser name | Becomes |
|---|---|
| `Left_Shoulder` | `Shoulder.L` |
| `Right_Lower_Cheek` | `Lower_Cheek.R` |
| `Left_Eye` | `Eye.L` |
| `lShldr` | `Shldr.L` |
| `leftEye` | `Eye.L` |
| `luLip` (LaFemme) | `UpperLip.L` |
| `rdCheek` (LaFemme) | `LowerCheek.R` |
| `LEye`, `LeftHand` | `Eye.L`, `Hand.L` |
| `Hip`, `Upper_Lip` | unchanged (not sided) |

The first three are the names Poser's FBX export uses. The next four are Poser's internal names,
which some files carry instead. The last sided row is how some third-party figures (AnimeDoll,
NearMe) name their parts.

Bones and vertex groups are renamed by exactly the same rules, so a vertex group always matches its
bone. Renaming the bones also renames the matching vertex groups on every mesh the armature deforms,
so for the figure you usually only need the **Bones** button. Use **Vertex Groups** for a mesh the
armature doesn't deform yet.

Names that already end in `.L` / `.R` are left alone, so clicking twice does no harm.

## Add Prefix

Type a prefix in the field (default `DEF-`, the prefix Rigify uses for deform bones) and click **Add
Prefix**. It's added to every bone (or vertex group), except:

- names that already start with it, so a second click doesn't double it;
- root bones and groups, which don't deform.

**Add Prefix** only adds the prefix. Convert the sides first with **Add .L/.R Suffixes** if you want
both.

All four buttons can be undone with <kbd>Ctrl</kbd>+<kbd>Z</kbd>, and the status bar says how many
names changed.
