#!/usr/bin/env python3
"""Build descriptive tables and figures for the paper draft."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".matplotlib"))
os.makedirs(os.environ["MPLCONFIGDIR"], exist_ok=True)

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


sys.path.insert(0, str(ROOT))

from baseline_fe_model import (  # noqa: E402
    DROP_COMMODITY_CODES,
    apply_sample_drops,
    build_estimation_sample,
    read_inputs,
    Paths,
)


TABLE_DIR = ROOT / "paper" / "tables"
FIGURE_DIR = ROOT / "paper" / "figures"


def latex_escape(value: object) -> str:
    text = str(value)
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "\\": r"\textbackslash{}",
    }
    return "".join(replacements.get(char, char) for char in text)


def write_sample_composition(export_value: pd.DataFrame) -> None:
    export = export_value.copy()
    export["commodity_code"] = export["commodity"].str.extract(r"^(\d{2})", expand=False)
    countries = sorted(export["country"].unique())
    included = sorted(export.loc[~export["commodity_code"].isin(DROP_COMMODITY_CODES), "commodity"].unique())
    excluded = sorted(export.loc[export["commodity_code"].isin(DROP_COMMODITY_CODES), "commodity"].unique())

    rows = [
        r"\begin{table}[H]",
        r"\centering",
        r"\begin{threeparttable}",
        r"\caption{Sample Composition}",
        r"\label{tab:sample_composition}",
        r"\small",
        r"\begin{tabularx}{\textwidth}{p{0.20\textwidth}X}",
        r"\toprule",
        r"Category & Included markets or commodity groups \\",
        r"\midrule",
        "Destination markets & " + latex_escape("; ".join(countries)) + r" \\",
        r"\addlinespace",
        "Included commodity groups & "
        + r"\begin{minipage}[t]{0.76\textwidth}\vspace{-0.8\baselineskip}\begin{enumerate}\setlength\itemsep{0pt}",
    ]
    rows.extend(r"\item " + latex_escape(item) for item in included)
    rows.extend(
        [
            r"\end{enumerate}\vspace{-0.8\baselineskip}\end{minipage} \\",
            r"\addlinespace",
            "Excluded commodity groups & "
            + r"\begin{minipage}[t]{0.76\textwidth}\vspace{-0.8\baselineskip}\begin{enumerate}\setlength\itemsep{0pt}",
        ]
    )
    rows.extend(r"\item " + latex_escape(item) for item in excluded)
    rows.extend(
        [
            r"\end{enumerate}\vspace{-0.8\baselineskip}\end{minipage} \\",
            r"\bottomrule",
            r"\end{tabularx}",
            r"\begin{tablenotes}",
            r"\small",
            r"\item Notes: Excluded groups are omitted because they do not satisfy the complete monthly export coverage or commodity-profile matching requirements used to form the regression sample.",
            r"\end{tablenotes}",
            r"\end{threeparttable}",
            r"\end{table}",
            "",
        ]
    )
    (TABLE_DIR / "sample_composition.tex").write_text("\n".join(rows), encoding="utf-8")


def write_variable_definitions() -> None:
    rows = [
        ("Export value", r"$EX_{ijt}$", r"Monthly export value from commodity $i$ to destination $j$ in month $t$, measured in New Taiwan dollars.", "財政部關務署 海關進出口統計"),
        ("Domestic CPI", r"$CPI^{TW}_{t}$", r"Taiwan consumer price index in month $t$, normalized to a 2010 base.", "主計總處 總體統計資料庫 - 消費者物價基本分類指數"),
        ("Foreign CPI", r"$CPI^{j}_{t}$", r"Destination-country consumer price index in month $t$, normalized to a 2010 base.", "IMF Data - Consumer Price Index"),
        ("Nominal exchange rate", r"$NER_{jt}$", r"Nominal exchange rate between the New Taiwan dollar and destination $j$'s currency.", "中央銀行 統計資料庫 - 我國與主要貿易對手通貨對美元之匯率依期間"),
        ("Real exchange rate", r"$RER_{jt}$", r"Constructed as $NER_{jt}\times CPI^j_t/CPI^{TW}_t$; higher values indicate real depreciation of the New Taiwan dollar.", "N/A (combined)"),
        ("Labor intensity", r"$L_i$", r"Persons engaged in the matched commodity-level production profile.", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("Capital intensity", r"$K_i$", r"Net assets used in the matched commodity-level production profile.", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("Profit margin", r"$PM_i$", r"$(total\ revenues-total\ expenditures)/total\ revenues$.", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("Production scale", r"$Scale_i$", r"Total value of production in the matched commodity-level production profile.", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("Export dependence", r"$ExDep_{ij}$", r"2021 annual exports for commodity-country pair $ij$ divided by total value of production for commodity $i$.", "N/A (combined)"),
    ]
    table_rows = [
        r"\begin{table}[H]",
        r"\centering",
        r"\begin{threeparttable}",
        r"\caption{Variable Definitions and Data Sources}",
        r"\label{tab:variable_definitions}",
        r"\small",
        r"\begin{tabularx}{\textwidth}{p{0.18\textwidth}p{0.13\textwidth}X p{0.25\textwidth}}",
        r"\toprule",
        r"Variable & Symbol & Definition & Data source \\",
        r"\midrule",
    ]
    for variable, symbol, definition, source in rows:
        table_rows.append(f"{latex_escape(variable)} & {symbol} & {definition} & {latex_escape(source)} \\\\")
    table_rows.extend(
        [
            r"\bottomrule",
            r"\end{tabularx}",
            r"\end{threeparttable}",
            r"\end{table}",
            "",
        ]
    )
    (TABLE_DIR / "variable_definitions.tex").write_text("\n".join(table_rows), encoding="utf-8")


def write_descriptive_statistics(sample: pd.DataFrame) -> None:
    desc = pd.DataFrame(
        {
            "Export growth (%)": sample["dlog_exports"] * 100,
            "RER growth (%)": sample["dlog_rer"] * 100,
            "Export dependence": sample["exdep_2021"],
            "Labor (thousand persons)": sample["persons_engaged"] / 1_000,
            "Capital (NT$ trillion)": sample["net_assets_used"] / 1_000_000_000,
            "Profit margin": sample["profit_margin"],
            "Production (NT$ trillion)": sample["total_value_production"] / 1_000_000_000,
        }
    )
    stats = desc.agg(["mean", "std", "min", "median", "max"]).T

    rows = [
        r"\begin{table}[H]",
        r"\centering",
        r"\begin{threeparttable}",
        r"\caption{Descriptive Statistics}",
        r"\label{tab:descriptive_statistics}",
        r"\small",
        r"\begin{tabularx}{\textwidth}{Xrrrrr}",
        r"\toprule",
        r"Variable & Mean & Std. dev. & Min. & Median & Max. \\",
        r"\midrule",
    ]
    for variable, row in stats.iterrows():
        rows.append(
            f"{latex_escape(variable)} & {row['mean']:,.3f} & {row['std']:,.3f} & "
            f"{row['min']:,.3f} & {row['median']:,.3f} & {row['max']:,.3f} \\\\"
        )
    rows.extend(
        [
            r"\bottomrule",
            r"\end{tabularx}",
            r"\begin{tablenotes}",
            r"\small",
            r"\item Notes: Statistics are computed on the regression sample of 41,250 commodity-country-month observations. Export and real exchange rate growth are monthly log changes multiplied by 100. Monetary variables from the production profile are reported in NT\$ trillion.",
            r"\end{tablenotes}",
            r"\end{threeparttable}",
            r"\end{table}",
            "",
        ]
    )
    (TABLE_DIR / "descriptive_statistics.tex").write_text("\n".join(rows), encoding="utf-8")


def write_commodity_profile_appendix(commodity_profile: pd.DataFrame) -> None:
    profile = commodity_profile.copy()
    profile["commodity_code"] = profile["commodity_code"].astype(str).str.zfill(2)
    profile["included_in_regression"] = profile["commodity_code"].map(
        lambda code: "No" if code in DROP_COMMODITY_CODES else "Yes"
    )
    profile["match_summary"] = profile.apply(
        lambda row: "No matching industry profile"
        if int(row["matched_subindustry_count"]) == 0
        else row["subindustries_zh"],
        axis=1,
    )

    rows = [
        r"\begin{center}",
        r"\scriptsize",
        r"\begin{longtable}{p{0.27\textwidth}p{0.12\textwidth}p{0.13\textwidth}p{0.40\textwidth}}",
        r"\caption{Commodity-Profile Matching Summary}\label{tab:commodity_profile_matching}\\",
        r"\toprule",
        r"Commodity group & In regression & Matched count & Matched subindustries or status \\",
        r"\midrule",
        r"\endfirsthead",
        r"\caption[]{Commodity-Profile Matching Summary (continued)}\\",
        r"\toprule",
        r"Commodity group & In regression & Matched count & Matched subindustries or status \\",
        r"\midrule",
        r"\endhead",
        r"\midrule",
        r"\multicolumn{4}{r}{Continued on next page}\\",
        r"\endfoot",
        r"\bottomrule",
        r"\endlastfoot",
    ]
    for _, row in profile.sort_values("commodity_code").iterrows():
        rows.append(
            f"{latex_escape(row['commodity'])} & "
            f"{latex_escape(row['included_in_regression'])} & "
            f"{int(row['matched_subindustry_count'])} & "
            f"{latex_escape(row['match_summary'])} \\\\"
        )
    rows.extend(
        [
            r"\end{longtable}",
            r"\end{center}",
            "",
        ]
    )
    (TABLE_DIR / "commodity_profile_matching.tex").write_text("\n".join(rows), encoding="utf-8")


def write_export_dependence_figure(sample: pd.DataFrame) -> None:
    pair_sample = sample[["pair", "exdep_2021"]].drop_duplicates()
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    ax.hist(pair_sample["exdep_2021"], bins=25, color="#4477AA", edgecolor="white", linewidth=0.8)
    ax.set_xlabel("2021 export dependence")
    ax.set_ylabel("Commodity-country pairs")
    ax.set_title("Distribution of Export Dependence")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "export_dependence_distribution.pdf")
    plt.close(fig)


def main() -> None:
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    paths = Paths(
        export_value=str(ROOT / "export_value.csv"),
        real_exchange_rate=str(ROOT / "real_exchange_rate.csv"),
        commodity_profile=str(ROOT / "commodity_profile_by_subindustries.csv"),
        output_dir=str(ROOT / "outputs"),
    )
    export_value_raw, real_exchange_rate, commodity_profile_raw = read_inputs(paths)
    write_sample_composition(export_value_raw)
    write_variable_definitions()
    write_commodity_profile_appendix(commodity_profile_raw)

    export_value, commodity_profile = apply_sample_drops(export_value_raw, commodity_profile_raw)
    sample = build_estimation_sample(export_value, real_exchange_rate, commodity_profile)
    write_descriptive_statistics(sample)
    write_export_dependence_figure(sample)


if __name__ == "__main__":
    main()
