"""Stream the two reference sheets to private, lossless text partitions."""

from datetime import date, datetime
from pathlib import Path
from time import perf_counter

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq

from app.config import ROOT, workbook_path

SHEETS = ("Year 2009-2010", "Year 2010-2011")
HEADERS = ("Invoice", "StockCode", "Description", "Quantity", "InvoiceDate",
           "Price", "Customer ID", "Country")
FIELDS = ("invoice", "stock_code", "description", "qty_text", "date_text",
          "price_text", "customer_id", "country")
CACHE = ROOT / "data" / "processed" / "retail"
SCHEMA = pa.schema([(key, pa.string()) for key in FIELDS] +
                   [("sheet", pa.int8()), ("source_row", pa.int32())])


def text(value):
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def extract(source: Path, folder: Path, batch_size: int = 25000) -> None:
    """Keep source row numbers for traceability. Publish only complete partitions."""
    folder.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    book = openpyxl.load_workbook(source, read_only=True, data_only=True)
    try:
        for index, name in enumerate(SHEETS, 1):
            rows = book[name].iter_rows(values_only=True)
            if next(rows, None) != HEADERS:
                raise ValueError(f"Unexpected workbook columns in {name}")
            temp = folder / f"sheet{index}.tmp"
            batch = []
            count = 0
            with pq.ParquetWriter(temp, SCHEMA) as writer:
                for count, values in enumerate(rows, 1):
                    row = dict(zip(FIELDS, map(text, values), strict=True))
                    batch.append(dict(row, sheet=index, source_row=count + 1))
                    if len(batch) == batch_size:
                        writer.write_table(pa.Table.from_pylist(batch, schema=SCHEMA))
                        batch.clear()
                if batch:
                    writer.write_table(pa.Table.from_pylist(batch, schema=SCHEMA))
            temp.replace(folder / f"sheet{index}.parquet")
            print(name, count, round(perf_counter() - start, 2), "seconds elapsed", flush=True)
    finally:
        book.close()


if __name__ == "__main__":
    extract(workbook_path(), CACHE / "source")
