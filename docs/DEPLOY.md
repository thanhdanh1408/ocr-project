# Deploy ứng dụng OCR bằng Docker

Ứng dụng dùng Tesseract, LibreOffice và một worker Python chạy nền. Docker đóng gói các engine và dữ liệu `vie`, `eng`, `osd`; không đưa công cụ Windows, tài liệu người dùng hoặc runtime vào image/Git. Chỉ chạy **một instance, một Uvicorn worker**, vì hàng đợi và file tác vụ hiện lưu tại chỗ.

## Render

Repo: https://github.com/thanhdanh1408/ocr-project

Import repo bằng Blueprint `render.yaml` hoặc tạo Web Service, chọn Docker và nhánh `main`. Thiết lập:

- `OCR_HTTP_USER`: tên đăng nhập, mặc định `admin`.
- `OCR_HTTP_PASSWORD`: mật khẩu riêng, nhập trong phần Environment của Render; không đưa vào repo hoặc chat. Image từ chối khởi động nếu thiếu mật khẩu.
- `OCR_REQUIRE_AUTH=true` và `OCR_RUNTIME=/data/runtime` đã có trong image/Blueprint.
- Host do Render cấp được chấp nhận qua `RENDER_EXTERNAL_HOSTNAME`. Với domain riêng, thêm `OCR_ALLOWED_HOSTS=ten-mien-cua-ban` (nhiều host ngăn cách bởi dấu phẩy).
- Health check: `/health`. Endpoint này chỉ trả trạng thái sống, không chứa dữ liệu tác vụ và không yêu cầu đăng nhập. Các trang/API khác cần HTTP Basic Auth qua HTTPS.

Blueprint dùng plan `free` cho demo, không tự chọn gói tính phí. OCR/LibreOffice có thể vượt tài nguyên của gói miễn phí; cần đo trên máy chủ thật và được chủ tài khoản chấp thuận trước khi nâng gói. Không coi việc health check thành công là các luồng chuyển đổi đã đạt.

Không có disk bền vững trong Blueprint này. Restart/redeploy có thể mất tác vụ và file trước thời hạn giữ 24 giờ. Nếu cần giữ qua restart, cấu hình persistent disk tại `/data` trên gói có hỗ trợ, sau khi chốt chi phí. Tài khoản truy cập hiện dùng chung một mật khẩu, chưa có phân quyền nhiều người; chỉ dùng cho demo riêng hoặc nhóm được tin cậy.

## Chạy Docker trên máy có Docker Engine

```powershell
docker build -t ocr-project .
$env:OCR_HTTP_PASSWORD = Read-Host 'Mat khau truy cap demo'
docker run --rm -p 8000:8000 -e OCR_HTTP_PASSWORD -v ocr-data:/data ocr-project
```

Mở http://localhost:8000, đăng nhập `admin` với mật khẩu đã đặt. Không dùng mật khẩu thật của dịch vụ khác. Với máy chủ công khai, luôn đặt HTTPS qua nhà cung cấp hoặc reverse proxy.

## Font trên Linux

Image dùng Liberation, Carlito và Caladea thay cho các họ font Microsoft tương ứng. Không sao chép font Windows lên Git. Bộ đo độ rộng chữ có đường dẫn font Linux riêng; hành vi Windows giữ nguyên. Vì font/renderer khác môi trường Windows, phải đối chiếu tài liệu thực sau deploy; không suy rộng kết quả bố cục Windows cho Linux.

## Kiểm chứng build và deploy

Workflow `.github/workflows/ci.yml` chạy pytest trên Windows và build image trên Linux, kiểm tra engine/ngôn ngữ, năm luồng chuyển đổi và HTTP authentication. Workflow chỉ chạy sau khi mã được đẩy lên GitHub; file workflow có mặt không có nghĩa CI đã đạt.

Sau deploy, kiểm tra:

1. `/health` trả 200; `/api/jobs` khi chưa đăng nhập trả 401.
2. Sau đăng nhập, tải một mẫu synthetic từ `samples/`, chạy ảnh/PDF → Word, Word → PDF, Excel → Word/PDF; tải kết quả và đối chiếu font/bố cục.
3. Chạy một tác vụ đủ dài và kiểm tra log xem worker có bị dừng vì thiếu RAM/timeout không.

## Vercel

Vercel hiện hỗ trợ [Container Runtime beta](https://vercel.com/docs/functions/runtimes/container). Tuy nhiên instance tự scale và hàng đợi/file cục bộ của ứng dụng này chưa được thiết kế để chia sẻ giữa các instance. Vercel cũng có [giới hạn request body và thời gian chạy](https://vercel.com/docs/functions/limitations). Vì vậy không đưa bản hiện tại lên Vercel rồi coi là triển khai đầy đủ; cần thiết kế storage/queue dùng chung hoặc chuyển backend xử lý sang dịch vụ phù hợp.

Không đưa mật khẩu, token, `.env`, file người dùng, `runtime/`, `verification/` hoặc `artifacts/` vào commit. GitHub chỉ chứa mã, tài liệu dự án và bộ mẫu tổng hợp.
