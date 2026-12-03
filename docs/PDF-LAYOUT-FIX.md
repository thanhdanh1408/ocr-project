# Sửa lệch bố cục PDF → Word — 03/12/2026

## Nguyên nhân

Builder trước đây gán A4/lề cố định, Arial, ghép các dòng thành đoạn và thêm ảnh theo luồng văn bản. Tọa độ trong IR không được dùng khi dựng Word. Khổ Letter, tiêu đề căn giữa, nhãn/giá trị trên cùng dòng, khoảng trắng lớn và mục lục vì vậy thay đổi vị trí. Ảnh nền có chữ native nằm đè lên bị bỏ, làm mất khung bìa.

## Thay đổi

- PDF mặc định dùng `layout=preserve`: đúng kích thước từng trang, khung chữ Word có tọa độ tuyệt đối, giữ dòng/font/cỡ chữ/baseline/màu và khoảng cách từ. Chữ vẫn chỉnh sửa được; không dùng ảnh toàn trang thay cho nội dung.
- Bảng tiếp tục là bảng Word với ô chỉnh sửa, đặt theo vị trí nguồn. Ảnh đặt theo tọa độ. Nét vector được giữ ở lớp trang trí riêng đã loại chữ và ảnh; ảnh nền trang trí chỉ được giữ sau khi kiểm tra không có mực tại các vùng chữ nằm đè lên, để tránh nhân đôi scan có lớp OCR.
- Tên font PDF được chuẩn hóa về họ font. Nếu Aptos không có ở thư mục font hệ thống trên Windows, dùng Calibri, điều chỉnh độ rộng theo PDF và cảnh báo rõ. Đây là thay font có kiểm soát, chưa phải nhúng font gốc.
- Giao diện có lựa chọn `Giữ vị trí theo trang PDF` và `Văn bản liền mạch, dễ biên tập lại`. CLI hỗ trợ `--layout preserve|flow`.

## Kiểm chứng

- 28 kiểm thử đạt, gồm ca mới chuyển PDF → Word → PDF rồi đối chiếu vị trí chữ, số trang, trang ngang, khổ giấy và màu viền ảnh nền. JavaScript qua kiểm tra cú pháp.
- 24/24 ca tích hợp ở `artifacts/integration-5dce7c82/integration.json` đạt sau bản sửa, gồm các luồng OCR/PDF/Word/Excel trên ba bộ mẫu.
- File người dùng 8 trang: đã kết xuất và xem đủ tám trang, kiểm tra bìa/logo/viền/mục lục/nội dung/phần ký tên; đúng 8 trang và tập từ trích xuất bằng nhau trên từng trang. Tọa độ từ được ghép tương ứng có sai số trái tối đa khoảng 4,1 pt, sai số trên khoảng 1,2 pt trong lần kiểm tra này. Không suy rộng số liệu này cho mọi PDF.
- Một PDF hỗn hợp 4 trang và một PDF bảng 4 trang được kết xuất lại đúng số trang. Bảng vẫn có cấu trúc Word.
- Đã tạo tác vụ mới bằng API local với `layout=preserve`; nội dung `word/document.xml` trùng với bản được xem, tác vụ thành công. Không ghi đè kết quả cũ.

## Giới hạn

Khung dòng giữ vị trí tốt hơn khi đọc và sửa cục bộ; thêm nhiều chữ có thể cần di chuyển/đổi kích thước khung trong Word. Font không có, chữ xoay/phối cảnh, nền ảnh có chữ hoặc bố cục phức tạp vẫn cần rà soát. Không cam kết giống hệt PDF trên mọi phiên bản Word. Kết xuất kiểm chứng lần này dùng LibreOffice, chưa có kiểm tra tương tác sửa trực tiếp trong Microsoft Word.

Mã ứng dụng đã thay đổi nên khóa đánh giá chất lượng synthetic-v1 cũ sẽ từ chối chạy trên mã hiện tại. Giữ nguyên báo cáo v1; sửa bố cục này không được coi là kết quả nghiệm thu lại chất lượng OCR.
