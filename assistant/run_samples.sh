#!/usr/bin/env bash
# Runs every sample question; output -> assistant/sample_run.txt
cd "$(dirname "$0")/.." && while IFS='|' read -r q u; do echo "### Q: $q  [--user $u]"; python3 assistant/ask.py "$q" --user "$u"; echo; done < assistant/sample_questions.txt | tee assistant/sample_run.txt
