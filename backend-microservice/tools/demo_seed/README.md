# Dữ liệu demo mở rộng theo service

Chạy từ thư mục gốc repo bằng PowerShell, Python 3.10+, Docker Desktop, JDK 17 và Node/npm.
MySQL Docker của Compose dùng cổng host 3307. Không cần cài MySQL client trên Windows.

```powershell
# Chuẩn bị schema, bổ sung data, bật cả backend có chatbot và frontend.
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 up

# Dùng lại JAR đã build khi source Java không đổi.
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 up -SkipBuild
```

`up` khởi động MySQL/Kafka/Elasticsearch; tạo schema còn thiếu; chạy migration 002 của
chatbot; backup và seed; kiểm tra dữ liệu; dừng rồi bật lại backend của repo với
`-WithNotification -WithChatbot -WaitForHealth`; đợi health từng service và Eureka;
đồng bộ search một lần rồi bật FE. Bật tuần tự tránh dồn nhiều JVM cùng khởi tạo DB.
Không reset DB. Cần Docker Desktop đang chạy. Lần đầu có thể phải tải dependency.

- Giao diện: <http://localhost:6688/trang-chu>, sản phẩm: <http://localhost:6688/san-pham>.
- Buyer: `customer1@ecommerce.local` / `Admin@123`.
- Admin: <http://localhost:6688/admin/login>, `admin@ecommerce.local` / `Admin@123`.
- Eureka: <http://localhost:8761>; gateway: <http://localhost:8080>.

Đây là tài khoản công khai của bộ demo có sẵn. Không dùng cho production.
Chatbot hiện ở U03: có lịch sử, quota và job dọn; chưa có UI chatbot hoặc trả lời LLM.
Seed chatbot là hội thoại minh họa có nhãn `[Dữ liệu mẫu]`, không phải câu trả lời của model.
Buyer 1 và buyer 2 mỗi người có hai hội thoại; toàn bộ có 8 lượt và 16 tin nhắn đã lọc.

## Nạp thêm mà không khởi động lại

```powershell
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task prepare
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task plan
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task apply
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task verify

# Chọn chatbot và các dependency của nó; không có nghĩa là chỉ chạm DB chatbot.
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task plan -Service chatbot
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task apply -Service chatbot
```

`plan` chỉ đọc metadata và báo số dòng dự kiến, không in nội dung hoặc secret.
`prepare` tạo DB/bảng còn thiếu từ schema do service sở hữu; không xóa hoặc đổi cột đang có.
`apply` kiểm tra toàn bộ schema được chọn trước khi ghi, backup rồi ghi DML trong một
transaction InnoDB có advisory lock. Mỗi INSERT dùng tên cột tường minh. Bản ghi trùng
được giữ nguyên; lỗi SQL giữa chừng đóng kết nối và rollback DML. Không dùng INSERT IGNORE
để che lỗi dữ liệu. `verify` kiểm số bản ghi tối thiểu và bất biến catalog; không thay cho E2E.
Auth dùng JWT, notification/discovery/gateway không có dữ liệu nghiệp vụ để bịa thêm.

## Thêm service

```powershell
powershell -ExecutionPolicy Bypass -File backend-microservice\dev.ps1 seed -Task new-service -Name example
```

Lệnh chỉ tạo `example/manifest.json`, `schema.sql`, `seed.sql`. Thay bảng ví dụ `demo_item`
bằng schema và seed đúng nghiệp vụ trước khi chạy `prepare`/`apply`. Không cần sửa engine
cho service dùng SQL. `database` phải là `ecommerce_*`; `depends_on` khai báo tên manifest
cần có trước. Thêm `checks` đủ chứng minh dữ liệu và kiểm tra ID tham chiếu xuyên bộ demo.
Service dùng migration khác Alembic chatbot cần adapter migration được review riêng.
Thêm service vào runner khởi động là một thay đổi riêng; scaffold không tự sửa runner.

Manifest trong `datasets/` trỏ tới `tools/demo_seed/seed-demo-data.sql` theo đúng schema,
riêng catalog dùng seed P1 hiện hành. Mọi source path trong manifest tính từ backend root.
Nguồn SQL chỉ nhận `CREATE TABLE IF NOT EXISTS`, `INSERT ... VALUES` và biến `SET @...`;
DDL tách khỏi transaction dữ liệu. Không thực thi DROP/TRUNCATE/DELETE hoặc UPDATE
nghiệp vụ từ file seed. Giá trị JSON nhận string/int/bool/null; tiền thập phân viết string.
Dùng ID ổn định; bảng sinh UUID/auto-increment phải có `natural_keys` phù hợp.

