# Kiểm tra và sửa các lỗi preserve đã được báo — 03/12/2026

Đã sửa trong phạm vi sáu nhóm yêu cầu. Kết xuất kiểm chứng bằng LibreOffice giữ nguyên vị trí chữ so với bản trước sửa trên file người dùng; đã xem đối chiếu đủ tám trang với PDF gốc. Không có mất/thừa từ hay chồng từ trên lần chạy này. Chưa kiểm chứng mở và sửa trong Microsoft Word thật: công cụ điều khiển ứng dụng báo không kết nối được native pipe.

## Phạm vi mã thay đổi

- `ocr_app/word_builder.py`: chèn framePr, run spacing, text scale và tblpPr bằng `insert_element_before` theo thứ tự thuộc tính; tính vị trí baseline bằng baseline và cỡ chữ của từ đầu dòng; tiền tố subset font 4–8 chữ; lỗi đọc lại số bảng dùng ValueError.
- `ocr_app/pdf_reader.py`: chỉ tạo decoration khi có fill khác trắng hoặc stroke có độ rộng dương. Không loại từng đường trắng khỏi trang có nét thật để tránh phá lớp che đồ họa. Trang ký tên chỉ có 16 hình tô trắng không sinh PNG trang trí nữa; trang có gạch chân đen vẫn giữ PNG.
- `ocr_app/ir.py`: thay toàn bộ assert trong validate bằng ValueError có thông điệp. Kiểm tra vẫn hoạt động với Python -O.
- `pytest.ini`: basetemp cố định `.pytest-tmp` trong dự án. Đây là thư mục test tự quản, không chứa dữ liệu người dùng. Đã chạy pytest hai lần liên tiếp mà không truyền basetemp thủ công.
- Test mới kiểm tra XML trực tiếp, bảng Word thật 2×2, baseline dòng nhiều cỡ chữ, decoration, subset font, Python -O, flow không mất từ, section xen dọc/ngang/dọc và ép Calibri không chồng từ. Không giảm ngưỡng test cũ.

Không thay đổi chữ ký API `pipeline.convert`. Không ghi đè file trong runtime, acceptance-lock hay final-synthetic-v1. Đầu ra kiểm tra ở `artifacts/preserve-review-fixes/`.

## Test trước và sau

Trước sửa, bộ test mới đầu tiên có **12 thất bại / 5 đạt**; các thất bại tái hiện thứ tự XML, baseline hỗn hợp cỡ chữ, ảnh trắng vô ích, font prefix 4/8 ký tự và validation bị vô hiệu hóa dưới -O. Sau sửa và bổ sung thêm test đếm bảng dưới -O, toàn bộ **46 test đạt**, bao gồm 28 test cũ. Một cảnh báo deprecation có sẵn của Starlette TestClient/httpx, không có test thất bại.

