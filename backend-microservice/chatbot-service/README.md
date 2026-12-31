# chatbot-service · UI buyer, sản phẩm và đơn chỉ đọc U07

U01 đã được duyệt và commit riêng tại `5d9975d`. U02 lưu lịch sử thật trong MySQL
`ecommerce_chatbot`, có migration 001, kiểm owner, phân trang và xóa. U02 đã duyệt và
commit riêng tại `b330674`. U03 thêm migration 002, quota, lease, token ledger, job dọn
và metric; chưa bật LLM, tool, UI hoặc SSE. Fixture U01 đã gỡ.
Nếu còn đặt `CHATBOT_U01_FIXTURE_ENABLED=true` thì startup từ chối để tránh chạy nhầm.
U01–U05 đã được chủ dự án duyệt; U05 commit riêng `70e2c17`. U06 thêm UI buyer riêng,
quota/xóa và metric; đã được chủ dự án duyệt. Web nối backend/Claude thật còn phải kiểm.
U07 bổ sung tool đơn chỉ đọc, mặc định tắt. Không SSE.
Mặc định LLM tắt và health ghi U03; bật tường minh thì health ghi U05/schema 002.

## Đơn chỉ đọc U07

`CHATBOT_ORDERS_ENABLED=false` mặc định. Khi bật `true`, bắt buộc có
`CHATBOT_LLM_ENABLED=true` và API U06A tại order-service (commit `0758427`). Runner
local chuyển tiếp cờ này; không cần đổi FE, schema hoặc body API chatbot.
Chỉ chuyển Bearer của request hiện tại tới gateway cố định để đọc đơn. Không dùng
token từ môi trường, lịch sử hoặc model làm danh tính buyer.

Buyer cần nêu mã đơn trong tin hiện tại hoặc hỏi đơn gần nhất (1–5). Mỗi lượt một
chế độ/một tra logic; yêu cầu hơn 5 được giới hạn 5 và giải thích. Không dùng mã cũ
từ lịch sử, không tra thêm trang, không đặt/hủy đơn hoặc hoàn tiền. Chỉ nhận năm trường
code/status/date/productNames/total; tổng null hoặc tên thiếu được trả lời là chưa biết.
Lỗi nguồn không dùng dữ liệu cũ; 401/403 dừng tra và không retry.

