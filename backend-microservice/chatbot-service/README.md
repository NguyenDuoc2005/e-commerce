# chatbot-service · U02

U01 đã được duyệt và commit riêng tại `5d9975d`. U02 lưu lịch sử thật trong MySQL
`ecommerce_chatbot`, có migration 001, kiểm owner, phân trang và xóa. Fixture U01 đã gỡ.
Nếu còn đặt `CHATBOT_U01_FIXTURE_ENABLED=true` thì startup từ chối để tránh chạy nhầm.

## Cài dependency và kiểm thử offline

Dùng Python 3.10 trở lên. Từ thư mục `backend-microservice/chatbot-service/` chạy

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q -m "boundary or history"
```

Bộ test offline dùng SQLite trong bộ nhớ với foreign key bật và cùng migration Alembic.
Không gọi Docker, DB đang chạy hoặc LLM. `requirements.txt` khóa cả dependency chạy,
driver và migration. `requirements-dev.txt` thêm công cụ test.

## Chuẩn bị DB riêng

Ứng dụng chỉ chấp nhận tên DB `ecommerce_chatbot`. Không có kết nối tới DB Java hoặc
cấu hình nhận URL database tùy ý. Trên MySQL của môi trường bạn quản lý, tạo riêng DB
nếu chưa có và cấp account chỉ có quyền trên DB đó. Tài khoản chạy cần SELECT, INSERT,
UPDATE và DELETE. Migration dùng tài khoản có thêm quyền DDL chỉ trong cùng DB.
Không dùng quyền root làm account chạy service.

Ví dụ tạo DB từ phiên quản trị MySQL đã được cấp quyền

```sql
CREATE DATABASE IF NOT EXISTS ecommerce_chatbot CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
```

Account và mật khẩu do bạn cấp, không có giá trị mặc định. Không lưu mật khẩu vào repo.
Từ terminal chạy chatbot, đặt biến môi trường tương ứng với `.env.example`. File mẫu
không tự được nạp. Có thể nhập mật khẩu mà không in ra màn hình

```powershell
$env:CHATBOT_DB_HOST = '127.0.0.1'
$env:CHATBOT_DB_PORT = '3307'
$env:CHATBOT_DB_NAME = 'ecommerce_chatbot'
$env:CHATBOT_DB_USER = Read-Host 'Account chi dung DB chatbot'
$dbSecret = Read-Host 'Mat khau DB chatbot' -AsSecureString
$env:CHATBOT_DB_PASSWORD = [Net.NetworkCredential]::new('', $dbSecret).Password
.\.venv\Scripts\python.exe -B -m alembic upgrade head
.\.venv\Scripts\python.exe -B -m alembic current
```

Chạy migration tường minh một lần trước khi start. Chạy lại khi đã ở `001` không đổi
dữ liệu. Service và runner chỉ kiểm schema, không tự tạo bảng khi nhận request.
Downgrade xóa dữ liệu đã bị khóa. Khi cần quay lui, dùng bản chạy tương thích schema
và snapshot đã duyệt. Không reset DB hoặc xóa volume.

## Khởi động và gọi qua gateway

Gateway và chatbot phải nhận cùng `SECURITY_GATEWAY_TOKEN`, không có default ở Python.
Nhập gateway token của stack local vào biến môi trường và xóa biến fixture U01 nếu còn

```powershell
$gatewaySecret = Read-Host 'Gateway token cho stack local' -AsSecureString
$env:SECURITY_GATEWAY_TOKEN = [Net.NetworkCredential]::new('', $gatewaySecret).Password
Remove-Item Env:CHATBOT_U01_FIXTURE_ENABLED -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -B -m chatbot_service --check
.\.venv\Scripts\python.exe -B -m chatbot_service
```

Chạy riêng Python theo cách trên nếu Eureka đã hoạt động. Gateway cần
`CHATBOT_ENABLED=true` và cùng gateway token. Nếu khởi động stack từ đầu, từ gốc repo
dùng `backend-microservice/run-all.ps1 -DbPort 3307 -WithNotification -WithChatbot`.
Runner truyền riêng các biến DB chatbot, không lấy thông tin DB Java để cấp cho Python.
Nếu dùng `start-backend.ps1`, lưu ý script vốn có bước dừng stack cũ và chuẩn bị hạ tầng.

Sau khi đăng nhập buyer bằng UI hoặc API auth hiện có, mở terminal gọi thử

```powershell
$buyerSecret = Read-Host 'Buyer access token' -AsSecureString
$buyerAccessToken = [Net.NetworkCredential]::new('', $buyerSecret).Password
$headers = @{Authorization="Bearer $buyerAccessToken"}
$base = 'http://127.0.0.1:8080/api/v1/buyer/chatbot'
$conversation = Invoke-RestMethod -Method Post -Uri "$base/conversations" -Headers $headers -ContentType 'application/json' -Body '{}'
$id = $conversation.data.id
$headers['Idempotency-Key'] = [guid]::NewGuid().ToString()
$body = @{text='Doi do mau trang co 41 khong?'} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$base/conversations/$id/messages" -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
Invoke-RestMethod -Uri "$base/conversations/$id/messages?limit=20" -Headers $headers
Invoke-RestMethod -Method Delete -Uri "$base/conversations/$id" -Headers $headers
Remove-Variable buyerAccessToken, buyerSecret, headers
```

Tạo trả 201. Tin nhắn trả 200, lịch sử có tin đã lọc và thông báo dịch vụ. Xóa trả 204,
đọc/xóa lại hoặc dùng buyer khác trả 404. Query chỉ nhận `limit` 1–50 và `cursor`.
Cursor bị sửa trả 422, cursor dùng sang owner hoặc hội thoại khác trả 404.
SSE trả 406 vì thuộc đợt sau. Không đưa token gateway vào request của buyer.

**Giới hạn U02.** LLM chưa bật. Phản hồi thực tế là “Tin nhắn đã được lưu. Tính năng trả
lời tự động chưa được bật.”, `outcome=unavailable`, `remainingToday=null`.
Phản hồi giả chỉ được inject trong test, không có biến môi trường bật model giả.
Chưa có quota, job dọn, tool hoặc framework agent.

## Lọc dữ liệu và hết hạn

Bộ lọc chỉ thay đoạn nhạy cảm bằng nhãn như `[SĐT]`, `[ĐỊA CHỈ]`, `[EMAIL]`, `[TOKEN]`.
Phần còn lại giữ nguyên, gồm giá, cỡ, mã đơn, phủ định, dấu câu và câu nối tiếp.
Unicode chuẩn hóa chỉ phục vụ dò vị trí. Nếu không xác định được ranh giới cần che,
trả 422 trước khi ghi tin. Không ghi nội dung thô, digest tính trên câu đã lọc.

Bộ lọc có giới hạn với tên không nhãn, tiếng lóng, số viết bằng chữ và cách chia nội
dung phức tạp. Test hồi quy kiểm lọc sót và lọc nhầm, không chứng minh lọc hết mọi PII.
Khi ghép ngữ cảnh, quét lại và từ chối chuỗi nhạy cảm nối qua các tin. Chưa gửi tới LLM.

Hết hạn đúng 30 × 24 giờ từ tin buyer mới nhất được chấp nhận. Đọc và replay không
gia hạn. Từ đúng mốc hết hạn, không đọc, ghi hoặc xóa được qua API. Bản ghi hết hạn
vẫn nằm trong DB đến khi U03 bổ sung job dọn. Xóa chủ động xóa cascade tin và lượt.
Phản hồi đang chờ kiểm lại owner, version và hạn trước khi ghi, không tái tạo hội thoại
đã xóa.

## Test tích hợp trên MySQL thật

Cần Docker với image `mysql:8.4`, JDK 17 và hai JAR đã build. Từ `backend-microservice/`

```powershell
.\gradlew.bat :api-gateway:test :api-gateway:bootJar :discovery-server:bootJar --no-daemon --max-workers=1
```

Từ thư mục chatbot, sau khi đặt `JAVA_HOME` đúng JDK 17

```powershell
.\.venv\Scripts\python.exe -B -u tests/integration_u02.py
```

Bài thử tạo container MySQL mang nhãn riêng, DB `ecommerce_chatbot`, user chỉ trong DB,
credential ngẫu nhiên qua environment và cổng loopback tạm. Nó không kết nối MySQL
3307 hoặc DB của service khác. Kiểm migration chạy lại, transaction, hai writer,
owner phân biệt hoa thường, cascade, hết hạn và luồng gateway/Eureka/Python thật.
Kết thúc kiểm nhãn container trước khi dừng đúng container test. Cần quyền đọc CIM
trên Windows cho phần kiểm start/stop runner.

## Dừng và quay lui

Chạy trong terminal thì Ctrl+C. Với tiến trình do runner quản lý, từ gốc repo có thể
chỉ dừng chatbot

```powershell
. .\backend-microservice\chatbot-runner.ps1
Stop-ChatbotU01Process
```

Tên helper giữ tương thích U01, nay dùng cho U02. `stop-all.ps1` gọi helper này trước
khi dừng Java. Nó kiểm PID, thời điểm tạo, đường dẫn và stop file. Sai owner thì giữ
metadata và báo lỗi, không dừng Python khác. Health `/health/ready` kiểm Eureka và
migration 001, `/health/live` chỉ kiểm tiến trình.

Để tắt tính năng, dừng service và tắt route gateway. Giữ DB, không downgrade phá dữ
liệu. Không bật lại fixture U01 như một cách rollback lịch sử. Có hai cảnh báo
deprecation từ OpenTelemetry và Starlette TestClient khi chạy pytest.

Nguồn dùng [SQLAlchemy transactions](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html),
[Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html) và
[Eureka REST](https://github.com/Netflix/eureka/wiki/Eureka-REST-operations).
Quyết định và bằng chứng ở [hồ sơ AI-DLC](../../docs/ai/work/20261229-chatbot-service/work.md).
