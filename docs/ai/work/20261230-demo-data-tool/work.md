# Công cụ dữ liệu mẫu cho marketplace

Ngày 30/12/2026 · `DONE` trong phạm vi công cụ và chạy demo local · Mốc nguồn `5d9975d`.
Giữ nguyên thay đổi U02 chưa commit; trạng thái duyệt U02 ở hồ sơ riêng không đổi.

## Inception

Chủ dự án yêu cầu tự thiết kế, triển khai và chạy công cụ seed mở rộng được khi thêm
service hoặc trường mới, gồm cả chatbot. Quyền lần này bao gồm nạp dữ liệu demo và chạy
stack local. Không reset DB, không sửa dữ liệu khách có sẵn, không triển khai U03 hoặc LLM.

Nguồn dữ liệu hiện có là `backend-microservice/tools/demo_seed/seed-demo-data.sql`, catalog P1 và
migration 001 của chatbot. Shared seed có layout catalog cũ, INSERT theo thứ tự cột
và thiếu released_amount của payout hiện tại. Reset wrapper xóa 8 DB nên không phù
hợp cho thao tác bổ sung. Snapshot local trước đó có dữ liệu demo đã được nạp bổ sung.

Chọn CLI Python chuẩn, entry point PowerShell, manifest theo service. Tách plan,
chuẩn bị schema có chủ đích, apply có backup/transaction và verify. Dùng tên cột tường
minh, mặc định giữ bản ghi trùng. Trường mới bắt buộc thiếu giá trị thì báo lỗi trước
ghi, giá trị bổ sung hoặc cập nhật phải khai báo. Mỗi service sở hữu schema/migration.
Không tự tạo tài khoản CDC hay cấp quyền toàn cục. Runtime local dùng secret mã hóa
theo user Windows, không ghi plaintext vào repo hoặc lệnh khởi động.

| AC | Điều kiện đạt |
|---|---|
| AC-01 | Một lệnh up chuẩn bị và nạp dữ liệu cho service có DB, kể cả chatbot, verify được số bản ghi. |
| AC-02 | Apply hai lần không nhân dữ liệu hoặc ghi đè bản ghi có sẵn. |
| AC-03 | Manifest có phụ thuộc, chọn service kéo đúng phụ thuộc, phát hiện cycle và service không hợp lệ. |
| AC-04 | Schema đổi được kiểm trước khi ghi, cột mới có thể cấu hình default/patch rõ ràng. Không tự ALTER đoán. |
| AC-05 | Chatbot chỉ có lịch sử đã lọc của buyer demo, ID ổn định, thời gian hợp lệ, revision 001, đọc được qua gateway. |
| AC-06 | Apply có backup, lỗi giữa chừng rollback DML, không DROP/TRUNCATE/DELETE hoặc cấp quyền CDC. |
| AC-07 | Có test offline và test MySQL thật trên container riêng, verify dữ liệu và stack local sau khi chạy. |

## Construction và Operations

Quyết định thực hiện: quyền tự thiết kế, xử lý và chạy local do chủ dự án cấp trực tiếp
trong phiên 30/12/2026. Không có quyền commit/merge/phát hành production. Công cụ chuẩn
Python và manifest SQL/JSON đủ dùng, không thêm skill/MCP/framework hoặc quy trình khác.

### Thay đổi và cách dùng

- Entry point sau khi gom công cụ: [dev.ps1](../../../../backend-microservice/dev.ps1), các lệnh
  `plan`, `prepare`, `apply`, `verify`, `up`, `new-service`.
- [Hướng dẫn duy nhất cho người dùng](../../../../backend-microservice/tools/demo_seed/README.md)
  mô tả thêm service/trường, dependency, natural key, defaults, patch có chủ đích,
  secret, backup và giới hạn. [Hướng dẫn local](../../../../RUN_PROJECT_LOCAL.md) và
  [lệnh kiểm tra](../../commands.md) dẫn tới công cụ, thay quickstart reset cũ bằng up bổ sung.
