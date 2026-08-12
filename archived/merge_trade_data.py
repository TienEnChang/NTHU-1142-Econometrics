#!/usr/bin/env python3
"""Merge Taiwan trade Excel exports into a long CSV panel.

Output columns:
    commodity,country,month,新臺幣(千元)

The current project includes legacy BIFF `.xls` files and one `.xlsx` file whose
styles are not accepted by openpyxl, so this script reads workbook values
directly from the Excel container formats.
"""

from __future__ import annotations

import argparse
import csv
import glob
import os
import re
import struct
import sys
import zipfile
from collections import Counter
from datetime import datetime
from typing import Any, Iterable
from xml.etree import ElementTree as ET


REQUIRED_COLUMNS = [
    "進出口別",
    "貨品號列",
    "中文貨名",
    "英文貨名",
    "國家",
    "日期",
    "新臺幣(千元)",
]
OUTPUT_COLUMNS = ["commodity", "country", "month", "新臺幣(千元)"]


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\u3000", " ").strip()


def clean_commodity_name(value: Any) -> str:
    return re.sub(r"\s+", " ", clean_text(value))


def normalize_code(value: Any) -> str:
    text = clean_text(value)
    if re.fullmatch(r"\d+(?:\.0)?", text):
        text = text.split(".", 1)[0]
    return text.zfill(2)


def parse_roc_month(value: Any) -> str:
    text = clean_text(value)
    match = re.fullmatch(r"(\d+)年(\d+)月", text)
    if not match:
        raise ValueError(f"invalid ROC month: {value!r}")
    year = int(match.group(1)) + 1911
    month = int(match.group(2))
    if not 1 <= month <= 12:
        raise ValueError(f"invalid month number in {value!r}")
    return f"{year:04d}-{month:02d}"


def numeric_value(value: Any) -> Any:
    if value is None or value == "":
        return ""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def col_index(cell_ref: str) -> int:
    letters = re.match(r"[A-Z]+", cell_ref.upper()).group(0)
    index = 0
    for char in letters:
        index = index * 26 + ord(char) - ord("A") + 1
    return index - 1


def find_header(rows: list[list[Any]], filename: str) -> tuple[int, dict[str, int]]:
    for row_index, row in enumerate(rows[:30]):
        normalized = [clean_text(cell) for cell in row]
        if all(column in normalized for column in REQUIRED_COLUMNS):
            return row_index, {column: normalized.index(column) for column in REQUIRED_COLUMNS}
    raise ValueError(f"{filename}: could not find required header row")


def transform_rows(filename: str, sheet_name: str, rows: list[list[Any]]) -> list[dict[str, Any]]:
    header_row, columns = find_header(rows, filename)
    out: list[dict[str, Any]] = []
    trade_flows = set()

    for source_row_number, row in enumerate(rows[header_row + 1 :], start=header_row + 2):
        if not any(cell not in (None, "") for cell in row):
            continue

        def get(column: str) -> Any:
            index = columns[column]
            return row[index] if index < len(row) else None

        trade_flow = clean_text(get("進出口別"))
        if trade_flow:
            trade_flows.add(trade_flow)

        code = normalize_code(get("貨品號列"))
        name_zh = clean_commodity_name(get("中文貨名"))
        country = clean_text(get("國家"))
        month = parse_roc_month(get("日期"))

        if not code or not name_zh or not country:
            raise ValueError(f"{filename}:{source_row_number}: missing key field")

        out.append(
            {
                "commodity": f"{code} {name_zh}",
                "country": country,
                "month": month,
                "新臺幣(千元)": numeric_value(get("新臺幣(千元)")),
                "_source_file": filename,
                "_source_sheet": sheet_name,
                "_source_row": source_row_number,
                "_trade_flow": trade_flow,
            }
        )

    if len(trade_flows) > 1:
        raise ValueError(f"{filename}: expected one trade-flow value, found {sorted(trade_flows)}")
    return out


# ---- XLSX reader ---------------------------------------------------------


