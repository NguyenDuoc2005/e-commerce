# Công cụ backend local

Một điểm vào: `backend-microservice/dev.ps1`. Chạy từ thư mục gốc repo bằng PowerShell.
Không cần nhớ từng script triển khai; các file dưới tools giữ riêng theo chức năng.

```powershell
# Xem cách dùng, không khởi động hay ghi dữ liệu.
.\backend-microservice\dev.ps1

# Có data demo, cả chatbot và frontend. Bỏ -SkipBuild khi Java source đã đổi.
.\backend-microservice\dev.ps1 up -SkipBuild

# Chỉ backend, không seed. Chatbot cần cấu hình DB/token hợp lệ từ trước.
.\backend-microservice\dev.ps1 start -SkipBuild
.\backend-microservice\dev.ps1 start -SkipBuild -WithChatbot

.\backend-microservice\dev.ps1 status
.\backend-microservice\dev.ps1 stop

# Xem kế hoạch lệnh, không thực thi:
.\backend-microservice\dev.ps1 up -Plan
```

Nếu Windows chặn script, dùng dạng:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 status
```

`start` giữ chế độ local Java/IntelliJ sẵn có; không tự cấu hình secret chatbot.
`up` dùng runtime demo DPAPI và dữ liệu bổ sung như [hướng dẫn seed](demo_seed/README.md).
`stop` chỉ dừng backend xác định thuộc repo, giữ Docker và DB. FE chạy bằng `npm run dev`
dừng riêng bằng Ctrl+C; FE do `up` bật nền cần dừng tiến trình Vite của thư mục `FE` riêng.
`status` chỉ đọc health, báo riêng chatbot nếu chưa bật; exit code khác 0 nếu có service thiếu.
Gradle `startLocalBackend`/`stopLocalBackend` và shared IntelliJ configuration vẫn dùng được.

## Cấu trúc

```text
backend-microservice/
├── dev.ps1                    # Điểm vào duy nhất cho thao tác hằng ngày
├── docker-compose.yml         # Giữ chỗ cũ để giữ project/volume và relative mount
├── build.gradle, gradlew*     # Giữ layout Gradle và service modules
└── tools/
    ├── local/                 # Runner Java, vòng đời chatbot, health
    ├── database/              # Init/reset chuyên dụng, không chạy mặc định
    ├── e2e/                   # 10 flow nghiệp vụ, 1 orchestrator, smoke
    ├── demo_seed/             # Engine, SQL gốc, datasets, test và hướng dẫn seed
    └── tests/                 # Test cấu trúc và dispatch của dev.ps1
```

Các thư mục cấu hình monitoring, search, filebeat/logstash và build context Docker vẫn có
người dùng thật. Không xóa module, Gradle wrapper, migration hoặc file mount để làm gọn cây.
Các thư mục `.gradle`, `build`, `logs`, `.venv` là cache/runtime; lần dọn này không đụng vào.

## Dữ liệu mẫu

```powershell
.\backend-microservice\dev.ps1 seed -Task plan
.\backend-microservice\dev.ps1 seed -Task prepare
.\backend-microservice\dev.ps1 seed -Task apply
.\backend-microservice\dev.ps1 seed -Task verify
.\backend-microservice\dev.ps1 seed -Task plan -Service chatbot
.\backend-microservice\dev.ps1 seed -Task new-service -Name example
```

Manifest nằm tại `demo_seed/datasets/<service>/manifest.json`, source SQL chung trong
`demo_seed/seed-demo-data.sql`. Chọn service bao gồm dependency của nó. Thêm trường/service
theo [hướng dẫn seed](demo_seed/README.md), không reset để né schema drift.

## E2E và test

E2E là kiểm tra một luồng đi qua nhiều thành phần thật. Ví dụ: đăng nhập → gateway →
chatbot → MySQL, kiểm buyer chỉ đọc được hội thoại của mình. Test unit dùng mock kiểm
một phần nhỏ; integration MySQL kiểm DB thật riêng. Không cần gộp mọi assertion vào một file.
Xem [danh sách flow và cách chọn](e2e/README.md).

```powershell
.\backend-microservice\dev.ps1 test -Suite tooling
.\backend-microservice\dev.ps1 test -Suite seed
.\backend-microservice\dev.ps1 test -Suite chatbot
.\backend-microservice\dev.ps1 test -Suite seed-mysql
.\backend-microservice\dev.ps1 test -Suite chatbot-mysql

.\backend-microservice\dev.ps1 e2e                  # Chỉ liệt kê, không tự chạy full
.\backend-microservice\dev.ps1 e2e -Flow smoke      # Chỉ đọc, cần stack/data demo
.\backend-microservice\dev.ps1 e2e -Flow full -FlowParameters @{Label='CLEAN1'} -Plan
```

`seed-mysql`/`chatbot-mysql` tạo container test riêng rồi dừng đúng container, không reset
MySQL marketplace. `smoke` kiểm 12 health, search, login demo, lịch sử/chatbot owner và FE;
không seed/reindex, đặt/hủy đơn, thanh toán, gửi email hoặc stop/start service.

Các flow nghiệp vụ `registration`, `catalog`, `cart`, `checkout`, `order-payout`,
`promotion`, `social`, `dispute`, `report`, `admin` và `full` **ghi dữ liệu kiểm thử**.
`full` còn dừng/bật seller/cart để thử degraded mode; dùng stack local từ `dev.ps1 up`
để restart giữ đúng token của phiên demo. Cần dữ liệu fixture và trạng thái phù hợp;
nhãn CLEAN1/CLEAN2 không làm runner tự reset. Xem `param(...)` của flow và truyền tham số
bằng `-FlowParameters @{...}`; `-Plan` chỉ kiểm đích gọi, không chứng minh flow đạt.
Các flow cũ có giả định snapshot/tài khoản riêng; không coi việc parse thành công là E2E PASS.

## File đã bỏ và lệnh thay thế

| Cũ | Hiện tại |
|---|---|
| `demo-data.ps1 up` | `dev.ps1 up` |
| `demo-data.ps1 apply` | `dev.ps1 seed -Task apply` |
| `run-all.ps1`, `start-backend.ps1`, `stop-all.ps1` ở gốc | `dev.ps1 start/stop`; triển khai trong local/ |
| `e2e-*-flow.ps1` ở gốc | `dev.ps1 e2e -Flow <tên>`; triển khai trong e2e/ |
| `e2e-clean-regression.ps1` | Bỏ alias trùng, dùng `dev.ps1 e2e -Flow full` |
| `reset-and-run-demo.ps1` | Bỏ wrapper mặc định xóa 8 DB; dùng `dev.ps1 up` để thêm dữ liệu |
| `Chạy PowerShell ở root project.txt` | Bỏ hướng dẫn reset trùng/lỗi thời; đọc tài liệu này |

Init/reset chuyên dụng còn ở `database/` cho việc chủ động bảo trì. Không được gọi từ
`up`, `start` hay `e2e`. Script reset vẫn xóa 8 DB Java được liệt kê trong nó, không bao
gồm chatbot; không dùng để khởi tạo service mới. Không chạy reset trong lần dọn thư mục này.