- [Engine](../../../../backend-microservice/tools/demo_seed) đọc metadata và compile mọi
  dataset trước ghi. Tên cột tường minh, giữ bản ghi trùng, collation so sánh theo cột DB,
  khóa advisory và transaction DML. Patch chỉ cột được chọn và chỉ khi ID bản ghi khớp,
  kể cả xung đột unique key khác. Schema thuộc service, không tự đoán migration.
- 12 manifest gồm 9 service có DB và 3 service không có dữ liệu nghiệp vụ. Auth có DB
  nhưng JWT không cần seed thêm bảng. Catalog dùng schema/seed P1; chatbot Alembic 001
  và fixture đã lọc; payout chỉ chọn đoạn ADD COLUMN released_amount khi còn thiếu từ
  migration do payout sở hữu. Không chạy UPDATE nghiệp vụ trong migration payout.
- [run-all.ps1](../../../../backend-microservice/tools/local/run-all.ps1) truyền môi trường trực tiếp
  cho Java, không ghi mật khẩu ra file lệnh. Thêm `-WaitForHealth` tùy chọn; tool dùng
  cùng `-WithNotification -WithChatbot`, đợi từng JVM để tránh dồn tải khởi động.
  Token gateway/mật khẩu chatbot local lưu DPAPI theo user Windows ngoài repo;
  chatbot runtime chỉ có quyền DML trên ecommerce_chatbot. Không ghi API key thật.

### Bằng chứng theo tiêu chí

Lệnh dưới đây chạy tại thư mục gốc trừ khi ghi khác. Kết quả ngày 30/12/2026.

| AC | Kiểm tra và kết quả |
|---|---|
| AC-01 | **PASS** `powershell -NoProfile -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 up -SkipBuild` exit 0, DEMO READY. 11 Spring Boot + FastAPI có health UP, 11 app đăng ký Eureka UP cộng discovery. Frontend `/trang-chu`, `/san-pham`, `/admin/login` HTTP 200. |
| AC-02 | **PASS** integration MySQL mới nạp hai lần: số dòng mọi bảng không đổi; sửa tên customer trước lần hai vẫn được giữ. Local apply chạy lại nhiều lần, nhóm seed vẫn đúng số lượng bên dưới. |
| AC-03 | **PASS** unit test chọn chatbot kéo user/catalog/order/promotion/seller, phát hiện cycle và service sai. `new-service` tạo manifest/schema/seed, không sửa runner tự động. |
| AC-04 | **PASS** unit + MySQL: thêm cột bắt buộc không default thì apply dừng trước ghi; thêm default nạp được; opt-in patch đổi 7 thành 9; ID khác trùng unique name không sửa bản ghi cũ. |
| AC-05 | **PASS** migration 001, 4 conversation/8 turn/16 message. Privacy seed qua đúng redactor. SQL verify owner và mốc expires_at-last_activity_at đúng 30 ngày. Hai buyer đọc được tin mẫu qua gateway, danh sách tách nhau, xem chéo trả 404. |
| AC-06 | **PASS** backup trước prepare/apply; integration lỗi SQL giữa batch rollback INSERT. Parser từ chối DROP/DELETE/TRUNCATE/ALTER trong seed. Không cấp quyền CDC toàn cục, không reset hay xóa dữ liệu cũ. |
| AC-07 | **PASS** 21 unit test công cụ, integration MySQL container riêng, 74 test chatbot, 21 test checker tài liệu, checker link/UTF-8, kiểm diff. Smoke gateway: login admin/buyer, search 4 sản phẩm, đọc lịch sử và owner isolation. |

Lệnh kiểm chứng:

```powershell
python -B -m unittest discover -s backend-microservice/tools/demo_seed/tests -p test_seed.py
python -B backend-microservice/tools/demo_seed/tests/integration_mysql.py
powershell -NoProfile -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 seed -Task verify
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p "test_*.py"
git diff --check
```

