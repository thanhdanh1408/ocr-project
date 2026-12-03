import re
from datetime import datetime, date, time
from copy import copy
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries, get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties
from .errors import ConversionError
from .ir import Page, Block, Table, Cell
from .office import convert_office


def selection(sheet, selected_range, settings):
    if selected_range and selected_range in sheet.tables:
        selected_range = sheet.tables[selected_range].ref
    selected_range = selected_range or sheet.calculate_dimension()
    if not re.fullmatch(r"\$?[A-Za-z]{1,3}\$?[1-9]\d*(?::\$?[A-Za-z]{1,3}\$?[1-9]\d*)?", selected_range):
        raise ConversionError("RANGE", "Vùng dữ liệu cần có dạng A1:D20 hoặc tên bảng tồn tại.")
    c0, r0, c1, r1 = range_boundaries(selected_range)
    if not (1 <= c0 <= c1 <= 16384 and 1 <= r0 <= r1 <= 1048576) or (r1 - r0 + 1) * (c1 - c0 + 1) > settings.max_cells:
        raise ConversionError("LIMIT", "Vùng Excel không hợp lệ hoặc vượt giới hạn số ô.")
    for merged in sheet.merged_cells.ranges:
        intersects = not (merged.max_col < c0 or merged.min_col > c1 or merged.max_row < r0 or merged.min_row > r1)
        if intersects and not (c0 <= merged.min_col <= merged.max_col <= c1 and r0 <= merged.min_row <= merged.max_row <= r1):
            raise ConversionError("MERGED_RANGE", "Vùng chọn cắt ngang ô gộp; hãy chọn đủ ô gộp.")
    return c0, r0, c1, r1


def format_value(value, number_format, warnings):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (datetime, date)):
        return value.strftime("%d/%m/%Y %H:%M" if isinstance(value, datetime) and (value.hour or value.minute) else "%d/%m/%Y")
    if isinstance(value, time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, (int, float)):
        fmt = number_format.split(";")[0]
        if fmt == "General":
            return str(value) if isinstance(value, int) else f"{value:g}"
        match = re.search(r"[0#](?:,##0)?(?:\.([0#]+))?", fmt)
        if match:
            decimals = len(match.group(1) or "")
            percent = "%" in fmt
            rendered = format(value * 100 if percent else value, ("," if "," in fmt else "") + f".{decimals}f")
            if percent:
                rendered += "%"
            currency = next((c for c in ("₫", "$", "€", "£") if c in fmt), None)
            if currency:
                rendered += " " + currency
            if "E+" in fmt or "?/" in fmt:
                warnings.append("Định dạng số khoa học/phân số được chuyển về số cơ bản; cần đối chiếu Excel.")
            return rendered
        warnings.append("Một số định dạng số tùy chỉnh chưa hỗ trợ; giá trị được giữ ở dạng cơ bản.")
    return str(value)


def open_selected(path, options, directory, settings, warnings):
    workbook = load_workbook(path, data_only=False, keep_links=False)
    values = load_workbook(path, data_only=True, keep_links=False)
    name = options.get("sheet") or next((s.title for s in workbook if s.sheet_state == "visible"), "")
    if name not in workbook.sheetnames or workbook[name].sheet_state != "visible":
        raise ConversionError("SHEET", "Sheet không tồn tại hoặc đang bị ẩn.")
    sheet = workbook[name]
    bounds = selection(sheet, options.get("range"), settings)
    c0, r0, c1, r1 = bounds
    missing, formula_count = [], 0
    for row in sheet.iter_rows(min_row=r0, max_row=r1, min_col=c0, max_col=c1):
        for cell in row:
            if cell.data_type == "f":
                formula_count += 1
                if values[name][cell.coordinate].value is None:
                    missing.append(cell.coordinate)
    if missing and options.get("recalculate", False):
        recalculated = convert_office(path, directory / "recalculated", directory, settings, "xlsx")
        values.close()
        values = load_workbook(recalculated, data_only=True, keep_links=False)
        missing = [cell for cell in missing if values[name][cell].value is None]
        warnings.append("Đã tính lại bằng LibreOffice; cần đối chiếu tính tương thích công thức Excel.")
    if missing:
        raise ConversionError("FORMULA_CACHE", f"Công thức chưa có kết quả lưu sẵn tại {', '.join(missing[:5])}. Bật tính lại hoặc mở và lưu bằng Excel.")
    if formula_count:
        warnings.append("Giá trị công thức dùng kết quả lưu sẵn/tính lại; không bảo đảm tương thích mọi công thức hoặc dữ liệu ngoài.")
    if workbook.calculation and (workbook.calculation.fullCalcOnLoad or workbook.calculation.forceFullCalc) and formula_count:
        warnings.append("Workbook yêu cầu tính lại; kết quả lưu sẵn có nguy cơ cũ.")
    if sheet._charts or sheet._images or sheet._pivots:
        warnings.append("Biểu đồ, ảnh và pivot không thuộc chuyển đổi bảng cơ sở; có thể bị lược bỏ.")
    if not any(cell.value is not None for row in values[name].iter_rows(min_row=r0, max_row=r1, min_col=c0, max_col=c1) for cell in row):
        raise ConversionError("EMPTY_RANGE", "Vùng dữ liệu đã chọn đang rỗng.")
    return workbook, values, sheet, bounds