## Thêm trường vào service cũ

1. Viết/chạy migration trong service sở hữu trước. Tool không tự đoán ALTER khi `plan` lỗi.
   `schema_patches` chỉ được chọn một đoạn ADD COLUMN khớp migration hiện có; không chạy
   UPDATE tiền hay toàn bộ migration thay cho chủ service. Xem manifest payout làm ví dụ.
2. Thêm cột vào INSERT có tên cột, hoặc khai báo `defaults` trong manifest. Cột mới có
   default DB/nullable có thể bỏ qua. Cột bắt buộc không có giá trị làm toàn bộ `apply`
   dừng trước backup/DML, không âm thầm điền dữ liệu đoán.
3. Nếu muốn cập nhật cột đó cho **bản ghi demo đã tồn tại**, khai báo `patch_columns`
   theo bảng. Chỉ cho bảng có seed ID ổn định; chỉ cột được nêu mới thay đổi. Đây là opt-in
   ghi đè có chủ đích, cần review ID và backup. `defaults` đơn thuần chỉ hỗ trợ INSERT mới.
4. Chạy `plan`, `apply`, `verify`, rồi test nghiệp vụ/API tương ứng. Không sửa seed cũ
   thành lệnh reset để né schema drift.

Ví dụ các trường trong manifest:

```json
{
  "defaults": {"demo_item": {"new_field": 0}},
  "patch_columns": {"demo_item": ["new_field"]},
  "natural_keys": {"demo_history": ["item_id", "event_type", "created_at"]}
}
```

Chatbot dùng `datasets/chatbot/history.json`, thời gian tương đối tại lần thêm mới, không gia hạn hội thoại
đã có mỗi lần seed. Owner lấy từ customer demo cố định; không có token, địa chỉ hay SĐT thật.
`prepare` kiểm dữ liệu qua đúng bộ lọc privacy của service. User xóa hội thoại demo rồi
chạy lại apply thì hội thoại mẫu được thêm lại theo ID; đây là hành vi nạp fixture local.

## Secret, backup và giới hạn

Runtime local của tool tạo gateway token và mật khẩu DB chatbot ngẫu nhiên, lưu ciphertext
DPAPI theo user Windows tại `%LOCALAPPDATA%\MarketplaceDemo\runtime-*.dpapi`, ngoài repo.
Chỉ truyền vào môi trường tiến trình con; runner Java không tạo file lệnh chứa mật khẩu.
Chatbot runtime chỉ được SELECT/INSERT/UPDATE/DELETE trên `ecommerce_chatbot.*`. Root Docker
chỉ dùng cho chuẩn bị schema, backup/seed và cấu hình datasource Java local hiện có.
Không cấp quyền CDC toàn cục. Không sửa `.env` và không bật LLM hoặc tiêu tiền API.

Backup ở `%LOCALAPPDATA%\MarketplaceDemo\backups\<timestamp-id>\before-seed.sql`, gồm
các DB được chọn đã tồn tại. Cất backup như dữ liệu riêng tư. DDL của `prepare` tự commit
theo MySQL, không được rollback bởi transaction DML. Khi lỗi, dừng và kiểm tra bước lỗi;
đừng import full dump lên DB đang có dữ liệu mới. Khôi phục là thao tác riêng cần chọn đúng
DB/bản ghi và duyệt tác động. Tool không có lệnh tự xóa data hay tự restore.

`up` làm mới tài liệu search của các sản phẩm active bằng snapshot catalog thực, giữ alias
đang có; chỉ tạo mapping/alias khi chưa có. Không xóa tài liệu khác hoặc đổi alias hiện có.
Đây là sync tại thời điểm chạy, chưa thay thế CDC cho sửa/xóa sản phẩm về sau. CDC vận hành
liên tục theo [runbook search](../../search-pipeline/README.md), cần cấp quyền riêng.
Các Kafka consumer chạy như stack local hiện tại; seed không phát sự kiện đơn/payout/email.
Không kiểm thử thanh toán, gửi email hoặc toàn bộ dashboard monitoring bằng lệnh này.

## Kiểm tra công cụ

Từ thư mục gốc repo:

```powershell
python -B -m unittest discover -s backend-microservice/tools/demo_seed/tests -p test_seed.py
python -B backend-microservice/tools/demo_seed/tests/integration_mysql.py
```

Lệnh thứ hai tạo một MySQL container riêng với cổng ngẫu nhiên, thử DB mới, apply hai lần,
giữ sửa đổi có sẵn, schema drift/default/patch và rollback; cuối cùng dừng container có nhãn
test khớp. Không dùng DB marketplace đang chạy. Không cần API LLM.
