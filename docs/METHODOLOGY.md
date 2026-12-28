# Methodology (`IPL-SI-v1.0`)

## 1. Fixed Individual Player Scoring System (out of 10)

| Window | Default Weight |
|---|---:|
| Recent T20 form — last 12 months | 35% |
| Last three completed IPL seasons (`2024`, `2025`, `2026`) | 25% |
| Other domestic and franchise T20 performances | 20% |
| Overall career T20 statistics | 10% |
| International T20 performances | 10% |
| **Total** | **100%** |

- **Proportional Weight Redistribution**: When a player has no IPL or T20I matches, unavailable weights are redistributed proportionally across applicable windows so uncapped Indian and emerging overseas players are never automatically penalized.
- **Overlap Disclosure**: `recent_12m` overlaps with the latest IPL/T20I/franchise matches and `career_t20` aggregates all standard T20 competitions. Exact effective marginal weights are exposed per player in the API and UI.
- **Empirical Bayes Shrinkage**: Strike rate, batting average, boundary %, dot %, bowling economy, bowling strike rate, and phase rates are shrunk toward role-specific priors (`(n * x + k * prior) / (n + k)`) to eliminate small-sample flukes.
- **Competition Strength Adjustments**: Multipliers span IPL (`1.00`), T20I (`0.96`), SA20 (`0.91`), BBL (`0.89`), ILT20/PSL (`0.88`), CPL/MLC (`0.87`), T20 Blast (`0.84`), BPL/LPL (`0.83`), and SMAT (`0.78`).
- **Proven vs Projected Potential**: Stored and displayed separately so young players with strong recent acceleration are clearly distinguished from established veterans.
- **Non-Standard Formats**: The Hundred (100-ball) is stored in its own `hundred` window and excluded from T20 totals.

## 2. Fixed Team Evaluation Rubric (100 Points)

| Category | Max Points |
|---|---:|
| Top-order batting | 10 |
| Middle-order batting | 10 |
| Finishing ability | 10 |
| Powerplay bowling | 10 |
| Middle-overs bowling | 10 |
| Death bowling | 15 |
| All-rounders | 10 |
| Recent T20 form | 10 |
| Team balance and flexibility | 10 |
| Bench strength and Impact Player | 5 |
| **Total** | **100** |

Only players in the **legal Playing XI** (plus eligible Impact Player and top 4 reserves for the 5-point bench category) contribute points, preventing overseas stars trapped on the bench from inflating starter ratings.

## 3. Close-Margin Audit & Tie-Breakers

When the top two squads are separated by **< 3.0 points**, the independent verification engine runs an additional tactical comparison in this exact order:
1. Death bowling
2. Overall team balance
3. Recent T20 form
4. Middle-overs wicket-taking
5. Performance across different conditions