Kiểm offline từ thư mục chatbot-service, không cần key thật hoặc stack:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m 'orders and not integration and not live'
```

FakeModel và Claude SDK dùng transport giả, chặn HTTP thật. Chưa xác minh luồng web
qua gateway/Eureka/order đang chạy hoặc chất lượng LLM thật. Tắt cả hai tool bằng
`CHATBOT_ORDERS_ENABLED=false` rồi khởi động lại đúng tiến trình chatbot; giữ dữ liệu,
quota và API U06A. Cờ không thay đổi các lượt đã hoàn tất trong lịch sử.

## Thử khung chat demo local, không cần key

Từ gốc repo:

```powershell
cd FE
npm run demo:chatbot
```

Mở **http://127.0.0.1:6689/chatbot-demo**. Cổng 6688 dành cho FE đang có; demo dùng
6689 riêng, không dừng tiến trình 6688. Nếu 6689 đã chạy demo thì mở URL đó, không cần
chạy lệnh lần nữa. Muốn dùng cổng khác: `npm run demo:chatbot -- --port 6690`, mở cùng
đường dẫn trên cổng 6690. Dừng bằng Ctrl+C trong terminal đã khởi động demo.

Đây là adapter UI giả trong bộ nhớ trình duyệt, chỉ được chọn bởi cờ dev
`--mode chatbot-demo` và hostname localhost/127.0.0.1/[::1]. Mặc định tắt; production
không có route/dữ liệu demo. Không cần Claude key, Docker, DB, backend hoặc đăng nhập.
Không chạy run-chatbot.ps1 để thử chế độ này. Demo có nhãn riêng; không phải LLM hiểu
ngôn ngữ hoặc dữ liệu sản phẩm thật. Tải lại trang xóa dữ liệu và đặt lại quota demo.

Các bước tự thử trên web:

1. Kiểm nhãn “Demo · Dữ liệu giả”, quota 20/20, nút gửi bị khóa khi chưa có chữ.
2. Chọn gợi ý giày đen và Gửi tin: xem trạng thái đang kiểm tra, hai tin và quota 19/20.
3. Tạo hội thoại mới, gửi “tím cỡ 46” (rỗng) và “lỗi 503” (thông báo nguồn chưa xác minh).
   Đây là phản hồi giả, không phải lỗi HTTP thật. Quay lại hội thoại cũ để xem lịch sử.
4. Xóa: chọn Xóa cuộc trò chuyện rồi Xác nhận xóa. Tin biến mất nhưng quota không hoàn.
   Có thể thử xóa trong khi đang đợi phản hồi để kiểm không có tin xuất hiện lại.
5. Gửi đủ 20 lượt ở các hội thoại để kiểm chặn nhập/gửi khi quota hết. Tải lại trang
   để bắt đầu demo mới. Chỉ dùng nội dung tổng hợp, không nhập thông tin cá nhân.
6. Thu hẹp cửa sổ/mobile, kiểm danh sách, khung tin, ô nhập, chữ dài và thao tác bàn phím.

Chủ dự án sẽ tự kiểm bằng mắt theo yêu cầu mới nhất. Phiên tiếp tục không dùng browser
hoặc chụp ảnh; chưa nghiệm thu đầy đủ desktop/mobile, chưa có ảnh bàn giao.

## UI thật qua gateway

UI thật tách khỏi `/tin-nhan` của chat shop. Bật cờ FE tường minh rồi chạy Vite:

```powershell
cd FE
$env:VITE_CHATBOT_ENABLED = 'true'
npm run dev -- --host 127.0.0.1
```

Nếu FE cũ đang giữ cổng 6688, cần khởi động lại đúng terminal FE đó với cờ, hoặc dùng
`--port 6690`; không khởi động chồng vào 6688. Đăng nhập buyer USERS rồi mở
`/tro-ly-mua-sam` trên cổng vừa chạy. API dùng ACCESS JWT của phiên hiện tại, không
gửi header identity/gateway từ FE. Khi hết phiên, yêu cầu đăng nhập lại; không tự replay
POST qua refresh interceptor. Retry thủ công giữ nguyên text/Idempotency-Key.

Backend cần stack thật và Claude như phần dưới; không được coi demo UI là bằng chứng
đã nối gateway/DB/Claude thật. FE gọi GET quota chỉ đọc trước gửi, backend vẫn quyết
định suất và owner. Quota làm mới theo UTC+7. Không lưu chat/key/token thêm vào browser
storage; text hiển thị bằng Vue interpolation, không dùng HTML/Markdown thô.

Kiểm offline U06 tại FE:

```powershell
npm run test:chatbot
npm run typecheck:chatbot
npm run build
```

Type-check này giới hạn component/client/demo mới. Lỗi vue-tsc toàn repo ở code cũ
giữ nguyên, không được suy ra đã đạt kiểm type toàn bộ FE từ lệnh này.

## Chat thử với Claude thật (tự chạy)

Từ gốc repo, trong PowerShell, nhập key vào lời nhắc ẩn. Ứng dụng nhận key qua môi
trường tiến trình, không tự đọc `.env` và không cần ghi key vào file hoặc command history.

```powershell
$secret = Read-Host 'ANTHROPIC_API_KEY' -AsSecureString
$env:ANTHROPIC_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
try {
    powershell -NoProfile -ExecutionPolicy Bypass -File .\run-chatbot.ps1 -WithClaude
} finally {
    Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
}
```

`run-chatbot.ps1` đã bổ sung `-WithClaude`, kiểm key/provider/model trước khi dừng stack
cũ, và chuyển cấu hình LLM cho chatbot qua `chatbot-runner.ps1`. Không cần tự sửa script.
Vẫn tự lấy mật khẩu MySQL từ cấu hình Docker hiện có, xoay hai account chatbot, cài
dependency, migrate head/schema 002, bật backend/notification/chatbot và kiểm health.
Không seed/reset dữ liệu hoặc bật FE. Lần sau có thể thêm `-SkipBuild` nếu jar đã mới.
Không có `-WithClaude` và `CHATBOT_LLM_ENABLED` không bật thì giữ chế độ thông báo U03.
Key chỉ đi vào runtime/preflight Python; Docker/SQL/pip không nhận key từ helper native.

Mặc định `LLM_PROVIDER=claude`, `LLM_MODEL=claude-haiku-5-5`, tối đa 5 vòng. Có thể đặt
`$env:LLM_MODEL` thành model Claude mà account được cấp quyền trước khi chạy; không
tự chuyển hãng hoặc model nếu lỗi. Quyền truy cập model mặc định chưa kiểm bằng API thật.
Health không gọi hãng và không chứng minh key/model hoạt động. Một POST thật mới gọi model.
Catalog/search/seller cần sẵn sàng và có dữ liệu phù hợp; lỗi nguồn trả thông báo chưa xác minh.

Chưa có màn hình chatbot U06. Sau khi đăng nhập buyer hợp lệ để có ACCESS JWT, dùng
PowerShell khác gọi gateway, không gửi `X-Gateway-Token` hoặc `X-User-Id` từ client:

```powershell
$secret = Read-Host 'Buyer ACCESS JWT' -AsSecureString
$headers = @{Authorization = 'Bearer ' + [System.Net.NetworkCredential]::new('', $secret).Password}
Remove-Variable secret
$base = 'http://127.0.0.1:8080/api/v1/buyer/chatbot'
try {
    $conversation = Invoke-RestMethod -Method Post -Uri "$base/conversations" -Headers $headers -ContentType 'application/json' -Body '{}'
    $id = $conversation.data.id
    $headers['Idempotency-Key'] = [guid]::NewGuid().ToString()
    $body = @{text='Tìm giày đen cỡ 42 tối đa 700 nghìn'} | ConvertTo-Json
    $reply = Invoke-RestMethod -Method Post -Uri "$base/conversations/$id/messages" -Headers $headers -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body))
    $reply.data.message.text
    # Hỏi tiếp: giữ $id, thay text và tạo Idempotency-Key mới.
    # Retry cùng tin khi chưa rõ kết quả: giữ nguyên text và key để nhận replay.
} finally {
    $headers.Clear()
    Remove-Variable headers
}
```

Tắt: bỏ `-WithClaude`, đặt `CHATBOT_LLM_ENABLED=false` rồi khởi động lại bằng script;
schema/lịch sử/quota giữ nguyên. Không cần downgrade DB. Chưa chạy stack/Claude thật
trong U05; hướng dẫn này là bước nghiệm thu local do chủ dự án tự thực hiện.

## Tool sản phẩm U05

Chỉ sáu trường `q, color, sizeValue, minPrice, maxPrice, sort`; giá là chuỗi Decimal,
không nhận ID/header/URL/phân trang từ model. Ít nhất một từ khóa/bộ lọc, sort-only hỏi rõ.
Client public chỉ GET qua `GATEWAY_BASE_URL` cố định, không chuyển Bearer/owner/token buyer;
tắt redirect/proxy. GET tối đa 3 giây, connect 1 giây, response 256000 byte; tối đa một
retry cho network/timeout/429/502/503/504 trong deadline. Tool có tổng hạn 3 giây theo core.
401/403 dừng lượt, không retry/fallback. Không gọi DB service khác hoặc API products cũ.

Search lấy 5 ứng viên/trang, tối đa hai trang/10 ứng viên, giữ nguyên filter/sort/cursor,
khử trùng ID. Chỉ đọc tiếp khi bị loại hợp lệ hết; có kết quả hoặc lỗi xác minh thì dừng.
Shop phải APPROVED. Detail phải khớp product/seller, ACTIVE; màu/cỡ/giá/tồn trên cùng
SKU ACTIVE. Không dùng giá/tồn chỉ mục. Buying loại tồn 0; hỏi tồn cụ thể được trả 0 đã kiểm.
Thiếu hoặc sai kiểu không thành 0. Biên giá Decimal gồm hai đầu, dưới/trên kiểm chặt hơn.

Server kiểm lại màu/cỡ/biên giá nhận dạng được từ câu buyer đã lọc; không nới điều kiện.
Đây là nhận dạng hữu hạn, chưa chứng minh hiểu mọi cách diễn đạt/ngữ cảnh tiếng Việt.
Chỉ đưa tên/màu/cỡ đã làm sạch, giá Decimal string và quantity vào model. Bỏ mô tả/HTML,
URL, tên nghi chèn lệnh, IDs, cursor và lý do nội bộ shop. Mỗi lượt xác minh nguồn lại.
Raw tool chỉ trong RAM. Giá/tồn trong phản hồi được server dựng từ nguồn vừa kiểm;
văn bản/số liệu model tự tạo không được công bố. Không có tool thì hỏi rõ nhu cầu.
Phân biệt `empty` (trong kết quả đã xét) và `unavailable` (chưa xác minh); không kết luận
hết hàng toàn sàn. Không nới truy vấn sau empty/lỗi để che kết quả. Không giữ/đặt hàng.

POST giữ owner/quota/lease/replay U03, lưu hai tin đã lọc, không lưu raw tool. Outcome
được lưu/phát lại là `final`, `empty` hoặc `unavailable`; lỗi provider/tool trái quyền
trả 503 và chỉ giữ tin user, không ghi reply dở. Usage thiếu giữ dự trù, không hoàn suất.

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q -m 'products and not integration and not live'
```

