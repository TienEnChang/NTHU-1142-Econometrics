# Exchange Rate Transmission and Export Dependence: Evidence from Taiwan's Commodity Exports

## Overview

This Econometrics II final project at National Tsing Hua University examines whether Taiwan's export response to real exchange rate changes varies with commodity characteristics and dependence on individual export markets. It combines monthly exports, exchange rates, and industry characteristics to study differences across commodity–trading partner relationships.

The main finding runs against the initial hypothesis: **greater export dependence is associated with a weaker cumulative response to real depreciation**. The average response is concentrated in the one-month-lagged term. These findings are interpreted as conditional associations rather than causal effects.

## Methods

The sample covers **15 commodity groups, 10 trading partners, and 276 months from January 2003 to December 2025**. Sources include Taiwan Customs Administration, the Central Bank, DGBAS, IMF, and the 2021 Industry and Service Census.

A dynamic model includes current exchange rate changes and two monthly lags, interacted with standardized labor intensity, capital intensity, export dependence, profit margin, and production scale. Commodity–partner and calendar-month fixed effects account for persistent export-relationship differences and common monthly shocks. Standard errors are clustered by commodity–partner pair; cumulative responses are compared across lag lengths `q = 0, 1, 2`.

## Results

[View the project presentation](https://canva.link/6c8vn62ztz6s2jk) — main estimates on slide 9 and lag-length robustness checks on slide 10.

The main `q = 2` specification reports:

| Quantity | Estimate | Two-sided p-value |
| --- | ---: | ---: |
| One-month-lagged exchange rate coefficient | 0.513 | <0.001 |
| Cumulative average response, lags 0–2 | 0.262 | 0.062 |
| Cumulative export-dependence interaction, lags 0–2 | −0.144 | 0.028 |

The positive average response provides **partial support for H1**. **H2 is significant in the opposite direction**: for a 1% real depreciation, export dependence one standard deviation higher corresponds to an estimated cumulative export-growth response about 0.144 percentage points lower. The cumulative interactions with labor intensity, capital intensity, profit margin, and production scale (H3 and H4) are not statistically significant at the 5% level.

The lag-length comparison on slide 10 reports:

| Maximum lag `q` | Cumulative average response | Cumulative export-dependence interaction |
| ---: | ---: | ---: |
| 0 | −0.027 | −0.140*** |
| 1 | 0.336** | −0.132* |
| 2 | 0.262* | −0.144** |

Significance markers: * p < 0.10; ** p < 0.05; *** p < 0.01.

The cumulative average response is not significant at `q = 0`, becomes positive and significant at the 5% level at `q = 1`, and weakens in size and significance at `q = 2`. The export-dependence interaction remains negative across all three specifications, with varying significance. This supports the presentation's interpretation of export dependence as the most consistent source of heterogeneity in the lag-length comparison, in the opposite direction to H2.

## Getting Started

Use Python 3.11. From the repository root, run the models on the three included input CSV files:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install numpy pandas scipy
python baseline_fe_model.py --output-dir outputs/reproduced
```

Results are written to `outputs/reproduced/`. See the [output and paper-building guide](docs/project-documentation.md#getting-started) for the main-model identifiers, cumulative tests, descriptive tables, and LaTeX workflow.

## Documentation

- **Model reference:** [sample construction, specification, and hypotheses](docs/project-documentation.md#methods).
- **Analysis workflow:** [execution commands and output interpretation](docs/project-documentation.md#getting-started).
- **Paper building:** [XeLaTeX and Overleaf setup](docs/project-documentation.md#paper-compilation).
- **Core implementation:** [estimation code](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/baseline_fe_model.py).
- **Historical preparation:** [earlier data-processing materials](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/archived).

## Resources

- **Full paper:** [research PDF](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/paper/main.pdf), [LaTeX source](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/paper/main.tex), and [Overleaf project](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/overleaf_project).
- **Data inputs:** [exports](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/export_value.csv), [real exchange rates](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/real_exchange_rate.csv), and [commodity characteristics](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/commodity_profile_by_subindustries.csv).
- **Data definitions and sources:** [variable definitions](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/paper/tables/variable_definitions.tex).
- **Statistical results:** [saved regression outputs](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/outputs).

Paper authors: 張添恩, 蕭妘蓁, 陳歆洛, 李昀宸, 賴爾安, and 游晏宇. Prepared for econometrics coursework at National Tsing Hua University.
