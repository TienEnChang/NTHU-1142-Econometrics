#!/usr/bin/env python3
"""Compute bilateral real exchange rates for Taiwan's major export partners.

Output columns:
    country,month,CPI_domestic_2010,CPI_foreign_2010,nominal_ex_rate,real_exchange_rate

Real exchange rate convention:
    real_exchange_rate = NTD_per_foreign_currency * foreign_CPI_2010 / domestic_CPI_2010

Higher values indicate a real depreciation of the Taiwan dollar against the
partner currency under this convention.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from statistics import mean
from typing import Any
from xml.etree import ElementTree as ET


TARGET_COUNTRIES = [
    "中國大陸",
    "香港",
    "美國",
    "日本",
    "新加坡",
    "南韓",
    "越南",
    "馬來西亞",
    "德國",
    "菲律賓",
]

FOREIGN_COUNTRY_MAP = {
    "China, People's Republic of": "中國大陸",
    "Hong Kong Special Administrative Region, People's Republic of China": "香港",
    "United States": "美國",
    "Japan": "日本",
    "Singapore": "新加坡",
    "Korea, Republic of": "南韓",
    "Vietnam": "越南",
    "Malaysia": "馬來西亞",
    "Germany": "德國",
    "Philippines": "菲律賓",
}

X_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\u3000", " ").strip()


def parse_number(value: Any) -> float | None:
    text = clean_text(value).replace(",", "")
    if text in {"", "-"}:
        return None
    return float(text)


def parse_roc_month(value: Any) -> str:
    match = re.fullmatch(r"(\d+)年(\d+)月", clean_text(value))
    if not match:
        raise ValueError(f"invalid ROC month: {value!r}")
    return f"{int(match.group(1)) + 1911:04d}-{int(match.group(2)):02d}"


def parse_fx_month(value: Any) -> str:
    match = re.fullmatch(r"(\d{4})M(\d{2})", clean_text(value))
    if not match:
        raise ValueError(f"invalid FX month: {value!r}")
    return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}"


def parse_foreign_month(value: Any) -> str:
    match = re.fullmatch(r"(\d{4})-M(\d{2})", clean_text(value))
    if not match:
        raise ValueError(f"invalid foreign CPI month: {value!r}")
    return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}"


def month_to_index(month: str) -> int:
    year, month_number = (int(part) for part in month.split("-"))
    return year * 12 + month_number - 1


def index_to_month(index: int) -> str:
    year, month_zero = divmod(index, 12)
    return f"{year:04d}-{month_zero + 1:02d}"


def format_value(value: float | None) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return f"{value:.10f}".rstrip("0").rstrip(".")


def col_index(cell_ref: str) -> int:
    letters = re.match(r"[A-Z]+", cell_ref.upper()).group(0)
    index = 0
    for char in letters:
        index = index * 26 + ord(char) - ord("A") + 1
    return index - 1


def read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    strings = []
    for si in root.findall(f"{X_NS}si"):
        strings.append("".join(text.text or "" for text in si.iter(f"{X_NS}t")))
    return strings


def sheet_targets(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rel_map = {
        rel.attrib["Id"]: rel.attrib["Target"]
        for rel in rels.findall(f"{PKG_NS}Relationship")
    }

    sheets = []
    for sheet in workbook.find(f"{X_NS}sheets").findall(f"{X_NS}sheet"):
        target = rel_map[sheet.attrib[f"{R_NS}id"]]
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        sheets.append((sheet.attrib["name"], target))
    return sheets


def cell_value(cell: ET.Element, shared_strings: list[str]) -> Any:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        inline = cell.find(f"{X_NS}is")
        return "" if inline is None else "".join(text.text or "" for text in inline.iter(f"{X_NS}t"))

    value = cell.find(f"{X_NS}v")
    if value is None or value.text is None:
        return ""

    raw = value.text
    if cell_type == "s":
        return shared_strings[int(raw)]
    if cell_type == "b":
        return raw == "1"
    if cell_type in {"str", "e"}:
        return raw

    try:
        number = float(raw)
        return int(number) if number.is_integer() else number
    except ValueError:
        return raw


def read_xlsx(path: str) -> dict[str, list[list[Any]]]:
    sheets: dict[str, list[list[Any]]] = {}
    with zipfile.ZipFile(path) as zf:
        shared_strings = read_shared_strings(zf)
        for sheet_name, target in sheet_targets(zf):
            root = ET.fromstring(zf.read(target))
            rows = []
            for row in root.findall(f".//{X_NS}sheetData/{X_NS}row"):
                values: list[Any] = []
                for cell in row.findall(f"{X_NS}c"):
                    ref = cell.attrib.get("r")
                    if not ref:
                        continue
                    index = col_index(ref)
                    while len(values) <= index:
                        values.append("")
                    values[index] = cell_value(cell, shared_strings)
                rows.append(values)
            sheets[sheet_name] = rows
    return sheets


def load_domestic_cpi(path: str) -> tuple[dict[str, float], float]:
    sheets = read_xlsx(path)
    rows = sheets.get("Sheet1")
    if rows is None:
        raise ValueError(f"{path}: expected Sheet1")
    if len(rows) < 4 or [clean_text(x) for x in rows[2][:2]] != ["統計期", "總指數"]:
        raise ValueError(f"{path}: unexpected domestic CPI header")

    cpi_2021_base = {}
    for row in rows[3:]:
        if len(row) < 2 or clean_text(row[0]) == "":
            continue
        if not re.fullmatch(r"\d+年\d+月", clean_text(row[0])):
            continue
        month = parse_roc_month(row[0])
        value = parse_number(row[1])
        if value is None:
            raise ValueError(f"{path}: missing domestic CPI for {month}")
        cpi_2021_base[month] = value

    base_values = [value for month, value in cpi_2021_base.items() if month.startswith("2010-")]
    if len(base_values) != 12:
        raise ValueError(f"{path}: expected 12 domestic CPI observations for 2010")
    base_2010 = mean(base_values)
    cpi_2010_base = {month: value / base_2010 * 100 for month, value in cpi_2021_base.items()}
    return cpi_2010_base, base_2010


def load_foreign_cpi(path: str) -> dict[tuple[str, str], float]:
    cpi = {}
    seen_source_countries = set()
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        expected = ["COUNTRY", "TIME_PERIOD", "OBS_VALUE"]
        if reader.fieldnames != expected:
            raise ValueError(f"{path}: expected columns {expected}, found {reader.fieldnames}")

        for row in reader:
            source_country = row["COUNTRY"]
            seen_source_countries.add(source_country)
            country = FOREIGN_COUNTRY_MAP.get(source_country)
            if not country:
                continue
            month = parse_foreign_month(row["TIME_PERIOD"])
            value = parse_number(row["OBS_VALUE"])
            if value is None:
                raise ValueError(f"{path}: missing CPI for {source_country} {month}")
            cpi[(country, month)] = value

    missing_sources = set(FOREIGN_COUNTRY_MAP) - seen_source_countries
    if missing_sources:
        raise ValueError(f"{path}: missing expected countries {sorted(missing_sources)}")

    for country in TARGET_COUNTRIES:
        base_values = [value for (row_country, month), value in cpi.items() if row_country == country and month.startswith("2010-")]
        if len(base_values) != 12:
            raise ValueError(f"{path}: expected 12 foreign CPI observations for {country} in 2010")
        if abs(mean(base_values) - 100) > 1e-6:
            raise ValueError(f"{path}: {country} CPI does not appear to be 2010-based")

    return cpi


def find_header_index(header: list[Any], keyword: str) -> int:
    normalized = [clean_text(item) for item in header]
    for index, item in enumerate(normalized):
        if keyword in item:
            return index
    raise ValueError(f"missing exchange-rate column containing {keyword!r}")


def load_nominal_exchange_rates(path: str) -> dict[tuple[str, str], float]:
    sheets = read_xlsx(path)
    rows = sheets.get("Sheet1")
    if rows is None:
        raise ValueError(f"{path}: expected Sheet1")
    if len(rows) < 3:
        raise ValueError(f"{path}: expected title, header, and data rows")

    header = rows[1]
    idx = {
        "month": find_header_index(header, "期間"),
        "NTD_USD": find_header_index(header, "NTD/USD"),
        "JPY_USD": find_header_index(header, "JPY/USD"),
        "HKD_USD": find_header_index(header, "HKD/USD"),
        "KRW_USD": find_header_index(header, "KRW/USD"),
        "SGD_USD": find_header_index(header, "SGD/USD"),
        "CNY_USD": find_header_index(header, "CNY/USD"),
        "MYR_USD": find_header_index(header, "MYR/USD"),
        "PHP_USD": find_header_index(header, "PHP/USD"),
        "USD_EUR": find_header_index(header, "USD/EUR"),
        "VND_USD": find_header_index(header, "VND/USD"),
    }

    rates: dict[tuple[str, str], float] = {}
    for row in rows[2:]:
        if not row or clean_text(row[idx["month"]]) == "":
            continue

        def value(name: str) -> float:
            parsed = parse_number(row[idx[name]] if idx[name] < len(row) else None)
            if parsed is None:
                raise ValueError(f"{path}: missing {name} for {row[idx['month']]}")
            return parsed

        month = parse_fx_month(row[idx["month"]])
        ntd_usd = value("NTD_USD")

        country_rates = {
            "美國": ntd_usd,
            "日本": ntd_usd / value("JPY_USD"),
            "香港": ntd_usd / value("HKD_USD"),
            "南韓": ntd_usd / value("KRW_USD"),
            "新加坡": ntd_usd / value("SGD_USD"),
            "中國大陸": ntd_usd / value("CNY_USD"),
            "馬來西亞": ntd_usd / value("MYR_USD"),
            "菲律賓": ntd_usd / value("PHP_USD"),
            "越南": ntd_usd / value("VND_USD"),
            "德國": ntd_usd * value("USD_EUR"),
        }
        for country, rate in country_rates.items():
            rates[(country, month)] = rate

    return rates


def interpolate_foreign_cpi(
    cpi: dict[tuple[str, str], float], months: list[str]
) -> tuple[dict[tuple[str, str], float], list[dict[str, Any]]]:
    filled = dict(cpi)
    interpolated = []
    month_set = set(months)

    for country in TARGET_COUNTRIES:
        known = {
            month: value
            for (row_country, month), value in cpi.items()
            if row_country == country and month in month_set
        }
        known_months = sorted(known, key=month_to_index)
        if not known_months:
            continue

        for month in months:
            key = (country, month)
            if key in filled:
                continue

            month_index = month_to_index(month)
            prev_month = next(
                (candidate for candidate in reversed(known_months) if month_to_index(candidate) < month_index),
                None,
            )
            next_month = next(
                (candidate for candidate in known_months if month_to_index(candidate) > month_index),
                None,
            )
            if prev_month is None or next_month is None:
                continue

            prev_index = month_to_index(prev_month)
            next_index = month_to_index(next_month)
            weight = (month_index - prev_index) / (next_index - prev_index)
            value = known[prev_month] + (known[next_month] - known[prev_month]) * weight
            filled[key] = value
            interpolated.append(
                {
                    "country": country,
                    "month": month,
                    "value": value,
                    "previous_month": prev_month,
                    "previous_value": known[prev_month],
                    "next_month": next_month,
                    "next_value": known[next_month],
                }
            )

    return filled, interpolated


def compute_rows(input_dir: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    domestic_cpi, domestic_base_2010 = load_domestic_cpi(os.path.join(input_dir, "CPI_domestic.xlsx"))
    foreign_cpi = load_foreign_cpi(os.path.join(input_dir, "CPI_foreign.csv"))
    nominal_rates = load_nominal_exchange_rates(os.path.join(input_dir, "nominal_ex_rate.xlsx"))

    months = sorted(domestic_cpi)
    foreign_cpi, interpolated_foreign_cpi = interpolate_foreign_cpi(foreign_cpi, months)
    rows = []
    missing_foreign_cpi = []
    missing_fx = []
    missing_domestic_cpi = []

    for country in TARGET_COUNTRIES:
        for month in months:
            cpi_domestic = domestic_cpi.get(month)
            cpi_foreign = foreign_cpi.get((country, month))
            nominal_rate = nominal_rates.get((country, month))
            if cpi_domestic is None:
                missing_domestic_cpi.append((country, month))
            if cpi_foreign is None:
                missing_foreign_cpi.append((country, month))
            if nominal_rate is None:
                missing_fx.append((country, month))

            real_exchange_rate = None
            if cpi_domestic is not None and cpi_foreign is not None and nominal_rate is not None:
                real_exchange_rate = nominal_rate * cpi_foreign / cpi_domestic

            rows.append(
                {
                    "country": country,
                    "month": month,
                    "CPI_domestic_2010": cpi_domestic,
                    "CPI_foreign_2010": cpi_foreign,
                    "nominal_ex_rate": nominal_rate,
                    "real_exchange_rate": real_exchange_rate,
                }
            )

    duplicate_keys = [
        key
        for key, count in Counter((row["country"], row["month"]) for row in rows).items()
        if count > 1
    ]
    if duplicate_keys:
        raise ValueError(f"duplicate country-month rows: {duplicate_keys[:5]}")

    report = {
        "domestic_base_2010": domestic_base_2010,
        "rows": len(rows),
        "months": len(months),
        "month_min": min(months),
        "month_max": max(months),
        "countries": len(TARGET_COUNTRIES),
        "missing_domestic_cpi": missing_domestic_cpi,
        "missing_foreign_cpi": missing_foreign_cpi,
        "missing_fx": missing_fx,
        "interpolated_foreign_cpi": interpolated_foreign_cpi,
        "nonmissing_real_exchange_rate": sum(1 for row in rows if row["real_exchange_rate"] is not None),
    }
    return rows, report


def write_csv(path: str, rows: list[dict[str, Any]]) -> None:
    columns = [
        "country",
        "month",
        "CPI_domestic_2010",
        "CPI_foreign_2010",
        "nominal_ex_rate",
        "real_exchange_rate",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "country": row["country"],
                    "month": row["month"],
                    "CPI_domestic_2010": format_value(row["CPI_domestic_2010"]),
                    "CPI_foreign_2010": format_value(row["CPI_foreign_2010"]),
                    "nominal_ex_rate": format_value(row["nominal_ex_rate"]),
                    "real_exchange_rate": format_value(row["real_exchange_rate"]),
                }
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default=".", help="Directory containing CPI and FX inputs")
    parser.add_argument("--output", default="real_exchange_rate.csv", help="Output CSV path")
    args = parser.parse_args()

    rows, report = compute_rows(args.input_dir)
    write_csv(args.output, rows)

    print(f"Wrote {args.output}")
    print(f"Rows: {report['rows']}")
    print(f"Countries: {report['countries']}")
    print(f"Months: {report['month_min']} to {report['month_max']} ({report['months']} months)")
    print(f"Domestic CPI 2010 average before rebasing: {report['domestic_base_2010']:.12f}")
    print(f"Nonmissing real_exchange_rate: {report['nonmissing_real_exchange_rate']}")
    print(f"Missing domestic CPI: {len(report['missing_domestic_cpi'])}")
    print(f"Missing foreign CPI: {len(report['missing_foreign_cpi'])}")
    print(f"Missing nominal FX: {len(report['missing_fx'])}")
    print(f"Interpolated foreign CPI: {len(report['interpolated_foreign_cpi'])}")
    if report["interpolated_foreign_cpi"]:
        print("Interpolated foreign CPI rows:")
        for item in report["interpolated_foreign_cpi"]:
            print(
                f"- {item['country']} {item['month']}: {item['value']:.10f} "
                f"from {item['previous_month']} and {item['next_month']}"
            )
    if report["missing_foreign_cpi"]:
        print("Missing foreign CPI rows:")
        for country, month in report["missing_foreign_cpi"]:
            print(f"- {country} {month}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