## Cài dependency và kiểm thử offline

Dùng Python 3.10 trở lên. Từ thư mục `backend-microservice/chatbot-service/` chạy

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -B -m pytest -q -m "not integration and not live"
```

Bộ test offline dùng SQLite trong bộ nhớ với foreign key bật và cùng migration Alembic.
Không gọi Docker, DB đang chạy hoặc LLM. `requirements.txt` khóa cả dependency chạy,
driver và migration. `requirements-dev.txt` thêm công cụ test.

## Core và Claude U04

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m "adapters and not integration and not live"
```

SDK `anthropic==2.25.0` cùng dependency bắc cầu được khóa trong requirements. SDK này
dùng `httpx2`; fixture chặn cả transport thật của httpx và httpx2, kiểm ở teardown để
không bị SDK nuốt lỗi mạng. Chỉ MockTransport được dùng với key tổng hợp, không cần
account/key thật, không gọi API model và không tính phí.

Interface trung lập gồm ModelRequest, ModelReply, ModelEvent, ToolCall/ToolResult và
Usage. Core không nhập SDK hoặc client nghiệp vụ. Registry tool rỗng mặc định; tool
trong U04 là callback tổng hợp trong RAM; U05 chỉ đăng ký search_products theo từng lượt.
Chưa có API order.
FakeModel chỉ inject trong process, không có biến môi trường bật fake cho production.

