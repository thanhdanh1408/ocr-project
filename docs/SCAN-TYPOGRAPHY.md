# Cải tiến kiểu chữ và OCR của tài liệu scan — 03/12/2026

## Phạm vi

Bản sửa trước giữ được một trang và hai bảng nhưng chưa giống nguồn: thiếu đậm/nghiêng, cỡ chữ dao động, bảng dùng font mặc định và chữ căn trái/trên. OCR còn làm mất dấu và đọc sai số mục. Không coi kiểm thử chức năng đạt là bằng chứng độ giống hình thức.

## Thay đổi

- So khớp các mẫu glyph của bốn họ font phổ biến với vùng chữ trong ảnh để ước lượng họ font. So sánh nét thường/đậm/nghiêng theo cụm chữ, yêu cầu mức cải thiện đủ rõ trước khi thêm đậm hoặc nghiêng. Cỡ chữ lấy từ nhiều từ và ổn định theo trang; baseline lấy từ hình học glyph thay vì đặt đỉnh hộp OCR làm đỉnh font.
- IR của ô bảng giữ dòng và từ, gồm thông tin font/cỡ/kiểu chữ. Căn ngang/dọc được suy từ hộp nội dung trong ô. Word sử dụng font tường minh, căn ô, dòng ngắt và viền bảng thay vì Cambria 10 pt mặc định. Các trường IR mới là bổ sung có giá trị mặc định để giữ khả năng đọc dữ liệu cơ sở.
- Ưu tiên bộ mô hình tessdata_best trên máy có đủ vie/eng/osd; TESSDATA_PREFIX tường minh vẫn được ưu tiên. Container tải vie/eng từ revision cố định và kiểm tra SHA-256 trong configs/ocr-models.json; không gọi dịch vụ OCR bên ngoài.
- Đọc lại tối đa 16 dòng đầu của mỗi trang tiếng Việt bằng ngưỡng Otsu cục bộ; tiêu đề nhiều chữ hoa dùng vie. Ô có tiếng Việt có thể được đọc lại riêng. Chỉ đổi token tương ứng khi so sánh với pixel nguồn tốt hơn, không nhận lượt đọc lại nếu làm gộp/tách token. Ghi raw_text, before/after và phương pháp trong IR/Document.changes; không dùng thay thế từ điển theo tên người, địa danh hoặc tên file.
- Giới hạn OpenMP mặc định một luồng cho tiến trình OCR để tránh quá nhiều luồng trên máy chủ ít CPU.

## Kiểm chứng ca người dùng

Đối chiếu PDF scan gốc và bản DOCX lỗi người dùng gửi. Bản mới được dựng tự động từ cùng PDF, không sửa tay nội dung trong DOCX. Kết xuất kiểm tra bằng LibreOffice: một trang; hai bảng 4×5 và 4×3; họ font Times New Roman/cỡ 12,5 pt ước lượng trong ca này; tiêu đề/đầu bảng/nhãn ký có đậm, ngày tháng có nghiêng, ô đầu bảng căn giữa.

Các cụm đã được kiểm tra bằng mắt so nguồn: số mục III và IV, TÓM TẮT, NGUYÊN, Tỉnh Đắk Lắk, chứng chỉ, phương nơi đăng ký hộ khẩu. Các mẫu in hằn mặt sau không được phục dựng thành nội dung mặt trước. Đây là kiểm chứng một ca cụ thể, không phải đo CER tổng quát hoặc xác nhận hoàn toàn trên Microsoft Word.

## Giới hạn

Font scan không có metadata nên kiểu chữ là ước lượng thị giác. Font không có trên máy đích, nguồn có nhiều cỡ/font, nền nhiễu hoặc chữ mờ có thể khác; cần tiếp tục kiểm tra. Quá trình đọc lại không bảo đảm mọi token tốt hơn, nên vẫn lưu xuất xứ và cảnh báo. Chưa đánh giá lại holdout độc lập; giữ nguyên báo cáo synthetic-v1 cũ.

Mô hình chính thức: https://github.com/tesseract-ocr/tessdata_best (Apache-2.0). Revision và mã băm cụ thể nằm trong manifest; không tải từ nhánh thay đổi khi build.
