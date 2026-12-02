#!/usr/bin/env bash
# Portable installer for kuron-design-figcraft 3.3.0.
#
# Stages a clean package beside DEST, verifies it there (version lock,
# harness manifest, and a starter smoke generation in an isolated temporary
# project), then promotes it over DEST. An existing installation is kept
# aside until promotion succeeds and is restored on any later failure, so a
# failed upgrade never leaves a broken skill behind. An existing DEST that
# is not recognizable as a skill installation is refused, never replaced.
#
# Usage:
#   bash install.sh [DEST] [--dry-run]
#   bash install.sh --harness claude-code|codex [--dry-run]
#   bash install.sh --help
#   DEST default: $HOME/.claude/skills/kuron-design-figcraft
#   --harness is an explicit alternative to DEST; combining them is an error.
# Only coreutils + python3 are required. No network, no credentials.
set -eu

fail() { echo "install: FAILED — $1" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage: bash install.sh [DEST] [--dry-run]
       bash install.sh --harness claude-code|codex [--dry-run]
       bash install.sh --help

DEST is the full path of the installed skill directory, e.g.
  ~/.claude/skills/kuron-design-figcraft
Default: $HOME/.claude/skills/kuron-design-figcraft

--harness is an explicit alternative to DEST for verified roots:
  claude-code  $HOME/.claude/skills/kuron-design-figcraft
  codex        $HOME/.codex/skills/kuron-design-figcraft
Other harnesses: pass DEST explicitly (manual copy also works).

Options:
  -n, --dry-run   Print the target and planned checks; do not copy files.
  -h, --help      Show this help.
EOF
}

DRY_RUN=0
DEST=""
HARNESS=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    -h|--help)   usage; exit 0 ;;
    -n|--dry-run) DRY_RUN=1; shift ;;
    --harness)
      [ "$#" -ge 2 ] || fail "--harness needs a value: claude-code|codex"
      [ -z "$HARNESS" ] || fail "only one --harness option is allowed"
      HARNESS="$2"; shift 2 ;;
    -*)          fail "unknown option: $1 (try --help)" ;;
    *)
      [ -z "$DEST" ] || fail "only one DEST argument is allowed (got: $DEST and $1)"
      DEST="$1"; shift ;;
  esac
done

if [ -n "$HARNESS" ] && [ -n "$DEST" ]; then
  fail "--harness and DEST cannot be combined; pass exactly one (try --help)"
fi
case "$HARNESS" in
  "") ;;
  claude-code) DEST="${HOME}/.claude/skills/kuron-design-figcraft" ;;
  codex)       DEST="${HOME}/.codex/skills/kuron-design-figcraft" ;;
  *)           fail "unknown --harness: $HARNESS (expected claude-code|codex)" ;;
esac
DEST="${DEST:-${HOME}/.claude/skills/kuron-design-figcraft}"
DEST="${DEST%/}"
SRC="$(cd "$(dirname "$0")" && pwd -P)"