Lệnh chạy tại thư mục gốc:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --tb=short
```

## OOXML trên file người dùng tám trang

Đếm trực tiếp các phần tử con đứng sau một phần tử đáng lẽ phải đứng sau chúng trong `word/document.xml`. Đây là kiểm tra thứ tự bốn loại property container, không phải xác nhận toàn bộ gói DOCX qua XSD.

| Container | Phần tử sai thứ tự trước | Sau |
|---|---:|---:|
| pPr | 190 | 0 |
| rPr | 5.168 | 0 |
| tblPr | 0 | 0 |
| sectPr | 0 | 0 |
| Tổng | 5.358 | 0 |

Trước sửa có 190 pPr và 3.382 rPr chứa lỗi. Sau sửa không có child không nhận diện trong các container được quét. File người dùng không có bảng Word nên tblPr trên file này không phải bằng chứng dương cho bảng: test riêng tạo một bảng nổi, xác nhận đủ bốn ô và tblpPr nằm ngay sau tblStyle, rồi kiểm tra thứ tự XML độc lập với LibreOffice. Test này thất bại trên builder cũ.

## Kết xuất trên tài liệu người dùng

Nguồn chỉ đọc: `runtime/dc1895dd-cde8-4363-b406-4e1a471f9ed9/source.pdf` và DOCX cũ cùng thư mục. Bản mới được tạo tại `artifacts/preserve-review-fixes/preserve/result.docx` và kết xuất tại `preserve/render/result.pdf`.

| Kiểm tra | Kết quả |
|---|---|
| Số trang / kích thước | 8/8, mỗi trang 612×792 pt |
| Từ nguồn / đích | 1.786 / 1.786 |
| Từ thiếu / thừa | 0 / 0; so sánh multiset riêng từng trang |
| Cặp bbox từ chồng nhau | 0; giao nhau phải rộng và cao trên 0,1 pt mới tính |
| Ép toàn bộ font Calibri | 8 trang, 0 từ thiếu/thừa, 0 cặp chồng |
| Flow trên cùng PDF | 1.786 từ nguồn và đích, 0 thiếu/thừa |
| Vị trí đầu dòng tối đa lệch nguồn | dx 0,1201 pt; dy 0,5399 pt |
| Vị trí từng từ body, bỏ trang mục lục | dx 1,7937 pt; dy 0,5399 pt |
| Tọa độ bbox chữ trước/sau sửa | Trùng hoàn toàn trên cả tám trang |

**Ngưỡng từng từ body dx/dy ≤1 pt chưa đạt ở dx**; sai lệch 1,7937 pt tồn tại y hệt trước sửa. Không thay đổi hình học body hoặc hạ ngưỡng test để che kết quả. Sau khi được báo số đo, người dùng chỉ dẫn ưu tiên nhìn giống bản gốc và không lỗi. Đối chiếu ảnh không thấy khối chữ/ảnh/bảng bị dịch chuyển mới, cắt chữ, chồng chữ hoặc trang trắng phát sinh; điều đó không đồng nghĩa mọi tọa độ từng ký tự trùng tuyệt đối.

## Baseline mục lục: phân biệt nguyên nhân thực tế

Đã làm rõ cách chọn: baseline và cỡ chữ tham chiếu đều lấy ở từ đầu dòng, không lấy cỡ lớn nhất của các từ phía sau để đặt y. Test dòng hỗn hợp Times 12 pt / Calibri 14 pt phát hiện được lỗi trên mã cũ.

Trên PDF người dùng, từ đầu dòng vốn đã có baseline và các từ trong dòng mục lục đều cùng cỡ chữ. Vì vậy thay đổi này không làm thay vị trí kết xuất của file đó. Sai lệch **baseline thực** ở đầu dòng mục lục đo được tối đa **0,12 pt**, không phải 2,90 pt. Con số khoảng **2,9144 pt** là sai lệch *mép trên bbox* của phần dấu chấm/số trang khi Aptos được thay bằng Calibri có thông số ascender khác. Sai lệch bbox ngang tối đa mục lục khoảng **4,08 pt**, cũng đã có trước sửa.

Không dịch cả dòng lên 2,9 pt để làm bbox của Calibri trùng Aptos, vì làm vậy sẽ làm sai baseline của phần Times New Roman đang đúng. Chưa loại bỏ sự khác nhau về hình dạng và bbox glyph giữa hai font; không tuyên bố lỗi mục lục đã biến mất tuyệt đối.

## Kích thước và bảo toàn dữ liệu

DOCX cũ **271.750 byte**, DOCX mới **270.613 byte**, giảm **1.137 byte**. Đã bỏ ảnh decoration trắng trang ký tên; không giảm về 142 KB vì ảnh viền bìa và logo vẫn được giữ theo yêu cầu. Không nén hoặc loại ảnh hữu ích ngoài phạm vi sửa.

Đã so SHA-256 **1.423 file bảo vệ** trong runtime, acceptance-lock và final-synthetic-v1: **0 file thay đổi**. Chi tiết số đo, audit trước/sau và kết quả gate nằm trong `artifacts/preserve-review-fixes/acceptance.json`. Bản đối chiếu tám trang nằm trong thư mục `page-comparison/` của cùng lần chạy. Không ghi các bản này ngược vào runtime.

## Cách kiểm tra lại

Sau khi tạo các output tương ứng trong thư mục review riêng:

```powershell
.\.venv\Scripts\python.exe -X utf8 tests/verify_preserve_acceptance.py --review-dir artifacts/preserve-review-fixes --original-dir runtime/dc1895dd-cde8-4363-b406-4e1a471f9ed9
```

Lệnh audit trả mã 1 vì gate nghiêm ngặt từng từ dx ≤1 pt chưa đạt; không được nhầm với pytest thất bại. JSON giữ rõ trạng thái này. Báo cáo chỉ áp dụng cho file và môi trường đã chạy; chưa xác nhận hành vi sửa khung/bảng trong Microsoft Word thật hoặc mọi PDF khác.
