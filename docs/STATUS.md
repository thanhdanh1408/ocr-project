# Trạng thái triển khai — 03/12/2026

Ứng dụng local đã có mã nguồn và chạy được các luồng bắt buộc. **Chưa hoàn thành nghiệm thu A–N**: kiểm thử cuối synthetic-v1 không đạt ngưỡng OCR; kiểm tra giao diện bằng mắt, bản kết xuất và khả năng sửa trong Word chưa hoàn tất. Không cắt phạm vi vì tiến độ.

Cập nhật sau phản hồi người dùng: đã sửa lệch bố cục PDF → Word, có 28 kiểm thử đạt và đã kiểm tra bản kết xuất đủ 8 trang trên tài liệu người dùng mới tải lên. Chi tiết ở `PDF-LAYOUT-FIX.md`. Đây là kiểm chứng cho lỗi cụ thể; chưa thay thế nghiệm thu toàn bộ mô-đun. Mã mới không còn khớp khóa synthetic-v1; giữ nguyên kết quả cũ, không coi kết quả OCR cũ là đo trên bản sửa.

## Bằng chứng hiện có

- 26 kiểm thử pytest đạt: logic OCR/IR/bảng/Excel, API, đầu vào hỏng, PDF bảo vệ, retention, đường dẫn và timeout cây tiến trình. Có một cảnh báo deprecation của Starlette TestClient/httpx.
- Bộ tích hợp: `scripts/smoke.py`, báo cáo `artifacts/integration-b05ad404/integration.json`. Kiểm tra ba mẫu mỗi luồng PNG/JPEG/PDF hỗn hợp/PDF bảng/DOCX–PDF/XLSX–DOCX/XLSX–PDF/tính lại công thức. Đây là kiểm tra tự động, không chứng minh bố cục hay khả năng sửa bằng giao diện Word.
- Môi trường và hash dữ liệu ngôn ngữ: `artifacts/environment.json`.
- JSON Schema IR 1.0: `docs/ir.schema.json`, sinh từ dataclass hiện tại. Các ràng buộc ngữ nghĩa như ô chồng nhau còn được kiểm tra bởi `Document.validate`.

## Đánh giá chất lượng

12 tài liệu tổng hợp, 48 trang, có chung mẫu sinh; không phải hồ sơ thực tế độc lập đầy đủ. Tách theo source_id thành 32 trang tune và 16 trang final. Nhãn chưa được người kiểm tra độc lập đối chiếu toàn bộ. CER tính micro trên ký tự NFC, gộp khoảng trắng, giữ hoa/thường, dấu và dấu câu.

| Lần chạy | Trang OCR | CER OCR | Cấu trúc bảng đúng | Kết luận |
|---|---:|---:|---:|---|
| tune-current-baseline | 28 | 1,3947% | 8/8 | Cấu hình cơ sở được chọn |
| tune-current-deskew | 28 | 1,4134% | 8/8 | Không bật deskew đại trà |
| final-synthetic-v1 | 14 | 7,6641% | 4/4 | **Không đạt** |

Tune còn 4 trang text_layer, final còn 2 trang text_layer; CER trích chữ đều 0%. Deskew có trung vị thời gian trung bình tài liệu 4,714 giây/trang so với 4,174 của baseline; chạy trên máy có tác vụ khác nên chỉ có giá trị tham khảo, chưa phải đo hiệu năng cách ly.

Final lưu tại `artifacts/final-synthetic-v1/evaluation.json`. CER OCR bootstrap 95% theo tài liệu: 1,6622–14,2436%, chỉ có 4 nguồn OCR. 16/16 trang được xử lý, không có lỗi conversion, đúng luồng. Trung vị và P90 thời gian trung bình theo tài liệu lần lượt 4,122 và 5,598 giây/trang. Đây không phải phân vị thời gian từng trang.

Ngưỡng được lưu trước khi chạy tại `configs/acceptance-lock.json`: CER OCR ≤3%, CER text_layer ≤0,1%, hình dạng bảng 100%, nội dung ô ≥90%, đủ trang, đúng luồng, không mất/đảo block chuẩn. Trung bình tỷ lệ nội dung ô theo trang đạt xấp xỉ 90%; số thực lưu là 0.8999999999999999 nên phép so sánh trực tiếp hiện đánh dấu thấp hơn 0.9. Đây là sai số biên cần sửa trong phiên bản evaluator tiếp theo; CER 7,66% vẫn làm v1 không đạt dù xử lý sai số này.

