# chatbot-service · U01

U01 có FastAPI, kiểm header tin cậy, health và vòng đời Eureka. Tính năng lưu lịch sử
thuộc U02. API danh sách trong U01 chỉ trả rỗng khi bật fixture tường minh.

## Chuẩn bị

Dùng Python 3.10 trở lên. Các phiên bản trong lock đã được thử trên Windows, Python
3.10.7. Từ thư mục `backend-microservice/chatbot-service/` chạy

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q -m boundary
```

`requirements.txt` khóa dependency chạy, `requirements-dev.txt` khóa thêm bộ test.
Không cần MySQL hay API key LLM cho U01. `.env.example` chỉ là mẫu, ứng dụng đọc môi
trường của tiến trình. Các SDK và cấu hình LLM sẽ được thêm ở U04 và U06B.

## Thử toàn luồng bằng dữ liệu giả

Từ `backend-microservice/`, chọn JDK 17 qua `JAVA_HOME` rồi build hai JAR

```powershell
.\gradlew.bat :api-gateway:test :api-gateway:bootJar :discovery-server:bootJar --no-daemon --max-workers=1
```

Sau đó từ thư mục service chạy

```powershell
.\.venv\Scripts\python.exe -B -u tests/integration_u01.py
```

Bài thử khởi động Eureka, gateway và Python thật trên các cổng loopback tạm. Nó tự tạo
credential giả, kiểm JWT, vai trò, header giả, heartbeat, dừng và hủy đăng ký, rồi dọn
đúng các tiến trình vừa tạo. Nó không dùng DB, tài khoản hay token của stack hiện có.
Chỉ chạy thủ công, không nằm trong nhóm pytest offline. Cần Windows PowerShell để
kiểm thêm runner. Test Java dùng gateway thật và HTTP backend giả để kiểm route chat
seller được giữ nguyên, cùng trường hợp chatbot chưa bật.

## Tự gọi gateway trên stack local

Hạ tầng Java cần có sẵn theo hướng dẫn repo. Từ gốc repo, nhập gateway token bạn cấp
cho môi trường local. Cùng giá trị được kế thừa bởi gateway và Python, không có mặc định
cho chatbot. Bật fixture để thử danh sách rỗng

```powershell
$gatewaySecret = Read-Host 'Gateway token cho stack local' -AsSecureString
$env:SECURITY_GATEWAY_TOKEN = [Net.NetworkCredential]::new('', $gatewaySecret).Password
$env:CHATBOT_U01_FIXTURE_ENABLED = 'true'
powershell -ExecutionPolicy Bypass -File backend-microservice\run-all.ps1 -DbPort 3307 -WithNotification -WithChatbot
```

Runner kiểm token, interpreter, cổng và dependency trước khi build hoặc chạy service.
Chatbot mặc định bind `127.0.0.1:8092`, chờ Eureka rồi gateway bật thêm route bằng
`CHATBOT_ENABLED=true`. Không bật `-WithChatbot` thì không kiểm Python hay cấu hình
chatbot, gateway giữ các route cũ. `start-backend.ps1` cũng nhận switch này nhưng có
các bước dừng stack cũ và khởi tạo hạ tầng như hành vi vốn có của script.

Nếu stack đang chạy, không chạy thêm cả runner. Khởi động riêng chatbot trong một
terminal đã có cùng biến môi trường và Eureka

```powershell
Set-Location backend-microservice/chatbot-service
.\.venv\Scripts\python.exe -B -m chatbot_service
```

Gateway phải được khởi động lại riêng với `CHATBOT_ENABLED=true` và cùng gateway token
để nhận route mới. Không tự đổi credential của các service Java đang chạy. Nếu dùng
Gradle `:api-gateway:bootRun`, profile local của repo vẫn áp dụng. Không gọi factory
trực tiếp bằng CLI uvicorn vì launcher của service bảo đảm kiểm token trước bind.

Đăng nhập buyer bằng UI hoặc API auth hiện có, lấy access token hợp lệ của buyer.
Trong terminal gọi thử, nhập token mà không in ra màn hình

```powershell
$buyerSecret = Read-Host 'Buyer access token' -AsSecureString
$buyerAccessToken = [Net.NetworkCredential]::new('', $buyerSecret).Password
Invoke-RestMethod -Uri 'http://127.0.0.1:8092/health/ready'
Invoke-RestMethod -Uri 'http://127.0.0.1:8080/api/v1/buyer/chatbot/conversations' -Headers @{Authorization="Bearer $buyerAccessToken"}
Remove-Variable buyerAccessToken, buyerSecret
```

Kỳ vọng health `UP`, danh sách `data.items=[]`, `data.nextCursor=null`. Response có
`X-Chatbot-Fixture: U01`, `X-Request-Id` và `Cache-Control: no-store`. Gateway có thể cần
khoảng 30–60 giây để cập nhật registry. Thiếu JWT nhận 401, vai trò khác buyer nhận 403.
Gọi thẳng 8092 chỉ với `X-User-Id` nhận 401. Để mặc định fixture tắt thì danh sách trả
503 `U01_FIXTURE_DISABLED`. Không có POST/DELETE hội thoại trong U01.

## Dừng và giới hạn

Chạy service trong terminal thì Ctrl+C để hủy đăng ký Eureka và dừng. Service do runner
quản lý có PID thật, thời điểm tạo, đường dẫn interpreter và file tín hiệu riêng trong
runtime của runner. Từ gốc repo có thể chỉ dừng chatbot

```powershell
. .\backend-microservice\chatbot-runner.ps1
Stop-ChatbotU01Process
```

`stop-all.ps1` gọi phần này trước khi dừng stack Java. Dừng thường chờ tối đa 15 giây,
sau đó chỉ buộc dừng tiến trình đã kiểm owner. Sai danh tính tiến trình thì giữ metadata
và báo lỗi. Nếu buộc dừng, Eureka có thể cần chờ lease 90 giây và cache cập nhật.

Health U01 kiểm cấu hình và kết nối Eureka, chưa kiểm migration/DB. Chưa có metrics
Prometheus hoặc giao diện buyer. Log của launcher gồm sự kiện, request ID và status,
tắt access log chứa URL. Không ghi header, body, owner hoặc secret. Bộ dependency hiện
có hai cảnh báo deprecation từ OpenTelemetry và Starlette TestClient khi chạy pytest.

Nguồn triển khai vòng đời dùng [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/)
và [Eureka REST](https://github.com/Netflix/eureka/wiki/Eureka-REST-operations).
Quyết định và bằng chứng nằm trong [hồ sơ AI-DLC](../../docs/ai/work/20261229-chatbot-service/work.md).