Từ `backend-microservice/chatbot-service/`:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m '(boundary or history) and not integration and not live'
```

74 passed, 2 warning deprecation thư viện; không gọi API LLM. Integration seed dùng
MySQL 8.4 container nhãn test riêng, dừng đúng container sau test; không reset DB local.
Rà UTF-8/khoảng trắng 30 file mới đạt. Đối chiếu secret runtime đang dùng với 44 file
review/log startup không phát hiện token gateway hoặc mật khẩu chatbot; chỉ báo số file,
không xuất giá trị. DPAPI chỉ đọc được trong ngữ cảnh user Windows ngoài sandbox.

Số liệu local sau chạy:

| Nhóm | Bản ghi |
|---|---|
| User | 3 customer, 2 staff |
| Seller | 3 seller, 2 banner, 4 review |
| Catalog | 8 category, 4 product, 12 variant |
| Cart | 2 cart, 3 cart_detail |
| Promotion | 4 voucher, 4 campaign |
| Order | 4 orders, 6 order_seller, 6 order_item, 4 dispute |
| Payout | 2 wallet, 4 receivable |
| Chatbot | 4 conversation, 8 turn, 16 message |

Các vòng kiểm tra ban đầu phát hiện và đã sửa: guard tạm cần chọn DB; collation biến
seed cũ khác cột hiện tại; PowerShell stdin cần dòng trống cuối block; handle stderr
không được giữ CLI chờ bởi child dài hạn. Thêm hai test Windows thực cho việc block
thực sự được chạy và lỗi stop ngăn start. Một lần bật JVM đồng loạt seller mất kết nối
MySQL; chế độ WaitForHealth sau sửa đã bật đủ stack thành công, không đổi cấu hình DB.

### Vận hành, giới hạn và hoàn tác

Backup trước lần up thành công: `%LOCALAPPDATA%\MarketplaceDemo\backups\20261230-102700-e0ffcae6\before-seed.sql`
(prepare) và `20261230-102709-873cd360\before-seed.sql` (apply) trong cùng thư mục backups.
Không đưa backup, DPAPI, `.venv`, log hoặc secret vào Git. Diff U02 hiện có vẫn giữ riêng;
không sửa tiếp unit U03, không đổi trạng thái duyệt U02 và không commit.

Search được làm mới một lần từ snapshot do API admin catalog tạo, search gateway có 4
sản phẩm. Không coi đây là bằng chứng CDC liên tục hoạt động; không cấp quyền CDC toàn
cục đã bị automatic approval từ chối ở phần thao tác trước đó. Thiết lập CDC là việc
riêng. Không xóa tài liệu search khác, không thay alias đang dùng. Lịch sử tên/giá trong
đơn cũ là snapshot từ seed gốc, không đổi theo tên/giá catalog P1 hiện tại; checkout phải
xác nhận lại giá/tồn qua service như source quy định.

Chatbot mới U02, chưa có UI/LLM, quota, tool hoặc cleanup job U03. Fixture không gia hạn
TTL khi apply lại; sau 30 ngày demo có thể hết hạn và verify qua API sẽ báo rõ. Các test
thanh toán thực, email/SMTP, mọi dashboard monitoring và CDC create/update/delete liên
tục **chưa xác minh**, ngoài phạm vi công cụ seed. Không khẳng định đã E2E mọi nghiệp vụ.

Khi lỗi: dừng lệnh gây tác động, giữ backup. DML lỗi rollback; DDL prepare của MySQL tự
commit nên phải kiểm schema trước thử lại. Không import full dump lên DB có thay đổi mới.
Khôi phục theo DB/bản ghi đã đối soát với backup là thao tác riêng, không tự xóa seed.
Có thể tắt backend bằng stop-all.ps1, bỏ dùng tool và bật runner cũ; dữ liệu bổ sung vẫn
giữ lại. Gỡ code công cụ không tự hoàn tác dữ liệu. Bước tiếp: chủ dự án review diff;
chỉ commit khi được yêu cầu. Với chatbot tiếp tục đúng trạng thái U02 ở hồ sơ của nó.
