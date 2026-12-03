# Công nghệ và hợp đồng triển khai

Ứng dụng Python local dùng FastAPI cho API và HTML/CSS/JavaScript cho giao diện. `Jobs` ghi trạng thái JSON theo UUID, xử lý tuần tự qua worker; timeout dừng cây tiến trình Windows bằng `taskkill /T /F`. Chỉ phục vụ localhost. Phiên bản thư viện khóa ở `requirements.txt`; bản công cụ thực tế và hash traineddata ở `artifacts/environment.json`.

## Luồng xử lý

`validation` kiểm tra chữ ký, parser và cấu trúc ZIP/OOXML trước khi chuyển đổi. PDF dùng PyMuPDF để đọc chữ hoặc raster RGB theo trang; chất lượng lớp chữ và vùng ảnh quyết định OCR, không dùng một số lượng ký tự duy nhất. Trang/vùng lỗi được giữ trong IR và đánh dấu partial. Ảnh dùng Pillow xử lý EXIF, OpenCV xử lý hình học/lọc ảnh theo tùy chọn, Tesseract xuất TSV. Lệnh engine dùng danh sách đối số, không ghép chuỗi shell.

IR 1.0 gồm document/page/block/line/word/table/cell, tọa độ pixel trang chuẩn hóa gốc trái trên và ma trận 3×3 nguồn → trang. Giữ raw_text và Unicode NFC, cấu hình, phiên bản, source hash, nguồn chữ và cảnh báo. Confidence Tesseract 0–100 không phải xác suất độ chính xác. `word_builder` là bộ dựng DOCX từ IR duy nhất; bảng tạo bằng đối tượng Word có ô chỉnh sửa, ảnh là tài sản tương đối trong thư mục tác vụ.

Excel dùng openpyxl đọc dữ liệu/cache và hình học ô gộp. Thiếu giá trị tính sẵn được báo lỗi hoặc tính lại qua LibreOffice theo tùy chọn. `office` chạy LibreOffice với profile riêng, kiểm tra PDF mở được/có trang và ghi các font nguồn/đích để rà soát. Khác tên font là tín hiệu kiểm tra, không tự chứng minh thay thế font. Biểu đồ/pivot và tính tương thích mọi công thức không được coi là bảng cơ sở.

## API local

| Phương thức | Đường dẫn | Mục đích |
|---|---|---|
| GET | `/api/config` | Giới hạn hiện tại |
| POST multipart | `/api/jobs`, trường `file` | Tải và kiểm tra tài liệu |
| POST JSON | `/api/jobs/{task_id}/start` | Bắt đầu với `mode` và các tùy chọn |
| GET | `/api/jobs`, `/api/jobs/{task_id}` | Danh sách/trạng thái |
| GET | `/api/jobs/{task_id}/download` | Tải kết quả succeeded/partial |
| DELETE | `/api/jobs/{task_id}` | Xóa tác vụ đã dừng và dữ liệu liên quan |

Mode: `ocr_docx`, `pdf_docx`, `docx_pdf`, `xlsx_docx`, `xlsx_pdf`. Tùy chọn OCR: `language`, `psm`, `orientation`, `deskew`, `perspective`, `clahe`, `denoise`, `binarize`. Excel: `sheet`, `range` hoặc tên bảng, `recalculate`, `paper` A4/Letter, `orientation_paper` landscape/portrait. Xem schema chính xác tại `/docs` khi server chạy.

## Đánh giá và tái hiện

`evaluate.py` đo CER, WER theo token khoảng trắng, lỗi dấu căn chỉnh, bảng và thứ tự đọc; tách OCR khỏi text_layer. Khóa v1 kiểm tra nội dung nguồn/nhãn, manifest, mã ứng dụng, evaluator, DPI, options, phiên bản engine/thư viện chính và hash traineddata trước khi chạy final. Lock không phải gói môi trường đầy đủ; cần giữ requirements, công cụ và dữ liệu để tái hiện.

`postprocess.suggest` chỉ đưa gợi ý, không tự sửa và chưa có bước duyệt trên giao diện. Probe DPI 200/300/400, PSM và các bộ traineddata là khảo sát trên một số trang tune; không phải so sánh engine hoàn chỉnh. `STATUS.md` ghi ngưỡng, kết quả không đạt và phần còn thiếu.

## Dữ liệu và giới hạn

Runtime mặc định giữ 24 giờ sau kết thúc, dọn lúc khởi động/mỗi phút; ảnh debug cùng chính sách. CLI/artifacts do người dùng quản lý. Giới hạn tài nguyên hiện là cấu hình ban đầu, chưa có stress test và peak RSS để nghiệm thu. Không xem việc có timeout hay kiểm tra ZIP là sandbox đầy đủ cho mọi file độc hại.

Mã nguồn chưa được chủ sở hữu chọn giấy phép phân phối. Dữ liệu synthetic khai báo CC0 trong manifest. PyMuPDF có điều kiện giấy phép cần được chủ sở hữu rà soát trước khi phát hành; các engine/font có giấy phép riêng. Chưa phát hành ứng dụng ra ngoài.
