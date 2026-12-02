---
name: kuron-design-figcraft
description: Token-driven UI design in FigCraft (.figcraft) with a MANDATORY project DESIGN.md as single source of truth, style directions, primitive→semantic→component token hierarchy, live terminal editing, and defect-driven visual verification before any design claim.
metadata:
  author: Kuron Studio Team
  license: MIT
  version: "3.3.0"
---

# kuron-design-figcraft — DESIGN.md-Driven Design + FigCraft Visual Verification

Design, modify, and verify UI screens in `.figcraft` format. Activate only
for FigCraft UI work (create, edit, review, export `.figcraft`); unrelated
frontend implementation stays outside this skill.

- **Yin (contract):** the rules here and in `references/`.
- **Yang (execution):** builders, linter, live terminal, exporter in `scripts/`.

Rules without scripts are never executed; scripts without rules produce
*slop*. Lock one version in `VERSION`, this frontmatter, and
`HARNESS_VERSION`.

> **Mandatory motto:** targeted, accurate work that directly solves the
> requirement and its root cause. Maintainer notes live in `CONTRIBUTING.md`.

Works with Claude Code and Codex; other harnesses follow the same
skills-folder layout but are untested. No credentials, private paths, or
third-party packages. Language tone, colour, and style direction are decided
by the consuming project, not by this skill.

All commands below run from the **consuming project** with
`SKILL` set to the installed skill path. `scripts/agent_terminal.py` takes
`--port` **before** the subcommand.

---

## 1. From Brief to Screens (before building anything)

The CLI builds deterministic presets; the agent does the product thinking.
Never generate first and rationalise later.

1. **Read `DESIGN.md`.** Missing contract: create it with
   `python3 "$SKILL/scripts/init_design.py"` — never overwrite an existing
   one, never borrow the skill's preset as a project decision.
2. **Extract four things** from the brief: audience, main task, desired
   outcome, artifact. Ask only a genuinely blocking question, then proceed.
3. **Specify before building:** screen hierarchy, domain copy,
   representative data, and required states. Sample copy is scaffolding:
   replace every label, project, and number with the project's own vocabulary
   and data. Write the brief result into `DESIGN.md` before the canvas.
4. **Pick the matching route** — a preset is a starting shape, not a domain:

   | Preset | Use for |
   |---|---|
   | `three-pages` | complete new design systems (`00_Foundations`, `01_Components`, `02_Screens` on dedicated pages) |
   | `three-board` | same system, adjacent on one page (legacy layout) |
   | `dashboard`, `ledger`, `drawer` | screens of that kind, then tailored to the brief |
   | `workbench` | translation-workbench-style operations consoles **only** — never for unrelated domains |
   | live builders / `--generate` | anything the presets do not cover, or scoped edits |

   Scoped edits preserve page structure: `Duplicate → Refine` the target
   node on its page, never rebuild the screen.
5. **Copy language:** generated copy stays English by default and honours an
   explicitly requested project `locale`. Rule S-15 checks label structure
   (generic names fail), never the language chosen.

---

## 2. DESIGN.md — Mandatory and Supreme (gate number one)

1. **Single source of truth** for colour, typography, spacing, radius,
   motion, style direction, `locale`/`copy_tone`, `a11y`, `states`. Full
   template and machine spec: `references/DESIGN.md`.
2. **Machine-parseable:** one JSON block between
   `<!-- design-contract:v1:start -->` / `<!-- design-contract:v1:end -->`,
   `$schema` = `kuron-design-figcraft/design-contract/v1`.
3. **Resolution:** searched upward from the project root; override with
   `FIGCRAFT_DESIGN_MANIFEST`. Validation covers keys, `$...` references,
   both theme pairs, and contrast.
4. **Failure = actionable error**, never a silent fallback. Silence means
   `DESIGN.md` wins; user overrides apply only where stated and are reported.
