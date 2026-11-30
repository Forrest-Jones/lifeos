#!/usr/bin/env bash
# Proves Claude Code loads LifeOS: install into a temp HOME, point Claude Code at a fake
# Anthropic API that records requests, and check the system prompt holds the vault.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"; LOG="$T/requests.jsonl"; PORT="${PORT:-18777}"
HOME="$T" bash "$ROOT/install.sh" --no-ollama >/dev/null
python3 "$ROOT/tests/mock_anthropic.py" "$PORT" "$LOG" & MOCK=$!
trap 'kill $MOCK 2>/dev/null || true' EXIT
sleep 1
mkdir -p "$T/proj" && cd "$T/proj"
HOME="$T" ANTHROPIC_BASE_URL="http://127.0.0.1:$PORT" ANTHROPIC_API_KEY=test \
  CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_TELEMETRY=1 \
  timeout 120 claude -p "say ok" >/dev/null 2>&1 || true
python3 - "$LOG" <<'PY'
import json, sys
bodies = [json.dumps(json.loads(l)["body"]) for l in open(sys.argv[1])]
hit = [b for b in bodies if "LifeOS context for Forrest Jones" in b and "Legal hacking only" in b]
print(f"requests={len(bodies)} with_lifeos_context={len(hit)}")
sys.exit(0 if hit else 1)
PY
echo "PASS: Claude Code loaded ~/.claude/CLAUDE.md and its @import of ~/.lifeos/LIFEOS.md"
