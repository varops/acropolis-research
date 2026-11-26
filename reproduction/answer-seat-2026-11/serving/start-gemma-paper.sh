#!/usr/bin/env bash
# Gemma 4 31B alone, the paper's serving flags (scripts/gpu/bootstrap-runpod.sh): fp8 KV cache, thinking on, gemma4 reasoning parser.
# usage: start-gemma-paper.sh UTIL [MAXLEN=131072, the paper's BEAM setting from 2026-09-14]  (0.90 alone; 0.55 beside Inkling)
V=/root/ink/venv/bin/vllm
cd /root/ink
pkill -f "vllm serv[e]" 2>/dev/null; sleep 15
HF_HOME=/workspace/hf nohup $V serve unsloth/gemma-4-31B-it --revision 51c9f6265ea38755c708a6e356dfc1af4a436e35 \
  --served-model-name gemma-4-31b-it --host 127.0.0.1 --port 8100 --max-model-len "${2:-131072}" \
  --gpu-memory-utilization "${1:-0.90}" --kv-cache-dtype fp8 --max-num-seqs 48 --reasoning-parser gemma4 \
  --default-chat-template-kwargs '{"enable_thinking":true}' > gemma.log 2>&1 < /dev/null &
for i in $(seq 1 120); do curl -sf 127.0.0.1:8100/v1/models >/dev/null && break; sleep 10; done
curl -sf 127.0.0.1:8100/v1/models >/dev/null && echo GEMMA_READY || { echo GEMMA_FAILED; grep -E "Error" gemma.log | tail -5; exit 1; }
grep -h -E "GPU KV cache size|Maximum concurrency" gemma.log | tail -2