| Nhóm final (chỉ OCR) | Lỗi / ký tự | CER |
|---|---:|---:|
| Scan sạch | 50 / 2968 | 1,6846% |
| Scan giảm chất lượng | 547 / 2968 | 18,4299% |
| Bảng | 48 / 1309 | 3,6670% |
| Trang OCR trong PDF hỗn hợp | 24 / 1484 | 1,6173% |

Nhóm giảm chất lượng chi phối lỗi; riêng trang 2–4 của degraded-3 có CER 23,72–24,66%. Các trang này hiện đã được quan sát, không còn là dữ liệu kiểm thử mù cho lần cải thiện kế tiếp. Giữ nguyên v1 và khóa; không ghi đè hay nới ngưỡng sau khi thấy kết quả. Lần tiếp theo cần phiên bản dữ liệu/khóa/báo cáo mới và tập holdout mới chưa dùng để tinh chỉnh.

## Đối chiếu kế hoạch

| Phần | Đã có | Còn phải kiểm chứng/hoàn thiện |
|---|---|---|
| A–D, N.1–N.3 | Phân lớp xử lý, IR, tiền xử lý, OCR TSV, phân luồng từng trang/vùng | Khảo sát nhiều mức nghiêng/nhiễu và so sánh engine trên nhiệm vụ tương đương; cải thiện nhóm scan suy giảm |
| E–F | Gom dòng/đoạn, cảnh báo nhiều cột, bảng đường kẻ, giữ vùng ảnh khi phát hiện, Word từ IR | Golden files được kiểm tra tay; bảng 2–8 cột/2–30 hàng và vùng ảnh trên mẫu đa dạng; bản render mọi trang |
| G | LibreOffice profile riêng, DOCX–PDF, chọn sheet/vùng, XLSX–PDF/DOCX, ô gộp và công thức | So sánh nguồn hiển thị trong Word/Excel với kết quả; kiểm tra font và phân trang bằng mắt |
| H, N.4 | CER/WER/lỗi dấu căn chỉnh, bảng, thứ tự đọc, thời gian, bootstrap; hash mã/nhãn/engine | Peak RSS toàn cây tiến trình, stress test ở giới hạn, dữ liệu thực có quyền sử dụng, nghiệm thu ngưỡng |
| I–J | Kiểm thử logic/API/tiến trình, kiểm tra gói/parser, giới hạn đầu vào, xóa/retention | Ca lỗi vùng OCR partial, độ bền khi nhiều upload, xác nhận vô hiệu hóa active content bằng mẫu kiểm thử |
| K–M | requirements khóa phiên bản, setup/run/check_env, hướng dẫn và các đầu ra chẩn đoán | Cài sạch trên máy khác; giấy phép phân phối do chủ sở hữu quyết định; chưa được ghi toàn bộ mô-đun là hoàn thành |

## Giao diện

Đã kiểm thử API và cú pháp JavaScript. Ngày 03/12, browser access host không khả dụng. Thử qua cửa sổ Edge bị Computer Use dừng do không xác định được URL hiện tại đủ tin cậy để thực thi chính sách. Không có bằng chứng giao diện bằng mắt từ lần này.

## Việc tiếp theo

1. Mở rộng tập phát triển với mức nghiêng/nhiễu đa dạng; thử deskew có điều kiện, DPI và bộ ngôn ngữ trên tập này, không tối ưu riêng nhãn final-v1.
2. Sửa so sánh biên số thực trong evaluator v2, bổ sung số đếm ô để gộp micro, đo peak RSS và cấu hình máy đầy đủ. Giữ nguyên báo cáo v1.
3. Xây holdout v2 độc lập, chốt ngưỡng trước khi chạy; bổ sung tài liệu thực có quyền sử dụng và nhãn được rà soát.
4. Kiểm tra giao diện, render từng trang DOCX/PDF, sửa chữ và ô bảng trong Word; lập golden files đã kiểm tra tay.
5. Kiểm tra cài sạch và chạy stress ở giới hạn công bố trước khi nghiệm thu toàn dự án.