5. **Cleanliness:** no private path, secret, CDN URL, or engine ID.

---

## 3. Tokens and Style Directions

- Hierarchy `primitive → semantic → component → theme/state`
  (`references/token-architecture.md`). Components use roles, never raw
  values; one role = one token; tints derive via `color-mix`; at most three
  elevation levels.
- Four directions (`references/style-directions.md`): `dense_operational`
  (dense work), `bento_modular` (dashboards), `editorial` (reading),
  `clean_utility` (narrow tools). Combine or go `custom` with `style_notes`.
  Glass is optional by direction. Favour cognitive clarity over decoration.
- The full Product Designer 2026 standard (four pillars) lives in
  `references/product-designer-2026.md` and binds every direction.

---

## 4. Boards and Smart Reuse

Multi-page mode gives each board a page: `00_Foundations` (token roles),
`01_Components` (reusable bases), `02_Screens` (screens assembled by
**copying** nodes from `01_Components`). Every node gets a descriptive
name and, where visible, a descriptive caption — never empty, `Untitled`,
or `text`. Wrapper cards contain their children with clean padding.
`audit_render.py` enforces both with S-15/S-16 on every page; use
`--page-index` / `--page-name` to select a page for audit, `frames`, and
`export-all`.

**Reuse rule:** if a component exists, copy it — never rebuild it.
`find_or_reuse_component()` then `duplicate_node()` with fresh IDs, and
refine only what is off. `quick_design.py --preset three-pages` implements
this end to end and is idempotent.

**Engine honesty:** the live canvas shows `pages[0]` by default and
`document.inspect` expands only the current page. Non-zero-page exports go
through a read-only temporary projection (source never rewritten). Verify
other pages with the page selectors, never by assuming.

---

## 5. Canonical Example (tailor, do not ship as-is)

Task: a team lead spots at-risk projects at a glance. Audience: the lead.
Outcome: status, owner, and next action read in seconds. Pages:
`00_Foundations`, `01_Components`, `02_Screens`. One primary action:
`Export status report`.

```bash
SKILL=~/.claude/skills/kuron-design-figcraft  # installed path
python3 "$SKILL/scripts/init_design.py"          # once per project
# write the brief (§1) into DESIGN.md: bento_modular, en-US, AA
python3 "$SKILL/scripts/quick_design.py" "team lead project status review" -p three-pages -o out/status.figcraft
# compose the Status Review screen on 02_Screens with figcraft_tool
# builders (Duplicate → Refine the header, cards, and badges), then:
python3 "$SKILL/scripts/audit_render.py" out/status.figcraft
python3 "$SKILL/scripts/quick_design.py" "team lead project status review" -p three-pages -o out/status.figcraft --preview --page-name 02_Screens
# open out/status_preview.png, record defects, fix, repeat (see §8)
```

Replace every sample project, number, and label with the lead's real
projects before calling the result tailored. Sample output demonstrates
the route; tailored output carries the domain.

---

## 6. End-to-End Commands

```bash
python3 "$SKILL/scripts/agent_terminal.py" --port 9880 start --file out/status.figcraft
python3 "$SKILL/scripts/agent_terminal.py" --port 9880 frames          # real IDs, never guessed
python3 "$SKILL/scripts/agent_terminal.py" --port 9880 export-all -o out/previews/ --scale 2
python3 "$SKILL/scripts/audit_render.py" out/status.figcraft
python3 "$SKILL/scripts/agent_terminal.py" --port 9880 stop
```

The port is not sacred: pass `--port` on every command. Offline (no
renderer), generation, lint, and audit still run; `--preview` then reports
which check is outstanding instead of claiming a PNG.

---

## 7. Builders and States

Build with `figcraft_tool.py` builders (`build_button`, `build_badge`,
`build_connector`, `build_dialog`, `build_empty_state`,
`build_error_inline`, `build_ledger_row`, `build_pipeline_bar`,
`Screen_*`) — never assemble screens from raw nodes. Full contract:
`references/dark-artifact-rules.md`; layout grammar: `references/patterns.md`.

