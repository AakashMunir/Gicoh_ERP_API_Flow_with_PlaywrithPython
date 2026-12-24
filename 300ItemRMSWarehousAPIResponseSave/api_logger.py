"""Shared Excel logger for all RMS API scripts.

Keep this file in the same folder as the scripts and api_response_log.xlsx.
Every request adds one new row; existing rows are never changed or removed.
"""

import json
import os
import time
from copy import copy
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill

LOG_FILE = Path(__file__).parent / "api_response_log.xlsx"
LOG_SHEET = "API Response Log"

# Rows wait here until they are safely in the Excel file
PENDING_FILE = LOG_FILE.with_name("api_response_log_pending.jsonl")

# "API Name" is last so the existing columns stay where they are
COLUMNS = {
    "Run Date": 12,
    "Run Time": 10,
    "Payload File": 55,
    "Total Items": 12,
    "HTTP Status": 12,
    "Result": 10,
    "Response Time (sec)": 18,
    "Response Time (ms)": 18,
    "Message / Error": 60,
    "API Name": 20,
}


class ResponseLogger:
    """Create just before the request, call save() right after it."""

    def __init__(self, api_name, payload_file, payload):
        items = payload.get("items") if isinstance(payload, dict) else payload
        self.api_name = api_name
        self.payload_name = Path(payload_file).name
        self.total_items = len(items) if isinstance(items, list) else None
        self.result = None
        self.started_at = datetime.now()
        self._start = time.perf_counter()

    def save(self, response=None, error=None):
        elapsed = time.perf_counter() - self._start

        if self.result is not None:  # this request is already logged
            return

        if response is not None:
            status = response.status
            message = response.text()
            failed = not response.ok or _has_api_error(message)
            self.result = "FAILED" if failed else "SUCCESS"
        else:
            status = None
            # First line only: Playwright's call log includes the auth header
            message = (str(error).splitlines() or [repr(error)])[0]
            self.result = "ERROR"

        print(f"\n{self.api_name} Response Time: {elapsed:.3f} seconds")

        _write_row([
            self.started_at.strftime("%Y-%m-%d"),
            self.started_at.strftime("%H:%M:%S"),
            self.payload_name,
            self.total_items,
            status,
            self.result,
            round(elapsed, 3),
            round(elapsed * 1000),
            ILLEGAL_CHARACTERS_RE.sub("", message)[:32000],
            self.api_name,
        ])


def _has_api_error(text):
    """The API can return HTTP 200 with {"message": {"error": "..."}}."""
    try:
        data = json.loads(text)
    except ValueError:
        return False
    if not isinstance(data, dict):
        return False
    message = data.get("message")
    return bool(
        data.get("exc")
        or data.get("error")
        or (isinstance(message, dict) and message.get("error"))
    )


def _write_row(row):
    try:
        with open(PENDING_FILE, "a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")

        with open(PENDING_FILE, "r", encoding="utf-8") as file:
            rows = [json.loads(line) for line in file if line.strip()]

        _append_to_excel(rows)
        PENDING_FILE.unlink()
        print(f"Log saved: {LOG_FILE}")

    except PermissionError:
        print(
            f"{LOG_FILE.name} is open in Excel. This entry is kept and will be "
            "added on the next run after you close the file."
        )
    except Exception as error:
        print(f"Log not saved to Excel ({error}). Entry kept in {PENDING_FILE.name}")


def _append_to_excel(rows):
    if LOG_FILE.exists():
        workbook = load_workbook(LOG_FILE)
    else:
        workbook = Workbook()
        workbook.active.title = LOG_SHEET

    if LOG_SHEET in workbook.sheetnames:
        sheet = workbook[LOG_SHEET]
    else:
        sheet = workbook.create_sheet(LOG_SHEET)

    for index, (header, width) in enumerate(COLUMNS.items(), start=1):
        cell = sheet.cell(row=1, column=index)
        if cell.value is None:
            cell.value = header
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.alignment = Alignment(horizontal="center")
            if index > 1:  # match the style of the existing header
                cell._style = copy(sheet.cell(row=1, column=index - 1)._style)
            sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = "A2"

    for row in rows:
        sheet.append(row)

    # Save to a temp file first, so a failed save cannot damage the old log
    temp_file = LOG_FILE.with_name("~api_response_log_tmp.xlsx")
    try:
        workbook.save(temp_file)
        os.replace(temp_file, LOG_FILE)
    finally:
        temp_file.unlink(missing_ok=True)
