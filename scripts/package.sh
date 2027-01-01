#!/usr/bin/env bash
# Build the ZIP that Claude.ai and ChatGPT accept as a skill upload.
# GitHub's own ZIP names the folder write-like-me-main, which doesn't match the skill's name.
# Usage: scripts/package.sh [git-ref] [output.zip]
set -euo pipefail
ref="${1:-HEAD}"
out="${2:-write-like-me.zip}"
git archive --format=zip --prefix=write-like-me/ --output="$out" "$ref" \
  SKILL.md README.md BENCHMARK.md LICENSE templates references scripts examples \
  docs/scripts.md docs/substack.md docs/voice-test.md docs/corrections-test.md docs/voice-check.png
