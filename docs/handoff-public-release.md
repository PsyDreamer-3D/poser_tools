# Handoff: 1.1.0 public release

Status: **released 2026-12-01.** All phases done (2b added on the way). PR #39 merged; `v1.1.0` tagged
and published; the PsyDreamer-3D extensions hub serves 1.1.0 (minimum Blender 5.2); the manual is live
at https://psydreamer-3d.github.io/poser_tools/ and is the repo's homepage. Decisions at the end.

## Why

The add-on is ready to drop the "still in active development — use at your own risk" line from the
README, but the code that's ready isn't what users can install. The latest GitHub release (and so the
PsyDreamer-3D extensions hub) is **v1.0.1 from 2026-05-26**. Everything since — auto-detected legacy
Daz3D naming, consolidation on import, JCM removal, the 5.2 minimum, UDIM conversion — is on `main`
but untagged. The `[1.0.2] - 2026-11-20` CHANGELOG section has a date but no tag. Meanwhile the README
on `main` already describes features the hub doesn't serve.

So "going public" here means one release that ships all of that together with: an N-panel that
makes sense to someone who didn't build it, a File → Import entry, a correct manifest, and a user
manual on GitHub Pages. Removing the disclaimer belongs in that release, not before it.

## Scope

In: release plumbing, N-panel restructure, File → Import entry, one import robustness fix, the user
manual and its Pages site, README trim, the release itself.

Out, with reasons:

- **Merging `feature/poser-library`.** About 5× main's code (121 commits, ~15k lines) and newer
  (2026-09 to 2026-11), with a "Still unverified" list in `docs/handoff-morph-injection.md`. Keeping the
  first public release to the importer core keeps the support surface to what's been tested longest.
  Recommendation (owner to decide): clear that list, merge, release as 1.2.0 with the library features
  marked experimental in the manual.
- **Folding `mesh_toolkit` in.** None of its tools are Poser-specific (JSON separation, color attribute
  I/O, material prefix swap, shape-key export, vertex-group transfer), it already ships through its own
  release index, and it would undo the tab cleanup below. Recommendation (owner to decide): keep it
  separate; move a single tool only if it turns out to be used on nothing but Poser figures.
