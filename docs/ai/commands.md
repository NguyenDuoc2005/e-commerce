# Lệnh và điều kiện chạy

Các khối sau dùng PowerShell. Mở đúng thư mục ghi ở từng mục. Chỉ chạy các dòng liên quan
đến thay đổi. Lưu thư mục, lệnh, kết quả thực và giới hạn vào [hồ sơ](task-record.md).
Xem [kết quả ngày 25/12/2026](work/20261225-ai-dlc/work.md) để phân biệt lỗi đã có.

## Tại thư mục gốc

```powershell
git status --short
git diff --name-only
git diff --cached --name-only
git diff --check
git diff --cached --check
```

Đọc cả nội dung diff và file mới có liên quan. `git diff --check` không bao phủ file untracked.
Khi sửa hướng dẫn AI, dùng Python 3.10 trở lên, chỉ cần thư viện chuẩn.

```powershell
python docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p "test_*.py"
```

[Trình kiểm tra](check_docs.py) rà file, UTF-8, khoảng trắng, liên kết Markdown nội bộ,
metadata và tham chiếu skill, module, một số cấu hình build, tên script và test trong tài liệu.
[Unit test](tests/test_check_docs.py) dùng thư mục tạm. Kiểm tra thủ công URL ngoài, nội dung
nghiệp vụ, quyền truy cập và khả năng công cụ tự nhận skill.

## Backend trong `backend-microservice/`

Cần JDK 17, wrapper và cache Gradle có quyền ghi. Các lệnh dùng `--offline` để tránh
tải dependency khi đã có bản phân phối Gradle và các gói cần thiết. Nếu thiếu cache,
ghi điều kiện thiếu và chỉ tải từ nguồn của dự án khi môi trường cho phép.
`--max-workers=1` giới hạn tài nguyên khi chạy local. Đây là lựa chọn cho lần kiểm tra này.

```powershell
.\gradlew.bat :cart-service:test --tests com.ecommerce.cart.service.impl.CartServiceImplTest --no-daemon --offline --max-workers=1
.\gradlew.bat :cart-service:test --no-daemon --offline --max-workers=1
.\gradlew.bat :catalog-service:test :promotion-service:test :seller-service:test --no-daemon --offline --max-workers=1
.\gradlew.bat :order-service:test :payout-service:test --no-daemon --offline --max-workers=1
.\gradlew.bat test --no-daemon --offline --max-workers=1 --continue
```

- Chọn lớp hoặc module hẹp nhất trước. Có thể tách từng task trong một dòng ghép.
  Đổi snapshot dùng chung cần kiểm cả catalog, cart, order, promotion và caller thực tế khác.
  Dùng dòng cuối cho thay đổi xuyên module. `--continue` tiếp tục task độc lập khi có lỗi.
- [Gradle gốc](../../backend-microservice/build.gradle) dùng JUnit Platform.
  `common-lib` là thư viện, không có `bootRun`. `NO-SOURCE` nghĩa là không có nguồn cho task.
  `UP-TO-DATE` không phải lần chạy test mới. Xem số test, lỗi và bỏ qua trong
  `build/test-results/test/` của từng module, không sửa hoặc commit kết quả sinh ra.
- Test Mockito, MockMvc độc lập và test đọc file hiện có chạy được khi không bật cả stack.
  Khi kiểm tra catalog cần giữ nguyên đường dẫn tới [mapping](../../backend-microservice/search-pipeline/elasticsearch)
  và [SQL](../../backend-microservice/catalog-service/src/main/resources/db/migration/manual).
  Xem lại điều kiện khi thêm test mới. Test mock không chứng minh luồng liên service chạy thật.

## Frontend trong `FE/`

Cần Node, npm và dependency khớp [package.json](../../FE/package.json).
Kiểm tra môi trường hiện có trước khi cài lại. Không sửa lockfile chỉ để chạy kiểm tra tài liệu.

```powershell
npm run build
npm run build:stage
npm run dev -- --host 127.0.0.1
```

- `build` chạy Vite. `build:stage` chạy `tsc -b` trước Vite ở mode stage. Đọc lỗi đầu tiên
  để biết bước nào chưa chạy. Chưa thấy script `test` hoặc `lint`. Build thành công chưa đủ
  xác nhận kiểu của tất cả component Vue hoặc hành vi giao diện.
- Dev server giữ terminal, [cổng 6688 cố định](../../FE/vite.config.ts). Nếu cổng đã bận,
  xác định tiến trình đang dùng. Không dừng phiên của người khác. Dừng phiên vừa chạy bằng Ctrl+C.
  Chỉ kiểm tra luồng đăng nhập, tạo đơn và thanh toán trên môi trường thử được phép.

## Khi cần chạy hệ thống thật

Điểm vào local là [dev.ps1](../../backend-microservice/dev.ps1), triển khai trong
[tools](../../backend-microservice/tools/README.md). `e2e` mặc định liệt kê;
`e2e -Flow smoke` chỉ kiểm tra đọc. Các flow nghiệp vụ/full ghi dữ liệu và cần được giao rõ.

```powershell
powershell -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 test -Suite tooling
powershell -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 status
powershell -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 e2e -Flow smoke
```

Công cụ dữ liệu demo theo service có [hướng dẫn và giới hạn](../../backend-microservice/tools/demo_seed/README.md).
Chỉ chạy apply/up khi đã được giao nạp dữ liệu hoặc chạy stack. Từ thư mục gốc:

```powershell
python -B -m unittest discover -s backend-microservice/tools/demo_seed/tests -p test_seed.py
python -B backend-microservice/tools/demo_seed/tests/integration_mysql.py
powershell -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 seed -Task plan
powershell -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 up -SkipBuild
```

Integration tạo và dừng MySQL test riêng. `plan` chỉ đọc; `up` backup, bổ sung data,
chuẩn bị schema và restart các tiến trình repo. Không dùng reset script để thêm service.

Đọc [RUN_PROJECT_LOCAL.md](../../RUN_PROJECT_LOCAL.md), [Compose](../../backend-microservice/docker-compose.yml),
[runner](../../backend-microservice/tools/local/start-backend.ps1) và [run-all](../../backend-microservice/tools/local/run-all.ps1).
Xác định dịch vụ, DB, cấu hình và dữ liệu dùng một lần trước khi khởi động. Đối chiếu
`startLocalBackend` trong Gradle với runner. Không chạy toàn stack để thay thế một test đơn vị.
Không tự reset, seed, xóa volume, đăng ký connector, đổi alias, replay, gọi cổng thanh toán
hay gửi email thật để kiểm tra tài liệu.