ModelSettings mặc định `LLM_PROVIDER=claude`, `LLM_MODEL=claude-haiku-5-5`,
`CHATBOT_MAX_TOOL_ROUNDS=5` (1–5). Provider chưa hỗ trợ/model sai bị từ chối trước bind.
`ANTHROPIC_API_KEY` bắt buộc khi CHATBOT_LLM_ENABLED=true hoặc tạo adapter tường minh.
Khi tắt cờ, POST giữ chế độ thông báo U03 và không tạo adapter. Factory
không fallback OpenAI, không đọc profile credential thay cho key và không cho custom
headers. URL hãng cố định; tắt proxy môi trường, redirect và retry SDK.

Core yêu cầu guard của turn đã được U03 tiếp nhận: kiểm owner/lease trước mỗi lần
model/tool và trước kết thúc, giữ trước ngân sách tối đa của lượt, quyết toán đúng một
lần khi usage đầy đủ. Usage thiếu hoặc lỗi không rõ kết quả giữ dự trù tới hết ngày;
không hoàn suất tin đã commit. Guard không tự tạo turn hoặc ghi câu trả lời; ghép API
và lưu phản hồi đã được U05 ghép tại ProductReplies/API. Model giả kiểm riêng xóa hội thoại,
hết lease và hủy giữa chừng.

