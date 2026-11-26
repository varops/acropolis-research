#!/usr/bin/env bash
# Usage: ink-serve.sh UTIL MAXLEN [EFFORT]   (Inkling 2 Mini on :8101; EFFORT = server default reasoning_effort)
cd /root/ink
EXTRA=()
[ -n "${3:-}" ] && EXTRA=(--default-chat-template-kwargs "{\"reasoning_effort\":\"$3\"}")
HF_HOME=/workspace/hf exec /root/ink/venv/bin/vllm serve thinkingmachines/Inkling-2-Mini --revision ed40e7da625f594fc9c4990f5f66be24873c22d7 \
  --served-model-name inkling-2-mini --host 127.0.0.1 --port 8101 --max-model-len "$2" --reasoning-parser inkling \
  --speculative-config '{"method":"dspark","num_speculative_tokens":7,"draft_sample_method":"probabilistic"}' \
  --gpu-memory-utilization "$1" "${EXTRA[@]}"