def ns_tag(name: str) -> str:
    return f"{{http://schemas.openxmlformats.org/spreadsheetml/2006/main}}{name}"


def rels_tag(name: str) -> str:
    return f"{{http://schemas.openxmlformats.org/package/2006/relationships}}{name}"


def relationship_tag(name: str) -> str:
    return f"{{http://schemas.openxmlformats.org/officeDocument/2006/relationships}}{name}"


def read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        raw = zf.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ET.fromstring(raw)
    strings = []
    for si in root.findall(ns_tag("si")):
        parts = [text.text or "" for text in si.iter(ns_tag("t"))]
        strings.append("".join(parts))
    return strings


def xlsx_sheet_targets(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rel_map = {
        rel.attrib["Id"]: rel.attrib["Target"]
        for rel in rels.findall(rels_tag("Relationship"))
    }
    sheets = []
    for sheet in workbook.find(ns_tag("sheets")).findall(ns_tag("sheet")):
        rel_id = sheet.attrib[relationship_tag("id")]
        target = rel_map[rel_id]
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        sheets.append((sheet.attrib["name"], target))
    return sheets


def xlsx_cell_value(cell: ET.Element, shared_strings: list[str]) -> Any:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        inline = cell.find(ns_tag("is"))
        return "" if inline is None else "".join(text.text or "" for text in inline.iter(ns_tag("t")))

    value = cell.find(ns_tag("v"))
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


def read_xlsx(path: str) -> list[tuple[str, list[list[Any]]]]:
    sheets = []
    with zipfile.ZipFile(path) as zf:
        shared_strings = read_shared_strings(zf)
        for sheet_name, target in xlsx_sheet_targets(zf):
            root = ET.fromstring(zf.read(target))
            rows = []
            for row in root.findall(f".//{ns_tag('sheetData')}/{ns_tag('row')}"):
                values: list[Any] = []
                for cell in row.findall(ns_tag("c")):
                    ref = cell.attrib.get("r", "")
                    if not ref:
                        continue
                    index = col_index(ref)
                    while len(values) <= index:
                        values.append("")
                    values[index] = xlsx_cell_value(cell, shared_strings)
                rows.append(values)
            sheets.append((sheet_name, rows))
    return sheets


# ---- BIFF8 XLS reader ----------------------------------------------------


END_OF_CHAIN = 0xFFFFFFFE
MAXREGSECT = 0xFFFFFFFA


def u16(buf: bytes, off: int) -> int:
    return struct.unpack_from("<H", buf, off)[0]


def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def sector_offset(sec_id: int, sector_size: int) -> int:
    return 512 + sec_id * sector_size


class CompoundFile:
    def __init__(self, path: str):
        self.data = open(path, "rb").read()
        if self.data[:8] != bytes.fromhex("d0cf11e0a1b11ae1"):
            raise ValueError(f"{path}: not an OLE2 compound file")
        self.sector_size = 1 << u16(self.data, 30)
        self.mini_sector_size = 1 << u16(self.data, 32)
        self.dir_start = u32(self.data, 48)
        self.mini_cutoff = u32(self.data, 56)
        self.minifat_start = u32(self.data, 60)
        self.minifat_count = u32(self.data, 64)
        self.difat_start = u32(self.data, 68)
        self.difat_count = u32(self.data, 72)
        self.fat = self._load_fat()
        self.dirs = self._load_directory()
        self.root = next((entry for entry in self.dirs if entry["type"] == 5), None)
        self.minifat = self._load_minifat()
        self.ministream = b""
        if self.root and self.root["start"] < MAXREGSECT and self.root["size"]:
            self.ministream = self._read_regular_stream(self.root["start"], self.root["size"])

    def _load_difat(self) -> list[int]:
        entries = []
        for i in range(109):
            sid = u32(self.data, 76 + 4 * i)
            if sid < MAXREGSECT:
                entries.append(sid)
        next_difat = self.difat_start
        for _ in range(self.difat_count):
            if next_difat >= MAXREGSECT:
                break
            off = sector_offset(next_difat, self.sector_size)
            per_sector = self.sector_size // 4 - 1
            for i in range(per_sector):
                sid = u32(self.data, off + 4 * i)
                if sid < MAXREGSECT:
                    entries.append(sid)
            next_difat = u32(self.data, off + 4 * per_sector)
        return entries

    def _load_fat(self) -> list[int]:
        fat = []
        for sid in self._load_difat():
            off = sector_offset(sid, self.sector_size)
            fat.extend(struct.unpack_from("<" + "I" * (self.sector_size // 4), self.data, off))
        return fat

    def _chain(self, start: int, table: list[int] | None = None) -> Iterable[int]:
        table = self.fat if table is None else table
        seen = set()
        sid = start
        while sid < MAXREGSECT and sid not in seen:
            yield sid
            seen.add(sid)
            sid = table[sid]

    def _read_regular_stream(self, start: int, size: int | None = None) -> bytes:
        raw = b"".join(
            self.data[sector_offset(sid, self.sector_size) : sector_offset(sid, self.sector_size) + self.sector_size]
            for sid in self._chain(start)
        )
        return raw if size is None else raw[:size]

    def _load_directory(self) -> list[dict[str, Any]]:
        raw = self._read_regular_stream(self.dir_start)
        entries = []
        for off in range(0, len(raw), 128):
            ent = raw[off : off + 128]
            if len(ent) < 128:
                continue
            name_len = u16(ent, 64)
            name = "" if name_len < 2 else ent[: name_len - 2].decode("utf-16le", errors="replace")
            obj_type = ent[66]
            if obj_type:
                entries.append({"name": name, "type": obj_type, "start": u32(ent, 116), "size": u32(ent, 120)})
        return entries

    def _load_minifat(self) -> list[int]:
        if self.minifat_start >= MAXREGSECT or not self.minifat_count:
            return []
        raw = self._read_regular_stream(self.minifat_start, self.minifat_count * self.sector_size)
        return list(struct.unpack_from("<" + "I" * (len(raw) // 4), raw, 0))

    def stream(self, name: str) -> bytes | None:
        entry = next((item for item in self.dirs if item["name"] == name), None)
        if not entry:
            return None
        if entry["size"] < self.mini_cutoff and entry["start"] < MAXREGSECT and self.minifat:
            chunks = []
            for sid in self._chain(entry["start"], self.minifat):
                off = sid * self.mini_sector_size
                chunks.append(self.ministream[off : off + self.mini_sector_size])
            return b"".join(chunks)[: entry["size"]]
        return self._read_regular_stream(entry["start"], entry["size"])


def biff_records(buf: bytes) -> Iterable[tuple[int, int, bytes]]:
    off = 0
    while off + 4 <= len(buf):
        record_type, size = struct.unpack_from("<HH", buf, off)
        yield off, record_type, buf[off + 4 : off + 4 + size]
        off += 4 + size


class SegReader:
    def __init__(self, segments: list[bytes]):
        self.segments = segments
        self.segment = 0
        self.pos = 0

    def read(self, size: int) -> bytes:
        out = bytearray()
        while size and self.segment < len(self.segments):
            segment = self.segments[self.segment]
            take = min(size, len(segment) - self.pos)
            if take:
                out += segment[self.pos : self.pos + take]
                self.pos += take
                size -= take
            if self.pos >= len(segment):
                self.segment += 1
                self.pos = 0
        if size:
            raise EOFError("unexpected end of BIFF string table")
        return bytes(out)

    def skip(self, size: int) -> None:
        self.read(size)

    def read_chars(self, char_count: int, is_16_bit: bool) -> str:
        out = bytearray()
        remaining = char_count
        encoding_16 = is_16_bit
        while remaining:
            segment = self.segments[self.segment]
            width = 2 if encoding_16 else 1
            chars_here = min(remaining, (len(segment) - self.pos) // width)
            if chars_here:
                bytes_here = chars_here * width
                out += segment[self.pos : self.pos + bytes_here]
                self.pos += bytes_here
                remaining -= chars_here
            if remaining:
                if self.pos >= len(segment) or len(segment) - self.pos < width:
                    self.segment += 1
                    self.pos = 0
                    encoding_16 = bool(self.read(1)[0] & 0x01)
        return out.decode("utf-16le" if is_16_bit else "latin1", errors="replace")


def parse_sst(records: list[tuple[int, int, bytes]]) -> list[str]:
    strings = []
    i = 0
    while i < len(records):
        _, record_type, body = records[i]
        if record_type != 0x00FC:
            i += 1
            continue
        segments = [body]
        j = i + 1
        while j < len(records) and records[j][1] == 0x003C:
            segments.append(records[j][2])
            j += 1

        unique_count = u32(segments[0], 4)
        reader = SegReader([segments[0][8:]] + segments[1:])
        for _ in range(unique_count):
            char_count = struct.unpack("<H", reader.read(2))[0]
            flags = reader.read(1)[0]
            is_16_bit = bool(flags & 0x01)
            rich_runs = struct.unpack("<H", reader.read(2))[0] if flags & 0x08 else 0
            ext_size = struct.unpack("<I", reader.read(4))[0] if flags & 0x04 else 0
            text = reader.read_chars(char_count, is_16_bit)
            if rich_runs:
                reader.skip(4 * rich_runs)
            if ext_size:
                reader.skip(ext_size)
            strings.append(text)
        i = j
    return strings


def decode_rk(raw: int) -> float | int:
    div100 = raw & 0x01
    is_int = raw & 0x02
    value_bits = raw & 0xFFFFFFFC
    if is_int:
        value: float | int = value_bits >> 2
        if value & 0x20000000:
            value -= 0x40000000
    else:
        value = struct.unpack("<d", struct.pack("<Q", value_bits << 32))[0]
    if div100:
        value = value / 100
    return value


def parse_biff_sheet(workbook: bytes, start: int, shared_strings: list[str]) -> list[list[Any]]:
    cells: dict[tuple[int, int], Any] = {}
    max_row = max_col = 0
    off = start
    while off + 4 <= len(workbook):
        record_type, size = struct.unpack_from("<HH", workbook, off)
        body = workbook[off + 4 : off + 4 + size]
        off += 4 + size
        if record_type == 0x000A:
            break
        if record_type == 0x00FD and len(body) >= 10:
            row, col, index = u16(body, 0), u16(body, 2), u32(body, 6)
            cells[(row, col)] = shared_strings[index]
        elif record_type == 0x0204 and len(body) >= 9:
            row, col = u16(body, 0), u16(body, 2)
            char_count = u16(body, 6)
            flags = body[8]
            raw = body[9 : 9 + char_count * (2 if flags & 1 else 1)]
            cells[(row, col)] = raw.decode("utf-16le" if flags & 1 else "latin1", errors="replace")
        elif record_type == 0x0203 and len(body) >= 14:
            row, col = u16(body, 0), u16(body, 2)
            cells[(row, col)] = struct.unpack_from("<d", body, 6)[0]
        elif record_type == 0x027E and len(body) >= 10:
            row, col = u16(body, 0), u16(body, 2)
            cells[(row, col)] = decode_rk(u32(body, 6))
        elif record_type == 0x00BD and len(body) >= 6:
            row, first_col = u16(body, 0), u16(body, 2)
            last_col = u16(body, len(body) - 2)
            for col in range(first_col, last_col + 1):
                pos = 4 + (col - first_col) * 6
                if pos + 6 <= len(body) - 2:
                    cells[(row, col)] = decode_rk(u32(body, pos + 2))
        elif record_type == 0x0205 and len(body) >= 8:
            row, col = u16(body, 0), u16(body, 2)
            cells[(row, col)] = bool(body[6]) if body[7] == 0 else ""

        if record_type in {0x00FD, 0x0204, 0x0203, 0x027E, 0x0205} and len(body) >= 4:
            max_row = max(max_row, u16(body, 0))
            max_col = max(max_col, u16(body, 2))
        elif record_type == 0x00BD and len(body) >= 6:
            max_row = max(max_row, u16(body, 0))
            max_col = max(max_col, u16(body, len(body) - 2))

    rows = []
    for row_index in range(max_row + 1):
        rows.append([cells.get((row_index, col_index_), "") for col_index_ in range(max_col + 1)])
    return rows


def read_xls(path: str) -> list[tuple[str, list[list[Any]]]]:
    cfb = CompoundFile(path)
    workbook = cfb.stream("Workbook") or cfb.stream("Book")
    if workbook is None:
        raise ValueError(f"{path}: missing Workbook stream")
    records = list(biff_records(workbook))
    shared_strings = parse_sst(records)
    sheets = []
    for _, record_type, body in records:
        if record_type == 0x0085 and len(body) >= 8:
            start = u32(body, 0)
            name_len = body[6]
            flags = body[7]
            raw = body[8 : 8 + name_len * (2 if flags & 1 else 1)]
            name = raw.decode("utf-16le" if flags & 1 else "latin1", errors="replace")
            sheets.append((name, parse_biff_sheet(workbook, start, shared_strings)))
    return sheets


def read_workbook(path: str) -> list[tuple[str, list[list[Any]]]]:
    suffix = os.path.splitext(path)[1].lower()
    if suffix == ".xlsx":
        return read_xlsx(path)
    if suffix == ".xls":
        return read_xls(path)
    raise ValueError(f"unsupported file type: {path}")


def input_files(input_dir: str) -> list[str]:
    patterns = ["*.xls", "*.xlsx"]
    files = []
    for pattern in patterns:
        files.extend(glob.glob(os.path.join(input_dir, pattern)))
    return sorted(path for path in files if not os.path.basename(path).startswith("~$"))


def merge(input_dir: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    merged = []
    file_stats = []
    for path in input_files(input_dir):
        filename = os.path.basename(path)
        workbook_rows = []
        for sheet_name, rows in read_workbook(path):
            try:
                transformed = transform_rows(filename, sheet_name, rows)
            except ValueError as exc:
                raise ValueError(f"{filename}/{sheet_name}: {exc}") from exc
            if transformed:
                workbook_rows.extend(transformed)
        merged.extend(workbook_rows)
        months = [row["month"] for row in workbook_rows]
        file_stats.append(
            {
                "file": filename,
                "rows": len(workbook_rows),
                "month_min": min(months) if months else None,
                "month_max": max(months) if months else None,
            }
        )

    key_counts = Counter((row["commodity"], row["country"], row["month"]) for row in merged)
    duplicates = [key for key, count in key_counts.items() if count > 1]
    if duplicates:
        examples = "; ".join(str(key) for key in duplicates[:5])
        raise ValueError(f"duplicate commodity/country/month keys found: {examples}")

    merged.sort(key=lambda row: (row["commodity"], row["country"], row["month"]))
    months = [row["month"] for row in merged]
    report = {
        "files": file_stats,
        "total_rows": len(merged),
        "month_min": min(months) if months else None,
        "month_max": max(months) if months else None,
        "countries": len({row["country"] for row in merged}),
        "commodities": len({row["commodity"] for row in merged}),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    return merged, report


def write_csv(path: str, rows: list[dict[str, Any]]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row[column] for column in OUTPUT_COLUMNS})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default=".", help="Directory containing Excel files")
    parser.add_argument("--output", default="merged_trade_long.csv", help="Output CSV path")
    args = parser.parse_args()

    rows, report = merge(args.input_dir)
    write_csv(args.output, rows)

    print(f"Wrote {args.output}")
    print(f"Rows: {report['total_rows']}")
    print(f"Months: {report['month_min']} to {report['month_max']}")
    print(f"Commodities: {report['commodities']}")
    print(f"Countries: {report['countries']}")
    for item in report["files"]:
        print(f"- {item['file']}: {item['rows']} rows, {item['month_min']} to {item['month_max']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
