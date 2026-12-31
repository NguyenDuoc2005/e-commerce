# Operations · Vận hành chatbot-service

## Cờ đơn chỉ đọc U07

`CHATBOT_ORDERS_ENABLED` mặc định `false`, chỉ bật cùng `CHATBOT_LLM_ENABLED=true`
và API U06A `0758427`. Cả runner backend và run-chatbot.ps1 chuyển tiếp cờ này.
Không lấy Bearer buyer từ env; mỗi request đọc đơn phải có đúng một Authorization
Bearer hiện tại, chỉ chuyển tới gateway cho hai GET summaries cố định.

Tắt cả hai tool bằng `CHATBOT_ORDERS_ENABLED=false` rồi restart đúng tiến trình
chatbot trước khi quay lui API U06A. Không xóa dữ liệu/schema/quota, không replay.
Đơn lỗi quyền hoặc trường thứ sáu: dừng, giữ chứng cứ đã lọc, kiểm lại orders/T02/T09
trước khi bật. U07 chưa phát hành; full stack và LLM thật **chưa xác minh**.

[Hồ sơ](work.md) · [Thiết kế](design.md) · [ADR](adr.md) · [Kiểm thử](testing.md)

**Trạng thái hiện tại.** U01–U02 đã duyệt và commit riêng. U03 có migration 002, quota,
lease turn/job, token ledger, cleanup và metric, tiếp tục giữ lọc/owner/hạn của U02.
Xem [cách chạy U03](../../../../backend-microservice/chatbot-service/README.md).
Fixture U01 đã gỡ, startup từ chối nếu còn bật `CHATBOT_U01_FIXTURE_ENABLED=true`.
Migration chạy tường minh trước khi start. Runner chỉ kiểm đúng schema rồi mới chạy.
U01–U04 đã duyệt, U04 commit `b2fd07f`. U05 ghép core/Claude/search_products vào JSON
POST nhưng mặc định tắt. CHATBOT_LLM_ENABLED=true bắt buộc key; không có key thoát
trước bind. Health U05 khi bật, U03 khi tắt; DB vẫn schema 002, không migration mới.
Chưa có UI, SSE hay tool order. Xem [cách chat thử](../../../../backend-microservice/chatbot-service/README.md#chat-thử-với-claude-thật-tự-chạy)
và [bằng chứng offline U05](work.md#construction-u05). Chưa chạy stack/model thật trong U05.
Route U01 được quản lý bởi [ChatbotRouteConfig](../../../../backend-microservice/api-gateway/src/main/java/com/ecommerce/gateway/config/ChatbotRouteConfig.java)
với `CHATBOT_ENABLED=true`, độc lập với danh sách route YAML. Các bước trong bảng dưới
về LLM và chi phí chỉ áp dụng khi triển khai unit tương ứng. Với U03, chuẩn bị DB
và chạy `alembic upgrade head` trước, không tự tạo bảng lúc nhận request. Tên helper
runner vẫn giữ tương thích U01, truyền riêng các biến DB chatbot cho tiến trình Python.

## Cấu hình

### U06A: hai API tóm tắt đơn chỉ đọc

order-service có hai GET mới qua gateway prefix /api/v1/buyer/orders/summaries:
`/by-code/{code}` và `/recent?limit=5`. Client cần buyer ACCESS JWT/USERS; không tự gửi
X-User-Id hoặc X-Gateway-Token. Gateway thay identity, service kiểm credential và owner.
DTO đúng code/status/date/productNames/total; không có thông tin giao hàng/thanh toán.
Mã vắng/khác chủ trả cùng 404 ORDER_NOT_FOUND; mã trùng của buyer trả 409. Limit 1–5,
query/body thừa trả 400; không retry bằng credential nội bộ.

Không migration hoặc biến cấu hình production mới; giữ API orders cũ. Unit chưa commit,
chờ duyệt. Chưa có tool order trong chatbot và không tự bật U07. Khi rollback chỉ quay
lại binary order-service trước U06A, không đổi DB; các client cũ vẫn dùng API cũ.
Kiểm DB/gateway và giới hạn bằng chứng tại [hồ sơ](work.md#construction-u06a) và
[lệnh test](testing.md#chạy-test-u06a). Web thật nối backend và Claude thật của U06 vẫn
còn phải kiểm riêng, không được xem test summary này là bằng chứng thay thế.

### U06: demo UI không cần key

Tại FE chạy `npm run demo:chatbot`, mở **http://127.0.0.1:6689/chatbot-demo**.
6688 vẫn dành cho FE hiện có, không dừng hoặc thay tiến trình đó. Nếu 6689 đang có
demo thì chỉ mở URL; muốn phiên khác dùng `npm run demo:chatbot -- --port 6690`.
Ctrl+C trong terminal đã mở để dừng demo. Mặc định không có demo; chỉ dev mode
chatbot-demo trên localhost mới chọn adapter giả trong RAM. Không backend/key/login,
không dùng sản phẩm thật, reload xóa demo; xóa hội thoại không hoàn quota demo.
Hướng dẫn thử từng bước nằm ở [README](../../../../backend-microservice/chatbot-service/README.md#thử-khung-chat-demo-local-không-cần-key).

UI thật bật VITE_CHATBOT_ENABLED=true, giữ role USERS và ACCESS JWT qua gateway.
Tắt cờ FE và restart/build để gỡ điểm vào trước khi tắt backend LLM. Không đổi schema
002 hoặc xóa dữ liệu/quota. GET /buyer/chatbot/quota chỉ đọc quota theo owner hiện tại.
U06 thêm metric tổng model requests/tool calls/reply errors/duration/privacy rejects,
không label owner, text, URL hay tên sản phẩm. Không expose metrics ra gateway.

Chủ dự án tự kiểm UI; phiên tiếp tục không dùng browser/chụp ảnh. Chưa có nghiệm thu
đầy đủ desktop/mobile hoặc nối UI–stack/Claude thật. Không ghi DONE từ test fixture.

### Biến môi trường backend

Đường dẫn dự kiến `backend-microservice/chatbot-service/`. Mẫu bên dưới chỉ nằm trong Markdown.
Khi có nhiệm vụ code, dùng làm cơ sở cho `.env.example` với mọi bí mật để trống.
Ứng dụng nhận biến từ môi trường của tiến trình. Không tự đọc file mẫu làm cấu hình chạy.

```dotenv
CHATBOT_PORT=8092
CHATBOT_LLM_ENABLED=false
GATEWAY_BASE_URL=http://127.0.0.1:8080
EUREKA_DEFAULT_ZONE=http://127.0.0.1:8761/eureka
SECURITY_GATEWAY_TOKEN=
CHATBOT_DB_HOST=127.0.0.1
CHATBOT_DB_PORT=3307
CHATBOT_DB_NAME=ecommerce_chatbot
CHATBOT_DB_USER=
CHATBOT_DB_PASSWORD=
LLM_PROVIDER=claude
LLM_MODEL=claude-haiku-5-5
ANTHROPIC_API_KEY=
CHATBOT_DAILY_MESSAGES=20
CHATBOT_TURN_LEASE_SECONDS=60
CHATBOT_CLEANUP_INTERVAL_SECONDS=3600
CHATBOT_MAX_TOOL_ROUNDS=5
CHATBOT_QUOTA_TIMEZONE=Asia/Ho_Chi_Minh
CHATBOT_MAX_CONTEXT_TOKENS=8192
CHATBOT_MAX_OUTPUT_TOKENS=512
CHATBOT_TURN_TIMEOUT_SECONDS=30
```

Khi tắt LLM chỉ cần cấu hình gateway/DB/Eureka, `CHATBOT_DAILY_MESSAGES`,
`CHATBOT_TURN_LEASE_SECONDS` và `CHATBOT_CLEANUP_INTERVAL_SECONDS`. Quota ngày cố định
UTC+7 (`Asia/Ho_Chi_Minh`), không nhận timezone tùy ý. U05 đọc CHATBOT_LLM_ENABLED,
GATEWAY_BASE_URL, LLM_PROVIDER/LLM_MODEL, ANTHROPIC_API_KEY và CHATBOT_MAX_TOOL_ROUNDS.
Ba biến context/output/timeout trong mẫu vẫn là kế hoạch; hiện core dùng trần cố định
8192/512/30 giây. Không suy ra có thể tăng trần bằng môi trường. Tool hạn 3 giây.

Root `run-chatbot.ps1 -WithClaude` đọc key có sẵn trong môi trường, kiểm trước khi
dừng stack/đổi DB, không ghi key vào file/log. Không cần sửa script thủ công. Native
Docker/SQL/pip bỏ key; sau migration mới thêm vào runtime/preflight Python. Helper
chatbot-runner chuyển đủ cờ/model/key và chỉ chuyển key khi bật LLM. Không tự gọi hãng
để health check. Tắt cờ và restart để quay về thông báo U03, giữ DB/quota/lịch sử.

Trước khi chuyển từ U02, dừng chatbot cũ, backup DB theo quy trình môi trường rồi
chạy `alembic upgrade head` bằng account DDL riêng. Schema 002 backfill quota theo
turn U02 còn lưu; lịch sử đã xóa trước U03 không thể truy ngược số tin đã dùng.
Không chạy U02 song song U03 trên cùng DB. Không downgrade/xóa hai bảng quota/lease
để quay lui vì sẽ làm mất hạn mức; dùng binary tương thích 002 và giữ dữ liệu.

Đến hết U06 chỉ cần Claude để chạy tính năng đợt 1. Không cài SDK OpenAI hoặc yêu cầu
bảng giá cho mốc này. Hai biến dự kiến dưới đây thuộc các unit riêng sau U06.

| Unit | Cấu hình bổ sung trong mẫu tương lai |
|---|---|
| U06B | `OPENAI_API_KEY=` để trống trong mẫu. Chỉ cấp khi chọn OpenAI. |
| U06C | `CHATBOT_DAILY_COST_LIMIT=` để trống khi chưa bật trần theo tiền. Cần migration 003 trước khi bật. |

- Tên biến ngoài các biến chỉ định sẵn là đề xuất. Mặc định đã duyệt gồm Claude,
  `claude-haiku-5-5`, 20 tin mỗi buyer mỗi ngày, tối đa 5 vòng và cổng 8092 nếu trống.
  Trần chi phí theo tiền chưa chốt. Chuẩn bị bảng giá theo provider, model, ngày hiệu lực
  và đơn vị tiền trước khi cho phép đánh giá có phí.
- **`SECURITY_GATEWAY_TOKEN` bắt buộc, tuyệt đối không có giá trị mặc định.** Gateway và
  chatbot nhận cùng giá trị được cấp qua môi trường. Không dùng chuỗi rỗng, khoảng trắng,
  giá trị mẫu hoặc mặc định của Spring local. Nếu thiếu, dừng trước khi mở socket, chạy
  migration trong runner, đăng ký Eureka hoặc khởi động job. Chỉ báo tên biến bị thiếu.
  Token không khớp giữa hai phía chỉ phát hiện được khi kiểm tra tích hợp. Khi đó mọi
  request bảo vệ bị từ chối và không mở lưu lượng.
- Chỉ cấp key của hãng đang dùng cho tiến trình chatbot. Từ U06B, với `LLM_PROVIDER=openai`,
  đổi cả `LLM_MODEL` và dùng `OPENAI_API_KEY`. Không truyền key qua CLI, file `*.run.cmd`,
  FE, tài liệu, log hoặc môi trường của các tiến trình Java khác. Không ghi dump môi trường.
  Tách quyền migration và quyền ứng dụng trong DB riêng. Không chuyển thông tin DB của
  các service Java vào Python.
- Kiểm tra token ngay cả khi dùng LLM giả trong môi trường tích hợp. Test thuần có thể
  dùng giá trị giả tại fixture. Thiếu key thật không được biến tiến trình thật thành mock.
  Không bật chức năng đơn hoặc SSE ở đợt 1. RAG luôn tắt trước khi duyệt nguồn.

## Thay đổi cần làm trong runner khi được giao code

| Nơi thay đổi | Hành vi yêu cầu |
|---|---|
| [run-all.ps1](../../../../backend-microservice/tools/local/run-all.ps1) | Thêm switch `-WithChatbot` mặc định tắt. Khi tắt không kiểm Python, key hoặc DB chatbot. Khi bật, kiểm cấu hình, cổng và môi trường trước khi khởi động. Không thêm chatbot vào `$modules` hoặc `Start-ServiceProcess` vốn tìm JAR và sinh file lệnh. |
| Nhánh Python của runner | Dùng interpreter riêng trong thư mục service, môi trường con được lọc, thư mục làm việc tuyệt đối. Chạy migration đã duyệt một lần, chờ Eureka rồi khởi động ASGI không reload. Lưu PID thật, thời điểm bắt đầu, đường dẫn và instance ID cho stop. Kiểm health và đăng ký trước khi báo sẵn sàng. |
| [start-backend.ps1](../../../../backend-microservice/tools/local/start-backend.ps1) | Nhận và truyền switch. Kiểm điều kiện trước khi dừng các dịch vụ cũ. Giữ kiểm tra 8 DB Java, kiểm DB chatbot riêng nếu bật. Danh sách health từ 11 lên 12 và đăng ký từ 10 lên 11 khi bật. Không in đuôi log chưa lọc của Python. |
| [stop-all.ps1](../../../../backend-microservice/tools/local/stop-all.ps1) | Xử lý chatbot **trước** quét tiến trình và dọn `*.pid`. Xác nhận PID, thời điểm, đường dẫn và repo. Dừng nhận tin, rút Eureka, chờ lượt và job, hủy khi hết thời gian, thu hồi lease rồi dừng đúng tiến trình. Nếu không chứng minh được owner, không kill hay xóa bằng chứng. Không chọn PID chỉ theo tên Python hoặc cổng. |
| [Gateway](../../../../backend-microservice/api-gateway/src/main/resources/application.yml) | Thêm route tường minh `/api/v1/buyer/chatbot/**`, giữ nguyên path đến `lb://chatbot-service`. Không đổi bộ lọc buyer, chat seller, discovery locator hoặc công khai endpoint vận hành. Chỉ bật route theo môi trường đã chuẩn bị. |
| [Prometheus](../../../../backend-microservice/monitoring/prometheus/prometheus.yml) | Khai báo riêng đích `/metrics` của Python nếu bật. Địa chỉ phải truy cập được từ tiến trình thu thập. Kiểm riêng trường hợp Prometheus chạy trong Docker và chatbot chạy trên Windows. Không giả định loopback trong container là máy host. |

Cổng 8092 không có listener lúc khảo sát 29/12/2026. Kiểm tra lại ở mỗi lần chạy.
Nếu cổng bận, báo lỗi và dừng nhánh chatbot. Không dừng tiến trình khác hoặc tự đổi
cổng mà chưa cập nhật địa chỉ quảng bá và đích thu thập.

## Trình tự khởi động và kiểm tra

1. Kiểm tra trạng thái stack cũ, quyền truy cập, port, dependency đã khóa, cấu hình và
   DB đích `ecommerce_chatbot`. Không dùng DB chung, không reset hoặc seed. Với máy dev
   dùng Docker, kiểm ánh xạ MySQL 3307 thay vì mặc định 3306 của runner.
2. Chuẩn bị DB riêng, snapshot được phép và xác minh cách khôi phục. Từ thư mục chatbot,
   dùng lệnh dự kiến `python -m alembic current` và `python -m alembic heads`.
   Kiểm script thay đổi, quyền và revision. Chỉ sau khi duyệt migration mới chạy
   `python -m alembic upgrade head` một lần và đối chiếu revision. Không chạy đồng thời
   từ nhiều worker. Nếu sai DB hoặc có nhiều head chưa xử lý, dừng.
3. Sau khi có runner mới, từ gốc repo dùng lệnh dự kiến
   `powershell -ExecutionPolicy Bypass -File backend-microservice\tools\local\start-backend.ps1 -WithChatbot`.
   Khi tự quản hạ tầng và đã build đúng bản, có thể dùng
   `powershell -ExecutionPolicy Bypass -File backend-microservice\tools\local\run-all.ps1 -DbPort 3307 -WithNotification -WithChatbot`.
   Không chạy nối tiếp hai runner. Không dùng `start-backend.ps1` để kiểm tra một stack
   đang được người khác sử dụng vì script hiện dừng phiên cũ.
4. Kiểm trực tiếp trên mạng vận hành và qua gateway. Đề xuất `GET /health/live` trả 200
   khi tiến trình còn chạy. `GET /health/ready` trả 503 trước khi DB đúng revision,
   cấu hình đủ và client discovery hoạt động. Đăng ký ban đầu ở trạng thái chưa nhận
   lưu lượng, quảng bá UP khi sẵn sàng. Không gọi API có phí để kiểm health.
   Duy trì heartbeat, đăng ký lại nếu mất instance và rút khi dừng theo
   [vòng đời Eureka](https://github.com/Netflix/eureka/wiki/Eureka-REST-operations).
   Dùng base URL đúng với Spring Eureka của repo, kiểm `/eureka/apps` như runner hiện có.
5. Kiểm gateway nhìn thấy instance, buyer thử GET danh sách thành công, thiếu JWT → 401,
   sai vai trò → 403, gọi trực tiếp không có credential → 401, khác chủ → 404.
   Kiểm cả route chat cũ. Với SSE, kiểm sự kiện đến trước khi kết thúc, hủy kết nối và
   không ghi lại tin nhắn lần hai. Không sao chép credential vào báo cáo.
6. Trước U07, kiểm bản order-service có hai GET [tóm tắt đơn](design.md#đơn-của-chính-buyer)
   của U06A qua gateway. Chỉ mở tool sau khi T02 và T07 đạt. Nếu cần quay lui API,
   tắt cả hai tool trước. Không dùng `/grouped` thay thế.

## Giới hạn đề xuất và chi phí

| Tài nguyên | Quy tắc |
|---|---|
| Suất ngày | Mặc định 20 tin mới được chấp nhận trên mọi hội thoại mỗi buyer. Ngày theo `Asia/Ho_Chi_Minh`, lưu mốc UTC. Tin thứ 21 trả 429 và thời gian đến đầu ngày sau. Chỉ nhận hạn mức nguyên dương. GET, DELETE, lỗi trước giữ suất và replay không tính. |
| Tốc độ ngắn hạn | Đề xuất tối đa 5 tin mới mỗi phút lịch mỗi buyer với bộ đếm dùng chung giữa worker. Kiểm khóa chống lặp trước khi trừ suất. Độc lập với giới hạn ngày và số vòng. |
| Vòng lặp | Từ 1 đến 5 vòng có tool. Tắt gọi song song ở từng adapter, tối đa 1 call mỗi vòng và 1 lần tổng hợp cuối không tool. Không tăng khi retry hoặc reconnect. |
| Ngữ cảnh | Đề xuất tối đa 8192 token đầu vào mỗi lần gọi gồm system, schema, lịch sử và tool. Đầu ra tối đa 512 token. Bỏ cặp tin cũ nhất trước, không cắt dở cặp tool hoặc bỏ quy tắc bảo mật. Không đủ chỗ thì hỏi lại. Không đổi thời hạn DB vì cắt ngữ cảnh. |
| Ngân sách token | Dự toán trước mỗi lần gửi, kể cả retry. Đề xuất trần 6 lần gửi tới hãng mỗi lượt, tối đa 49152 token đầu vào và 3072 token đầu ra cộng dồn. Giữ trần này cả khi bật kiểm soát theo tiền sau U06. |
| HTTP | Đề xuất 30 giây toàn lượt, kết nối 1 giây, mỗi GET gateway 3 giây, mỗi lần gọi hãng 12 giây, luôn lấy phần nhỏ hơn thời gian còn lại. Đề xuất chặn body order quá 1 MiB trước khi đưa vào bộ phân tích. |
| Retry | Tối đa 1 lần cho GET lỗi kết nối, timeout, 429 hoặc 502/503/504, có jitter và tôn trọng `Retry-After` trong hạn. Với hãng chỉ thử lại khi chắc chắn chưa gửi hoặc yêu cầu bị từ chối tạm thời trước xử lý. Không thử lại sau delta, timeout không rõ kết quả, lỗi quyền, lỗi schema hoặc hủy. Tắt retry tự động của SDK. |

Các giá trị đề xuất cần kiểm tải rồi duyệt. Đếm tổng thời gian, token và số lần thử của
cả lượt, không cấp lại ngân sách riêng không giới hạn cho từng tool. Xem [quy tắc đồng thời](design.md#đồng-thời-và-chống-lặp).

**Riêng U06C.** `CHATBOT_DAILY_COST_LIMIT` là trần theo buyer mỗi ngày, đề xuất cùng
đơn vị với bảng giá. Tính bằng Decimal theo [độ chính xác đã đề xuất](design.md#dữ-liệu-và-vòng-đời).
Để trống nghĩa là chưa đặt trần theo tiền, các giới hạn tin, vòng, token và thời gian
vẫn có hiệu lực. Nếu đã đặt trần mà không có bảng giá tương ứng, từ chối gọi hãng.
Giữ ngân sách nguyên tử trước khi gửi, quyết toán theo usage và không hoàn dự trù
cho lần gọi chưa biết kết quả trong ngày. Tránh cộng phí cache hai lần.

## Job dọn dữ liệu và quan sát

U03 đã có job và metric tối thiểu. Job bắt đầu sau schema gate, poll 30 giây và dùng
giờ DB UTC. Lease 60 giây, lô tối đa 100, tối đa 100 lô mỗi pha/lượt chạy. Job thành
công đặt mốc chạy kế tiếp theo interval (mặc định một giờ); lỗi/mất lease rollback
lô và worker khác có thể giành lại sau hết lease. Shutdown đợi lô hiện tại rồi đóng
DB/Eureka. Quota hôm nay không bị xóa theo hội thoại. Usage ngày cũ chỉ dọn khi không
còn turn running; nếu còn backlog thì chỉ số vẫn báo số tồn.

`GET /metrics` trực tiếp trên cổng Python không đi qua gateway. U03 xuất tên cố định:
`chatbot_accepted_total`, `chatbot_limit_rejections_total`,
`chatbot_input_tokens_total`, `chatbot_output_tokens_total`,
`chatbot_usage_unknown_total`, `chatbot_turns_recovered_total`,
`chatbot_cleanup_deleted_total`, `chatbot_cleanup_errors_total`,
`chatbot_expired_backlog`, `chatbot_cleanup_last_success_timestamp_seconds`.
Không có nhãn định danh; counter theo process. Metric theo provider/tool, histogram
và tích hợp dashboard ở các gạch đầu dòng sau vẫn là kế hoạch từ U04/U06.

- Dùng giờ DB UTC, quét mỗi giờ với lease có thời hạn, mỗi lô tối đa 100 hội thoại đã
  đủ 30 ngày từ hoạt động cuối. Chạy giao dịch ngắn, kiểm lại hạn trước xóa. Không đọc
  nội dung để ghi log. Nếu nhiều worker, kiểm đếm chỉ một worker dọn cùng lô. Khởi động
  lại không làm sống lại hội thoại hết hạn. Chi tiết tại [thiết kế](design.md#xóa-và-hết-hạn).
- Prometheus thu `chatbot_turns_total` theo outcome và provider, histogram
  `chatbot_turn_duration_seconds`, `chatbot_tool_calls_total` theo tên đã đăng ký,
  `chatbot_tokens_total` theo chiều, `chatbot_limit_rejections_total` theo loại,
  `chatbot_usage_unknown_total`, `chatbot_cleanup_deleted_total`, `chatbot_cleanup_errors_total`,
  `chatbot_expired_backlog` và `chatbot_cleanup_last_success_timestamp_seconds`.
  Tên nhãn có tập giá trị hữu hạn theo [hướng dẫn Prometheus](https://prometheus.io/docs/practices/naming/).
  Không đưa buyer, mã đơn, ID hội thoại hay request ID vào nhãn.
- Log theo danh sách cho phép gồm thời điểm, request ID do service cấp, loại thao tác,
  trạng thái, độ trễ, số lần thử và loại lỗi. Truyền ID tương quan qua các client nội bộ.
  Tắt log body, query string, header, prompt, stack trace có dữ liệu và SDK debug.
  Không dùng ID buyer làm request ID. Kiểm cả access log gateway, ASGI và công cụ trace.
- Đề xuất cảnh báo ngay khi có lỗi quyền bất thường hoặc dấu rò dữ liệu, khi job bỏ lỡ
  hai chu kỳ, backlog tăng, tỷ lệ lỗi/429 hoặc số token không xác định tăng so với baseline.
  Chưa có SLA duyệt cho độ trễ và tỷ lệ lỗi. Phải hiệu chỉnh bằng số đo thử nghiệm.

## Xử lý sự cố và quay lui

| Hiện tượng | Cách khoanh vùng và hành động |
|---|---|
| Không khởi động hoặc 401 hàng loạt | Kiểm biến có mặt ở từng tiến trình, phiên bản secret, vai trò và đồng bộ cấu hình. Không in giá trị, không thêm secret mặc định. Nếu nghi rò, cô lập, thu hồi và phối hợp đổi token gateway với tất cả service liên quan theo quyền đã cấp. |
| 503 qua gateway | Kiểm route, health, Eureka, heartbeat, địa chỉ quảng bá và cache discovery. Đối chiếu từng phụ thuộc trước khi bật lại. Không mở cổng downstream công khai để né gateway. |
| Search trống hoặc dữ liệu cũ | Phân biệt `empty` sau tối đa hai trang với `unavailable` do lỗi nguồn. Kiểm độ trễ theo [catalog-search](../../skills/catalog-search/SKILL.md). Không nới bộ lọc, đăng ký connector, đổi alias hoặc replay tự động. |
| Đơn sai chủ, sai trường, model làm lộ dữ liệu | Tắt ngay đường gọi liên quan, ngừng stream và gửi sang hãng. Giữ chứng cứ đã lọc, kiểm tra phạm vi với người phụ trách. Chỉ mở lại khi T02, T07, T09 đạt. |
| Job trễ hoặc xóa lỗi | Tiếp tục chặn truy cập hết hạn. Kiểm lease, đồng hồ và khóa DB, cho job chạy lại theo lô khi an toàn, đối chiếu số lượng. Không xóa hàng loạt thủ công. |
| Hãng lỗi hoặc vượt ngân sách | Ngừng gửi lượt mới tới hãng, báo tạm thời không khả dụng, vẫn cho đọc và xóa lịch sử nếu an toàn. Không tự đổi hãng. |
| Bản mới lỗi | Tắt điểm vào FE và nhận tin mới, dừng có kiểm soát, quay về phiên bản tương thích migration. Nếu tắt cả service, giữ cơ chế dọn dữ liệu độc lập đã duyệt. Không downgrade phá dữ liệu hoặc xóa volume. |

Trước khi mở lại, đối chiếu schema, quyền, hạn lịch sử và kết quả một luồng thành công
cùng một luồng bị chặn. Ghi thời điểm, bản chạy, số liệu đã lọc, người quyết định và
phạm vi còn **chưa xác minh** vào [hồ sơ](work.md).
