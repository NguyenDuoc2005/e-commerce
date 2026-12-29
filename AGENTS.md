# E-commerce · Hướng dẫn AI

Đây là nguồn quy tắc chính. Dùng [AI-DLC của repo](docs/ai/README.md) cho công việc hiện tại.
Đọc thêm đúng phần liên quan. Ưu tiên yêu cầu của người dùng và mã nguồn đang có.
Ghi **chưa xác minh** khi thiếu bằng chứng. Không dùng báo cáo cũ để kết luận trạng thái hiện tại.

## Bắt đầu

1. Đọc `git status --short`, diff đã và chưa stage cùng file mới liên quan. Giữ thay đổi của người khác.
2. Xác định kết quả mong muốn, phần ngoài phạm vi và cách chứng minh. Tra [bản đồ mã nguồn](docs/ai/repository-map.md).
3. Chọn mức theo [quy trình](docs/ai/workflow.md). Chỉ rút gọn cho việc nhỏ hoặc lỗi đã rõ và ít rủi ro.
   Tính năng và thay đổi rủi ro cao có bước duyệt thiết kế và kết quả. Tôn trọng quyền đã cấp đúng phạm vi.
4. Khi có đổi hợp đồng, đọc [API và Feign](docs/ai/skills/backend-contract/SKILL.md).
   Khi sửa tìm kiếm hoặc outbox sản phẩm, đọc [catalog và search](docs/ai/skills/catalog-search/SKILL.md).
   Khi sửa tiền, saga hoặc sự kiện chi trả, đọc [checkout và payout](docs/ai/skills/checkout-payout/SKILL.md).
   Với chatbot buyer, đọc [service và tool](docs/ai/skills/chatbot-service/SKILL.md)
   hoặc [kiểm thử và đánh giá](docs/ai/skills/chatbot-evaluation/SKILL.md) theo nhiệm vụ.

## Dự án và lệnh PowerShell

- Marketplace cho người mua, người bán và quản trị viên. `FE/` dùng Vue 3, TypeScript, Vite.
  Từ `FE/` chạy `npm run dev -- --host 127.0.0.1` để phát triển, `npm run build` để đóng gói.
- `backend-microservice/` có 11 ứng dụng Spring Boot và `common-lib`. Dùng JDK 17, Gradle Wrapper,
  Eureka và OpenFeign. Khi đã có cache Gradle, từ thư mục này kiểm tra giỏ hàng bằng
  `.\gradlew.bat :cart-service:test --no-daemon --offline --max-workers=1`.
  Đổi module theo [settings.gradle](backend-microservice/settings.gradle).
- Chọn đúng [lệnh kiểm tra](docs/ai/commands.md). Test dùng mock thuần không cần Docker.
  Chạy ứng dụng và E2E cần đúng hạ tầng và dữ liệu thử nghiệm. Không tự reset, seed, replay hay deploy.

## Các ràng buộc phải giữ

- Gateway loại header giả, kiểm tra JWT `ACCESS` và vai trò trên tuyến được bảo vệ.
  Tuyến seller cần `sellerId` và shop hoạt động. Giữ `TrustedRequestFilter` và token nội bộ.
  Xác minh chủ sở hữu tại service. Không dùng ID từ client làm bằng chứng phân quyền.
- Mỗi service quản lý dữ liệu của mình. Không đọc DB hay import entity/repository của service khác.
  Dùng API, DTO và snapshot. Không đặt entity JPA nghiệp vụ trong `common-lib`.
- Server xác nhận giá và tồn từ catalog, voucher từ promotion. Không tin tổng từ client hoặc dữ liệu tìm kiếm.
  Không dùng `double` hoặc `float` cho tiền. Xác định độ chính xác và cách làm tròn khi sửa phép tính.
- Giữ vòng đời đơn, tranh chấp, payout, chống lặp và bù trừ. Ghi thay đổi và outbox cùng transaction
  của service. Giữ khóa, nội dung sự kiện, xử lý trùng, retry và DLT theo từng luồng.
- Không ghi bí mật, token, mật khẩu hay dữ liệu thanh toán vào log, tài liệu, FE hoặc commit.
  Không trả password hash. Không sửa, format hoặc đưa vào patch `.env`, `logs/`, `build/`, `.gradle/`,
  `.idea/`, `.tmp/`, `hs_err_pid*.log` và `replay_pid*.log`.
- Java theo file lân cận, thường 4 dấu cách. FE theo [EditorConfig](FE/.editorconfig).
  Dùng DTO, validation và cách trả lỗi của module. Chỉ commit khi được giao, dùng Conventional Commit.

## Bàn giao

Đối chiếu [review P0/P1](docs/ai/review.md). Chỉ ghi `DONE` khi tiêu chí có bằng chứng,
kiểm tra bắt buộc đạt, không còn lỗi chặn và diff đúng phạm vi. Thiếu kiểm tra bắt buộc ghi `BLOCKED`.
Ghi [trạng thái và bước tiếp](docs/ai/task-record.md), thay đổi API/schema/config, kết quả kiểm tra,
giới hạn và cách hoàn tác. PR thay đổi UI cần ảnh. Hoàn thành công việc không tự cấp quyền phát hành.
