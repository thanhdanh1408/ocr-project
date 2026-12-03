# OCR · Chuyển đổi tài liệu cục bộ

Docker và hướng dẫn triển khai Render: [docs/DEPLOY.md](docs/DEPLOY.md). Bản hosted mở công khai không cần đăng nhập; tác vụ riêng theo cookie trình duyệt, chạy một instance và các engine được đóng gói trong image.

Ứng dụng Python chạy trên máy cá nhân theo `Ke hoach de tai OCR.txt`, lấy mô hình IR làm trung tâm. Giao diện tiếng Việt, không yêu cầu tài khoản, không gửi tài liệu đến dịch vụ OCR bên ngoài.

## Chạy trên máy hiện tại

```powershell
cd 'D:\Thực Tập\OCR-project'
.\run.ps1
```

Mở **http://127.0.0.1:8000**. Nếu PowerShell chặn chạy script, chạy trực tiếp:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m uvicorn ocr_app.app:app --host 127.0.0.1 --port 8000
```

Chọn tài liệu → chọn chuyển đổi → thiết lập ngôn ngữ/sheet/vùng → chuyển đổi → tải kết quả. Cảnh báo và kết quả một phần được hiển thị ở từng tác vụ. Nút Xóa xóa cả nguồn, kết quả và dữ liệu chẩn đoán của tác vụ đã kết thúc.

PDF → Word mặc định **giữ vị trí theo trang PDF**, dùng khung chữ và bảng chỉnh sửa được, giữ khổ trang và ảnh tại tọa độ nguồn. Nếu muốn biên tập lại đoạn dài, chọn **Văn bản liền mạch**. Khi thêm nhiều chữ ở chế độ giữ vị trí, có thể cần điều chỉnh khung trong Word. Xem `docs/PDF-LAYOUT-FIX.md` để biết bản sửa và phạm vi kiểm chứng.

## Các luồng đã triển khai

| Đầu vào | Đầu ra và hành vi |
|---|---|
| PNG, JPEG | OCR tiếng Việt/Anh → DOCX có chữ và bảng chỉnh sửa được |
| PDF scan | Kết xuất từng trang → OCR → IR → DOCX |
| PDF có chữ/hỗn hợp | Ưu tiên lớp chữ hợp lệ; OCR trang hoặc vùng ảnh cần thiết; tránh nhân đôi chữ |
| DOCX | LibreOffice → PDF, giữ nội dung, bảng, ảnh theo khả năng bộ kết xuất |
| XLSX | Chọn sheet/vùng hoặc tên bảng → IR → bảng DOCX; hỗ trợ ô gộp chữ nhật |
| XLSX | Chọn sheet/vùng, A4/Letter, ngang/dọc, vừa chiều ngang → PDF |

Chỉ nhận `.docx`, `.xlsx`; không nhận `.doc`, `.xls`, PDF mã hóa và gói có macro/đối tượng nhúng/liên kết dữ liệu ngoài. Chỉ chọn sheet hiện. File Excel thiếu cache công thức phải được tính lại hoặc trả lỗi; không xuất chuỗi công thức như giá trị. Có cảnh báo nguy cơ cache cũ.

## Cài trên máy khác

Yêu cầu Python 3.12 x64, Tesseract 5.x và LibreOffice x64. Chạy `setup.ps1` để tạo venv và cài các phiên bản Python được khóa trong `requirements.txt`.

- Tesseract: [tài liệu cài đặt](https://tesseract-ocr.github.io/tessdoc/Installation.html). Cần `vie.traineddata`, `eng.traineddata`, `osd.traineddata`. Ưu tiên `tools/tessdata_best` nếu có đủ vie/eng/osd; `TESSDATA_PREFIX` tường minh vẫn được ưu tiên. Container dùng mô hình best có revision/SHA-256 khóa tại `configs/ocr-models.json`; hash thực tế được ghi theo tác vụ. Các báo cáo chất lượng cũ không được đánh đồng với cấu hình mới.
- LibreOffice: [trang tải chính thức](https://www.libreoffice.org/download/download-libreoffice/). Trên Windows ưu tiên `soffice.com`. Máy này dùng bản 26.8.3.1 được giải nén riêng tại `tools/libreoffice`, không thay đổi bộ Microsoft Office hiện có.
- Nếu không cài tại vị trí mặc định, đặt `TESSERACT_CMD`, `TESSDATA_PREFIX`, `SOFFICE_CMD` trước khi chạy. Ví dụ dưới đây chỉ minh họa đường dẫn, cần thay bằng đường dẫn cài thật:

```powershell
$env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
$env:TESSDATA_PREFIX = 'C:\Program Files\Tesseract-OCR\tessdata'
$env:SOFFICE_CMD = 'C:\Program Files\LibreOffice\program\soffice.com'
.\.venv\Scripts\python.exe -X utf8 scripts/check_env.py
```

Script kiểm tra engine, dữ liệu ngôn ngữ, font phổ biến và quyền ghi. Có font chưa chứng minh không lỗi hiển thị; vẫn cần xem bản kết xuất với tài liệu thật. Cài đúng font mà nguồn sử dụng. `tools/`, `.venv/`, `runtime/`, `artifacts/` không thuộc mã nguồn cần commit; khi chuyển máy phải cài lại công cụ hoặc sao chép bộ công cụ phù hợp giấy phép.

## Kiểm thử và đánh giá

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --basetemp=runtime/test-new-run
node --check ocr_app/static/app.js
.\.venv\Scripts\python.exe -X utf8 scripts/smoke.py
```

