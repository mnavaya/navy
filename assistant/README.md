# assistant/ — deterministic intelligence assistant (no LLM, no API keys)
    python3 assistant/ask.py "month-end revenue projection" --user cfo_demo [--login] [--json]
    python3 assistant/ask.py --list-intents
    ./assistant/run_samples.sh            # sample_questions.txt -> sample_run.txt
    python3 assistant/tests/test_assistant.py
Regex intent routing -> pandas over ops CSVs, finance/, predictive/output/, market_intel/market_intel.csv.
Permissions: scripts/access_control.py (`can`, `can_read_market_area`); stub fallback only if missing.
`--login` verifies the password (MORUT_PASSWORD (or RGH_PASSWORD) env or prompt); otherwise the role is looked up from users.json.
Refuses diagnosis/treatment/dosing and individual patient/encounter questions; unknown -> "not available".
