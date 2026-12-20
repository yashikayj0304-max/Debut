"""Spreadsheets in and out of the app.

A moodboard could already hold a table, but only one you typed or pasted into it. The data a small
business actually has is in a file — a price list, a stock sheet, last month's orders — and asking
someone to open Excel, select the right block and paste it in is three steps too many. This reads
such a file into plain grids of text, and writes grids back out as a workbook Excel opens without
complaint.

Nothing here knows about the database or the request. It takes bytes and gives back lists, so the
same two functions serve the board import, the board export and the AI board builder.
"""
import csv
import datetime as dt
import io
import re

MAX_ROWS = 60              # the same ceiling a board table has, so what is read is what can be shown
MAX_COLS = 12
MAX_SHEETS = 6             # a workbook with forty tabs would bury the board it landed on
MAX_CELL = 120

_BAD_SHEET = re.compile(r"[\\/*\[\]:?]")


def sheet_title(raw, fallback="Sheet"):
    """A name Excel will accept: no \\ / * [ ] : ?, never blank, never over 31 characters."""
    cleaned = _BAD_SHEET.sub("-", str(raw or "")).strip()
    return (cleaned or fallback)[:31]


def _cell(v):
    """One cell as the text a person would expect to see.

    openpyxl hands back real Python types, and the naive str() of those is wrong in ways that show:
    a quantity of 12 arrives as the float 12.0, and a date as '2026-11-29 00:00:00'. A price list
    imported with a column of '.0' on every number looks broken, and it is the first thing anyone
    would notice.
    """
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float) and v == int(v) and abs(v) < 1e15:
        v = int(v)
    if isinstance(v, (dt.datetime, dt.date)):
        v = v.date() if isinstance(v, dt.datetime) and not (v.hour or v.minute or v.second) else v
        return v.isoformat(sep=" ", timespec="minutes") if isinstance(v, dt.datetime) else v.isoformat()
    if isinstance(v, dt.time):
        return v.strftime("%H:%M")
    # A tab or newline inside one cell (a wrapped address, an alt-entered note) would read as the
    # end of that cell anywhere the grid is written out as text.
    return re.sub(r"\s*[\t\r\n]+\s*", " ", str(v)).replace("\x00", "").strip()[:MAX_CELL]


def _tidy(rows):
    """Trim a raw block to something a table can hold, and say what was left behind.

    Exported sheets are full of empty space — a thousand blank rows under the data, trailing columns
    where a formula once was. Dropping them is not tidying for its own sake: an import that came
    back as sixty blank rows would look like the file had failed to read.
    """
    rows = [[_cell(c) for c in r] for r in rows]
    while rows and not any(c for c in rows[-1]):
        rows.pop()
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return [], 0, 0
    wide = max(len(r) for r in rows)
    while wide > 1 and not any((r[wide - 1] if wide - 1 < len(r) else "") for r in rows):
        wide -= 1
    extra_rows = max(0, len(rows) - MAX_ROWS)
    extra_cols = max(0, wide - MAX_COLS)
    wide = min(wide, MAX_COLS)
    rows = [((r + [""] * wide)[:wide]) for r in rows[:MAX_ROWS]]
    return rows, extra_rows, extra_cols


def _read_csv(data):
    """A CSV, TSV or clipboard dump. The separator is sniffed, because a file saved out of Excel in
    India is as likely to be semicolon-separated as comma-separated, depending on the machine's
    locale — and a wrong guess gives one fat column of text."""
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except (UnicodeDecodeError, UnicodeError):
            continue
    else:
        return None, "Could not read that file. In Excel or Sheets use Save as → CSV (UTF-8)."
    head = "\n".join(text.splitlines()[:20])
    counts = {sep: head.count(sep) for sep in ("\t", ";", ",", "|")}
    sep = max(counts, key=lambda s: counts[s]) if any(counts.values()) else ","
    try:
        rows = list(csv.reader(io.StringIO(text), delimiter=sep))
    except csv.Error as e:
        return None, f"Could not read that file ({e})."
    return [dict(name="Sheet1", rows=rows)], ""