Dùng một đường dẫn `--basetemp` mới cho mỗi lần nếu máy có hạn chế quyền thư mục Temp. Pytest quản lý và có thể xóa nội dung trong basetemp được chỉ định; không trỏ vào thư mục có dữ liệu cần giữ.

`samples/manifest.json` mô tả **12 tài liệu tổng hợp, 48 trang**: 32 trang điều chỉnh và 16 trang kiểm thử cuối, tách theo nguồn. Dữ liệu được tạo mới, không dùng hồ sơ công ty. Cùng dùng mẫu sinh nên không đại diện đầy đủ cho tài liệu thực tế. Nhãn tự sinh cần được kiểm tra thủ công nếu dùng làm bằng chứng nghiệm thu. Tạo lại bằng `scripts/make_samples.py` sẽ thay bộ mẫu cùng tên; không chạy sau khi đã khóa dữ liệu đánh giá nếu chưa tạo phiên bản mới.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/evaluate.py --out artifacts/my-tune --options-file configs/baseline.json
.\.venv\Scripts\python.exe -X utf8 scripts/probe_ocr.py
```

`evaluate.py` lưu CER, WER theo token khoảng trắng, lỗi dấu qua căn chỉnh, cấu trúc/nội dung bảng, thứ tự đọc, thời gian, phiên bản và hash. CER OCR được tách khỏi trích xuất trực tiếp. Bootstrap 1.000 lần theo tài liệu nguồn, seed cố định. Chỉ số thứ tự đọc dùng căn chỉnh token để xử lý tách/gộp block; không phải thuật toán ghép bố cục tổng quát.

Chạy kiểm thử cuối cần `--split final --lock configs/acceptance-lock.json`. Khóa bao gồm hash mã Python, manifest, DPI và tùy chọn; thay đổi cần phiên bản đánh giá mới. Ngưỡng trong khóa chỉ áp dụng cho bộ tổng hợp thử nghiệm, không phải cam kết độ chính xác tài liệu công ty. Xem `docs/STATUS.md` và báo cáo kết quả thực tế trong `artifacts/`.

## Cấu trúc mã nguồn

```text
ocr_app/
  app.py, jobs.py, worker.py       API, hàng đợi, tiến trình cách ly
  validation.py, process.py       kiểm tra parser/gói, timeout và dừng cây tiến trình
  ir.py                          IR có phiên bản, tọa độ, nguồn chữ, raw/NFC
  preprocess.py, ocr.py           EXIF/OSD, hình học, Tesseract TSV
  tables.py, layout.py            lưới bảng, dòng/đoạn, thứ tự đọc, cảnh báo
  pdf_reader.py                  lớp chữ, scan, vùng ảnh, trang trắng, xoay
  excel.py, office.py             dữ liệu Excel và bộ kết xuất văn phòng
  word_builder.py                bộ dựng Word duy nhất từ IR
  metrics.py, postprocess.py      đo lường; đề xuất từ điển không tự áp dụng
  static/                        giao diện HTML/CSS/JavaScript