- **Rig conversion (issue #2).** A feature, not release prep.
- **extensions.blender.org listing.** Possible later; the `[permissions]` block added in Phase 1 is one
  of its requirements anyway.

## Phases

One branch off `main` (e.g. `release/1.1.0`), one commit per phase, one PR. None of this is big enough
for a long-lived feature branch. Each phase leaves the add-on working.

### Phase 1 — Release plumbing

- **`.github/workflows/release.yml`: `BLENDER_VERSION` `5.1.1` → `5.2.5`.** The manifest's minimum is
  5.2.0, so packaging with 5.1.1 builds with a Blender the add-on doesn't support. 5.2.5 is the latest
  5.2 LTS build on download.blender.org (checked 2026-12-01) and the version UDIM conversion was verified
  on. 5.3 is out, but packaging on the minimum's own line is the conservative choice.
- **`blender_manifest.toml`:**
  - `website = "https://psydreamer-3d.github.io/poser_tools/"`. The org is `PsyDreamer-3D`, so Pages
    lowercases it to `psydreamer-3d`; this is a project site, so the repo name is the path. It 404s
    until Phase 5 deploys, which is fine since both land before the tag.
  - `[permissions]` with `files = "Import FBX and textures, export UDIM texture tiles"`. The add-on reads
    FBX files and textures and writes UDIM tiles to disk; Blender shows this reason at install. Blender's
    validator (`blender_ext.py`, `pkg_manifest_validate_terse_description_or_error`) wants at most 64
    characters with no trailing punctuation; this is 50.
- **CHANGELOG:** fold the untagged `[1.0.2]` section and `[Unreleased]` into one `[1.1.0]` section,
  dated at tagging. No user ever installed a 1.0.2, so a separate heading would only describe a version
  that doesn't exist.

### Phase 2 — N-panel restructure

Today: a tab named **Poser FBX Importer** with seven top-level panels, mostly one button each, named
for the importer although most of them are post-import tools. `feature/poser-library` adds three more
panels (Materials, Morph Injection, Poser Library Shelf), so it only gets worse.

New layout (tab name `_TAB` in `core/utils.py`):

```
Poser
├─ Import            [Import Poser FBX]
├─ Shape Key Consolidation  Legacy Daz3D ▾  [Consolidate Shape Keys]       (closed by default)
├─ Rig Naming
│   ├─ Bones          [Add .L/.R Suffixes]   Prefix [DEF-] [Add Prefix]
│   └─ Vertex Groups  [Add .L/.R Suffixes]   Prefix [DEF-] [Add Prefix]
└─ Textures          [Convert UVs to UDIM]
```

- **Tab name `Poser`.** Sidebar tabs are vertical text, so shorter reads better, and the add-on is
  already listed as Poser Tools.
- **Shape Key Consolidation is closed by default.** Consolidation runs on import; the panel is for re-runs and meshes
  imported another way. The three-line `textwrap` block goes: the dropdown's tooltip already says the
  same thing, and a label saying it re-runs the import step is enough.
- **Four rename/prefix panels become one `Rig Naming` panel** with `Bones` and `Vertex Groups`
  sub-panels (`bl_parent_id`), each prefix field on one row with its button. New file `ui/rigNaming.py`
  replaces `ui/renameArmatureBones.py`, `ui/prefixArmatureBones.py`, `ui/renameWeightGroups.py`,
  `ui/prefixWeightGroups.py`. The do-nothing mixin base classes in the old files (`RenameArmatureBones`,
  `RenameWeightGroups`, `FixPoserShapekeys`) go with them.
- **Panels always visible; buttons grey out through the existing `poll()`s**, with a one-line hint
  ("Select an armature" / "Select a mesh") when the active object is the wrong type. Hiding a whole
  panel on the wrong selection reads as "the tool disappeared".
- **Blender's terms in UI text:** "Shape Keys", not "Shapekeys"; "Vertex Groups", not "Weight Groups";
  title case on every label (`Rename weight groups` is lowercase today). Button text is overridden in
  the panel (`layout.operator(..., text="Add .L/.R Suffixes")`), while each operator's `bl_label` stays
  unique and descriptive ("Add .L/.R Suffixes to Bones"), since tooltips and the Info log show it
  without the sub-panel header around it.
- **Panel idnames standardize on `VIEW3D_PT_poser_*`** (today a mix of `VIEW_3D_PT_…` and
  `VIEW3D_PT_…`). The only side effect is that users' panel collapse state resets once.
- **Kept as-is:** operator `bl_idname`s (`poser.*`, so keymaps and scripts don't break), the
  `poser_shapekeys_addon` scene property group and its RNA property names (renaming them would drop
  values saved in existing .blend files for no user-visible gain).
- **`feature/poser-library`'s panels aren't touched here.** When `main` is next merged into that branch,
  Morph Injection becomes a sub-panel of Shape Key Consolidation, Materials a sub-panel of Textures, and Poser
  Library Shelf stays its own panel, closed by default. Expect a conflict in `ui/__init__.py` at that
  merge.

### Phase 2b — Rig Naming fixes (added 2026-12-01)

Found while doing Phase 2, by running the rename code over the real bone names of the test figures.
Before, the four rename/prefix buttons:

- ignored the prefix field and always added `DEF-`;
- renamed bones and vertex groups differently: `lShldr` → `Shldr.L` for bones but `lShldr.L` for
  vertex groups, because the vertex-group code stripped the `l` with a literal-string `replace('^l')`;
- mangled `leftEye` / `rightEye` into `eftEye.L` / `ightEye.R` (the bone code only checked for a
  leading `l`/`r`);
- had Add Prefix on bones also rename sides, stacking `DEF-DEF-` on a second click;
- had no undo step.

Fix: one converter in `core/naming.py` used by both buttons, with `tests/test_naming.py` over the
Aiko 3 / Hiro 3 / LaFemme FBX names and the CR2 internal names. Owner's naming calls: `leftEye` →
`Eye.L`; LaFemme's internal `luLip` → `UpperLip.L` and `ldCheek` → `LowerCheek.L` (`d` = lower,
confirmed by the CR2's `name Left Lower Lip` for `ldLip`). Every test FBX turned out to use display
names (`Left_Upper_Lip` → `Upper_Lip.L`), so the internal-name path only matters for exports that
carry CR2 names.

Also from the owner: LaFemme's facial bones sit on the wrong side. Measured on import, exactly four
do: `Left/Right_Lower_Cheek` and `Left/Right_Lower_Lip`, heads 3 mm across the midline from the
vertices they deform. The importer now mirrors such bones (`mirror_wrong_side_bones()`, see
CLAUDE.md). The inner brows sit exactly on the midline and aren't moved. Most of LaFemme's face bones
have their heads near the center line, as the figure was rigged; only the side is corrected, not
moved to the middle of their weights, since that would change where each one pivots.

Verified headless on all three FBX files: import, then each button in turn; no vertex group left
without a matching bone at any step; second Add Prefix changes nothing.

### Phase 3 — File → Import entry

`TOPBAR_MT_file_import.append()` in `ui/__init__.py` (removed in `unregister()`), label
`Poser FBX (.fbx)`, calling `poser.import_poser_fbx`. That's where people look for importers; the
N-panel button stays as the in-workflow entry.

Ruled out: a `FileHandler` for drag-and-drop. Blender's own FBX importer registers `IO_FH_fbx`, and
with two handlers for one extension Blender asks which to use on every drop
(`source/blender/editors/io/io_drop_import_file.cc` builds a popup when there's more than one). That
would put a menu in front of every FBX drop, Poser or not, for every user.

### Phase 4 — Import robustness

`operators/importPoserFBX.py` enters Edit Mode for the armature corrections, and its `finally` only
ends the progress bar. An exception in that stretch leaves the user in Edit Mode on a half-corrected
armature. Wrap the Edit Mode section so `mode_set(mode='OBJECT')` always runs, and let the exception
propagate (no swallowing; Blender reports it). Verified by forcing `recalculate_bone_rolls()` to raise during a
headless Aiko 3 import: Edit Mode before the change, Object Mode after, the error raised both times.

Not in this phase: `armature.name = "Armature"` gives a second figure in the scene `Armature.001`. It
stays `Armature` for 1.1.0. The planned Rigify / CloudRig conversion (issue #2) will rename it to
`META-{FigureName}` (`suggest_primary_root()` already finds the figure name), since the imported
armature becomes the meta-rig there; renaming it now would change it twice.

### Phase 5 — User manual on GitHub Pages

URL: **https://psydreamer-3d.github.io/poser_tools/** (project site). Pages is enabled with
"GitHub Actions" as the source (owner, 2026-12-01).

- **Source in `manual/` at the repo root**, not `docs/`. `docs/` stays developer-facing (handoff docs);
  moving those would churn paths referenced from CLAUDE.md on both `main` and `feature/poser-library`,
  and publishing `docs/` as-is would put the handoff docs on the public site. `manual/` sits outside
  `poser_tools/`, so it never ends up in the extension zip.
- **Built with Jekyll and the Just the Docs theme** (sidebar nav and search, which a multi-page manual
  needs), via `.github/workflows/docs.yml`, `actions/upload-pages-artifact` and `actions/deploy-pages`
  as in the extensions repo. Pull requests touching `manual/**` build only; pushes to `main` build and
  deploy.
  - **As built, not `actions/jekyll-build-pages`** (changed 2026-12-01). That action runs GitHub's
    `github-pages` gem, which pins Jekyll 3. Just the Docs 0.12.0's own template uses a `Gemfile`
    (Jekyll 4.4.1, `just-the-docs` 0.12.0) with `ruby/setup-ruby` and `bundle exec jekyll build`, and
    the workflow follows that template, so the theme runs on the Jekyll it's documented for and a
    local build is the same as CI. `Gemfile.lock` is committed, locked with Bundler 2.5 as the
    template is.
  - **Built and checked locally** (2026-12-01, after the owner installed `ruby-dev`): all 7 pages
    build; a script found no broken internal link or anchor among 95; search and navigation checked
    in a browser. The local build caught pages rendering without the theme (no `layout`), fixed with
    a site-wide `defaults:` in `_config.yml`.
  - Why not Material for MkDocs: it went into maintenance mode in November 2025, with critical fixes
    promised only through 2026-11-05 (a later date appears on one package mirror, unconfirmed).
  - Why not Zensical (its MIT-licensed successor, reads `mkdocs.yml`): about a year old. Worth
    revisiting; the Markdown pages carry over unchanged either way.
  - Why not a GitHub wiki: a separate repo that PRs can't update, so it drifts from the code.
  - Check Just the Docs' current release and that `jekyll-build-pages` supports it before writing
    `_config.yml`.
- **Pages:**
  1. Home: what it does, requirements, install (extensions hub URL), link to the changelog.
  2. Quick start: import → check → rename, five steps.
  3. Import: the dialog options, what the importer fixes, conforming figures.
  4. Shape Keys: what consolidation does and doesn't do (it's a heuristic, from FBX data alone), Legacy
     Daz3D detection, JCM removal, the **Poser Shapekey Report**.
  5. Rig Naming: bones and vertex groups, prefixes, why `.L`/`.R` matters (mirroring, Rigify, CloudRig).
  6. Textures: UDIM conversion, dry run, texture formats, refused layouts, editing tiles afterwards.
  7. Troubleshooting: the report text blocks, tested figures, how to file an issue with what's useful
     (figure, Poser version, the report text).
- **Screenshots** in `manual/assets/`, captured by the owner in Blender after Phase 2 lands (they show
  the new tab). `docs/screenshot-01.png` shows the old one. Each slot is an HTML comment in the page,
  so the site reads fine before they exist:

  | File | Page | Shows |
  |---|---|---|
  | `sidebar-overview.png` | Home | Imported figure, Poser tab open, all four panels |
  | `import-dialog.png` | Import | File browser with the import options panel |
  | `shape-keys-panel.png` | Shape keys | Sidebar → Poser tab → the add-on's Shape Key Consolidation panel expanded (Legacy Daz3D dropdown, Consolidate Shape Keys button), figure mesh selected; not Properties → Object Data → Shape Keys |
  | `rig-naming-panel.png` | Rig naming | Rig Naming with both sub-panels, armature selected |
  | `udim-uv-editor.png` | Textures | UV Editor on the UDIM map, head on 1001 |
  | `udim-dialog.png` | Textures | Convert UVs to UDIM options dialog |
  | `udim-paint-across-seam.png` | Textures | A paint stroke crossing the face/neck seam |

  Replace each comment with `![alt text](assets/<file>)`.

  Done 2026-12-01 by a scripted Blender run (factory settings, default theme, UI at 2× and saved at
  half size, `Aiko3_Textured.fbx`): `shape-keys-panel.png`, `rig-naming-panel.png`,
  `udim-uv-editor.png`. `sidebar-overview.png` the same way from the owner's
  `Test_Poser_Assets/Aiko3_Textured.blend` (Aiko 3 in a skin suit, textures packed), in Material
  Preview, cropped to a 16:10 slice ending at the sidebar. The UV shot shows the layout on the tile grid with no textures loaded,
  because the Daz texture maps carry a copyright notice. `quick-start-before-after.png` was dropped
  (owner, 2026-12-01): Blender's own importer, at default settings, brings Aiko 3 in lying down at 1/100
  scale, so a fair comparison would need per-figure tuning of that importer. `import-dialog.png`,
  `udim-dialog.png` and `udim-paint-across-seam.png` are the owner's (dialogs a script can't hold
  open for the capture). `udim-paint-across-seam.png` is the owner's viewport capture at half size.
  A second capture of the same stroke in the Image Editor was left out of the repo: it shows the
  Daz texture maps, which carry a notice forbidding redistribution in any form.
  `import-dialog.png` and `udim-dialog.png` are the owner's captures in the default theme, at half
  size. All seven slots are filled (2026-12-01). The first import-dialog capture showed the
  options panel truncating labels, fixed in the same PR.
- **README trimmed** to: what it does, install, a short quick start, link to the manual, tested
  figures, link to issues. The disclaimer is replaced by a tested-figures line: Aiko 3, Hiro 3 and
  LaFemme, the LaFemme line including the AnimeGirl and AnimeBoy morphs, plus an ask to report figures
  that don't work. Kira isn't listed separately: it's a Hiro 3 morph.
- **Repo homepage** set to the Pages URL (`gh repo edit --homepage`, with the owner's OK).
- **CLAUDE.md** updated in the same commit: new tab and panel names in the Testing steps, `manual/` and
  the docs workflow in Layout.

### Phase 6 — Release

1. Manual smoke test from CLAUDE.md on Blender 5.2.5 and 5.3, plus: the new tab and sub-panels, grey-out
   hints, File → Import → Poser FBX. Cover every figure the README lists as tested; `Test_Poser_Assets/`
   has no Hiro 3 export yet.
2. `.venv/bin/python -m pytest tests/`.
3. Merge the PR; check the Pages deploy and every manual link.
4. Tag `v1.1.0`. The release workflow builds the zip and index and dispatches the extensions hub.
5. Check the hub's `index.json` lists 1.1.0, and that Blender with the hub added offers the update.

## Decisions (owner, 2026-12-01)

1. **CHANGELOG:** `[1.0.2]` folds into `[1.1.0]`.
2. **Tab name:** `Poser`.
3. **Tested figures:** Aiko 3, Hiro 3, LaFemme (with the AnimeGirl and AnimeBoy morphs). Kira is a
   Hiro 3 morph, not a figure of its own.
4. **Armature name:** stays `Armature`; becomes `META-{FigureName}` with the Rigify / CloudRig
   conversion (issue #2).
5. **Docs tooling:** Jekyll + Just the Docs.
6. **PR shape:** one PR, one commit per phase.
7. **LaFemme face bones (Phase 2b):** mirror the four wrong-side bones back across the midline; don't
   move face bones out to the center of their weights.
8. **Panel name:** the consolidation panel is **Shape Key Consolidation**, not **Shape Keys** (renamed 2026-12-01).
   "Shape Keys" already names Blender's Properties → Object Data panel and the `shape_keys_ntab`
   add-on's sidebar tab and panel; three panels with one name made the manual ambiguous.