case "$DEST" in
  "$SRC"|"$SRC"/*)
    fail "DEST must not be the source tree or inside it ($SRC); pick an install location outside the package" ;;
esac

[ -f "$SRC/SKILL.md" ] || fail "SKILL.md not found in $SRC"
[ -f "$SRC/VERSION" ] || fail "VERSION not found in $SRC"
[ -f "$SRC/scripts/agent_terminal.py" ] || fail "scripts/agent_terminal.py not found in $SRC"

# --- Requirements -------------------------------------------------------
command -v python3 >/dev/null 2>&1 \
  || fail "python3 is required but was not found on PATH; install Python 3 and retry"
PYV="$(python3 -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
echo "install: requirements OK (python3 $PYV, coreutils)"

# --- Version lock (checked on the source before anything is copied) ------
version_of() {
  tr -d ' \n\r' < "$1/VERSION"
}
skill_version_of() {
  python3 - "$1/SKILL.md" <<'PY'
import sys
found = ""
in_meta = False
with open(sys.argv[1], encoding="utf-8") as handle:
    for line in handle:
        if line.strip() == "metadata:":
            in_meta = True
            continue
        if not in_meta:
            continue
        stripped = line.strip()
        if stripped.startswith("version:"):
            found = stripped.split(":", 1)[1].strip().strip('"').strip("'")
            break
        if line and not line[0].isspace():
            break
print(found)
PY
}
harness_version_of() {
  python3 - "$1/scripts/agent_terminal.py" <<'PY'
import sys
found = ""
with open(sys.argv[1], encoding="utf-8") as handle:
    for line in handle:
        if line.startswith("HARNESS_VERSION"):
            found = line.split("=", 1)[1].strip().strip('"').strip("'")
            break
print(found)
PY
}

V="$(version_of "$SRC")"
[ -n "$V" ] || fail "VERSION is empty"
[ "$V" = "$(skill_version_of "$SRC")" ] \
  || fail "version mismatch: VERSION=$V vs SKILL.md=$(skill_version_of "$SRC")"
[ "$V" = "$(harness_version_of "$SRC")" ] \
  || fail "version mismatch: VERSION=$V vs HARNESS_VERSION=$(harness_version_of "$SRC")"
echo "install: versions locked at $V"

if [ "$DRY_RUN" -eq 1 ]; then
  echo "install: dry-run — would stage $SRC beside $DEST and verify"
  echo "install: dry-run — would verify harness-info and a starter smoke"
  echo "install: dry-run — generation in an isolated temporary project"
  echo "install: dry-run — would promote the verified stage to $DEST"
  echo "install: dry-run OK — DEST=$DEST (kuron-design-figcraft $V)"
  exit 0
fi

# --- Set aside any previous installation --------------------------------
# The previous directory is preserved until the verified stage promotes
# successfully, and restored on any failure after this point.
PARENT="$(dirname "$DEST")"
mkdir -p "$PARENT" || fail "cannot create $PARENT"
BACKUP=""
cleanup_backups() { [ -z "$BACKUP" ] || rm -rf "$BACKUP"; }
if [ -e "$DEST" ]; then
  if [ ! -f "$DEST/SKILL.md" ] || [ ! -f "$DEST/VERSION" ] \
    || [ ! -f "$DEST/scripts/agent_terminal.py" ] \
    || ! grep -q "kuron-design-figcraft" "$DEST/SKILL.md" 2>/dev/null; then
    fail "refusing: $DEST exists and is not a skill installation; move it aside or pick another DEST"
  fi
  BACKUP="$(mktemp -d "$PARENT/.figcraft-backup-XXXXXX")" \
    || fail "cannot create a backup directory in $PARENT"
  mv "$DEST" "$BACKUP/prev" || { cleanup_backups; fail "cannot set $DEST aside"; }
fi
restore_and_fail() {
  if [ -n "$BACKUP" ]; then
    rm -rf "$DEST"
    mv "$BACKUP/prev" "$DEST" 2>/dev/null || true
    rm -rf "$BACKUP"
    BACKUP=""
  fi
  fail "$1; previous installation restored"
}

# --- Stage the clean package (no .git, no caches) ------------------------
STAGE="$(mktemp -d "$PARENT/.figcraft-stage-XXXXXX")" \
  || { restore_and_fail "cannot create a staging directory in $PARENT"; }
# Explicit target directories keep reruns safe: overwriting is idempotent, no
# file outside DEST is touched, and no renamed file is left behind by this
# installer (all package files keep their documented paths).
mkdir -p "$STAGE/references" "$STAGE/scripts" "$STAGE/tests" \
  "$STAGE/docs/assets" "$STAGE/docs/assets/showcase" \
  || { rm -rf "$STAGE"; restore_and_fail "cannot create staging directories"; }
cp "$SRC/install.sh" "$SRC/SKILL.md" "$SRC/README.md" "$SRC/LICENSE" "$SRC/VERSION" \
   "$SRC/CHANGELOG.md" "$SRC/DESIGN.md" "$SRC/CONTRIBUTING.md" \
   "$SRC/.gitignore" "$STAGE/" \
  || { rm -rf "$STAGE"; restore_and_fail "failed to copy root files"; }
cp "$SRC"/references/*.md "$SRC"/references/*.css "$STAGE/references/" \
  || { rm -rf "$STAGE"; restore_and_fail "failed to copy references"; }
cp "$SRC"/scripts/*.py "$STAGE/scripts/" \
  || { rm -rf "$STAGE"; restore_and_fail "failed to copy scripts"; }
cp "$SRC"/tests/*.py "$STAGE/tests/" \
  || { rm -rf "$STAGE"; restore_and_fail "failed to copy tests"; }
cp "$SRC/docs/assets/demo.gif" "$STAGE/docs/assets/" 2>/dev/null || true
cp "$SRC"/docs/assets/showcase/* "$STAGE/docs/assets/showcase/" 2>/dev/null || true
if [ -d "$SRC/assets/showcase" ]; then
  mkdir -p "$STAGE/assets/showcase" \
    && cp "$SRC"/assets/showcase/* "$STAGE/assets/showcase/" \
    || { rm -rf "$STAGE"; restore_and_fail "failed to copy release examples"; }
fi
echo "install: staged package beside $DEST"

# --- Verify the stage before it is published ------------------------------
SV="$(version_of "$STAGE")"
[ "$V" = "$SV" ] \
  && [ "$V" = "$(skill_version_of "$STAGE")" ] \
  && [ "$V" = "$(harness_version_of "$STAGE")" ] \
  || { rm -rf "$STAGE"; restore_and_fail "staged version lock failed"; }
echo "install: staged versions locked at $V"

HARNESS_OUT="$(cd "$STAGE" && python3 -B scripts/agent_terminal.py harness-info 2>&1)" \
  || { rm -rf "$STAGE"; restore_and_fail "staged harness-info failed: $HARNESS_OUT"; }
NAME="$(printf '%s\n' "$HARNESS_OUT" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin).get("name",""))' 2>/dev/null \
  || true)"
[ "$NAME" = "kuron-design-figcraft" ] \
  || { rm -rf "$STAGE"; restore_and_fail "staged harness-info reported unexpected name or invalid JSON: $HARNESS_OUT"; }
echo "install: staged harness manifest OK ($NAME)"

# Starter smoke generation in an isolated temporary project: the bundled
# starter must produce a readable three-page archive. The full test suite is
# a contributor/release command, not part of installation.
SMOKE="$(mktemp -d "${TMPDIR:-/tmp}/figcraft-smoke-XXXXXX")" \
  || { rm -rf "$STAGE"; restore_and_fail "cannot create a smoke-test directory"; }
SMOKE_OUT="$(cd "$SMOKE" && FIGCRAFT_DESIGN_MANIFEST="$STAGE/references/DESIGN.md" \
  python3 -B "$STAGE/scripts/quick_design.py" "smoke check" -p three-pages \
  -o smoke.figcraft 2>&1)" \
  || { rm -rf "$SMOKE" "$STAGE"; restore_and_fail "staged starter smoke generation failed: $SMOKE_OUT"; }
SMOKE_PAGES="$(python3 - "$SMOKE/smoke.figcraft" <<'PY' 2>&1
import json, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    document = json.loads(archive.read("document.json"))
nodes = document.get("nodes", {})
print(",".join(str(nodes.get(str(pid), {}).get("name")) for pid in document.get("pages", [])))
PY
)" || SMOKE_PAGES=""
rm -rf "$SMOKE"
[ "$SMOKE_PAGES" = "00_Foundations,01_Components,02_Screens" ] \
  || { rm -rf "$STAGE"; restore_and_fail "staged starter smoke archive has unexpected pages: $SMOKE_PAGES"; }
echo "install: staged starter smoke generation OK (three-pages)"

# --- Promote the verified stage -------------------------------------------
mv "$STAGE" "$DEST" \
  || { rm -rf "$STAGE"; restore_and_fail "promotion to $DEST failed"; }
cleanup_backups
echo "install: OK — DEST=$DEST (kuron-design-figcraft $V)"
printf 'install: example: python3 %q  # in your project, then\n' "$DEST/scripts/init_design.py"
printf 'install: example: python3 %q "three-page design system" -p three-pages -o out/system.figcraft\n' "$DEST/scripts/quick_design.py"