Mỗi lượt tối đa 5 lần thực thi tool, 1 call/vòng và 6 request. Không tự retry. Lần
tổng hợp cuối bỏ tools/tool_choice; nhiều call hoặc call lặp/lạ bị chặn trước dispatch.
Adapter kiểm JSON và ghép stream tới message_stop; không chạy JSON dở, không phát
text/tool_ready khi phản hồi chưa kết thúc hợp lệ. ModelEvent là interface nội bộ,
không phải endpoint SSE U08. Cờ disable_parallel_tool_use nằm trong tool_choice auto
ở mọi request có tool, được kiểm trên JSON SDK thực gửi tới transport giả.

Context chỉ bỏ cặp user/assistant cũ hoàn chỉnh; giữ câu mới và toàn bộ tool chain
đang chạy. Budget trước gửi dùng số byte UTF-8 cộng overhead, là ước lượng bảo thủ,
chưa đối chiếu tokenizer hãng. Per-call tối đa 8192 input/512 output, tối đa 30 giây
toàn lượt; core hủy I/O khi hết hạn. Nội dung mới/history/tool/output được lọc lại,
giữ phần câu không nhạy cảm. Raw SDK/tool chỉ ở RAM, không đưa vào DB/log. Cảnh báo
serializer có thể chứa payload bị tắt; validator của adapter/core vẫn kiểm độc lập.

Usage Claude cộng raw input + cache read + cache write đúng một lần để thành tổng
input; delta stream lấy giá trị cuối từng trường thay vì cộng các giá trị tích lũy.
Kiểm thử không chứng minh chất lượng hiểu nghĩa, độ đúng dữ kiện của model thật,
quyền dùng model/key thực tế hoặc hiệu quả tokenizer. Các phép thử đó chưa thực hiện.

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

Chạy migration tường minh một lần trước khi start. Chạy lại khi đã ở `002` không đổi
dữ liệu. Service và runner chỉ kiểm schema, không tự tạo bảng khi nhận request.
Nâng từ 001 giữ lịch sử và cộng lại số turn U02 theo buyer/ngày UTC+7, tránh đặt lại
suất đã dùng. Cần dừng bản chatbot cũ trước migration; không chạy U02 và U03 cùng DB
trong lúc nâng. Bản cũ chỉ nhận schema 001 nên không dùng nó sau khi đã nâng 002.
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
dùng `backend-microservice/tools/local/run-all.ps1 -DbPort 3307 -WithNotification -WithChatbot`.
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

**Khi tắt LLM.** Phản hồi thực tế là “Tin nhắn đã được lưu. Tính năng trả
lời tự động chưa được bật.”, `outcome=unavailable`. Tin mới có `remainingToday` nguyên
không âm; replay giữ nguyên kết quả đã commit (turn cũ U02 có thể vẫn null).
Phản hồi giả chỉ được inject trong test, không có biến môi trường bật model giả.

## Hạn mức và job U03

Mặc định 20 tin mới được chấp nhận/buyer/ngày trên mọi hội thoại, ngày theo UTC+7
(`Asia/Ho_Chi_Minh`). Tin thứ 21 trả 429, `DAILY_LIMIT_REACHED` và header `Retry-After`
là số giây đến đầu ngày sau. Quota dùng cùng transaction với turn/tin đã lọc. Lỗi trước
commit không trừ; lỗi sau commit vẫn tính. Đọc, xóa và replay không tính thêm; xóa hội
thoại không reset quota. Cùng khóa khác nội dung, đang chạy hoặc đã lỗi trả 409.

Các biến tùy chọn, runner truyền riêng cho Python:

```powershell
$env:CHATBOT_DAILY_MESSAGES = '20'
$env:CHATBOT_TURN_LEASE_SECONDS = '60'
$env:CHATBOT_CLEANUP_INTERVAL_SECONDS = '3600'
```

Chỉ nhận số nguyên dương; mức tối đa tương ứng 1000000/3600/86400. Quota đã dùng giữ
nguyên khi đổi cấu hình. DB/quota không truy cập được trả 503, không tiếp nhận tin để
bỏ qua kiểm hạn mức. Giờ production lấy từ DB, không dùng giờ riêng của từng worker.

