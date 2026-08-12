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
from matplotlib import font_manager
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
        r"\caption{樣本組成}",
        r"\label{tab:sample_composition}",
        r"\scriptsize",
        r"\begin{tabularx}{\textwidth}{p{0.20\textwidth}X}",
        r"\toprule",
        r"類別 & 貿易對象國或商品群 \\",
        r"\midrule",
        "貿易對象國 & " + latex_escape("；".join(countries)) + r" \\",
        r"\addlinespace",
        "納入樣本之商品群 & "
        + r"\begin{minipage}[t]{\linewidth}\vspace{-0.8\baselineskip}\begin{enumerate}\setlength\itemsep{0pt}",
    ]
    rows.extend(r"\item " + latex_escape(item) for item in included)
    rows.extend(
        [
            r"\end{enumerate}\vspace{-0.8\baselineskip}\end{minipage} \\",
            r"\addlinespace",
            "排除之商品群 & "
            + r"\begin{minipage}[t]{\linewidth}\vspace{-0.8\baselineskip}\begin{enumerate}\setlength\itemsep{0pt}",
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
            r"\item 註：排除之商品群未同時滿足完整月資料覆蓋與商品特徵資料對應之要求，因此未納入迴歸樣本。",
            r"\end{tablenotes}",
            r"\end{threeparttable}",
            r"\end{table}",
            "",
        ]
    )
    (TABLE_DIR / "sample_composition.tex").write_text("\n".join(rows), encoding="utf-8")


def write_variable_definitions() -> None:
    rows = [
        ("出口值", r"$EX_{ijt}$", r"商品 $i$ 於月份 $t$ 出口至貿易對象國 $j$ 之月出口值，以新臺幣計價。", "財政部關務署 海關進出口統計"),
        ("本國 CPI", r"$CPI^{TW}_{t}$", r"臺灣月份 $t$ 之消費者物價指數，以 2010 年為基期。", "主計總處 總體統計資料庫 - 消費者物價基本分類指數"),
        ("外國 CPI", r"$CPI^{j}_{t}$", r"貿易對象國 $j$ 於月份 $t$ 之消費者物價指數，以 2010 年為基期。", "IMF Data - Consumer Price Index"),
        ("名目匯率", r"$NER_{jt}$", r"新臺幣與貿易對象國 $j$ 貨幣之名目匯率。", "中央銀行 統計資料庫 - 我國與主要貿易對手通貨對美元之匯率依期間"),
        ("實質匯率", r"$RER_{jt}$", r"由 $NER_{jt}\times CPI^j_t/CPI^{TW}_t$ 建構；數值上升代表新臺幣相對於貿易對象國貨幣實質貶值。", "不適用（合併建構）"),
        ("勞動密集度", r"$L_i$", r"商品特徵資料中對應產業之從業員工人數。", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("資本密集度", r"$K_i$", r"商品特徵資料中對應產業之使用資產淨額。", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("利潤率", r"$PM_i$", r"（總收入 - 總支出）/ 總收入。", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("生產規模", r"$Scale_i$", r"商品特徵資料中對應產業之生產總額。", "主計總處 110年普查統計表 - 工業及服務業企業單位經營概況"),
        ("出口依賴程度", r"$ExDep_{ij}$", r"商品–貿易對象國組合 $ij$ 之 2021 年出口值除以商品 $i$ 之生產總額。", "不適用（合併建構）"),
    ]
    table_rows = [
        r"\begin{table}[H]",
        r"\centering",
        r"\begin{threeparttable}",
        r"\caption{變數定義與資料來源}",
        r"\label{tab:variable_definitions}",
        r"\small",
        r"\begin{tabularx}{\textwidth}{p{0.18\textwidth}p{0.13\textwidth}X p{0.25\textwidth}}",
        r"\toprule",
        r"變數 & 符號 & 定義 & 資料來源 \\",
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
            "出口成長率（%）": sample["dlog_exports"] * 100,
            "實質匯率變動率（%）": sample["dlog_rer"] * 100,
            "出口依賴程度": sample["exdep_2021"],
            "勞動（千人）": sample["persons_engaged"] / 1_000,
            "資本（兆元）": sample["net_assets_used"] / 1_000_000_000,
            "利潤率": sample["profit_margin"],
            "生產規模（兆元）": sample["total_value_production"] / 1_000_000_000,
        }
    )
    stats = desc.agg(["mean", "std", "min", "median", "max"]).T

    rows = [
        r"\begin{table}[H]",
        r"\centering",
        r"\begin{threeparttable}",
        r"\caption{敘述統計}",
        r"\label{tab:descriptive_statistics}",
        r"\small",
        r"\begin{tabularx}{\textwidth}{Xrrrrr}",
        r"\toprule",
        r"變數 & 平均數 & 標準差 & 最小值 & 中位數 & 最大值 \\",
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
            r"\item 註：統計量以 41,250 筆商品–貿易對象國–月份迴歸樣本計算。出口成長率與實質匯率變動率為月對數差乘以 100。商品特徵資料中的金額變數以新臺幣兆元表示。",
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
        lambda row: "無可對應之產業特徵資料"
        if int(row["matched_subindustry_count"]) == 0
        else row["subindustries_zh"],
        axis=1,
    )

    rows = [
        r"\begin{center}",
        r"\scriptsize",
        r"\begin{longtable}{@{}p{0.24\textwidth}p{0.10\textwidth}p{0.10\textwidth}p{0.42\textwidth}@{}}",
        r"\caption{商品特徵對應摘要}\label{tab:commodity_profile_matching}\\",
        r"\toprule",
        r"商品群 & 納入迴歸 & 對應數 & 對應次產業或狀態 \\",
        r"\midrule",
        r"\endfirsthead",
        r"\caption[]{商品特徵對應摘要（續）}\\",
        r"\toprule",
        r"商品群 & 納入迴歸 & 對應數 & 對應次產業或狀態 \\",
        r"\midrule",
        r"\endhead",
        r"\midrule",
        r"\multicolumn{4}{r}{續下頁}\\",
        r"\endfoot",
        r"\bottomrule",
        r"\endlastfoot",
    ]
    for _, row in profile.sort_values("commodity_code").iterrows():
        rows.append(
            f"{latex_escape(row['commodity'])} & "
            f"{'是' if row['included_in_regression'] == 'Yes' else '否'} & "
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
    cjk_font_path = "/System/Library/Fonts/STHeiti Medium.ttc"
    cjk_font = font_manager.FontProperties(fname=cjk_font_path) if os.path.exists(cjk_font_path) else None

    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    ax.hist(pair_sample["exdep_2021"], bins=25, color="#4477AA", edgecolor="white", linewidth=0.8)
    ax.set_xlabel("2021年出口依賴程度", fontproperties=cjk_font)
    ax.set_ylabel("商品–貿易對象國組合數", fontproperties=cjk_font)
    ax.set_title("出口依賴程度分布", fontproperties=cjk_font)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "export_dependence_distribution.png", dpi=300)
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
