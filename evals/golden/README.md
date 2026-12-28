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

## Calibration set

`calibration_dataset.json` and `calibration_labels.json` hold 22 harder synthetic answers: negation, hypotheticals, lookalike domains, similar company names and prompt injection. `growth-harness calibrate` reports agreement, Cohen's kappa, precision, recall and every disagreement. It is a report, not a CI gate, because the baseline scorer is expected to miss some cases.

The labels were drafted by an AI model. Have a person review them before treating kappa as a measure of judge quality.
