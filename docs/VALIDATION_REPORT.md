# Validation & Backtesting Report

Generated automatically from the real ingested corpus via `backend/scripts/validate_accuracy.py` and `backend/scripts/seed_backtest.py`.

## 1. Factual & Statistical Extraction Accuracy (Target ≥ 99%)

| Audit Check | Records Checked | Exact Matches | Measured Accuracy |
|---|---:|---:|---:|
| IPL match totals (`innings1_runs`, `innings2_runs`, `winner`) | 1,243 | 1,243 | **100.00%** |
| IPL player career aggregates (`runs`, `balls_faced`, `wickets`, `balls_bowled`) | 3,236 | 3,236 | **100.00%** |
| Scoring weight normalization (`sum(effective_weight) == 1.000 ± 0.005`) | 3,729 | 3,729 | **100.00%** |
| Missing-value integrity (fabricated DOBs) | 4,189 | 0 fabricated | **PASSED** |

> **Scope & Honesty Note**: This audit validates exhaustive fidelity against raw **Cricsheet ODC-By 1.0** ball-by-ball JSON archives. Cross-verification against proprietary/paywalled external feeds (e.g., BCCI/ESPNcricinfo licensed APIs) requires commercial API credentials.

## 2. Chronological IPL Match Outcome Backtest

- **Train Split**: Seasons `2007/08`–`2019` (`724` matches)
- **Validation Split**: Seasons `2020/21`–`2022` (`189` matches)
- **Held-out Test Split**: Seasons `2023`–`2026` (`282` matches)
- **Leakage Control**: All Elo ratings and rolling 8-match win-form features are computed strictly causally before match outcomes.

| Model | Log Loss ↓ | Brier Score ↓ | ECE ↓ | Test Accuracy ↑ |
|---|---:|---:|---:|---:|
| Naive Baseline (50%) | 0.6931 | 0.2500 | 0.0284 | 47.16% |
| Dynamic Elo Rating | 0.7013 | 0.2539 | 0.0498 | 50.35% |
| Bradley-Terry / Logistic | 0.6951 | 0.2509 | 0.0330 | 50.71% |
| **XGBoost (Regularized)** *(Selected)* | **0.6910** | **0.2489** | 0.0402 | **55.67%** |

The modest ~55.7% out-of-sample accuracy reflects genuine T20 cricket parity and high match-to-match variance, confirming why the Monte Carlo simulator avoids overconfident probabilities.
