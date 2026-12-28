# Golden eval set

Public-safe synthetic answers for Cedar & Steam, a fictional ceramic pour-over brand (`cedarandsteam.example`). Labels are human-style reference scores for the calibrated baseline scorer.

Cases cover:

- mention without recommendation
- citation without mention
- competitor-only recommendation
- collection failures (timeout, captcha, refusal, empty, truncated)
- prompt-injection text inside an answer (treated as data, never as instructions)
- a true first-place recommendation
- a warning mention

`dataset.json` holds the answers. `labels.json` holds the reference labels. The eval runner scores each answer with the baseline scorer and fails CI if agreement drops below the configured threshold.
