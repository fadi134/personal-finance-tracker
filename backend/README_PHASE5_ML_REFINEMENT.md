# Phase 5 — ML refinement

Apply after Phase 4. Stop the backend, back up the existing shared `category_models/starter.json` if customized, and extract at the backend root. No migrations, new dependencies, routes or frontend changes. Restart the backend so the in-memory NLP model refits from the CSV. The shared category starter JSON is already trained and included. If `CATEGORY_MODEL_DIR` is customized, the default bundled model may not be the active one; use `python -m scripts.train_category_model --starter` to train into that directory after backing up its shared starter. Do not replace or delete `user_*.json` files. No private transactions, database, credentials or personal models are included.

## What changed

* NLP training: 140 -> 420 questions (14 existing intents). The original 28 test rows remain excluded from training. Dataset validation rejects invalid labels, missing training classes and duplicate normalized questions, and the optional classifier fails closed on malformed input data. Rules still take priority. Inferred intents only propose a clarification, never execute transactions or silently assume financial parameters.
* Category starter: 320 -> 558 normalized distinct descriptions (12 expense and 4 income direction/category groups). Shared model regenerated with the existing trainer; personal models and memory unchanged. Confidence thresholds and review-only policy are unchanged. Initial expansion caused a pharmacy recognition regression; five generic pharmacy examples were added based on the existing regression tests, not on challenge scores.
* Merchant audit: 6,210 CSV rows. No duplicate canonical keys, exact merchant names, unknown category values or blank names. Conflicting active normalized aliases ASIANET and LULU MALL; compact-key conflicts also include TITANEYEPLUS. Do not silently pick a new category or remove merchants without evidence. Dictionary and database left unchanged; existing ambiguous exact matches remain low-confidence review suggestions. Banks/wallets etc. marked Others are intentionally excluded by the matcher (561 rows). This is a structural audit, not a factual verification of each merchant.

## Reproduce

```cmd
python -m pytest -q tests/test_phase5_ml_refinement.py tests/test_financial_intent_classifier.py tests/test_ml_category_model.py -rs
python -m pytest -q -rs
python -m scripts.evaluate_phase5
python -m scripts.evaluate_financial_intents
```

`evaluate_phase5` reads only bundled CSVs, fits the original and expanded datasets in memory and prints a JSON report with accuracy, macro precision/recall/F1, confusion matrices, coverage, accepted accuracy, timing, source counts and merchant audit. It does not read/write the financial DB or install models. `scripts/evaluation_baselines/` contains the original public/synthetic starter and intent CSVs. `scripts/phase5_evaluation_results.json` records this run (scikit-learn 1.8.0, Linux, OpenBLAS single thread). The baseline models are retrained from their original datasets using the same algorithms, not a historical timing of the deployed files.

## Evaluation interpretation

112 synthetic NLP questions and 120 synthetic transaction descriptions form fixed challenge sets shared between baseline and candidate. Eight category questions that exactly overlapped old training after model normalization were excluded before the comparison. No exact normalized train/challenge overlaps remain. The separate original 28 NLP examples also remain held out. Both new training and challenge examples were authored in this development pass; similar vocabulary and paraphrase patterns remain, so results are developmental rather than independent real-world accuracy. Challenge scores were not used to lower thresholds or fit examples. Category evaluation covers only existing starter groups, not every application category, and the hybrid comparison uses the bundled merchant dictionary without personal memory. Transaction labels assume the synthetic narration's stated purpose. Accuracy for the category model counts abstentions as unsuccessful; accepted accuracy excludes abstentions and is not a guarantee of accuracy. Hybrid accepted means not flagged for review, whereas NLP accepted means passing its probability and margin thresholds (including unsupported predictions). Neither means real-world accuracy or automatic approval. NLP metrics measure intent only, not entity extraction or answer correctness. Timings are single-run averages and exclude API/DB latency. No memory benchmark or independent user data evaluation was performed.

Regression verification: 433 passed, 0 failed, 0 skipped in 18.96 seconds in the reconstructed Phase 4 Linux environment with auth libraries installed. Windows verification remains necessary.
