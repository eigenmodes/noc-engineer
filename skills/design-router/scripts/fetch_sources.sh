#!/usr/bin/env bash
set -euo pipefail

# Fetch curated upstream repositories into one local directory for review.
# This script does not install them into Hermes and does not stage/commit them.
# Keep each upstream repository's LICENSE and NOTICE files intact.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${1:-$ROOT/upstream}"
mkdir -p "$DEST"

repos=(
  "https://github.com/alchaincyf/huashu-design.git"
  "https://github.com/Leonxlnx/taste-skill.git"
  "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill.git"
  "https://github.com/pbakaus/impeccable.git"
  "https://github.com/hugohe3/ppt-master.git"
  "https://github.com/zarazhangrui/frontend-slides.git"
  "https://github.com/op7418/guizang-ppt-skill.git"
  "https://github.com/nicobailon/visual-explainer.git"
  "https://github.com/shadcn-ui/ui.git"
  "https://github.com/recharts/recharts.git"
  "https://github.com/apache/echarts.git"
  "https://github.com/xyflow/xyflow.git"
  "https://github.com/mermaid-js/mermaid.git"
  "https://github.com/d3/d3.git"
)

for url in "${repos[@]}"; do
  name="${url##*/}"
  name="${name%.git}"
  target="$DEST/$name"
  if [[ -d "$target/.git" ]]; then
    echo "SKIP existing: $name"
    continue
  fi
  echo "CLONE $url"
  git clone --depth 1 "$url" "$target"
  if [[ ! -f "$target/LICENSE" && ! -f "$target/LICENSE.md" && ! -f "$target/COPYING" ]]; then
    echo "REVIEW LICENSE: $name (no top-level LICENSE/COPYING found)"
  fi
done

echo
echo "Fetched sources into: $DEST"
echo "Review every upstream license and README before copying code or committing vendored sources."