scripts/                         kiểm tra môi trường, chuyển CLI, tạo mẫu, đánh giá
tests/                           kiểm thử logic, API, lỗi, timeout, đọc PDF
```

IR và nhật ký từng tác vụ nằm tại `runtime/<UUID>/`. IR giữ raw text, Unicode NFC, hộp tọa độ pixel trang chuẩn hóa, ma trận 3×3 từ nguồn, nguồn `ocr/text_layer/mixed`, engine và hash dữ liệu ngôn ngữ. Lưu schema tại `docs/ir.schema.json`. Word và Excel PDF dùng renderer trực tiếp; IR của các tác vụ này chỉ lưu xuất xứ/cấu hình, không bịa kết quả OCR.

## Giới hạn và dữ liệu tạm

Mặc định: 20 MB/file; 30 trang PDF; 40 triệu pixel/trang; 300 triệu pixel/PDF; 10.000 ô/vùng Excel; gói giải nén tối đa 100 MB; timeout engine 120 giây; tác vụ 900 giây. Đây là cấu hình ban đầu, chưa được xác nhận bằng stress test tại giới hạn. Sửa bằng biến `OCR_MAX_BYTES`, `OCR_MAX_PAGES`, `OCR_MAX_PIXELS`, `OCR_MAX_TOTAL_PIXELS`, `OCR_MAX_CELLS`, `OCR_PROCESS_TIMEOUT`, `OCR_JOB_TIMEOUT`.

Mặc định giữ file 24 giờ **sau khi tác vụ kết thúc**, dọn khi khởi động và mỗi phút. File đã tải lên nhưng chưa chạy dùng thời điểm tải lên. `OCR_RETENTION_HOURS` điều chỉnh thời gian giữ; `OCR_RUNTIME` đổi thư mục tác vụ; `OCR_DEBUG=true` lưu thêm ảnh các bước, cùng bị xóa theo tác vụ. Kết quả chạy CLI ra thư mục `--out` do người dùng quản lý, không được cơ chế retention của web tự xóa. Dữ liệu mẫu công khai và báo cáo tổng hợp trong `samples/`, `artifacts/` được giữ để tái hiện thử nghiệm.

Chỉ phục vụ localhost, một worker xử lý lần lượt, không triển khai công khai. Lệnh engine dùng danh sách đối số, profile LibreOffice riêng; từ chối macro, nhúng chủ động và nguồn dữ liệu ngoài. Cấu hình tắt macro/active content được đối chiếu schema của LibreOffice đang dùng. Không phải môi trường sandbox cho mọi tài liệu độc hại.

## Phạm vi bố cục và chất lượng

- Văn bản in một cột; bảng có đủ đường kẻ 2–8 cột, 2–30 hàng. Độ rộng cột có thể khác nhau. Không đoán ô gộp trong ảnh; trường hợp không đủ bằng chứng giữ chữ và cảnh báo.
- Ảnh minh họa được giữ khi nhận diện được vùng ảnh riêng; không bảo đảm phát hiện mọi ảnh/sơ đồ trong scan. Trang có nội dung nhưng không nhận dạng ra chữ chỉ giữ ảnh sẽ đánh dấu `partial`, không tính là chuyển Word chỉnh sửa thành công.
- PDF có OCR layer trên ảnh phủ trang dùng lớp chữ khi hợp lệ và cảnh báo cần kiểm tra độ đầy đủ. Chất lượng ngôn ngữ có thể sai dù ký tự Unicode hợp lệ.
- Nhiều cột chỉ cảnh báo theo hình học khi phát hiện được; chữ viết tay, bảng không viền, gộp phức tạp, công thức toán và khôi phục mọi font nằm ngoài cơ sở.
- Header/footer lặp chỉ phân loại khi đủ bằng chứng từ ít nhất 4 trang; vẫn giữ hiển thị để tránh mất nội dung.
- Không tự sửa chữ. `postprocess.suggest` chỉ trả đề xuất với trạng thái chưa xác nhận, chưa tích hợp bước duyệt đề xuất trên giao diện.
- Đọc lại DOCX kiểm tra cấu trúc không thay cho kiểm tra bằng mắt. Xem `docs/DEMO.md` để chạy demo và kiểm tra khả năng sửa trong Word.

## Tài liệu và giấy phép

Tham khảo API/lệnh cùng giới hạn trong `docs/TECHNOLOGY.md`, tình trạng đáp ứng kế hoạch tại `docs/STATUS.md`. Đặc biệt **PyMuPDF dùng giấy phép AGPL hoặc thương mại**; phải chọn hình thức phân phối phù hợp trước khi phát hành. Dữ liệu minh họa được ghi nhận CC0 trong manifest; font hệ thống không được đưa vào gói nguồn. Không có giấy phép do người sở hữu chọn cho mã nguồn ứng dụng ở thời điểm này.
