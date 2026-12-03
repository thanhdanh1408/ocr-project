# Deploy ứng dụng OCR bằng Docker

Ứng dụng dùng Tesseract, LibreOffice và một worker Python chạy nền. Docker đóng gói các engine và dữ liệu `vie`, `eng`, `osd`; không đưa công cụ Windows, tài liệu người dùng hoặc runtime vào image/Git. Chỉ chạy **một instance, một Uvicorn worker**, vì hàng đợi và file tác vụ hiện lưu tại chỗ. Bản online mặc định mở công khai, không cần tài khoản hoặc mật khẩu; tác vụ được tách theo cookie ẩn danh của trình duyệt.

## Render

Repo: https://github.com/thanhdanh1408/ocr-project

Import repo bằng Blueprint `render.yaml` hoặc tạo Web Service, chọn Docker và nhánh `main`. Thiết lập:

- `OCR_PUBLIC_ACCESS=true`: mở công khai; bỏ Basic Auth kể cả khi biến mật khẩu cũ còn tồn tại. Cookie `ocr_visitor` ngẫu nhiên, HttpOnly, SameSite=Lax và Secure trên HTTPS giúp giới hạn đọc/chạy/tải/xóa tác vụ vào đúng trình duyệt. Cookie tồn tại 24 giờ; server chỉ lưu SHA-256 của mã cookie trong metadata tác vụ. Tác vụ cũ chưa có chủ sở hữu không được hiển thị công khai.
- `OCR_REQUIRE_AUTH=false` và `OCR_RUNTIME=/data/runtime` đã có trong image/Blueprint.
- Nếu muốn bản riêng có mật khẩu: đặt `OCR_PUBLIC_ACCESS=false`, `OCR_REQUIRE_AUTH=true`, `OCR_HTTP_USER=admin` và `OCR_HTTP_PASSWORD` bằng secret trên Render. Không đưa mật khẩu vào repo hoặc chat.
- Host do Render cấp được chấp nhận qua `RENDER_EXTERNAL_HOSTNAME`. Với domain riêng, thêm `OCR_ALLOWED_HOSTS=ten-mien-cua-ban` (nhiều host ngăn cách bởi dấu phẩy).
- Health check: `/health`. Endpoint này chỉ trả trạng thái sống, không chứa dữ liệu tác vụ. Nếu tạo service trực tiếp qua MCP mà chưa cấu hình được healthCheckPath, Render dùng kiểm tra TCP; vẫn phải thử `/health` và luồng chuyển đổi qua HTTP sau khi deploy.

Blueprint dùng plan `free` cho demo, không tự chọn gói tính phí. OCR/LibreOffice có thể vượt tài nguyên của gói miễn phí; cần đo trên máy chủ thật và được chủ tài khoản chấp thuận trước khi nâng gói. Không coi việc health check thành công là các luồng chuyển đổi đã đạt.

Không có disk bền vững trong Blueprint này. Restart/redeploy hoặc ngủ do không có traffic có thể mất tác vụ và file trước thời hạn giữ 24 giờ. Nếu cần giữ qua restart, cấu hình persistent disk tại `/data` trên gói có hỗ trợ, sau khi chốt chi phí. Website không có tài khoản, nên không khôi phục được lịch sử khi xóa cookie/đổi trình duyệt. Chưa có cơ chế quota nâng cao cho lưu lượng công cộng lớn.

## Chạy Docker trên máy có Docker Engine

```powershell
docker build -t ocr-project .
docker run --rm -p 8000:8000 -v ocr-data:/data ocr-project
```

Mở http://localhost:8000, dùng trực tiếp không cần đăng nhập. Với máy chủ công khai, luôn đặt HTTPS qua nhà cung cấp hoặc reverse proxy. API client cần giữ cookie giữa bước upload, theo dõi, chuyển đổi và tải xuống.

## Font trên Linux

Image dùng Liberation, Carlito và Caladea thay cho các họ font Microsoft tương ứng. Không sao chép font Windows lên Git. Bộ đo độ rộng chữ có đường dẫn font Linux riêng; hành vi Windows giữ nguyên. Vì font/renderer khác môi trường Windows, phải đối chiếu tài liệu thực sau deploy; không suy rộng kết quả bố cục Windows cho Linux.

## Kiểm chứng build và deploy

Workflow `.github/workflows/ci.yml` chạy pytest trên Windows và build image trên Linux, kiểm tra engine/ngôn ngữ, năm luồng chuyển đổi và HTTP public access. Workflow chỉ chạy sau khi mã được đẩy lên GitHub; file workflow có mặt không có nghĩa CI đã đạt.

Sau deploy, kiểm tra:

1. `/health`, `/` và `/api/jobs` trả 200 mà không có header Authorization; không có WWW-Authenticate. Hai trình duyệt khác nhau không xem/chạy/tải/xóa tác vụ của nhau dù biết UUID.
2. Tải một mẫu synthetic từ `samples/`, chạy ảnh/PDF → Word, Word → PDF, Excel → Word/PDF; tải kết quả và đối chiếu font/bố cục.
3. Chạy một tác vụ đủ dài và kiểm tra log xem worker có bị dừng vì thiếu RAM/timeout không.

## Render ngủ sau 15 phút nghĩa là gì?

Theo [Render Free](https://render.com/docs/free), web service Free ngủ sau 15 phút không có traffic đến, gồm cả HTTP và WebSocket. Đây là điều kiện của máy chủ, không phải bộ đếm 15 phút kể từ lúc mở website hoặc lần cuối bấm nút. Giao diện hiện tự gọi API cập nhật tác vụ khoảng 2,5 giây/lần, nên tab còn gửi yêu cầu sẽ giữ dịch vụ hoạt động; trình duyệt có thể hạn chế timer khi tab nền hoặc máy ngủ.

Ví dụ: đóng tất cả tab lúc 14:00, không còn người nào truy cập; khoảng 14:15 dịch vụ có thể ngủ. Lúc 15:00 có người mở lại cùng URL, Render tự khởi động dịch vụ, thường khoảng một phút. Không cần chủ website deploy lại. File và kết quả nằm trên ổ tạm sẽ mất khi ngủ/restart; mã nguồn và URL vẫn còn. Do đó tải kết quả về ngay, và giữ tab mở trong lúc chờ chuyển đổi.

## Vercel

Vercel hiện hỗ trợ [Container Runtime beta](https://vercel.com/docs/functions/runtimes/container). Tuy nhiên instance tự scale và hàng đợi/file cục bộ của ứng dụng này chưa được thiết kế để chia sẻ giữa các instance. Vercel cũng có [giới hạn request body và thời gian chạy](https://vercel.com/docs/functions/limitations). Vì vậy không đưa bản hiện tại lên Vercel rồi coi là triển khai đầy đủ; cần thiết kế storage/queue dùng chung hoặc chuyển backend xử lý sang dịch vụ phù hợp.

Không đưa mật khẩu, token, `.env`, file người dùng, `runtime/`, `verification/` hoặc `artifacts/` vào commit. GitHub chỉ chứa mã, tài liệu dự án và bộ mẫu tổng hợp.