Lease turn mặc định 60 giây. Lượt mất lease bị từ chối hoàn tất/gia hạn; yêu cầu mới
hoặc job thu hồi turn cũ thành failed, không tự gửi lại câu hỏi. Token ledger nội bộ
giữ chỗ một lần theo turn (tối đa 52224 token), quyết toán tổng input/output đúng một
lần; usage thiếu giữ dự trù đến hết ngày. U03 chưa gọi hãng nên tin thông báo dịch vụ
không phát sinh token hãng. Khi bật U05 áp dụng vòng tool U04; chưa có trần chi phí theo tiền.

Job bắt đầu sau schema gate, poll 30 giây, giành lease 60 giây và chạy dọn mỗi giờ mặc
định. Mỗi lô tối đa 100, mỗi pha tối đa 100 lô/lượt chạy. Job thu hồi turn quá lease,
xóa hội thoại quá hạn cùng message/turn, kiểm lại hạn và holder trước/sau xóa; lỗi
rollback lô. Dừng service chờ lô đang xử lý rồi ngừng poll. Usage ngày hiện tại được
giữ; usage ngày cũ chỉ dọn khi không còn turn running cần quyết toán.

`GET /metrics` trực tiếp ở cổng Python xuất counter quota/tokens/unknown/recovery/
cleanup và gauge backlog/lần thành công gần nhất. Tên metric cố định, không có nhãn
buyer, conversation hoặc request; không trả nội dung chat/SQL/credential. Gateway không
công khai route metrics. Counter theo process, bảng usage là dữ liệu quota bền vững.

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
được job U03 dọn vật lý theo lô. Xóa chủ động xóa cascade tin và lượt.
Phản hồi đang chờ kiểm lại owner, version và hạn trước khi ghi, không tái tạo hội thoại
đã xóa.

## Test tích hợp trên MySQL thật

Cần Docker với image `mysql:8.4`, JDK 17 và hai JAR đã build. Từ `backend-microservice/`

```powershell
.\gradlew.bat :api-gateway:test :api-gateway:bootJar :discovery-server:bootJar --no-daemon --max-workers=1
```

Từ thư mục chatbot, sau khi đặt `JAVA_HOME` đúng JDK 17

```powershell
.\.venv\Scripts\python.exe -B -u tests/integration_u03.py
```

Bài thử tạo container MySQL mang nhãn riêng, DB `ecommerce_chatbot`, user chỉ trong DB,
credential ngẫu nhiên qua environment và cổng loopback tạm. Nó không kết nối MySQL
3307 hoặc DB của service khác. Kiểm migration chạy lại, transaction, hai writer,
owner phân biệt hoa thường, cascade, hết hạn và luồng gateway/Eureka/Python thật.
U03 kiểm nâng 001 → 002, hai worker tranh suất 20, token ledger không nhân đôi,
lease takeover, cleanup rollback, HTTP 429/Retry-After/replay qua gateway và metric.
Kết thúc kiểm nhãn container trước khi dừng đúng container test. Cần quyền đọc CIM
trên Windows cho phần kiểm start/stop runner.

## Dừng và quay lui

Chạy trong terminal thì Ctrl+C. Với tiến trình do runner quản lý, từ gốc repo có thể
chỉ dừng chatbot

```powershell
. .\backend-microservice\tools\local\chatbot-runner.ps1
Stop-ChatbotU01Process
```

Tên helper giữ tương thích U01, nay dùng cho U03. `stop-all.ps1` gọi helper này trước
khi dừng Java. Nó kiểm PID, thời điểm tạo, đường dẫn và stop file. Sai owner thì giữ
metadata và báo lỗi, không dừng Python khác. Health `/health/ready` kiểm Eureka và
migration 002, `/health/live` chỉ kiểm tiến trình. Job không chạy nếu schema chưa đạt.

Để tắt tính năng, dừng service và tắt route gateway. Giữ DB, không downgrade phá dữ
liệu. Không bật lại fixture U01 như một cách rollback lịch sử. Có hai cảnh báo
deprecation từ OpenTelemetry và Starlette TestClient khi chạy pytest.

Nguồn dùng [SQLAlchemy transactions](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html),
[Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html) và
[Eureka REST](https://github.com/Netflix/eureka/wiki/Eureka-REST-operations).
Quyết định và bằng chứng ở [hồ sơ AI-DLC](../../docs/ai/work/20261229-chatbot-service/work.md).