- One `action-primary` action per screen; `data-technical` for short mono
  technical data only. Documentation canvases are exempt from the CTA rule.
- Every `states` entry in `DESIGN.md` (`empty`, `loading`, `error`,
  `disabled`/`focus`, `success`, length variants) gets a real design.
- `create_vector` draws grid-24 icons; connectors use `build_connector`.
  One line of text = one node.

---

## 8. Live Session Essentials

Details: `references/live-editing-workflow.md`. Capabilities are mandatory:
edit tokens/nodes in-session and sync (`exec`, `file.save`,
`reload --soft/--hard`, `watch` bounded by `--max-events/--max-seconds`);
generate Components/Screen/Form with builders; `diff` every change; export
and **open the PNG** — JSON is never proof. One writer per file; `watch`
is read-only. Parallel pages: freeze base + `DESIGN.md` first, shard pages
with ID namespaces, merge serially (`multi_agent_worker.py`).

---

## 9. Verification (defect-driven, at most five)

Re-export and open the PNG after **each changed visual state**; record
every defect and fix it; iterate while defects remain — at most five
iterations for one delivery. Still defective after five: report, do not
ship.

Report four fields, distinctly: (1) artifact path + target pages,
(2) lint, (3) structural audit — document-data only, (4) PNG review.
Without a renderer, (1)–(3) stand and the PNG review is marked
outstanding; an incomplete audit never reports visual success.

Claim clean only with: utilisation ≥60% and no >150px dead bottom; no
overflow, clipping, or overlap; intact connector topology; status colours
paired with text/icons; distinct hover/focus/selected; `clip: true` on
screens; contrast per `a11y.minContrast` in both themes. Editing text (or
`DESIGN.md`) = re-export. Full defect catalogue:
`references/dark-artifact-rules.md` §5.1.

---

## 10. Anti-Assumption Rules

1. **Stale state:** `frames` each session and after `reload`; visual claims
   need a fresh PNG. `save()` always reflows — fix structure, never tune `y`.
2. **Match by `name`, not ID:** IDs shift between saves; confirm the fresh
   `id + name` pair before mutating.
3. **Schema from live `save_file`:** the saved zip's `document.json` is the
   render contract, not a guess.
4. **Single writer:** never write while the user's app has the file open —
   pause, back up, coordinate reload.
5. **Closed engine:** prove behaviour with a small probe file and measured
   pixels; do not theorise.

---

## 11. Script Contract and Version Lock

| File | Role |
|---|---|
| `scripts/design_manifest.py` | find/parse/validate/resolve `design-contract/v1` |
| `scripts/figcraft_tool.py` | builders, manifest `TOKENS`, `lint_design()`, `save()`, client |
| `scripts/build_artistic_flow.py` | layout resolver used by `save()`; reference-flow generator |
| `scripts/agent_terminal.py` | start/stop/frames/export/reload/diff/watch/exec/harness-info |
| `scripts/quick_design.py` | rapid generator + Live Generate + PNG preview |
| `scripts/audit_render.py` | utilisation/overflow/clip/contrast/topology audit |
| `scripts/multi_agent_worker.py` | partitioned IDs + lock for parallel work |

Obligations: parse `design-contract/v1` before build/lint/export; resolve
references and validate contrast/touch/states; no frozen colour/size
dictionaries — the preset is the project's file, never a silent fallback;
report overrides and violations actionably; keep builder/port/env names
stable. Overrides: `FIGCRAFT_APP`, `FIGCRAFT_DESIGN`,
`FIGCRAFT_DESIGN_MANIFEST`.

Single version: `VERSION` = frontmatter `metadata.version` =
`HARNESS_VERSION` = **`3.3.0`**. `install.sh` refuses out-of-sync installs.