def _read_xlsx(data):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except InvalidFileException:
        return None, ("That does not look like an .xlsx file. If it is an older .xls, open it and use "
                      "Save as → Excel Workbook (.xlsx), or Save as → CSV.")
    except Exception:
        return None, "Could not open that workbook. Try Save as → Excel Workbook (.xlsx) and upload again."
    out = []
    try:
        for ws in wb.worksheets[:MAX_SHEETS]:
            if ws.sheet_state != "visible":
                continue           # a hidden sheet is usually a lookup table, not something to pin up
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i >= MAX_ROWS * 4:
                    break          # read a little past the cap so the "there was more" note is honest
                rows.append(list(row))
            out.append(dict(name=ws.title, rows=rows))
    finally:
        wb.close()
    return out, ""


TEXT_EXTS = (".csv", ".tsv", ".tab", ".txt")
XLSX_EXTS = (".xlsx", ".xlsm")


def read_grids(data, filename=""):
    """An uploaded file as a list of {name, rows, over_rows, over_cols}, or ([], message).

    `data` is bytes straight off the upload. The message is written for the person who chose the
    file, not for a log: it says what to do next.
    """
    if not data:
        return [], "That file is empty."
    name = (filename or "").lower()
    if name.endswith(XLSX_EXTS):
        sheets, err = _read_xlsx(data)      # says what to do if it is not really a workbook
    elif data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or name.endswith(".xls"):
        return [], ("That is an older .xls file, which cannot be read here. Open it and use Save as → "
                    "Excel Workbook (.xlsx), or Save as → CSV.")
    elif name.endswith(TEXT_EXTS):
        sheets, err = _read_csv(data)
    else:
        # Anything that decodes as text would otherwise come back as a one-cell table: an SVG, a
        # stray note, half a script. A spreadsheet has to say it is one, rather than be guessed at
        # from bytes that happen to be readable.
        return [], ("That is not a picture or a spreadsheet. Use a .xlsx workbook or a .csv file, or "
                    "a PNG, JPG, GIF or WebP image.")
    if err:
        return [], err
    out = []
    for sh in sheets or []:
        rows, over_r, over_c = _tidy(sh["rows"])
        if rows:
            out.append(dict(name=sheet_title(sh["name"], "Sheet"), rows=rows,
                            over_rows=over_r, over_cols=over_c))
    if not out:
        return [], ("There were no filled-in cells in that file. Every table needs a name on top of each "
                    "column and something underneath.")
    return out, ""


def write_workbook(sheets, accent="7C5CD6"):
    """Grids out as a real .xlsx: bold white header on the brand colour, sensible column widths, top
    row frozen. Returns the bytes.

    `sheets` is a list of (name, rows). A CSV was already downloadable, but a CSV loses the header
    row the moment someone sorts the sheet, and it cannot hold more than one table — so a board with
    four tables on it came out as four separate downloads.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    wb.remove(wb.active)
    used = set()
    for raw_name, rows in sheets:
        title = sheet_title(raw_name, "Sheet")
        base, n = title, 2
        while title.lower() in used:       # Excel refuses two tabs with one name, and two tables on a
            suffix = f" ({n})"             # board are quite often both called "Prices"
            title, n = base[:31 - len(suffix)] + suffix, n + 1
        used.add(title.lower())
        ws = wb.create_sheet(title)
        for r in rows or [[""]]:
            ws.append([("" if c is None else str(c)) for c in r])
        if rows:
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor=accent)
                c.alignment = Alignment(vertical="center", wrap_text=True)
            for i in range(1, (max(len(r) for r in rows) or 1) + 1):
                longest = max((len(str(r[i - 1])) for r in rows if i - 1 < len(r)), default=8)
                ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = max(12, min(44, longest + 4))
            ws.freeze_panes = "A2"
    if not wb.sheetnames:
        wb.create_sheet("Empty")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def safe_filename(raw, fallback="sheet"):
    out = re.sub(r"[^A-Za-z0-9_-]+", "-", str(raw or "")).strip("-")
    return (out or fallback)[:60]
