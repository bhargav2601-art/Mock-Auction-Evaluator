# Data Sources, Availability & Licensing

| Source | Competition / Role | Format | URL | License | Access Status | Missing Fields Policy |
|---|---|---|---|---|---|---|
| Cricsheet | IPL (2008–2026) | T20 | https://cricsheet.org/downloads/ipl_json.zip | ODC-By 1.0 | Ingested (Verified) | DOB, batting hand, bowling pace/spin style, auction prices, injuries kept `NULL` |
| Cricsheet | Men's T20Is | T20 | https://cricsheet.org/downloads/t20s_male_json.zip | ODC-By 1.0 | Ingested (Verified) | Top 18 competitive nations included |
| Cricsheet | Syed Mushtaq Ali Trophy | T20 | https://cricsheet.org/downloads/sma_json.zip | ODC-By 1.0 | Ingested (Verified) | Domestic Indian T20 |
| Cricsheet | SA20, BBL, ILT20, PSL, CPL, MLC, T20 Blast, BPL, LPL | T20 | https://cricsheet.org/downloads/ | ODC-By 1.0 | Ingested (Verified) | Competition-strength adjusted |
| Cricsheet | The Hundred (Men's) | 100-ball | https://cricsheet.org/downloads/hnd_male_json.zip | ODC-By 1.0 | Ingested Separately | Never mixed into T20 totals |
| Cricsheet | People Register (`people.csv`) | Crosswalk | https://cricsheet.org/register/people.csv | ODC-By 1.0 | Ingested (Verified) | Canonical player IDs + ESPNcricinfo crosswalk keys |
| Official IPL / BCCI | Playing conditions & auction regulations | Rules | https://www.iplt20.com/ | Public guidelines | Referenced | 4 OS XI limit, 8 OS squad, 18–25 squad, Impact Player rule |
| ESPNcricinfo / Cricbuzz / Licensed APIs | DOB, pace/spin style, official prices, injury news | Metadata | Commercial / ToS-restricted | Proprietary | Not scraped | Respects robots.txt/ToS; integration point left open for licensed keys |

> We strictly do **not** bypass paywalls, scrape restricted websites, or fabricate unavailable player attributes.