def excel_to_ir(path, document, directory, settings, options):
    warnings = document.warnings
    workbook, values, sheet, bounds = open_selected(path, options, directory, settings, warnings)
    c0, r0, c1, r1 = bounds
    widths = [max(30, min(400, sheet.column_dimensions[get_column_letter(c)].width * 7)) for c in range(c0, c1 + 1)]
    xcoords = [0]
    for width in widths:
        xcoords.append(xcoords[-1] + width)
    merges, covered = {}, set()
    for merged in sheet.merged_cells.ranges:
        if c0 <= merged.min_col <= merged.max_col <= c1 and r0 <= merged.min_row <= merged.max_row <= r1:
            merges[(merged.min_row, merged.min_col)] = (merged.max_row - merged.min_row + 1, merged.max_col - merged.min_col + 1)
            covered.update((r, c) for r in range(merged.min_row, merged.max_row + 1) for c in range(merged.min_col, merged.max_col + 1) if (r, c) != (merged.min_row, merged.min_col))
    cells = []
    for row in range(r0, r1 + 1):
        for col in range(c0, c1 + 1):
            if (row, col) in covered:
                continue
            rs, cs = merges.get((row, col), (1, 1))
            value = values[sheet.title].cell(row, col).value
            cell = sheet.cell(row, col)
            if values[sheet.title].cell(row, col).data_type == "e":
                warnings.append(f"Ô {cell.coordinate} có lỗi công thức: {value}.")
            text = format_value(value, cell.number_format, warnings)
            cells.append(Cell(row - r0, col - c0, [xcoords[col - c0], (row - r0) * 25, xcoords[col - c0 + cs], (row - r0 + rs) * 25], text, rs, cs, raw_text=str(value) if value is not None else ""))
    table = Table(r1 - r0 + 1, c1 - c0 + 1, cells, widths)
    width, height = xcoords[-1], max(25, (r1 - r0 + 1) * 25)
    document.pages.append(Page(0, width, height, None, "spreadsheet", blocks=[Block("table", [0, 0, width, height], table=table, source_kind="spreadsheet")], routing_reason=f"Sheet {sheet.title}; vùng {bounds}"))
    workbook.close()
    values.close()


def prepare_excel_pdf(path, options, directory, settings, warnings):
    workbook, values, sheet, bounds = open_selected(path, options, directory, settings, warnings)
    c0, r0, c1, r1 = bounds
    # Freeze cached results BEFORE removing other sheets, avoiding broken cross-sheet references.
    for row in sheet.iter_rows(min_row=r0, max_row=r1, min_col=c0, max_col=c1):
        for cell in row:
            if cell.data_type == "f":
                cell.value = values[sheet.title][cell.coordinate].value
    for other in list(workbook):
        if other.title != sheet.title:
            workbook.remove(other)
    workbook.active = 0
    sheet.print_area = f"{get_column_letter(c0)}{r0}:{get_column_letter(c1)}{r1}"
    sheet.page_setup.orientation = options.get("orientation_paper", "landscape")
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4 if options.get("paper", "A4") == "A4" else sheet.PAPERSIZE_LETTER
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    warnings.append(f"Chỉ xuất sheet {sheet.title}, vùng {sheet.print_area}; khổ {options.get('paper', 'A4')}, {sheet.page_setup.orientation}, vừa 1 trang theo chiều ngang.")
    prepared = directory / "selected.xlsx"
    workbook.save(prepared)
    workbook.close()
    values.close()
    return prepared
