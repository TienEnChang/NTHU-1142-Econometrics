#!/usr/bin/env python3
"""Estimate exchange-rate transmission fixed-effects models.

Baseline specification:
    dlog(EX_ijt) =
        beta_0 dlog(RER_jt)
      + beta_L z(L_i) * dlog(RER_jt)
      + beta_K z(K_i) * dlog(RER_jt)
      + beta_PM z(ProfitMargin_i) * dlog(RER_jt)
      + beta_Scale z(Scale_i) * dlog(RER_jt)
      + beta_ExDep z(ExDep_ij) * dlog(RER_jt)
      + commodity-country FE
      + month FE
      + error_ijt

where ExDep_ij is 2021 annual exports_ij / total_value_production_i and
RER_jt is the project's real_exchange_rate.
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


DROP_COMMODITY_CODES = {"03", "05", "12", "14", "19", "21"}

FACTOR_COLUMNS = [
    "persons_engaged",
    "net_assets_used",
    "profit_margin",
    "total_value_production",
    "exdep_2021",
]

COEFFICIENT_LABELS = {
    "dlog_rer": "dlog(real_exchange_rate)",
    "dlog_rer_l1": "dlog(real_exchange_rate), lag 1",
    "dlog_rer_l2": "dlog(real_exchange_rate), lag 2",
    "int_persons_engaged": "z(persons_engaged) x dlog(RER)",
    "int_net_assets_used": "z(net_assets_used) x dlog(RER)",
    "int_profit_margin": "z(ProfitMargin) x dlog(RER)",
    "int_total_value_production": "z(total_value_production) x dlog(RER)",
    "int_exdep_2021": "z(ExDep_2021) x dlog(RER)",
    "int_l1_persons_engaged": "z(persons_engaged) x dlog(RER), lag 1",
    "int_l1_net_assets_used": "z(net_assets_used) x dlog(RER), lag 1",
    "int_l1_profit_margin": "z(ProfitMargin) x dlog(RER), lag 1",
    "int_l1_total_value_production": "z(total_value_production) x dlog(RER), lag 1",
    "int_l1_exdep_2021": "z(ExDep_2021) x dlog(RER), lag 1",
    "int_l2_persons_engaged": "z(persons_engaged) x dlog(RER), lag 2",
    "int_l2_net_assets_used": "z(net_assets_used) x dlog(RER), lag 2",
    "int_l2_profit_margin": "z(ProfitMargin) x dlog(RER), lag 2",
    "int_l2_total_value_production": "z(total_value_production) x dlog(RER), lag 2",
    "int_l2_exdep_2021": "z(ExDep_2021) x dlog(RER), lag 2",
}

MODEL_SPECS = {
    "rer_only_pair_month": {
        "label": "RER-only Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer",
        ],
        "absorb": ["pair", "month"],
    },
    "baseline_pair_month": {
        "label": "Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer",
            "int_persons_engaged",
            "int_net_assets_used",
            "int_profit_margin",
            "int_total_value_production",
            "int_exdep_2021",
        ],
        "absorb": ["pair", "month"],
    },
    "lag1_baseline_pair_month": {
        "label": "Lag-1 Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer_l1",
            "int_l1_persons_engaged",
            "int_l1_net_assets_used",
            "int_l1_profit_margin",
            "int_l1_total_value_production",
            "int_l1_exdep_2021",
        ],
        "absorb": ["pair", "month"],
    },
    "j_curve_pair_month": {
        "label": "J-curve Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
        ],
        "absorb": ["pair", "month"],
    },
    "j_curve_full_pair_month": {
        "label": "Full J-curve Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
            "int_persons_engaged",
            "int_l1_persons_engaged",
            "int_net_assets_used",
            "int_l1_net_assets_used",
            "int_profit_margin",
            "int_l1_profit_margin",
            "int_total_value_production",
            "int_l1_total_value_production",
            "int_exdep_2021",
            "int_l1_exdep_2021",
        ],
        "absorb": ["pair", "month"],
    },
    "lag2_pair_month": {
        "label": "Lag-2 Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer_l2",
        ],
        "absorb": ["pair", "month"],
    },
    "lag2_full_pair_month": {
        "label": "Full Lag-2 Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer_l2",
            "int_l2_persons_engaged",
            "int_l2_net_assets_used",
            "int_l2_profit_margin",
            "int_l2_total_value_production",
            "int_l2_exdep_2021",
        ],
        "absorb": ["pair", "month"],
    },
    "j_curve_012_pair_month": {
        "label": "J-curve 0-2 Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
            "dlog_rer_l2",
        ],
        "absorb": ["pair", "month"],
    },
    "j_curve_012_full_pair_month": {
        "label": "Full J-curve 0-2 Pair FE + month FE",
        "fixed_effects": "commodity-country FE + month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
            "dlog_rer_l2",
            "int_persons_engaged",
            "int_l1_persons_engaged",
            "int_l2_persons_engaged",
            "int_net_assets_used",
            "int_l1_net_assets_used",
            "int_l2_net_assets_used",
            "int_profit_margin",
            "int_l1_profit_margin",
            "int_l2_profit_margin",
            "int_total_value_production",
            "int_l1_total_value_production",
            "int_l2_total_value_production",
            "int_exdep_2021",
            "int_l1_exdep_2021",
            "int_l2_exdep_2021",
        ],
        "absorb": ["pair", "month"],
    },
    "pair_commodity_month": {
        "label": "Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer",
            "int_persons_engaged",
            "int_net_assets_used",
            "int_profit_margin",
            "int_total_value_production",
            "int_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "lag1_pair_commodity_month": {
        "label": "Lag-1 Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer_l1",
            "int_l1_persons_engaged",
            "int_l1_net_assets_used",
            "int_l1_profit_margin",
            "int_l1_total_value_production",
            "int_l1_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "j_curve_pair_commodity_month": {
        "label": "J-curve Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "j_curve_full_pair_commodity_month": {
        "label": "Full J-curve Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
            "int_persons_engaged",
            "int_l1_persons_engaged",
            "int_net_assets_used",
            "int_l1_net_assets_used",
            "int_profit_margin",
            "int_l1_profit_margin",
            "int_total_value_production",
            "int_l1_total_value_production",
            "int_exdep_2021",
            "int_l1_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "lag2_pair_commodity_month": {
        "label": "Lag-2 Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer_l2",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "lag2_full_pair_commodity_month": {
        "label": "Full Lag-2 Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer_l2",
            "int_l2_persons_engaged",
            "int_l2_net_assets_used",
            "int_l2_profit_margin",
            "int_l2_total_value_production",
            "int_l2_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "j_curve_012_pair_commodity_month": {
        "label": "J-curve 0-2 Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
            "dlog_rer_l2",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "j_curve_012_full_pair_commodity_month": {
        "label": "Full J-curve 0-2 Pair FE + commodity-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE",
        "regressors": [
            "dlog_rer",
            "dlog_rer_l1",
            "dlog_rer_l2",
            "int_persons_engaged",
            "int_l1_persons_engaged",
            "int_l2_persons_engaged",
            "int_net_assets_used",
            "int_l1_net_assets_used",
            "int_l2_net_assets_used",
            "int_profit_margin",
            "int_l1_profit_margin",
            "int_l2_profit_margin",
            "int_total_value_production",
            "int_l1_total_value_production",
            "int_l2_total_value_production",
            "int_exdep_2021",
            "int_l1_exdep_2021",
            "int_l2_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month"],
    },
    "saturated_pair_commodity_month_country_month": {
        "label": "Pair FE + commodity-month FE + country-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE + country-month FE",
        "regressors": [
            "int_persons_engaged",
            "int_net_assets_used",
            "int_profit_margin",
            "int_total_value_production",
            "int_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month", "country_month"],
    },
    "j_curve_full_saturated_pair_commodity_month_country_month": {
        "label": "Full J-curve Pair FE + commodity-month FE + country-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE + country-month FE",
        "regressors": [
            "int_persons_engaged",
            "int_l1_persons_engaged",
            "int_net_assets_used",
            "int_l1_net_assets_used",
            "int_profit_margin",
            "int_l1_profit_margin",
            "int_total_value_production",
            "int_l1_total_value_production",
            "int_exdep_2021",
            "int_l1_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month", "country_month"],
    },
    "lag1_saturated_pair_commodity_month_country_month": {
        "label": "Lag-1 Pair FE + commodity-month FE + country-month FE",
        "fixed_effects": "commodity-country FE + commodity-month FE + country-month FE",
        "regressors": [
            "int_l1_persons_engaged",
            "int_l1_net_assets_used",
            "int_l1_profit_margin",
            "int_l1_total_value_production",
            "int_l1_exdep_2021",
        ],
        "absorb": ["pair", "commodity_month", "country_month"],
    },
}


@dataclass
class AbsorbedModelResult:
    params: pd.Series
    bse: pd.Series
    tvalues: pd.Series
    pvalues: pd.Series
    covariance: pd.DataFrame
    nobs: int
    df_resid: int
    cluster_count: int
    rsquared: float
    absorbed_fe_count: int


@dataclass
class Paths:
    export_value: str
    real_exchange_rate: str
    commodity_profile: str
    output_dir: str


def commodity_code(series: pd.Series) -> pd.Series:
    return series.str.extract(r"^(\d{2})", expand=False)


def read_inputs(paths: Paths) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    export_value = pd.read_csv(paths.export_value, encoding="utf-8-sig")
    real_exchange_rate = pd.read_csv(paths.real_exchange_rate, encoding="utf-8-sig")
    commodity_profile = pd.read_csv(paths.commodity_profile, encoding="utf-8-sig")
    return export_value, real_exchange_rate, commodity_profile


def apply_sample_drops(export_value: pd.DataFrame, commodity_profile: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    export_value = export_value.copy()
    commodity_profile = commodity_profile.copy()
    export_value["commodity_code"] = commodity_code(export_value["commodity"])
    commodity_profile["commodity_code_str"] = commodity_code(commodity_profile["commodity"])

    export_value = export_value[~export_value["commodity_code"].isin(DROP_COMMODITY_CODES)].copy()
    commodity_profile = commodity_profile[~commodity_profile["commodity_code_str"].isin(DROP_COMMODITY_CODES)].copy()
    return export_value, commodity_profile


def audit_balanced_export_panel(export_value: pd.DataFrame) -> dict[str, int]:
    commodities = sorted(export_value["commodity"].unique())
    countries = sorted(export_value["country"].unique())
    months = sorted(export_value["month"].unique())
    full_panel_size = len(commodities) * len(countries) * len(months)
    return {
        "export_rows": len(export_value),
        "commodities": len(commodities),
        "countries": len(countries),
        "months": len(months),
        "expected_balanced_rows": full_panel_size,
        "missing_export_cells": full_panel_size - len(export_value),
    }


def build_estimation_sample(
    export_value: pd.DataFrame,
    real_exchange_rate: pd.DataFrame,
    commodity_profile: pd.DataFrame,
) -> pd.DataFrame:
    profile = commodity_profile.copy()
    profile["profit_margin"] = (
        profile["total_revenues"] - profile["total_expenditures"]
    ) / profile["total_revenues"]

    exports_2021 = (
        export_value[export_value["month"].str.startswith("2021-")]
        .groupby(["commodity", "country"], as_index=False)["新臺幣(千元)"]
        .sum()
        .rename(columns={"新臺幣(千元)": "exports_2021"})
    )
    months_2021 = (
        export_value[export_value["month"].str.startswith("2021-")]
        .groupby(["commodity", "country"], as_index=False)
        .size()
        .rename(columns={"size": "months_2021"})
    )
    exports_2021 = exports_2021.merge(months_2021, on=["commodity", "country"], how="left")

    rer_changes = real_exchange_rate[["country", "month", "real_exchange_rate"]].copy()
    rer_changes["date"] = pd.to_datetime(rer_changes["month"] + "-01")
    rer_changes = rer_changes.sort_values(["country", "date"]).copy()
    rer_changes["dlog_rer"] = rer_changes.groupby("country")["real_exchange_rate"].transform(
        lambda s: np.log(s).diff()
    )
    rer_changes["dlog_rer_l1"] = rer_changes.groupby("country")["dlog_rer"].shift(1)
    rer_changes["dlog_rer_l2"] = rer_changes.groupby("country")["dlog_rer"].shift(2)

    df = export_value.merge(
        rer_changes[["country", "month", "real_exchange_rate", "dlog_rer", "dlog_rer_l1", "dlog_rer_l2"]],
        on=["country", "month"],
        how="inner",
        validate="many_to_one",
    )
    df = df.merge(
        profile[
            [
                "commodity",
                "persons_engaged",
                "net_assets_used",
                "profit_margin",
                "total_value_production",
            ]
        ],
        on="commodity",
        how="left",
        validate="many_to_one",
    )
    df = df.merge(exports_2021, on=["commodity", "country"], how="left", validate="many_to_one")
    df["exdep_2021"] = df["exports_2021"] / df["total_value_production"]

    df["date"] = pd.to_datetime(df["month"] + "-01")
    df = df.sort_values(["commodity", "country", "date"]).copy()
    df["pair"] = df["commodity"] + "|" + df["country"]

    previous_date = df.groupby(["commodity", "country"])["date"].shift()
    month_gap = (df["date"].dt.year - previous_date.dt.year) * 12 + (
        df["date"].dt.month - previous_date.dt.month
    )
    lag_exports = df.groupby(["commodity", "country"])["新臺幣(千元)"].shift()
    df["dlog_exports"] = np.where(
        month_gap.eq(1),
        np.log(df["新臺幣(千元)"]) - np.log(lag_exports),
        np.nan,
    )

    df = df.dropna(subset=["dlog_exports", "dlog_rer", *FACTOR_COLUMNS]).copy()
    df["commodity_month"] = df["commodity"] + "|" + df["month"]
    df["country_month"] = df["country"] + "|" + df["month"]
    for column in FACTOR_COLUMNS:
        standardized = (df[column] - df[column].mean()) / df[column].std()
        df[f"z_{column}"] = standardized
        df[f"int_{column}"] = standardized * df["dlog_rer"]
        df[f"int_l1_{column}"] = standardized * df["dlog_rer_l1"]
        df[f"int_l2_{column}"] = standardized * df["dlog_rer_l2"]

    return df


def absorb_fixed_effects(
    values: np.ndarray,
    groups: list[np.ndarray],
    tolerance: float = 1e-10,
) -> np.ndarray:
    """Absorb commuting fixed effects in one pass (complete balanced panel)."""
    residualized = values.astype(float, copy=True)
    scale = np.maximum(1.0, np.max(np.abs(residualized), axis=0))

    for group in groups:
        frame = pd.DataFrame(residualized)
        frame["_group"] = group
        means = frame.groupby("_group", sort=False).transform("mean").to_numpy()
        residualized -= means

    # A later projection must not reintroduce an earlier fixed effect.
    for group in groups:
        frame = pd.DataFrame(residualized)
        frame["_group"] = group
        means = frame.groupby("_group", sort=False).mean().to_numpy()
        if not np.all(np.abs(means) <= tolerance * scale):
            raise RuntimeError(
                "Single-pass fixed-effect absorption failed: group means are not zero."
            )

    return residualized


def absorbed_fe_rank(sample: pd.DataFrame, absorb_columns: list[str]) -> int:
    if not absorb_columns:
        return 0

    levels: list[tuple[str, object]] = []
    for column in absorb_columns:
        levels.extend((column, value) for value in pd.unique(sample[column]))
    parent = {level: level for level in levels}

    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(left, right) -> None:
        left_root = find(left)
        right_root = find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for row in sample[absorb_columns].itertuples(index=False, name=None):
        first = (absorb_columns[0], row[0])
        for column, value in zip(absorb_columns[1:], row[1:]):
            union(first, (column, value))

    components = len({find(level) for level in levels})
    return len(levels) - components


def estimate_model(sample: pd.DataFrame, regressors: list[str], absorb_columns: list[str]) -> AbsorbedModelResult:
    columns = ["dlog_exports", *regressors]
    sample = sample.dropna(subset=columns).copy()
    groups = [sample[column].to_numpy() for column in absorb_columns]
    residualized = absorb_fixed_effects(sample[columns].to_numpy(), groups)
    y = residualized[:, 0]
    x = residualized[:, 1:]

    xtx_inv = np.linalg.pinv(x.T @ x)
    beta = xtx_inv @ x.T @ y
    residuals = y - x @ beta

    cluster = sample["pair"].to_numpy()
    meat = np.zeros((len(regressors), len(regressors)))
    for cluster_id in pd.unique(cluster):
        idx = cluster == cluster_id
        xu = x[idx].T @ residuals[idx]
        meat += np.outer(xu, xu)

    nobs = len(sample)
    absorbed_rank = absorbed_fe_rank(sample, absorb_columns)
    df_resid = nobs - absorbed_rank - len(regressors)
    cluster_count = sample["pair"].nunique()
    finite_sample = (cluster_count / (cluster_count - 1)) * ((nobs - 1) / df_resid)
    covariance = finite_sample * xtx_inv @ meat @ xtx_inv
    std_errors = np.sqrt(np.diag(covariance))
    tvalues = beta / std_errors
    pvalues = 2 * stats.t.sf(np.abs(tvalues), df=cluster_count - 1)
    rsquared = 1 - float(residuals.T @ residuals) / float(y.T @ y)

    index = pd.Index(regressors)
    return AbsorbedModelResult(
        params=pd.Series(beta, index=index),
        bse=pd.Series(std_errors, index=index),
        tvalues=pd.Series(tvalues, index=index),
        pvalues=pd.Series(pvalues, index=index),
        covariance=pd.DataFrame(covariance, index=index, columns=index),
        nobs=nobs,
        df_resid=df_resid,
        cluster_count=cluster_count,
        rsquared=rsquared,
        absorbed_fe_count=absorbed_rank,
    )


def estimate_models(sample: pd.DataFrame) -> dict[str, object]:
    return {
        name: estimate_model(sample, spec["regressors"], spec["absorb"])
        for name, spec in MODEL_SPECS.items()
    }


def coefficient_table(model, model_name: str) -> pd.DataFrame:
    rows = []
    for term, label in COEFFICIENT_LABELS.items():
        if term not in model.params:
            continue
        rows.append(
            {
                "model": model_name,
                "model_label": MODEL_SPECS[model_name]["label"],
                "term": term,
                "label": label,
                "coefficient": model.params[term],
                "std_error": model.bse[term],
                "t_stat": model.tvalues[term],
                "p_value": model.pvalues[term],
            }
        )
    return pd.DataFrame(rows)


def model_summary_row(model_name: str, sample: pd.DataFrame, model) -> dict[str, object]:
    model_sample = sample.dropna(subset=["dlog_exports", *MODEL_SPECS[model_name]["regressors"]])
    return {
        "model": model_name,
        "model_label": MODEL_SPECS[model_name]["label"],
        "fixed_effects": MODEL_SPECS[model_name]["fixed_effects"],
        "regression_observations": int(model.nobs),
        "regression_commodities": model_sample["commodity"].nunique(),
        "regression_countries": model_sample["country"].nunique(),
        "regression_pairs": model_sample["pair"].nunique(),
        "regression_months": model_sample["month"].nunique(),
        "first_regression_month": model_sample["month"].min(),
        "last_regression_month": model_sample["month"].max(),
        "r_squared": model.rsquared,
        "df_resid": model.df_resid,
        "absorbed_fe_rank": model.absorbed_fe_count,
    }


def comparison_table(models: dict[str, object]) -> pd.DataFrame:
    rows = []
    for model_name, model in models.items():
        for term, label in COEFFICIENT_LABELS.items():
            rows.append(
                {
                    "model": model_name,
                    "model_label": MODEL_SPECS[model_name]["label"],
                    "term": term,
                    "label": label,
                    "coefficient": model.params.get(term, np.nan),
                    "std_error": model.bse.get(term, np.nan),
                    "p_value": model.pvalues.get(term, np.nan),
                }
            )
    return pd.DataFrame(rows)


def linear_test_rows(models: dict[str, object]) -> pd.DataFrame:
    tests = [
        (
            "cumulative_average_rer_effect",
            "dlog(RER_t) + dlog(RER_t-1)",
            ["dlog_rer", "dlog_rer_l1"],
        ),
        (
            "cumulative_0_2_average_rer_effect",
            "dlog(RER_t) + dlog(RER_t-1) + dlog(RER_t-2)",
            ["dlog_rer", "dlog_rer_l1", "dlog_rer_l2"],
        ),
        (
            "cumulative_persons_engaged_interaction",
            "z(persons_engaged) x [dlog(RER_t) + dlog(RER_t-1)]",
            ["int_persons_engaged", "int_l1_persons_engaged"],
        ),
        (
            "cumulative_0_2_persons_engaged_interaction",
            "z(persons_engaged) x [dlog(RER_t) + dlog(RER_t-1) + dlog(RER_t-2)]",
            ["int_persons_engaged", "int_l1_persons_engaged", "int_l2_persons_engaged"],
        ),
        (
            "cumulative_net_assets_used_interaction",
            "z(net_assets_used) x [dlog(RER_t) + dlog(RER_t-1)]",
            ["int_net_assets_used", "int_l1_net_assets_used"],
        ),
        (
            "cumulative_0_2_net_assets_used_interaction",
            "z(net_assets_used) x [dlog(RER_t) + dlog(RER_t-1) + dlog(RER_t-2)]",
            ["int_net_assets_used", "int_l1_net_assets_used", "int_l2_net_assets_used"],
        ),
        (
            "cumulative_profit_margin_interaction",
            "z(ProfitMargin) x [dlog(RER_t) + dlog(RER_t-1)]",
            ["int_profit_margin", "int_l1_profit_margin"],
        ),
        (
            "cumulative_0_2_profit_margin_interaction",
            "z(ProfitMargin) x [dlog(RER_t) + dlog(RER_t-1) + dlog(RER_t-2)]",
            ["int_profit_margin", "int_l1_profit_margin", "int_l2_profit_margin"],
        ),
        (
            "cumulative_total_value_production_interaction",
            "z(total_value_production) x [dlog(RER_t) + dlog(RER_t-1)]",
            ["int_total_value_production", "int_l1_total_value_production"],
        ),
        (
            "cumulative_0_2_total_value_production_interaction",
            "z(total_value_production) x [dlog(RER_t) + dlog(RER_t-1) + dlog(RER_t-2)]",
            ["int_total_value_production", "int_l1_total_value_production", "int_l2_total_value_production"],
        ),
        (
            "cumulative_exdep_2021_interaction",
            "z(ExDep_2021) x [dlog(RER_t) + dlog(RER_t-1)]",
            ["int_exdep_2021", "int_l1_exdep_2021"],
        ),
        (
            "cumulative_0_2_exdep_2021_interaction",
            "z(ExDep_2021) x [dlog(RER_t) + dlog(RER_t-1) + dlog(RER_t-2)]",
            ["int_exdep_2021", "int_l1_exdep_2021", "int_l2_exdep_2021"],
        ),
    ]
    rows = []
    for model_name, model in models.items():
        for test_name, label, terms in tests:
            if not all(term in model.params for term in terms):
                continue
            weights = pd.Series(0.0, index=model.params.index)
            weights.loc[terms] = 1.0
            estimate = float(weights @ model.params)
            variance = float(weights @ model.covariance @ weights)
            std_error = np.sqrt(max(variance, 0.0))
            t_stat = estimate / std_error
            df = model.cluster_count - 1
            rows.append(
                {
                    "model": model_name,
                    "model_label": MODEL_SPECS[model_name]["label"],
                    "test": test_name,
                    "label": label,
                    "terms": " + ".join(terms),
                    "estimate": estimate,
                    "std_error": std_error,
                    "t_stat": t_stat,
                    "p_value_two_sided": 2 * stats.t.sf(abs(t_stat), df=df),
                    "p_value_positive": stats.t.sf(t_stat, df=df),
                }
            )
    return pd.DataFrame(rows)


def write_outputs(paths: Paths, audit: dict[str, int], sample: pd.DataFrame, models: dict[str, object]) -> None:
    os.makedirs(paths.output_dir, exist_ok=True)

    all_coefficients = pd.concat(
        [coefficient_table(model, model_name) for model_name, model in models.items()],
        ignore_index=True,
    )
    all_coefficients.to_csv(os.path.join(paths.output_dir, "fe_model_coefficients.csv"), index=False)
    comparison_table(models).to_csv(os.path.join(paths.output_dir, "fe_model_comparison.csv"), index=False)
    linear_test_rows(models).to_csv(os.path.join(paths.output_dir, "j_curve_linear_tests.csv"), index=False)

    summary = pd.DataFrame(
        [
            audit
            | model_summary_row(model_name, sample, model)
            for model_name, model in models.items()
        ]
    )
    summary.to_csv(os.path.join(paths.output_dir, "fe_model_summary.csv"), index=False)

    # Keep the original baseline filenames for compatibility with earlier runs.
    baseline = models["baseline_pair_month"]
    coefficient_table(baseline, "baseline_pair_month").to_csv(
        os.path.join(paths.output_dir, "baseline_fe_coefficients.csv"),
        index=False,
    )
    pd.DataFrame([audit | model_summary_row("baseline_pair_month", sample, baseline)]).to_csv(
        os.path.join(paths.output_dir, "baseline_fe_summary.csv"),
        index=False,
    )


def print_report(audit: dict[str, int], sample: pd.DataFrame, models: dict[str, object]) -> None:
    print("Exchange-rate transmission FE models")
    print(f"Dropped commodity codes: {', '.join(sorted(DROP_COMMODITY_CODES))}")
    print("\nSample audit")
    for key, value in audit.items():
        print(f"{key}: {value}")
    print("\nRegression sample")
    first_model = next(iter(models.values()))
    print(f"observations: {int(first_model.nobs)}")
    print(f"commodities: {sample['commodity'].nunique()}")
    print(f"countries: {sample['country'].nunique()}")
    print(f"commodity-country pairs: {sample['pair'].nunique()}")
    print(f"months: {sample['month'].nunique()} ({sample['month'].min()} to {sample['month'].max()})")
    for model_name, model in models.items():
        spec = MODEL_SPECS[model_name]
        print(f"\n{spec['label']}")
        print(f"fixed effects: {spec['fixed_effects']}")
        table = coefficient_table(model, model_name)
        for _, row in table.iterrows():
            print(
                f"{row['label']}: "
                f"coef={row['coefficient']: .6f} "
                f"se={row['std_error']: .6f} "
                f"p={row['p_value']: .4f}"
            )
        print(f"R-squared: {model.rsquared:.6f}")


def parse_args() -> Paths:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-value", default="export_value.csv")
    parser.add_argument("--real-exchange-rate", default="real_exchange_rate.csv")
    parser.add_argument("--commodity-profile", default="commodity_profile_by_subindustries.csv")
    parser.add_argument("--output-dir", default="outputs")
    args = parser.parse_args()
    return Paths(
        export_value=args.export_value,
        real_exchange_rate=args.real_exchange_rate,
        commodity_profile=args.commodity_profile,
        output_dir=args.output_dir,
    )


def main() -> None:
    paths = parse_args()
    export_value, real_exchange_rate, commodity_profile = read_inputs(paths)
    export_value, commodity_profile = apply_sample_drops(export_value, commodity_profile)
    audit = audit_balanced_export_panel(export_value)
    sample = build_estimation_sample(export_value, real_exchange_rate, commodity_profile)
    models = estimate_models(sample)
    write_outputs(paths, audit, sample, models)
    print_report(audit, sample, models)


if __name__ == "__main__":
    main()
