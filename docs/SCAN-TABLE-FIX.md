# Sửa lỗi PDF scan sang Word — 03/12/2026

## Nguyên nhân

Một bản scan có lưới bảng nghiêng nhẹ không đáp ứng phép chiếu ngang/dọc của bộ phát hiện lưới. Phần bảng rơi vào OCR toàn trang; chữ tiêu đề nhiều dòng ở các ô khác nhau bị ghép lẫn. Bộ dựng preserve lấy chiều cao hộp cả dòng làm cỡ chữ khiến chữ bị phóng lớn, xuống dòng và chồng lên nội dung khác. Các dòng chấm dành để viết tay còn bị OCR thành ký tự rác.

## Bản sửa

- Thử chỉnh nghiêng theo các đoạn thẳng dài gần ngang. Chỉ nhận biến đổi nếu bộ xác thực đường kẻ hiện có tìm được nhiều bảng hoàn chỉnh hơn; giữ ma trận biến đổi trong IR. Không bật deskew đại trà cho mọi trang.
- Nhận dạng riêng từng ô có mực, bỏ đường kẻ và thêm lề trắng trước OCR. Không đọc một bảng nhiều ô như một đoạn văn liên tục.
- Dựng chữ OCR bằng Times New Roman, ước lượng cỡ theo trung vị chiều cao từ thay vì hộp bao cả dòng; đo độ rộng và khoảng cách cho chữ OCR như lớp chữ native.
- Giữ các dòng kẻ mảnh dài/dòng chấm dưới dạng ảnh vùng nhỏ và loại chúng khỏi OCR, thay vì xóa hoặc nhận thành chữ.

## Kiểm chứng

Ca người dùng: nguồn PDF scan một trang; bản cũ không có bảng Word và chữ phóng lớn/chồng lấn. Bản chuyển lại có một trang, hai bảng Word chỉnh sửa được (4×5 và 4×3), nội dung tiêu đề nằm trong ô tương ứng, các dòng chấm vẫn hiển thị. Đã kết xuất bằng LibreOffice và kiểm tra toàn trang. Dữ liệu người dùng chỉ lưu trong thư mục artifacts bị loại khỏi Git.

Ba kiểm thử hồi quy tổng hợp kiểm tra lưới nghiêng, OCR từng ô và giữ dòng chấm, cùng giới hạn cỡ chữ khi hộp dòng bao nhiều hàng. Không đưa tài liệu cá nhân vào kiểm thử hoặc kho mã.

Chưa bảo đảm OCR chính xác tuyệt đối: dấu tiếng Việt, số thứ tự và nội dung scan mờ/in hằn mặt sau vẫn cần đối chiếu. Bản sửa hình thức này không phải đánh giá lại CER trên tập holdout mới. Các báo cáo synthetic-v1 được giữ nguyên.
