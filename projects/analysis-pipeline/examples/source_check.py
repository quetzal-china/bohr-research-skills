"""Optional, separate evidence check for the UCI workbook. Requires xlrd 2.0.1."""
import csv
import hashlib
from pathlib import Path
import sys
import zipfile

import xlrd

HERE = Path(__file__).resolve().parent
EXPECTED = "dad85d14de8aee4e07479daa774e6b569a313715b71a3b92c95a07cf91c2c9a7"
HEADER = ["source_row", "cement","slag","flyash","water","plasticizer","coarse","fine","days","strength"]


def extract(archive):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != EXPECTED:
        raise ValueError("Different source revision: recheck column order and dictionary")
    with zipfile.ZipFile(archive) as z:
        s = xlrd.open_workbook(file_contents=z.read("Concrete_Data.xls")).sheet_by_index(0)
    assert (s.nrows, s.ncols) == (1031, 9)
    yield HEADER
    for i in range(1, s.nrows):
        values = s.row_values(i)
        assert float(values[7]).is_integer()
        values[7] = int(values[7])
        yield [str(i + 1), *map(str, values)]


if __name__ == "__main__":
    with (HERE/"concrete.csv").open(encoding="utf8", newline="") as file:
        table = list(csv.reader(file))
    assert table == list(extract(Path(sys.argv[1])))
    print("UCI Concrete_Data.xls: all 1030 source rows verified")

