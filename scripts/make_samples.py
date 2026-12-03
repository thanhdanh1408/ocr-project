"""Reproducible synthetic fixtures, original text, no company/customer data."""
import io
import json
import sys
from pathlib import Path
import numpy as np
import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from docx import Document
from docx.shared import Inches
from openpyxl import Workbook
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr_app.config import ROOT

BASE = ROOT / "samples"
FONT = "C:/Windows/Fonts/arial.ttf"
TEXTS = [
    "Tài liệu số giúp việc tìm kiếm thông tin thuận tiện hơn.",
    "Nhân viên kiểm tra nội dung trước khi lưu hồ sơ vào hệ thống.",
    "Tiếng Việt có nhiều dấu thanh cần được nhận dạng chính xác.",
    "Bản scan rõ nét giúp giảm thời gian sửa lỗi sau chuyển đổi.",
    "Mỗi trang được xử lý riêng và giữ đúng thứ tự nội dung.",
    "Bảng có đường kẻ được chuyển thành các ô có thể chỉnh sửa.",
    "Dữ liệu mẫu được tạo mới để kiểm thử, không thuộc công ty.",
    "Kết quả cần được đối chiếu với tài liệu gốc trước khi dùng.",
    "Quản lý tài liệu tốt giúp tiết kiệm chi phí và công sức.",
    "Công thức tính toán phải có kết quả trước khi xuất báo cáo.",
    "Định dạng ngày tháng, số lượng và tỷ lệ cần được giữ rõ ràng.",
    "Không tự thay đổi tên riêng hoặc số liệu trong quá trình xử lý."
]


def make():
    BASE.mkdir(exist_ok=True)
    manifest = {"license": "CC0-1.0 synthetic original text and geometric fixtures", "synthetic": True,
                "limitations": "Generated pages are not a real-world acceptance corpus. Independent source documents share generator templates.", "documents": []}
    demo = None
    for group in ("clean", "degraded", "tables", "mixed"):
        for di in range(3):
            identity = f"{group}-{di + 1}"
            labels = []
            pdf = fitz.open()
            for pi in range(4):
                image = Image.new("RGB", (1654, 2339), "white")
                draw = ImageDraw.Draw(image)
                font = ImageFont.truetype(FONT, 30 + (di % 2) * 2)
                heading = f"HỒ SƠ KIỂM THỬ {di + 1} — TRANG {pi + 1}"
                lines = [heading, ""] + [TEXTS[(j + pi * 2 + di * 3) % len(TEXTS)] for j in range(12)]
                if group == "tables":
                    lines = [heading, TEXTS[(di + pi) % len(TEXTS)]]
                y = 150
                for line in lines:
                    draw.text((100, y), line, fill="black", font=font)
                    y += 55
                table_labels = []
                if group == "tables":
                    cols, rows = [2, 3, 5][di], [3, 6, 10][di]
                    xs = np.linspace(100, 1554, cols + 1).astype(int).tolist()
                    if cols == 3:
                        xs = [100, 830, 1200, 1554]
                    ys = [400 + r * 85 for r in range(rows + 1)]
                    for x in xs: draw.line((x, ys[0], x, ys[-1]), fill="black", width=3)
                    for yy in ys: draw.line((xs[0], yy, xs[-1], yy), fill="black", width=3)
                    cells = []
                    for r in range(rows):
                        for c in range(cols):
                            text = ["Mặt hàng", "Số lượng", "Đơn giá", "Ghi chú", "Mã số"][c] if r == 0 else (f"Sách {r + pi}" if c == 0 else str((r + 1) * (c + 1) * 10 + pi))
                            draw.text((xs[c] + 12, ys[r] + 25), text, fill="black", font=font)
                            cells.append({"row": r, "col": c, "text": text, "rowspan": 1, "colspan": 1})
                    table_labels = [{"n_rows": rows, "n_cols": cols, "cells": cells}]
                expected_blocks = [" ".join(line for line in lines if line)]
                if table_labels:
                    expected_blocks.append(" ".join(c["text"] for c in table_labels[0]["cells"]))
                expected = " ".join(expected_blocks)
                if group == "degraded":
                    image = image.rotate([-2, 1.5, 3][di], Image.Resampling.BICUBIC, expand=False, fillcolor="white")
                    rng = np.random.default_rng(di * 10 + pi)
                    noise = rng.normal(0, [4, 8, 13][di], (image.height, image.width, 1))
                    pixels = np.clip(np.asarray(image).astype(float) + noise, 0, 255).astype(np.uint8)
                    image = Image.fromarray(pixels).filter(ImageFilter.GaussianBlur([.2, .5, .8][di]))
                page = pdf.new_page(width=595.44, height=842.04)
                native = group == "mixed" and pi % 2 == 0
                if native:
                    page.insert_font(fontname="arial", fontfile=FONT)
                    for li, line in enumerate(lines):
                        page.insert_text((36, 62 + li * 19.8), line, fontname="arial", fontsize=10.8)
                else:
                    buffer = io.BytesIO(); image.save(buffer, format="PNG")
                    page.insert_image(page.rect, stream=buffer.getvalue())
                labels.append({"index": pi, "text": expected, "blocks": expected_blocks, "tables": table_labels, "expected_source": "text_layer" if native else "ocr"})
                if group == "clean" and pi == 0:
                    image.save(BASE / f"anh-tieng-viet-{di + 1}.png")
                    image.save(BASE / f"anh-tieng-viet-{di + 1}.jpg", quality=90)
                if demo is None:
                    demo = image.copy()
            pdf.save(BASE / (identity + ".pdf"), deflate=True)
            pdf.close()
            label_path = identity + ".truth.json"
            (BASE / label_path).write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
            manifest["documents"].append({"source_id": identity, "file": identity + ".pdf", "truth": label_path, "group": group, "split": "tune" if di < 2 else "final", "pages": 4})
    demo.save(BASE / "illustration.png")
    for index in range(1, 4):
        doc = Document(); doc.add_heading(f"Báo cáo minh họa {index}", 0)
        for line in TEXTS[:index + 2]: doc.add_paragraph(line)
        table = doc.add_table(rows=3, cols=3); table.style = "Table Grid"
        for r, row in enumerate(table.rows):
            for c, cell in enumerate(row.cells): cell.text = f"Ô {r + 1}, {c + 1}"
        doc.add_picture(str(BASE / "illustration.png"), width=Inches(2))
        doc.save(BASE / f"van-ban-{index}.docx")
        wb = Workbook(); ws = wb.active; ws.title = "Báo cáo"
        ws.append(["Mặt hàng", "Số lượng", "Đơn giá", "Ngày lập"])
        from datetime import date
        for r in range(2, 5 + index):
            ws.append([f"Vật tư {r}", r * index, r * 1200.5, date(2026, 12, r)])
            ws.cell(r, 3).number_format = '#,##0.00'; ws.cell(r, 4).number_format = 'dd/mm/yyyy'
        ws.merge_cells(f"A{6 + index}:D{6 + index}"); ws.cell(6 + index, 1, "Tổng hợp dữ liệu")
        for col in "ABCD": ws.column_dimensions[col].width = 22
        wb.create_sheet("Không xuất").append(["KHÔNG ĐƯỢC XUẤT SHEET NÀY"])
        ws = wb.create_sheet("Công thức"); ws.append(["Tổng"]); ws['A2'] = "=SUM('Báo cáo'!B2:B4)"
        wb.save(BASE / f"bang-tinh-{index}.xlsx")
    (BASE / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Created 12 synthetic documents / 48 pages + image, Word, Excel fixtures.")


if __name__ == "__main__":
    make()
