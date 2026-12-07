# Project Documentation for NTHU-1142-Econometrics

This guide contains detailed methods, operating instructions, and reproduction notes moved out of the portfolio README. For the three course projects, research descriptions and reported results follow the linked presentation; execution instructions describe the current repository implementation.

[Return to the README](../README.md)

## Methods

The sample covers **15 core commodity groups**, **10 core trading partners**, and **276 months from January 2003 to December 2025**. Commodity groups are excluded when they lack complete monthly coverage or a corresponding set of commodity characteristics.

- **Data sources:** export values from Taiwan Customs Administration; exchange rate and price data from the Central Bank, DGBAS, and IMF; commodity characteristics from the 2021 Industry and Service Census.
- **Heterogeneity:** real exchange rate changes are interacted with standardized indicators of labor intensity, capital intensity, export dependence, profit margin, and production scale.
- **Main specification:** a dynamic model with current, one-month-lagged, and two-month-lagged exchange rate changes and their interactions, measuring the cumulative response over a three-month window.
- **Fixed effects:** commodity–partner effects account for persistent differences between export relationships; calendar-month effects account for common monthly shocks. Standard errors are clustered by commodity–partner pair.
- **Hypotheses:** positive cumulative exchange rate transmission; stronger transmission with greater export dependence or supply capacity; and weaker transmission with higher profit margins.

## Results

[View the project presentation on Canva](https://canva.link/6c8vn62ztz6s2jk) — main estimates on slide 9 and lag-length robustness checks on slide 10.

The main model finds a delayed average response and a negative association between export dependence and cumulative exchange rate sensitivity:

| Quantity in the main model | Estimate | Two-sided p-value |
| --- | ---: | ---: |
| Current exchange rate coefficient | −0.158 | 0.280 |
| One-month-lagged coefficient | 0.513 | <0.001 |
| Two-month-lagged coefficient | −0.094 | 0.467 |
| Cumulative average response, lags 0–2 | 0.262 | 0.062 |
| Cumulative export-dependence interaction, lags 0–2 | −0.144 | 0.028 |

The presentation interprets these results as follows:

- **H1, partially supported:** the positive response is concentrated in the one-month-lagged term. The cumulative average response is positive but only significant at the 10% level in the main model.
- **H2, significant in the opposite direction:** for a 1% real depreciation, a commodity–partner pair with export dependence one standard deviation higher has an estimated cumulative export-growth response about **0.144 percentage points lower**.
- **H3 and H4, not supported by statistically significant cumulative effects:** labor intensity, capital intensity, profit margin, and production scale do not show significant cumulative interactions at the 5% level.

The lag-length comparison on slide 10 reports:

| Maximum lag `q` | Cumulative average response | Cumulative export-dependence interaction |
| ---: | ---: | ---: |
| 0 | −0.027 | −0.140*** |
| 1 | 0.336** | −0.132* |
| 2 | 0.262* | −0.144** |

Significance markers: * p < 0.10; ** p < 0.05; *** p < 0.01.

The cumulative average response is not significant at `q = 0`, becomes positive and significant at the 5% level at `q = 1`, and weakens in size and significance at `q = 2`. The export-dependence interaction remains negative across all three specifications, with varying significance. This supports the presentation's interpretation of export dependence as the most consistent source of heterogeneity in the lag-length comparison, in the opposite direction to H2.

These findings describe conditional associations rather than causal effects.

## Getting Started

Use Python 3.11. From the repository root, install the estimation dependencies and run the models on the three included input CSV files:

```bash
git clone https://github.com/TienEnChang/NTHU-1142-Econometrics.git
cd NTHU-1142-Econometrics
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install numpy pandas scipy
python baseline_fe_model.py --output-dir outputs/reproduced
```

The command writes coefficient tables, model summaries, comparisons, and cumulative-effect tests to `outputs/reproduced/`. Use `fe_model_coefficients.csv`, `fe_model_summary.csv`, and `j_curve_linear_tests.csv` for the main results; the separately named `baseline_fe_*` files describe the static specification.

To regenerate descriptive paper tables and the export-dependence figure:

```bash
python -m pip install matplotlib
python paper/build_empirical_docs.py
```

This second script updates descriptive assets under `paper/`; it does not regenerate the regression-results tables. For the paper, open the included PDF or upload `overleaf_project.zip` to Overleaf and compile `main.tex` with XeLaTeX.

## Resources

- [Research paper](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/paper/main.pdf) and [LaTeX source](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/paper/main.tex)
- [Estimation implementation](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/baseline_fe_model.py) and [saved outputs](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/outputs)
- [Variable definitions and data sources](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/paper/tables/variable_definitions.tex): Taiwan Customs Administration, DGBAS, the Central Bank, and IMF CPI data
- [Overleaf project](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/overleaf_project)
- [Earlier data preparation materials](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/archived) and [earlier English paper draft](https://github.com/TienEnChang/NTHU-1142-Econometrics/tree/master/paper_EN_old_draft)

Paper authors: 張添恩, 蕭妘蓁, 陳歆洛, 李昀宸, 賴爾安, and 游晏宇. Prepared in the context of econometrics coursework at National Tsing Hua University.

## Paper Compilation

The `overleaf_project/` folder and `overleaf_project.zip` provide the paper project. Upload either to Overleaf and compile `main.tex` with XeLaTeX. The included `latexmkrc` configures latexmk to use XeLaTeX automatically. The existing folder-level README remains available with these instructions.

## Existing Project Notes

This repository had no root README at the reviewed source snapshot. The existing [Overleaf instructions](https://github.com/TienEnChang/NTHU-1142-Econometrics/blob/master/overleaf_project/README.md) remain a separate guide to compiling the paper.
