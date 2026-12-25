"""Refresh GOFI monthly means from the public IGC workbook."""
import datetime as dt
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from pyxlsb import open_workbook, convert_date

SOURCE = "https://igc.int/_csv/igc_gofi.xlsb"
TARGET = Path("management-prototype/gofi.json")
START = "2026-01-01"

def load_series():
    req = Request(SOURCE, headers={"User-Agent": "Mozilla/5.0 (compatible; SesolGP market monitor)"})
    with urlopen(req, timeout=45) as response:
        data = response.read(12_000_001)
    if len(data) > 12_000_000 or not data.startswith(b"PK"):
        raise ValueError("Expected IGC XLSB workbook")
    points = {}
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "gofi.xlsb"
        path.write_bytes(data)
        with open_workbook(str(path)) as workbook, workbook.get_sheet("GOFI & Indices") as sheet:
            date_col = value_col = None
            for row in sheet.rows():
                cells = [cell.v for cell in row]
                labels = [str(v or "").strip().upper() for v in cells]
                if "DATE" in labels and "IGC GOFI" in labels:
                    date_col, value_col = labels.index("DATE"), labels.index("IGC GOFI")
                    continue
                if date_col is None or len(cells) <= max(date_col, value_col):
                    continue
                day, value = cells[date_col], cells[value_col]
                if not isinstance(day, (int, float)) or not isinstance(value, (int, float)):
                    continue
                if not (40000 <= day < 80000 and math.isfinite(value) and value > 0):
                    continue
                date = convert_date(day).date().isoformat()
                if date >= START:
                    points[date] = float(value)
    if len(points) < 20:
        raise ValueError("Insufficient IGC data")
    return points

def main():
    values = load_series()
    groups = {}
    for day, value in sorted(values.items()):
        groups.setdefault(day[:7], []).append(value)
    months = {m: {"value": round(sum(v)/len(v), 2), "days": len(v)} for m, v in groups.items()}
    last = max(values)
    previous = json.loads(TARGET.read_text()) if TARGET.exists() else {}
    if last < previous.get("last_date", ""):
        raise ValueError("Stale IGC series; preserving previous file")
    result = {"source": SOURCE, "months": {**previous.get("months", {}), **months},
              "last_date": last, "latest_value": round(values[last], 2)}
    if all(previous.get(k) == v for k, v in result.items()):
        print("GOFI unchanged", last)
        return
    result["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print("GOFI:", last, result["latest_value"], "months:", len(result["months"]))

if __name__ == "__main__":
    main()
