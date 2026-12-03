# Chạy và kiểm tra demo

Từ thư mục gốc `OCR-project`, chạy:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/check_env.py
.\run.ps1
```

Mở http://127.0.0.1:8000. Nếu script bị chặn, lệnh Python trực tiếp có trong README. Chỉ mở một server cho cùng thư mục runtime.

## Kịch bản giao diện

1. Tải `samples/anh-tieng-viet-1.png`, chọn OCR → Word, giữ tiếng Việt + Anh. Xem trạng thái rồi tải DOCX; đối chiếu dấu tiếng Việt và sửa thử một đoạn.
2. Tải `samples/mixed-1.pdf`. Kiểm tra đủ bốn trang và không nhân đôi chữ. IR trong thư mục tác vụ ghi nguồn OCR hoặc text_layer từng trang.
3. Tải `samples/tables-1.pdf`. Mở Word, kiểm tra bốn bảng theo trang; sửa từng ô và kiểm tra hàng/cột không tràn.
4. Tải `samples/van-ban-1.docx`, chuyển PDF. Mở nguồn bằng Word để đối chiếu dấu, bảng, ảnh, font và số trang.
5. Tải `samples/bang-tinh-1.xlsx`, chọn sheet `Báo cáo`, vùng `A1:D5`; chạy Word và PDF. Chỉ xuất vùng chọn, không có dòng `KHÔNG ĐƯỢC XUẤT`. Chọn sheet `Công thức`, bật tính lại rồi kiểm tra kết quả số.
6. Thử file hỏng hoặc PDF có mật khẩu; xác nhận thông báo dễ hiểu và ứng dụng vẫn nhận tác vụ tiếp theo.

Các bước trên là hướng dẫn kiểm tra, chưa phải biên bản xác nhận đã thực hiện bằng mắt. Xem `STATUS.md` để biết bằng chứng thực tế.

## Kiểm thử tự động và CLI

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --basetemp=runtime/demo-tests-new
node --check ocr_app/static/app.js
.\.venv\Scripts\python.exe -X utf8 scripts/smoke.py
.\.venv\Scripts\python.exe -X utf8 scripts/convert.py samples/mixed-1.pdf --mode pdf_docx --out artifacts/demo-new --debug
```

Chọn basetemp mới và trống. Pytest có thể xóa thư mục này. CLI xuất kết quả ngoài cơ chế retention của web; người sử dụng quản lý các file đó.

## Tái hiện đánh giá v1

Khóa đã có, không tạo lại hoặc ghi đè:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate.py --split final --lock configs/acceptance-lock.json --options-file configs/baseline.json --out artifacts/final-v1-reproduction-new
```

Thư mục `--out` phải chưa tồn tại. Lệnh trả mã lỗi 1 nếu không đạt ngưỡng; đây là hành vi đúng với v1. Nếu mã/engine/dữ liệu thay đổi, evaluator từ chối và phải mở phiên bản đánh giá mới, công bố việc đã quan sát nhãn v1. `freeze_evaluation.py` tạo khóa bằng chế độ exclusive để tránh ghi đè.
