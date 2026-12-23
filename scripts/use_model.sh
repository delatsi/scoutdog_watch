#!/usr/bin/env bash
# Choose which model runs the agent.
#   scripts/use_model.sh requesty   paid API through Requesty (needs REQUESTY_API_KEY); ChatGPT as fallback
#   scripts/use_model.sh chatgpt    personal ChatGPT sign-in; Requesty as fallback
#   scripts/use_model.sh show
set -euo pipefail
. "$(dirname "$0")/env.sh"
R="requesty/openai/gpt-6.2-sol"; C="openai/gpt-6-astra"
case "${1:-show}" in
  requesty) P="$R"; F="$C" ;;
  chatgpt)  P="$C"; F="$R" ;;
  show)     $OC config get agents.defaults.model 2>/dev/null | clean; exit 0 ;;
  *) echo "usage: $0 requesty|chatgpt|show" >&2; exit 1 ;;
esac
printf '{"agents":{"defaults":{"model":{"primary":"%s","fallbacks":["%s"]}}}}' "$P" "$F" \
  | $OC config patch --stdin 2>&1 | clean | tail -1
$OC config get agents.defaults.model 2>/dev/null | clean
