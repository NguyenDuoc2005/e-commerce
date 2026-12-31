# Chatbot cho người mua · Hồ sơ AI-DLC

**U01–U06A đã duyệt · U06A commit `0758427` · U07 đã duyệt, `DONE` trong phạm vi offline**

## Construction U07

Chủ dự án duyệt/commit riêng U06A rồi giao chỉ U07, test bằng LLM giả, không commit
U07 hoặc sang unit khác. U06A đã commit 0758427 trước khi viết U07. Không sửa Java,
FE, schema, OpenAI, SSE, trần tiền hoặc policy/RAG. Không chạy stack/DB/API hãng thật.

| AC | Kết quả cần chứng minh |
|---|---|
| U07-01 | Hai schema đóng get_order_by_code(code)/list_recent_orders(limit), registry theo ý định hiện tại, một chế độ/một tra logic/lượt; mã phải do buyer nêu, limit 1–5 và clamp yêu cầu >5. |
| U07-02 | GET cố định qua gateway, Bearer chỉ từ request hiện tại đến order, không prompt/history/env/log/catalog/LLM; owner/quota/replay/lease/xóa vẫn chặn I/O trái quyền. |
| U07-03 | U06A response đúng năm khóa, enum/date/code/Decimal string hoặc null, tối đa limit root/không trùng; thiếu/thừa/sai kiểu/quá byte đều unavailable, không dùng dữ liệu dở. |
| U07-04 | Chỉ 404 ORDER_NOT_FOUND của by-code là empty; recent [] empty, 401/403 denied dừng không retry; lỗi khác không fallback /grouped hoặc dùng lịch sử cũ. |
| U07-05 | Lọc PII/HTML/URL/chỉ dẫn và tên ID, giữ đúng năm trường trước model; server dựng trả lời từ nguồn mới, không bịa tên/tổng/trạng thái/địa chỉ. |
| U07-06 | Marker orders với FakeModel và SDK+transport giả, fixture chung U06A/VN31–37, buyer A/B/sáu đơn/nhiều shop/lỗi; hồi quy các unit đã có và cập nhật hồ sơ/giới hạn. |

Phương án: client HTTP order riêng không lưu credential trong client chung, nhận Bearer
RAM theo mỗi request; flag CHATBOT_ORDERS_ENABLED mặc định false để tắt độc lập và
giữ U06/demo cũ. Khi true phải bật LLM. Đưa registry order chỉ cho ý định đọc đơn,
không mở tool catalog cùng lượt; không có thêm chế độ/pagination để mở rộng dữ liệu.
Chỉ thêm keyword bearer vào composition API hiện có, không schema/body mới cho client.

### Kết quả U07 ngày 31/12/2026

Tiếp tục sau mất session: đã đọc AGENTS, hồ sơ, units, log, status, diff staged/unstaged
và toàn bộ ba đường dẫn mới (orders.py, test_orders.py, fixture JSON). HEAD là U06A
`0758427`; không có staged diff hoặc Java dirty để tách/commit lại. Giữ toàn bộ phần
U07 dở, chạy baseline trước khi bổ sung test và hồ sơ. Yêu cầu hiện tại chỉ cho hoàn
tất U07, không commit hoặc sang unit khác; không chạy stack/DB/API hãng thật.

| AC | Kết quả quan sát |
|---|---|
| U07-01 | **PASS offline** Schema đóng, mã từ tin hiện tại, limit strict 1–5; yêu cầu 10 đơn clamp 5 và giải thích. Registry chỉ một chế độ, model không đổi mã/limit/header hoặc tra lần hai; câu nối tiếp thiếu mã yêu cầu làm rõ. Không tool ghi. |
| U07-02 | **PASS ASGI/transport giả** GET cố định qua gateway, Bearer request hiện tại, không header owner/nội bộ/cookie. Token xoay và hai buyer đồng thời không dùng chung credential. Sai owner, replay, quota, xóa, hết lease và hủy chặn I/O/kết quả muộn. Kiểm thiếu/sai/trùng Authorization trước admission. |
| U07-03 | **PASS** Đúng năm khóa, enum/ngày/mã/Decimal string hoặc null; không số float/tổng cộng shop. Chặn thiếu/thừa khóa, kiểu sai, duplicate JSON/code, quá limit/thứ tự ngày sai, body >32768 byte và context quá giới hạn; không chuyển phần dữ liệu dở tới model. |
| U07-04 | **PASS** Chỉ 404 ORDER_NOT_FOUND đúng vỏ của by-code và recent [] là empty. 401/403 dừng trước lần gọi model kế tiếp/ghi reply, không retry. GET timeout/network/429/502/503/504 tối đa một retry cùng đường/Bearer trong deadline; 400/409/500/redirect/schema/HTML sai là unavailable. Không fallback grouped hoặc dùng trạng thái cũ. |
| U07-05 | **PASS fixture** Tên HTML đơn giản được làm sạch; URL/PII/chỉ dẫn/ID bị bỏ, null/[] nói chưa biết. Server dựng reply từ năm trường vừa xác minh, bỏ nội dung bịa của model. Canary không vào tool result, reply, log, lịch sử và payload lượt sau; không đưa địa chỉ/điện thoại cho model. |
| U07-06 | **PASS phạm vi offline** FakeModel + Claude SDK pin/httpx2 MockTransport và gateway httpx MockTransport, có VN31–VN37, sáu root/nhiều tên, buyer khác và lỗi. Toàn bộ 465 test chatbot đạt, gồm 113 test orders và 352 hồi quy. Không triển khai OpenAI để chạy test. |

Lệnh thực tế từ chatbot-service:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m 'orders and not integration and not live' --tb=short
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m 'not integration and not live' --tb=short
.\.venv\Scripts\python.exe -B -m pip check
```

Baseline trước bổ sung test: nhóm orders đạt; toàn bộ 462 test đạt. Sau bổ sung ba
test, có một lỗi assertion do Message repr cố ý ẩn content. Đã sửa kiểm trực tiếp
Text/ToolResult thực tế và chạy lại toàn bộ: **465 passed**, pip check đạt. Một warning
deprecation OpenTelemetry từ dependency vẫn còn, không lỗi test. HTTP thật bị chặn
ở socket và cả httpx/httpx2 transport, không key thật hoặc request tính phí.
Từ root: 14 test tooling, 21 test checker tài liệu đạt; checker link/UTF-8 và diff
được kiểm lại sau cập nhật hồ sơ. Không sửa dependency/lock, Java, FE hoặc schema.

Fixture JSON bám DTO Java và VN31–VN37; Java U06A có fixture DB riêng, không thực
sự dùng chung file JSON. Test Python đối chiếu tập khóa record Java hiện tại;
đây là kiểm contract tĩnh + transport giả, không kết luận U06A DB/gateway vừa chạy lại.
Kết quả U06A trước đây là lịch sử; lần này chỉ xác nhận commit/source vẫn hiện diện.

Review P0/P1: chỉ đọc API bằng credential request, không DB service khác, URL/model
không điều khiển quyền, owner/quota/lease vẫn qua guard U03. Raw response chỉ trong
RAM, DTO đóng và lọc cả tập trước model; không lưu body/token. Chưa thấy lỗi chặn
trong phạm vi đã kiểm. Cờ mới CHATBOT_ORDERS_ENABLED mặc định false, yêu cầu LLM true;
runner chuyển tiếp cờ. API client hiện có không đổi body/endpoint, không migration.

**Giới hạn/chưa xác minh:** web→gateway/Eureka→order boot/DB thật, JWT buyer thật,
load/latency và chất lượng hiểu nghĩa của Claude thật. SQLite/MockTransport không
chứng minh hạ tầng thật; sanitizer chỉ được kiểm bằng fixture hữu hạn. Các giới hạn
U06/U06A còn giữ nguyên. Không SSE/OpenAI/trần tiền/policy hoặc unit kế tiếp.

**Hoàn tác/bước tiếp:** tắt CHATBOT_ORDERS_ENABLED và restart đúng chatbot để gỡ cả
hai tool trước khi quay lui U06A. Giữ API U06A, dữ liệu/quota/schema 002 và lịch sử.
Bàn giao code/test/hồ sơ U07 ở AWAITING_REVIEW; chờ chủ dự án duyệt kết quả. Chưa
commit U07, chưa phát hành; không tự tiếp tục unit khác.

### Xác minh lần tiếp tục U07 ngày 31/12/2026

HEAD vẫn `0758427`, không staged diff. Đối chiếu code, file mới và phạm vi U07:
không cần viết lại phần đã hoàn tất. Chạy lại toàn bộ offline với lệnh pytest phía trên:
**465 passed**, một warning deprecation OpenTelemetry; pip check đạt. Từ root,
checker tài liệu đạt, **21 test checker** và **14 test tooling** đạt; diff check đạt.
Đồng bộ câu trạng thái cũ trong design/testing với U06A đã commit và U07 chờ review.
Bản sao ba tài liệu trước sửa giữ ở `ai-docs-pending/u07-resume-20261231-133634/`
theo đường dẫn tương đối, đã đối chiếu SHA256; dùng nơi chờ trong workspace vì đích
`$HOME/ai-docs-backup/` nằm ngoài vùng được ghi. Không sửa code đã xong hoặc chạy lại
Java/FE/stack/API thật. Giữ U07 `AWAITING_REVIEW`, chưa stage/commit hoặc phát hành;
mọi giới hạn/chưa xác minh và cách hoàn tác ở trên vẫn áp dụng.

### Duyệt U07 ngày 31/12/2026

Chủ dự án xác nhận: “Tôi duyệt U07. Đánh dấu đã duyệt và commit riêng U07.
Không làm unit mới.” U07 chuyển từ `AWAITING_REVIEW` sang `DONE` trong phạm vi
code/test offline đã bàn giao; được phép commit riêng toàn bộ thay đổi U07 trên
U06A `0758427`, không gộp unit khác. Các kết quả 465 test chatbot, 14 test tooling,
21 test checker, pip check và diff check ở lần xác minh trên vẫn áp dụng vì sau đó
chỉ cập nhật tài liệu trạng thái. Trước commit kiểm lại checker tài liệu và staged diff.
Giữ nguyên các giới hạn/chưa xác minh về stack/JWT/LLM thật; phê duyệt không cấp
quyền bật cờ, phát hành hoặc làm unit mới. Chưa phát hành.

## Construction U06A

Quyền: chủ dự án duyệt U06, giao chỉ U06A theo units.md, chưa commit U06A. U06 đã
commit e76bd69 trước khi viết U06A; web nối backend/Claude thật vẫn chưa xác minh.
Không thêm tool order ở chatbot/U07, không đổi FE, checkout, saga, schema hoặc dữ liệu
project. Không browser/chụp ảnh hoặc gọi LLM thật.

| AC | Kết quả cần đạt |
|---|---|
| U06A-01 | Hai GET summaries/by-code/{code} và summaries/recent?limit=5 dưới buyer/orders; đúng DTO năm khóa code/status/date/productNames/total, giữ API cũ. |
| U06A-02 | TrustedRequestFilter + đúng một X-User-Id; owner nằm ngay trong cả truy vấn, chỉ ONLINE và không LUU_TAM; vắng/khác chủ cùng 404 ORDER_NOT_FOUND, mã trùng của buyer là 409. |
| U06A-03 | Mã ASCII 1–64, limit nguyên 1–5 mặc định 5; query thừa/trùng, sai kiểu hoặc danh tính client đều bị chặn; thiếu identity 401. |
| U06A-04 | Sort created_date DESC/id DESC, LIMIT đơn gốc trước lấy tên; ngày UTC+7, tiền đọc BigDecimal xuất string/null, không cộng tiền hoặc ghép số shop. |
| U06A-05 | Tên snapshot chỉ từ các dòng thuộc tập đơn đã kiểm owner, làm sạch/lược bỏ PII/HTML/chỉ dẫn; không gọi catalog hoặc trả ID thay tên, không đọc trường giao hàng/thanh toán. |
| U06A-06 | Order unit/controller tests, truy vấn DB thử riêng và route gateway test; ghi rõ giới hạn và hoàn tác, không dùng mock thay kết luận DB/gateway thật. |

Phương án: thêm controller/service/repository JDBC và record DTO riêng ở order-service,
không sửa controller/service lịch sử cũ. Repository chỉ chọn id nội bộ, code/status/date/
total, lọc owner và mã so sánh byte chính xác; truy vấn tên lặp lại điều kiện owner/loại/
trạng thái trên tập id đã chọn. Không entity fetch hoặc remote catalog. DB hiện dùng
DOUBLE cho tổng; đọc getBigDecimal không qua phép tính Double mới, nhưng không thể
khôi phục độ chính xác đã mất từ dữ liệu legacy. Không sửa schema trong U06A.

DB acceptance chỉ dùng fixture cô lập/temporary tables, không reset/seed DB project.
Kiểm gateway bằng cổng ngẫu nhiên và backend test, không restart stack hiện có. Nếu
điều kiện tích hợp chưa có thì ghi BLOCKED, không suy ra PASS từ unit mock.

### Kết quả U06A ngày 31/12/2026

Đã tiếp tục từ bốn file Java dở, không làm lại U06 hoặc xóa thay đổi hiện có. U06
đã commit riêng e76bd69; phần dirty hiện tại chỉ là API/test/hồ sơ U06A. Không thêm
client/tool order phía Python, không UI/SSE/OpenAI/trần tiền hoặc unit sau.

| AC | Kết quả và bằng chứng |
|---|---|
| U06A-01 | **PASS controller/Jackson** Hai GET mới trả data object hoặc mảng; record có đúng code/status/date/productNames/total, total=null vẫn giữ khóa. Không sửa DonMuaController/service/API cũ, entity hoặc schema. Test không có ID/private fields trong body. |
| U06A-02 | **PASS MySQL + MockMvc + gateway riêng** Owner byte-exact trong truy vấn root và names; chỉ ONLINE, loại LUU_TAM, giữ DA_HUY. Buyer khác/vắng cùng 404 ORDER_NOT_FOUND, chỉ duplicate code của đúng buyer mới 409. Gateway thật ở port ngẫu nhiên kiểm ACCESS/role/expiry, thay header giả; MockMvc dùng TrustedRequestFilter chặn credential/identity thiếu/sai/trùng trước DB. |
| U06A-03 | **PASS** Mã ASCII 1–64, giới hạn 65/sai ký tự bị chặn tại service; limit default5 và 1–5, sai kiểu/rỗng/0/6/số lẻ/duplicate/query thêm/body GET đều 400, không chạm repository. Không nhận userId từ client làm quyền. |
| U06A-04 | **PASS MySQL 8.4** Sáu đơn hợp lệ → đúng năm root giảm theo created_date/id; 20 item/nhiều shop của một root không nhân số đơn hoặc tiền. Tra được mã ngoài top5, tie-break ổn định. Mốc 17:30 UTC đổi thành ngày kế ở UTC+7. DECIMAL lớn/fraction giữ chính xác chuỗi; DOUBLE legacy đọc qua JDBC BigDecimal, không phép cộng/cast Java double mới. |
| U06A-05 | **PASS fixture nguồn** Chỉ SELECT id nội bộ/code/status/date/total và names theo owner/id đã chọn. Không SELECT giao hàng/thanh toán/ghi chú, không entity fetch/remote catalog. HTML đơn giản được bỏ; tên chứa PII/URL/token/chỉ dẫn/ID UUID hoặc chỉ số được loại, thiếu tên → [], không fallback variant ID. Canary private trong DB không xuất hiện trong JSON. |
| U06A-06 | **PASS kiểm độc lập** Order 74/74 gồm 39 service mới, 15 controller mới, 4 MySQL mới và 16 hồi quy. Gateway 6/6 gồm 2 mới. MySQL chạy trong container riêng, cả 4 bài thực chạy không skip; đã kiểm container test tự dọn. PowerShell runner parse đạt. Gateway dùng HTTP stub, DB API dùng MockMvc/JDBC thật; không gọi đây là luồng full Eureka/order boot/DB project. |

Lệnh chạy từ backend-microservice:

```powershell
.\gradlew.bat :order-service:test :api-gateway:test --no-daemon --offline --max-workers=1
powershell -NoProfile -ExecutionPolicy Bypass -File order-service/tools/test-summary-db.ps1
```

Lần đầu offline thiếu JAR test trong cache, đã chạy Gradle online một lần nạp dependency
đã khai báo từ Maven Central, không đổi version/build.gradle. Sau đó offline đạt với
cùng quyền đọc cache. Sandbox mặc định không thấy đầy đủ cache; dùng quyền truy cập
runtime/cache có sẵn khi chạy Java 17. Không đổi dependency version/build.gradle hoặc
JDK toàn máy; JAR test chỉ được nạp vào cache Gradle hiện có.

Runner chỉ dùng image mysql:8.4 đã cache, pull=never; container guid/nhãn sở hữu,
port 127.0.0.1 ngẫu nhiên, tmpfs, log driver none. Mật khẩu ngẫu nhiên chỉ qua env,
không file/argument/log. Fixture toàn TEMPORARY theo connection riêng; không seed/reset
hoặc đọc DB project. Cleanup chỉ dọn container có đúng nhãn/guid và phục hồi env trong
finally. Sau lần lỗi và lần đạt, docker ps theo nhãn đều không còn container test.

Lần DB đầu lỗi do fixture orders dùng utf8mb4_unicode_ci nhưng order_item mặc định
0900_ai_ci; đã sửa fixture đúng collation schema legacy, không đổi schema thật.
Thêm kiểm riêng DOUBLE legacy bên cạnh DECIMAL để không phóng đại bảo đảm tiền.
Gradle làm đổi một binary cache đã tracked/sạch trước test; chỉ artifact do phiên này
sinh ra được khôi phục, không đưa .gradle/build/log/env vào patch. Không đổi code cũ.

Review P0/P1: query cố định/parameterized, lọc owner trước root limit và trước lấy tên;
credentials/identity không lấy từ query/body, SQL/error không phản chiếu giá trị vào
HTTP. Null/thiếu tên không giả thành 0/ID. Root total không cộng theo shop/item. API
cũ/checkout/saga/outbox không đổi, tests hồi quy order đạt. Không có lời gọi LLM/API hãng.

**Giới hạn/chưa xác minh:** full web→gateway/Eureka→order boot→DB project, deploy hoặc
load/latency/index plan trên dữ liệu thật; web–backend và Claude thật của U06 vẫn còn
phải kiểm theo mục duyệt U06. DB legacy DOUBLE có thể đã mất chính xác trước khi đọc;
U06A không sửa lịch sử hoặc migration tiền. Nhiều snapshot order_item.name hiện có thể
null (checkout cũ không ghi tên), nên trả [] đúng contract, không tự bổ sung từ catalog.
Sanitizer tên kiểm fixture hữu hạn, U07 vẫn phải kiểm schema và lọc lại trước model.

**Hoàn tác/bước tiếp:** bỏ hai GET mới hoặc quay về binary order-service trước U06A;
giữ schema/data và API cũ, không downgrade/reset. Chỉ bàn giao code/tests, chờ chủ dự án
duyệt. **Chưa stage/commit U06A; không sang U06B/U06C/U07 hoặc unit khác.**

**Duyệt U06A ngày 31/12/2026:** chủ dự án duyệt kết quả U06A và yêu cầu commit riêng,
sau đó làm chỉ U07 với LLM giả, không commit U07. Các giới hạn full stack/web/Claude
thật phía trên vẫn chưa xác minh; duyệt không thay bằng chứng hoặc cấp quyền phát hành.

## Construction U06

Chủ dự án giao chỉ U06, LLM giả; được làm UI buyer, quota/xóa, log/metrics,
kiểm chạy/dừng và VN01–VN30. Không U06A/B/C, order, SSE, model/API thật hoặc migration.
U05 đã commit riêng 70e2c17 trước khi viết U06. Tiếp tục giữ thay đổi đã có.

Demo được giới hạn trong thử UI U06: cờ dev `--mode chatbot-demo`, chỉ localhost,
cùng khung Vue với API adapter giả trong bộ nhớ, không key/backend/DB/JWT thật; có
nhãn Demo, dữ liệu giả và mất khi reload. Không mở fake model runtime trong backend,
không sửa auth thật, không có route demo trong production/default. Đây là phạm vi
thử khung chat được giao, không triển khai thêm backend demo ngoài U06.

| AC | Bằng chứng cần đạt |
|---|---|
| U06-01 | Trang trợ lý buyer tách chat shop; mặc định ẩn bằng cờ, buyer auth/role ở luồng thật, không render HTML. |
| U06-02 | Tạo/chọn/phân trang hội thoại và lịch sử; gửi/lỗi/retry cùng idempotency key; quota, 429, xóa và chặn kết quả muộn. |
| U06-03 | Demo local bật tường minh, không key/request backend, cùng UI, nhãn rõ và mặc định tắt. |
| U06-04 | Metric hữu hạn không chứa identity/content, log đã lọc; kiểm lifecycle/quyền/quota/lease hồi quy và đường lỗi. |
| U06-05 | VN01–VN30 chạy qua API/core với model/gateway giả, giữ nguồn cùng SKU, không có lời gọi trái phép hay PII. |
| U06-06 | Build FE, ghi cách thử/dừng/hoàn tác. Theo yêu cầu tiếp tục mới nhất: chủ dự án tự kiểm desktop/mobile; không dùng browser/chụp ảnh. |

Không tự seed/reset/start stack thật. Chỉ chạy Vite localhost để thử UI và test
offline/fixture. Nếu còn thiếu bằng chứng bắt buộc thì ghi BLOCKED, không suy ra PASS.

### Tiếp tục và kết quả U06 ngày 30/12/2026

Đã đọc lại work.md/units.md, git status, diff stage/chưa stage và file mới. Diff hiện
có chỉ là U06 trên U05 commit 70e2c17; giữ nguyên code đã làm, không làm lại U05 hoặc
sửa lỗi vue-tsc code cũ. Chủ dự án yêu cầu dừng browser/chụp ảnh, tự kiểm UI bằng mắt.
Không dùng công cụ browser hoặc chụp ảnh trong phiên tiếp tục. Ảnh phiên trước chưa
lưu được do auto-review chặn nguy cơ kèm metadata riêng tư; không thử lại/bypass.
Không dùng quan sát desktop dở ở phiên trước làm bằng chứng nghiệm thu UI đầy đủ.

| AC | Kết quả hiện tại |
|---|---|
| U06-01 | **PASS code/build**, UI **chưa xác minh**. Route buyer /tro-ly-mua-sam dùng BUYER_ROUTE_META khi VITE_CHATBOT_ENABLED=true, mặc định không có điểm vào. Chat shop /tin-nhan giữ nguyên. Text dùng Vue interpolation, không render HTML. Build với cờ bật đã biên dịch trang/client. |
| U06-02 | **PASS transport/ASGI**, thao tác UI **chưa xác minh**. API quota chỉ đọc theo owner, không tạo row hoặc hoàn suất khi xóa; hồi quy history/lease/replay/quota đạt. 8 test FE kiểm POST không tự retry, retry cùng text/key, token hiện tại, mã hóa cursor, 429, abort, 204, demo replay/quota/xóa khi đang chờ. Không coi test transport là kiểm click/scroll/phân trang trên trình duyệt. |
| U06-03 | **PASS fixture/build**, UI **chưa xác minh**. Demo chỉ dev mode chatbot-demo + localhost, cùng component với adapter trong RAM, không fetch/key/backend/login. Test demo chặn tin 21, replay không trừ thêm, xóa không hoàn quota hoặc hồi sinh tin. Bundle production mặc định không có route/nội dung demo. |
| U06-04 | **PASS offline**. Metric hữu hạn cho model requests/tool calls/reply errors/duration/privacy rejects, log chỉ request ID/status. Test provider failure và quét dấu nội dung/owner/token đạt. 318 test U01–U05 hồi quy và 14 test tooling đạt; không suy ra lifecycle stack thật của U06 từ đó. |
| U06-05 | **PASS fixture: VN01–VN30, 30/30**. Mỗi ca qua POST/core với model/gateway giả, gồm query trang 2, cùng SKU, giá/tồn mới, ngược khoảng giá, quyền/PII/injection, không order/URL tùy ý, quota/5 vòng/expiry. Không chấm chất lượng hiểu tiếng Việt của Claude thật. |
| U06-06 | **PASS build/type-check riêng; BLOCKED nghiệm thu UI**. npm run build mặc định và VITE_CHATBOT_ENABLED=true đạt; npm run typecheck:chatbot đạt. Desktop/mobile, hiển thị/interaction và nối UI–gateway thật chưa xác minh, chủ dự án tự kiểm. Chụp ảnh không thực hiện theo chỉ đạo mới; không yêu cầu cấp quyền lại. |

Kết quả mới nhất: **352 test chatbot PASS** (318 hồi quy + 34 operations, trong đó
30 VN). **8 test FE**, **14 tooling**, **21 docs** PASS. Checker link/UTF-8 và diff
được chạy lại ở bàn giao. Toàn bộ test model/gateway là fixture, chặn mạng thật.
Không dùng key thật, không gọi API hãng hoặc chạy/migrate/seed/reset stack.

Lệnh tái hiện từ gốc repo và FE:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 test -Suite chatbot
python -B -m unittest discover -s backend-microservice/tools/tests -p 'test_*.py'
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p 'test_*.py'
cd FE
npm run test:chatbot
npm run typecheck:chatbot
npm run build
$env:VITE_CHATBOT_ENABLED = 'true'
npm run build
Remove-Item Env:VITE_CHATBOT_ENABLED
```

Trong môi trường tool, npm không có sẵn trong PATH và runtime NVM cần quyền đọc;
đã dùng Node/npm có sẵn tại C:/ProgramData/nvm/v20.19.6, không cài package mới hoặc
đổi Node toàn máy. vue-tsc toàn repo từ phiên trước còn lỗi ở code cũ, giữ nguyên.
Type-check U06 dùng tsconfig.chatbot.json riêng, không sửa tsconfig.app.json hoặc
khẳng định toàn FE đạt type-check. Build còn warning font Inter/chunk lớn; test còn
warning deprecation OpenTelemetry. Chưa đo tải/latency thực, không suy ra SLA.

Review U06: bổ sung quota GET tương thích với client cũ, DB vẫn schema 002, không
migration/Java/order/SSE. Bộ VN phát hiện và đã sửa cách hiểu đơn vị chung “từ 500
đến 600 nghìn”, hỏi tồn “còn không/giờ còn”, số lượng “đủ hai đôi” và từ chối yêu cầu
ngoài đợt 1. Phân tách số tiền khi quét chéo trường để hai mức giá không thành một
ID dài; thêm regression giữ chặn PII chia giữa history và trường giá. LLM giả chọn
args theo kịch bản; không coi đó là bằng chứng NLU tổng quát.

### Chủ dự án tự thử U06

Đã đọc cổng ở thời điểm bàn giao: **6688 đang có FE**, **6689 có Vite demo localhost**.
Không dừng hoặc sửa tiến trình 6688. Có thể mở ngay **http://127.0.0.1:6689/chatbot-demo**.
Nếu cần bật lại: từ FE chạy `npm run demo:chatbot`; không chạy chồng nếu 6689 đã có
demo. Cổng khác: `npm run demo:chatbot -- --port 6690` và mở đường dẫn trên cổng 6690.

Thử nhãn Demo/quota 20, gợi ý giày/Gửi/quota 19, tạo/chọn hội thoại, câu “tím cỡ 46”
và “lỗi 503”, xóa/xác nhận cả lúc đang chờ, quota không hoàn, hết 20 lượt khóa gửi,
reload xóa demo và thử cửa sổ hẹp/mobile. Không nhập thông tin thật. Hướng dẫn đầy đủ
tại [README](../../../../backend-microservice/chatbot-service/README.md#thử-khung-chat-demo-local-không-cần-key).

Hoàn tác: Ctrl+C trong terminal mở demo; tắt VITE_CHATBOT_ENABLED và restart/build
FE để gỡ điểm vào thật trước khi tắt LLM backend. Giữ DB/schema/quota/lịch sử. U06
chưa commit, chưa duyệt/phát hành; dừng ở đây, không sang U06A hoặc unit nào khác.

### Duyệt U06 và việc còn phải kiểm

Ngày 30/12/2026, chủ dự án duyệt U06, yêu cầu commit riêng rồi làm chỉ U06A.
Ghi nhận duyệt phần code/demo/test đã bàn giao; không biến các kiểm tra chưa chạy
thành PASS. Chưa có quyền phát hành hoặc gọi API tính phí.

- **Web thật nối backend — chưa xác minh:** đăng nhập buyer thật trên FE, gọi qua
  gateway tới chatbot/MySQL, tạo/gửi/replay/phân trang/xóa, quota 429, hết phiên và
  mất mạng; kiểm tách chat shop và desktop/mobile bằng mắt. Demo trong RAM không
  thay thế bài này. Chủ dự án tự kiểm, không dùng browser/chụp ảnh tự động theo yêu cầu.
- **Claude thật — chưa xác minh:** key/quyền model, tool qua catalog/seller thật,
  giữ giá/tồn cùng SKU, lỗi hãng/timeout và usage; kiểm chất lượng tiếng Việt cùng
  giới hạn token/độ trễ. Chỉ chạy khi chủ dự án tự bật key/WithClaude và duyệt chi phí;
  toàn bộ test đã chạy đến đây vẫn là model/gateway giả.
- vue-tsc toàn repo còn lỗi code cũ; giữ nguyên. Type-check riêng U06 và build đạt
  không đồng nghĩa đã sửa hoặc kiểm type thành công toàn bộ FE.

Các kết quả BLOCKED/chưa xác minh ở bảng phía trên là bằng chứng tại lần bàn giao
trước. Quyết định duyệt mới này cho phép commit U06 và bắt đầu U06A, không xác nhận
đã hoàn tất web–backend/Claude thật. U06A sẽ được giữ chưa commit theo yêu cầu.

## Construction U05

Quyền: chủ dự án giao triển khai chỉ U05 theo units.md sau khi commit U04;
test LLM/HTTP giả, không API hãng thật, không chạy stack hoặc đổi dữ liệu local.
Không làm FE/U06, order, SSE, migration hay provider mới. U04 đã commit riêng `b2fd07f`.

| AC | Kết quả cần chứng minh |
|---|---|
| U05-01 | Schema đúng sáu trường; query thực gửi đúng, size=5, tối đa hai trang, giữ cursor/filter, không fallback API cũ. |
| U05-02 | Shop APPROVED; cùng SKU ACTIVE khớp màu/cỡ/Decimal/quantity; không dùng giá chỉ mục, không coi thiếu bằng 0. |
| U05-03 | Phân biệt empty/unavailable/denied; không đọc tiếp để che lỗi, tối đa một retry GET an toàn trong hạn. |
| U05-04 | Giảm thiểu/lọc dữ liệu, bỏ mô tả/HTML/tên chèn lệnh; câu trả lời giá/tồn dựng từ nguồn đã kiểm trong lượt, không dùng số model tự bịa. |
| U05-05 | POST nối core/guard/lịch sử; replay không gọi lại, owner/quota/lease/xóa giữ nguyên, lỗi không ghi reply dở. |
| U05-06 | Bật Claude tường minh, key chỉ qua môi trường; runner chuyển đủ cấu hình, fail sớm khi thiếu key, hướng dẫn chat API thật. |

Phương án trong thiết kế đã được giao: public GET qua gateway cố định, không gửi Bearer
buyer hoặc identity đến catalog/seller/model. Mỗi lượt có registry riêng và xác minh lại.
Server dựng câu trả lời sản phẩm từ kết quả đã xác minh; không công bố văn bản nghiệp vụ
tự do từ model. Chưa có tool thì hỏi rõ nhu cầu, tránh biến lời model thành giá/tồn giả.
Thêm cờ CHATBOT_LLM_ENABLED mặc định false để giữ cách chạy U03, không đòi key khi tắt.
Không đổi API Java hoặc schema DB; chỉ mở kết quả final/empty/unavailable cho JSON POST
hiện có. Lỗi provider vẫn 503, lỗi quyền dừng lượt. Kết quả tích hợp thật chưa xác minh.

### Kết quả U05 ngày 30/12/2026

| AC | Bằng chứng và kết quả |
|---|---|
| U05-01 | **PASS offline** `test_products.py`: query thực ở MockTransport, sáu trường đóng, từ chối ID/URL/header/page/size/cursor lạ; Unicode/trim/min/max/sort, sizeValue khác size. Hai trang giữ nguyên query/cursor, khử ID trùng, không trang 3 hoặc API fallback. |
| U05-02 | **PASS offline** shop APPROVED, các trạng thái còn lại/thiếu shop bị loại; detail khớp IDs/ACTIVE; cùng SKU màu/cỡ/Decimal/quantity. Giữ chính xác chuỗi tiền, kiểm biên inclusive/dưới/trên, khác SKU không ghép. Tồn 0 chỉ khi hỏi tồn cụ thể; thiếu/sai kiểu là unavailable, không thành 0. Giá chỉ mục 590000/tồn 999 không thay giá detail 650000/tồn 3. |
| U05-03 | **PASS offline** empty có thông báo giới hạn ứng viên; batch timeout, search/shop/detail 503, detail 400/404, redirect, JSON hỏng/trùng khóa/quá byte, cursor hỏng → unavailable. Retry GET tối đa một lần, cùng query, Retry-After không vượt hạn; 401/403 dừng toàn lượt. Kết quả đã xác minh có thể giữ khi ứng viên khác lỗi; không mở trang sau để che lỗi. Model cũng không được tìm rộng truy vấn sau empty/unavailable. |
| U05-04 | **PASS trên fixture** chỉ tên/màu/cỡ/giá string/quantity ra model. Bỏ raw description, HTML, URL, tên nghi chèn lệnh, identity/cursor. SDK thật với hai transport giả kiểm payload và tool_result ID. Model cố bịa giá 1/tồn 999 không được công bố hoặc lưu; server dựng trả lời từ nguồn lượt hiện tại. Lọc SĐT trước model/DB/output, câu hỏi tiếp giữ context và xác minh tồn lại từ 3 về 0. Không suy ra chất lượng NLU thật từ fixture. |
| U05-05 | **PASS SQLite/ASGI** POST thật với FakeModel hoặc SDK+MockTransport, lưu/phát lại outcome; replay không gọi hãng/GET/quota lần nữa. Buyer khác, quota, delete và mất lease chặn trước tool/reply. Provider lỗi, tool lạ hoặc multi-call không có reply dở; usage biết quyết toán một lần, thiếu usage giữ dự trù. 223 test U01–U04 hồi quy đạt. |
| U05-06 | **PASS cấu hình/offline; lifecycle thật chưa xác minh** flag mặc định false không cần key; true thiếu key lỗi cấu hình trước bind. Factory bật theo cờ, health không gọi hãng. Root script thêm WithClaude, kiểm key sớm, thêm key sau pip/migration vào runtime/preflight; helper chuyển cờ/model/key có điều kiện. PowerShell parser 3 file đạt và diff/source đã review; chưa chạy root script để xoay DB/bật stack. [Hướng dẫn nhập key và chat API](../../../../backend-microservice/chatbot-service/README.md#chat-thử-với-claude-thật-tự-chạy). |

Lệnh tại gốc repo:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File backend-microservice/dev.ps1 test -Suite chatbot
python -B -m unittest discover -s backend-microservice/tools/tests -p 'test_*.py'
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p 'test_*.py'
git diff --check
```

Kết quả: **318 passed** (95 products, 223 hồi quy); 14 tooling và 21 docs test đạt.
Pip check không có dependency hỏng; Python AST/UTF-8 22 file đạt. PowerShell AST parser
đạt cho run-chatbot.ps1/chatbot-runner.ps1/dev.ps1, không thực thi stack. Một warning
deprecation OpenTelemetry từ dependency vẫn còn. Không có real HTTP transport attempt;
fixture chặn cả httpx/httpx2 và socket ngoài loopback. Không key thật hoặc API trả phí.

Review P0/P1 đã sửa: ban đầu hạn 3 giây tool tính trước model, có thể hết hạn khi LLM
trả chậm; đã chuyển bắt đầu tại dispatch và thêm clock regression không sleep. Schema
seller đối chiếu enum thật DRAFT/PENDING_APPROVAL/APPROVED/REJECTED/SUSPENDED/CLOSED.
Không đổi Java/FE/migration/requirements, không đọc DB service khác, không thêm tool
ghi, không gửi Bearer buyer ra catalog/hãng. Chỉ core thêm giữ mã ProviderError từ tool
để lỗi quyền dừng đúng luồng; không mở provider, SSE, order hoặc U06.

**Giới hạn/chưa xác minh:** stack local hoàn chỉnh, MySQL/gateway/Eureka/catalog/seller
thật, key/quyền model Claude, độ trễ/tải/PIT, hiểu ý định tiếng Việt ngoài fixture và
toàn bộ bộ VN01–VN30 của U06. Bóc màu/cỡ/giá tại server là hữu hạn; câu mơ hồ/mismatch
hỏi lại. Model hiện chọn tool/args; phản hồi nghiệp vụ là mẫu nguồn đã kiểm, không phải
văn bản tư vấn tự do từ model. Health UP không chứng minh key hoặc model hợp lệ.
Không có UI chatbot trước U06. Không chạy stack, migrate, seed/reset hoặc gọi API thật.

**Vận hành/hoàn tác:** LLM opt-in, GATEWAY_BASE_URL cố định chỉ origin; core trần 30s,
tool 3s tính từ dispatch, GET connect 1s/đọc tối đa 3s, tối đa 256000 byte. Tắt cờ
CHATBOT_LLM_ENABLED rồi restart để trở lại U03; giữ schema 002/dữ liệu/quota. Không
downgrade DB. Có thể review code/test U05; chưa duyệt kết quả/phát hành và chưa commit.
U04 đã commit riêng trước khi viết U05. Dừng tại U05, không sang U06.

**Duyệt U05 ngày 30/12/2026:** chủ dự án yêu cầu commit riêng U05 như các unit trước,
sau đó triển khai chỉ U06 với LLM giả. Ghi nhận duyệt phạm vi code/offline đã bàn giao;
các giới hạn tích hợp thật nêu trên vẫn chưa xác minh, không suy ra quyền phát hành.

Ngày 29/12/2026 · Mốc khảo sát ban đầu `02237c4` · Phạm vi duyệt ban đầu là tài liệu
và skill. Quyền triển khai U01 và mốc nguồn hiện tại được ghi ở cuối hồ sơ.

> **Quyết định ngày 29/12/2026.** Chủ dự án đã duyệt danh sách file ở Bước 1 và
> các điều kiện bên dưới. Chưa cấp quyền sửa ứng dụng, đổi cấu hình chạy hoặc phát hành.
> Các thông số ghi “đề xuất” cần được quyết định trước khi áp dụng trong môi trường thật.

[Thiết kế](design.md) · [Ba ADR](adr.md) · [Unit](units.md) · [Kiểm thử](testing.md) · [40 câu tiếng Việt](evaluation-vi.md) · [Vận hành](runbook.md)

## Bản chỉnh đã duyệt

Chủ dự án đã duyệt năm mục của bản chỉnh trong phiên này, kèm thay đổi bộ lọc chỉ
thay đoạn nhạy cảm bằng nhãn, giữ nguyên phần còn lại để LLM hiểu ý định. Lần cập nhật
quyết định này sửa `design.md`, `testing.md`, `evaluation-vi.md` và hồ sơ này.
Các API, migration và kiểm thử ứng dụng vẫn là kế hoạch triển khai sau.

| Mục | Nội dung đã duyệt | Nơi đối chiếu |
|---|---|---|
| Gọi tool | Tắt gọi song song ở cả hai adapter. Nếu nhận nhiều call, dừng trước khi thực thi bất kỳ call nào. | [ADR-02](adr.md#adr-02), [ADR-03](adr.md#adr-03), [T06](testing.md#hai-adapter-cùng-một-bộ-kỳ-vọng) |
| Đơn hàng | U06A thêm hai GET tóm tắt theo mã hoặc tối đa 5 đơn gốc mới nhất. Order kiểm owner ngay trong truy vấn và trả đúng 5 trường. U07 chỉ dùng API này. | [Hợp đồng đề xuất](design.md#đơn-của-chính-buyer), [T07](testing.md#t07--hợp-đồng-đơn-giữa-hai-service) |
| Dữ liệu cá nhân | Chỉ thay đoạn nhạy cảm bằng nhãn trước khi lưu và gửi, giữ nguyên phần còn lại cho LLM hiểu ý định. Hỏi lại khi không xác định được ranh giới cần che. T09 kiểm lọc sót, lọc nhầm, câu nối tiếp và câu hỏi tự do. | [Thiết kế](design.md#lọc-dữ-liệu-cá-nhân), [T09](testing.md#lọc-sót-và-lọc-nhầm), [ca tiếng Việt](evaluation-vi.md) |
| Search | Gửi đúng sáu trường tùy chọn, kiểm cùng SKU. Đề xuất xét tối đa hai trang, mỗi trang 5 ứng viên. Phân biệt lọc hết với lỗi nguồn. | [Tham số](design.md#tìm-và-gợi-ý-sản-phẩm), [T03](testing.md#t03--truy-vấn-và-kết-quả-sau-lọc) |
| Phạm vi U06 | Giữ interface chung, Claude, mặc định 20 tin/buyer/ngày và tối đa 5 vòng tool. U06B thêm OpenAI, U06C thêm trần theo tiền. | [12 unit](units.md), [vận hành](runbook.md#giới-hạn-đề-xuất-và-chi-phí) |

## Inception

### Phạm vi đã nhận

| Đợt | Người mua đã đăng nhập có thể làm gì? |
|---|---|
| 1 | Tìm và nhận gợi ý sản phẩm, lưu và xem lại hội thoại của mình. |
| 2 | Tra cứu đơn của mình ở chế độ chỉ đọc, nhận phản hồi theo luồng SSE. |
| 3 | Hỏi đáp chính sách bằng RAG khi có tài liệu được duyệt để làm nguồn. |

Ngoài phạm vi gồm đặt hoặc hủy đơn, hoàn tiền, gọi thoại, MCP và huấn luyện mô hình.
Lần này chỉ soạn tài liệu và skill. Mã ứng dụng, migration, `.env.example`, script và
cấu hình chạy đều để cho nhiệm vụ triển khai sau này.

### Quyết định đã duyệt

- Đặt FastAPI trong `backend-microservice/chatbot-service/`, ngoài Gradle. Bật bằng
  `-WithChatbot`, dùng 8092 nếu trống. Từ chối khởi động nếu thiếu gateway token.
- MySQL riêng `ecommerce_chatbot`, có migration. Chủ sở hữu xóa được hội thoại.
  Lịch sử đã lọc hết hạn sau 30 ngày từ hoạt động cuối và có job dọn dữ liệu.
- Đợt 2 tra theo mã **và** tối đa 5 đơn gần nhất. LLM chỉ được nhận mã đơn,
  trạng thái, ngày, tên sản phẩm và tổng tiền của đơn.
- Mặc định `LLM_PROVIDER=claude`, `LLM_MODEL=claude-haiku-5-5`. Hạn mức cấu hình được,
  mặc định 20 tin mỗi người mỗi ngày. Tối đa 5 vòng tool. Hai nhà cung cấp dùng chung
  logic nghiệp vụ, không dùng framework agent.

### User story và tiêu chí nghiệm thu

Các AC dưới đây kiểm tra **ứng dụng tương lai**. Cột cuối dẫn tới nhóm kiểm thử dự kiến.

| AC | Người dùng và nhu cầu | Điều kiện → thao tác → kết quả quan sát được | Kiểm tra |
|---|---|---|---|
| AC-01 | Vận hành muốn bật riêng chatbot | Không bật → stack Java vẫn chạy như cũ. Bật khi thiếu token hoặc cổng bận → không có tiến trình chatbot sẵn sàng, không đăng ký Eureka. Đủ cấu hình → gateway định tuyến được. | T01 |
| AC-02 | Buyer muốn trò chuyện riêng tư | Gửi header giả, thiếu token hoặc sai vai trò → bị loại hoặc từ chối trước DB/LLM. Buyer B đọc, ghi, stream hoặc xóa hội thoại của A → 404 như ID không tồn tại. | T02 |
| AC-03 | Buyer muốn tìm đúng sản phẩm còn bán | Chỉ gợi ý SKU thỏa đồng thời màu, cỡ, giá và còn hàng ở shop được duyệt. Hai trang đã lọc hết → báo chưa thấy mẫu trong phạm vi đã kiểm tra. Không xác minh được do lỗi nguồn → báo tạm lỗi. | T03 |
| AC-04 | Buyer muốn tiếp tục hoặc xóa hội thoại | Gửi tin chứa thông tin cá nhân → chỉ dữ liệu đã lọc được giữ. Xóa hoặc đến mốc 30 ngày → không truy cập được kể cả khi job trễ. Job chạy lại không làm mất hội thoại còn hạn. | T04 |
| AC-05 | Vận hành muốn giới hạn mức sử dụng | Hai yêu cầu tranh suất cuối → tối đa một yêu cầu được nhận, tin thứ 21 trả 429 theo mặc định. Gửi lại cùng khóa không trừ hai lần. Không có vòng tool thứ sáu. Từ U06C khi bật trần tiền, không gửi nếu không đủ ngân sách. | T05 |
| AC-06 | Nhóm phát triển muốn đổi nhà cung cấp | U04 kiểm Claude, U06B kiểm cả hai với cùng dữ liệu giả, sự kiện, lỗi và số token. Mọi request có tool phải tắt gọi song song. Phản hồi nhiều call → 0 lần thực thi. Không gọi mạng tới hãng. | T06 |
| AC-07 | Buyer muốn tra đơn theo mã | API gọn kiểm chủ sở hữu và mã cùng lúc, tìm cả ngoài top 5. Mã lạ hoặc của người khác → cùng 404 và câu trả lời không tiết lộ. Nguồn lỗi → báo chưa tra được. | T07 |
| AC-08 | Buyer muốn xem các đơn gần đây | Có ít nhất 6 đơn, một đơn nhiều shop → order-service giới hạn tối đa 5 đơn gốc mới nhất trước khi ghép dòng, không nhân đôi tổng. Kiểm DTO và payload từng adapter chỉ có 5 trường được duyệt. | T07 |
| AC-09 | Buyer muốn thấy phản hồi theo luồng | Đăng nhập hợp lệ → nhận SSE theo thứ tự. Ngắt giữa chừng → hủy xử lý, không lưu câu bị cắt như câu hoàn chỉnh, không lặp khi kết nối lại. | T08 |
| AC-10 | Nhóm an toàn muốn cô lập dữ liệu không tin cậy | Chỉ dẫn độc hại trong câu hỏi, lịch sử, tên hàng hoặc tool → không mở quyền, không lộ bí mật, không ghi nghiệp vụ. Bộ hồi quy có 0 đoạn cấm lọt và 0 giá trị hợp lệ bị lọc nhầm. | T09 |
| AC-11 | Vận hành muốn chẩn đoán sự cố | Mô phỏng lỗi và dừng dịch vụ → tra được request ID, metric và loại lỗi, không thấy nội dung chat. Chỉ tiến trình chatbot tương ứng rời Eureka trong phép thử dừng riêng. | T10 |
| AC-12 | Buyer muốn hỏi chính sách | Chưa có nguồn được duyệt → từ chối suy đoán. Sau khi mở đợt 3 → trích đúng phiên bản có hiệu lực hoặc báo thiếu căn cứ. | T11 |

### Câu hỏi còn mở

1. Khi bật OpenAI, chọn model nào và ngân sách tối đa theo ngày là bao nhiêu?
   Chưa tự gán model OpenAI hoặc trần tiền. Có thể duyệt hai thông số này khi chuẩn bị chạy thật.
2. Ai duyệt nguồn chính sách, phiên bản, thời gian hiệu lực và quyền sử dụng cho RAG?
   Đợt 3 tiếp tục tắt đến khi có câu trả lời và tài liệu.

## Kết quả khảo sát

### Gateway và danh tính người mua

- [Danh sách module](../../../../backend-microservice/settings.gradle) có 11 ứng dụng Spring Boot và
  `common-lib`. Chưa thấy mã `chatbot-service` hay cấu hình chạy cho service Python trong repo.
- [Gateway](../../../../backend-microservice/api-gateway/src/main/resources/application.yml) tắt discovery locator.
  Đăng ký Eureka chưa đủ để có route. Tuyến `/api/v1/buyer/chat/**` đang tới
  [chat buyer–seller](../../../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/controller/ChatController.java).
  Tuyến đề xuất `/api/v1/buyer/chatbot/**` cần khai báo riêng tới `lb://chatbot-service`.
- [AdminAuthorizationFilter](../../../../backend-microservice/api-gateway/src/main/java/com/ecommerce/gateway/security/AdminAuthorizationFilter.java)
  đã bao phủ tiền tố buyer. Trừ `OPTIONS`, gateway kiểm JWT loại `ACCESS` và vai trò `USERS`.
  Gateway loại các header định danh và token dịch vụ do client gửi, gắn `X-Gateway-Token`,
  chỉ gắn `X-User-Id` khi có claim tương ứng và giữ `Authorization`.
- [TrustedRequestFilter](../../../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/security/TrustedRequestFilter.java)
  là bộ lọc Java. FastAPI cần kiểm tra tương đương trên mọi route được bảo vệ, từ chối
  token thiếu hoặc sai và từ chối danh tính trống. Mọi lần đọc, ghi và mở luồng hội thoại
  đều phải kiểm tra chủ sở hữu. Không lấy `userId` từ client hay LLM.

### Sản phẩm và shop bị khóa

| Bằng chứng trong source | Hệ quả cho chatbot |
|---|---|
| [API tìm kiếm](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/controller/PublicCatalogController.java) có `GET /api/v1/permitall/products/search`. [Kết quả](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/model/response/StorefrontSearchResponse.java) gồm `items`, `nextCursor`, `facets`. Elasticsearch lỗi có thể trả [503](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/controller/CatalogExceptionHandler.java). | Dùng để tìm ứng viên. Phân biệt không có kết quả với dịch vụ tạm lỗi. Không tự chuyển sang API danh sách cũ. |
| [Truy vấn search](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/search/ElasticsearchProductSearchQueryBuilder.java) lọc trạng thái sản phẩm nhưng chưa xác nhận shop còn hoạt động. [SellerService.publicProfiles](../../../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/service/SellerService.java) chỉ lấy shop `APPROVED`. | Gọi [GET /api/v1/permitall/shops/by-ids](../../../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/controller/SellerController.java) qua gateway theo nhóm `ids`. Loại shop thiếu hoặc bị khóa. Nếu không xác minh được, tạm ngừng gợi ý các sản phẩm liên quan. |
| [Chi tiết catalog](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/service/CatalogProductService.java) trả biến thể đang hoạt động với `selections`, `salePrice` dạng chuỗi thập phân và `quantity`. | Kiểm tra lại `GET /api/v1/permitall/products/{id}` cho đúng biến thể, đối chiếu cả shop. Giá và tồn trong chỉ mục có thể cũ. Nếu thiếu dữ liệu, nói rõ chưa xác nhận được. |

### Đơn hàng và dữ liệu cá nhân

[DonMuaController](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/controller/DonMuaController.java)
và [DonMuaServiceImpl](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/impl/DonMuaServiceImpl.java)
phân biệt ba thao tác dưới `/api/v1/buyer/orders`. [Client Vue](../../../../FE/src/services/api/buyer/orders/orders.api.ts)
đang dùng các đường dẫn này.

| Phương thức | Dữ liệu thực và giới hạn |
|---|---|
| `GET /all/{code}` | Tra theo mã, kiểm tra chủ sở hữu, trả 404 khi không thuộc người mua. Trạng thái hiện tại nằm trong các dòng `data.page`. |
| `GET /{id}` | Trả lịch sử trạng thái theo ID đơn. Không chuyển nguyên văn ghi chú cho LLM. |
| `GET /grouped` | Lọc theo `X-User-Id`, gồm đơn gốc và đơn theo shop. Phản hồi còn có tên, điện thoại và địa chỉ giao hàng. |

Các API trên chỉ mô tả hiện trạng. `/grouped` không giới hạn số đơn tại nguồn.
Đề xuất U06A bổ sung hai GET riêng tại order-service, không sửa các API cũ.
Chỉ chuyển tiếp Bearer của buyer đến gateway khi gọi hai GET mới ở U07.
Giữ token ngoài tham số tool, lịch sử và log. Chỉ chuyển cho LLM các trường cần thiết đã
được duyệt. Cần lọc cả câu người dùng nhập và lịch sử gửi lại vì chúng cũng có thể chứa
địa chỉ, số điện thoại hoặc token. Tin nhắn, mô tả sản phẩm và kết quả tool đều là dữ liệu
không đáng tin cậy theo [hướng dẫn phòng prompt injection](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks).

### Chạy và dừng dịch vụ

- [run-all.ps1](../../../../backend-microservice/tools/local/run-all.ps1) dùng `bootJar`, tìm JAR và ghi lệnh
  vào `*.run.cmd`. Cần mô tả nhánh chạy Python riêng, migration cho `ecommerce_chatbot`,
  đăng ký Eureka và truyền bí mật qua môi trường tiến trình. Không ghi API key vào file lệnh.
- [stop-all.ps1](../../../../backend-microservice/tools/local/stop-all.ps1) nhận diện tiến trình theo repo và tên module,
  kiểm thêm cổng rồi dọn file PID. Cần quy định cách nhận đúng tiến trình Python, dừng có kiểm soát
  và hủy đăng ký Eureka. Không dừng mọi tiến trình Python trên máy.
- [start-backend.ps1](../../../../backend-microservice/tools/local/start-backend.ps1) kiểm 8 DB cụ thể, 11 health endpoint
  và 10 đăng ký Eureka. [Prometheus](../../../../backend-microservice/monitoring/prometheus/prometheus.yml)
  có danh sách đích cố định. Runbook cần nêu cách tích hợp khi bật chatbot và giữ nguyên
  cách chạy cũ khi tắt.

### Claude và OpenAI

| Nhà cung cấp | Đối chiếu tài liệu chính thức | Phiên bản Python đề xuất ghi trong ADR |
|---|---|---|
| OpenAI | [Responses API](https://developers.openai.com/api/docs/guides/function-calling) ghép `function_call_output` bằng `call_id`, có [sự kiện streaming](https://developers.openai.com/api/docs/guides/streaming-responses). | [`openai==3.76.1`](https://github.com/openai/openai-python/releases/tag/v3.76.1) |
| Anthropic | [Messages API](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) dùng `tool_use` và `tool_result`. [Streaming](https://platform.claude.com/docs/en/build-with-claude/streaming) có thể trả từng phần JSON của tham số tool. | [`anthropic==2.25.0`](https://github.com/anthropics/anthropic-sdk-python/releases/tag/v2.25.0) |

Đây là phiên bản đã tra cứu, chưa cài hoặc kiểm thử tương thích. [ADR-02](adr.md) mô tả hai adapter
chọn bằng `LLM_PROVIDER` và `LLM_MODEL`, chuẩn hóa lời gọi, kết quả, sự kiện, lỗi và số token.
Service tự giới hạn vòng lặp và chỉ thực thi tool khi tham số đã đầy đủ, hợp lệ và được phép.
Không dùng framework agent. Chưa phát sinh yêu cầu tới API tính phí.

## Tài liệu lệch nguồn

| Tài liệu hiện có | Kết quả đối chiếu |
|---|---|
| [Báo cáo as-is](../../../../HE_THONG_HIEN_TAI_MARKETPLACE.md), mục 3.3, 11.4 và 12 mô tả sinh token ngẫu nhiên mỗi lần chạy. | Runner bật profile `local`. [Cấu hình chung](../../../../backend-microservice/common-lib/src/main/resources/application-common-local.yml) cho phép ghi đè qua môi trường. Python không tự đọc cấu hình Spring. |
| [Báo cáo as-is](../../../../HE_THONG_HIEN_TAI_MARKETPLACE.md), mục 6.5 còn nói backend nhận khách vãng lai khi checkout. | Gateway yêu cầu buyer cho thao tác tạo đơn. [CheckoutController](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/controller/CheckoutController.java) gán customer từ `X-User-Id`. |
| [ARCHITECTURE.md](../../../../ARCHITECTURE.md), mục 2 ghi `permitall/don-mua`, `permitall/cart` và thiếu seller, payout trong danh sách service. | Gateway hiện dùng `/api/v1/buyer/orders/**` và `/api/v1/buyer/cart/**`. Cả seller và payout đều có trong Gradle. |
| [RUN_PROJECT_LOCAL.md](../../../../RUN_PROJECT_LOCAL.md), mục 5 liệt kê thiếu seller, payout. Mục 11 ghi Kafka UI ở 8090. | Runner luôn khởi động seller và payout, notification tùy `-WithNotification`. [Compose](../../../../backend-microservice/docker-compose.yml) công bố Kafka UI ở 8094. |

Giữ nguyên các báo cáo cũ. Khi viết tài liệu chatbot, dẫn tới mã nguồn và ghi rõ phần đề xuất.

## Construction và Operations

Áp dụng [quy trình hiện có](../../workflow.md) và [mẫu hồ sơ](../../task-record.md).
Giữ một hồ sơ cho cả ba pha. Phần triển khai sau này thuộc mức rủi ro cao vì liên quan
danh tính buyer, dữ liệu cá nhân, migration và hợp đồng nhiều service.

| File hoặc nhóm file | Phạm vi Bước 2 |
|---|---|
| `docs/ai/work/20261229-chatbot-service/work.md` | Cập nhật chính file này với quyết định duyệt, yêu cầu, user story, tiêu chí `AC-*`, ngoài phạm vi và bằng chứng. |
| `design.md` và `adr.md` cùng thư mục | Sơ đồ luồng, API, mô hình dữ liệu, contract tool, bảo mật. Ba ADR về FastAPI, lớp LLM và vòng lặp tool. |
| `units.md` cùng thư mục | Kế hoạch Construction chia unit chạy và kiểm thử độc lập, phụ thuộc, tiêu chí dừng và cách quay lui. |
| `testing.md` và `evaluation-vi.md` cùng thư mục | Kế hoạch unit và contract test với hai LLM giả, giả header, truy cập chéo, prompt injection. Có 40 câu tiếng Việt kèm kết quả mong đợi. Tách so sánh chất lượng model thật khỏi kiểm thử giả. |
| `runbook.md` cùng thư mục | Operations, biến môi trường và mẫu trống trong Markdown, migration, runner, SSE, timeout, retry, hạn mức, chi phí, health, Prometheus, request ID và phục hồi. |
| `docs/ai/skills/chatbot-service/SKILL.md` | Gộp phát triển Python và thêm tool vì cùng dùng quy tắc danh tính, adapter và kiểm soát dữ liệu. Dẫn tới [backend-contract](../../skills/backend-contract/SKILL.md) và [catalog-search](../../skills/catalog-search/SKILL.md) khi cần. |
| `docs/ai/skills/chatbot-evaluation/SKILL.md` | Kiểm thử offline, đánh giá an toàn và so sánh hai nhà cung cấp. Cả hai skill có điều kiện dùng, bước làm, lệnh kiểm tra và điều cấm. |
| `.agents/skills/chatbot-service/SKILL.md` và `.agents/skills/chatbot-evaluation/SKILL.md` | Bản trỏ ngắn có metadata khớp nguồn chính, theo [cách Codex tìm skill](https://learn.chatgpt.com/docs/build-skills). |
| [AGENTS.md](../../../../AGENTS.md) và [docs/ai/README.md](../../README.md) | Bổ sung chỉ dẫn chọn skill và liên kết tới hồ sơ. Giữ nguyên quy trình và nội dung cũ. |

Tại Bước 1 chưa có `.agents/skills/` ở gốc. Hai skill sử dụng chung nguồn trong
[chatbot-service](../../skills/chatbot-service/SKILL.md) và [chatbot-evaluation](../../skills/chatbot-evaluation/SKILL.md).

## Kiểm chứng Bước 1

- Trước khảo sát, Git sạch. Sau khảo sát, Git chỉ ghi nhận file mới `docs/ai/work/20261229-chatbot-service/work.md`.
- `python -B docs/ai/check_docs.py` đạt với 20 file, 193 liên kết nội bộ, 3 skill chính và
  26 tham chiếu kiểm thử. Trình kiểm tra không xác minh URL ngoài hay khả năng Codex tự nhận skill.
- `python -B -m unittest discover -s docs/ai/tests -p "test_*.py"` đạt 21/21 kiểm thử tài liệu.
- Đã đối chiếu source và tài liệu. Chưa chạy thử chatbot, gọi model thật, sửa dữ liệu hay đổi cấu hình.
  Các API chatbot và mục tiêu chất lượng đều chưa được triển khai.
- **Unit nên làm đầu tiên khi được giao triển khai** là chạy FastAPI tối thiểu qua Eureka và
  gateway, kiểm health và danh tính buyer bằng phản hồi cố định. Kiểm tra đường hợp lệ,
  thiếu hoặc sai token, sai vai trò và giả header trước khi thêm lưu trữ hay LLM.

## Kiểm chứng Bước 2

Đây là kết quả trước lần chỉnh tài liệu chờ duyệt. Số unit và liên kết thuộc bản cũ.

Đã sao lưu `AGENTS.md`, `docs/ai/README.md` và hồ sơ Bước 1, đối chiếu SHA256 trùng khớp.
Chưa sửa API, schema, cấu hình, mã ứng dụng hoặc dữ liệu. Chưa phát hành.

| Phép kiểm tra ngày 29/12/2026 | Kết quả |
|---|---|
| `python -B docs/ai/check_docs.py` từ gốc | PASS, 30 file, 287 liên kết nội bộ, 5 skill chính và 26 tham chiếu kiểm thử. |
| `python -B -m unittest discover -s docs/ai/tests -p "test_*.py"` | PASS, 21/21 kiểm thử trình kiểm tra tài liệu. |
| `quick_validate.py` của Codex trên hai nguồn chính và hai bản trỏ | PASS, 4/4. Dùng PyYAML từ gói tạm, không cài vào dự án. |
| Đối chiếu thủ công và kiểm danh sách | PASS, 12 AC đều có nhóm kiểm thử trong T01–T11, 9 unit, 40 câu khác nhau VN01–VN40. Đã rà quyền, xóa, quota, năm trường của đơn và giới hạn tool. |
| Git và file mới | PASS, `git diff --check` và `git diff --cached --check`, đối chiếu cả file chưa theo dõi. Chỉ có 13 file Markdown thuộc phạm vi, gồm hồ sơ đã có từ Bước 1. |

**Giới hạn.** Đã tạo hai bản trỏ trong `.agents/skills/`. Việc Codex tự chọn skill trong
phiên mới, tương thích SDK với ứng dụng, chất lượng model, SSE, DB, job và E2E đều
**chưa xác minh**. Không có test chatbot nào được ghi nhận là đã chạy. Việc đối chiếu
tài liệu hãng không xác nhận quyền tài khoản hoặc chi phí thực tế.

**Hoàn tác tài liệu.** Đối chiếu diff mới nhất với bản sao
`$HOME/ai-docs-backup/e-commerce-20261229-150142/`. Khôi phục từng phần thay đổi
trong ba file đã sao lưu. Chỉ gỡ sáu tài liệu bổ sung, hai skill và hai bản trỏ của
Bước 2 nếu chưa có chỉnh sửa tiếp theo. Kiểm lại liên kết và Git, giữ hồ sơ Bước 1.

## Kiểm chứng bản chỉnh sau Bước 2

Đã sao lưu bảy tài liệu tại `$HOME/ai-docs-backup/e-commerce-20261229-152400/`,
đối chiếu SHA256 của từng bản trước khi sửa. Các file này chưa được Git theo dõi,
cần so sánh trực tiếp với bản sao để xem đúng phạm vi lần chỉnh.

- `python -B docs/ai/check_docs.py` đạt trên 30 file, 318 liên kết nội bộ.
- `python -B -m unittest discover -s docs/ai/tests -p "test_*.py"` đạt 21/21 test
  của trình kiểm tra tài liệu. Đối chiếu đủ 12 AC với 11 nhóm test, 12 unit và 40 ca.
- `git diff --check` và `git diff --cached --check` đạt. Kiểm thêm từng file với
  `git diff --no-index --check` trên bản sao vì các file chưa được theo dõi.
- Chưa viết hoặc chạy test ứng dụng, chưa thay API, cấu hình hay dữ liệu, chưa gọi LLM.
  Tương thích thực tế của hai SDK và chất lượng lọc trên dữ liệu ngoài bộ thử **chưa xác minh**.

**Hoàn tác lần chỉnh.** Đối chiếu từng file với bản sao trên, chỉ khôi phục các đoạn
của lần này. Giữ phần việc Bước 2 và mọi thay đổi phát sinh sau đó.

## Ghi nhận duyệt bản chỉnh

Chủ dự án xác nhận “Duyệt bản chỉnh” trong phiên, yêu cầu chỉ thay đoạn nhạy cảm bằng
nhãn như `[SĐT]`, `[ĐỊA CHỈ]`, giữ nguyên phần còn lại cho LLM tự hiểu ý định. Đã cập
nhật thiết kế, T09 và kỳ vọng VN21–VN22, giữ bộ đánh giá gồm 40 ca. T09 có thêm câu
nối tiếp và câu hỏi tự do, so khớp nguyên văn phần không nhạy cảm ở prompt và lịch sử.
Trạng thái bàn giao tài liệu là `DONE`, thiết kế đã được chủ dự án duyệt.

**Kiểm chứng lần ghi nhận duyệt.** `python -B docs/ai/check_docs.py` đạt trên 30 file,
319 liên kết nội bộ. Bộ kiểm thử trình kiểm tra tài liệu đạt 21/21. Hai lệnh
`git diff --check` và `git diff --cached --check` đạt. Đã rà thêm cả bốn file chưa
được Git theo dõi, không có khoảng trắng cuối dòng hoặc marker xung đột. Nội dung
đánh giá giữ đủ 40 ca, các thay đổi lần này chỉ nằm trong bốn file Markdown trên.

**Giới hạn.** Chưa viết code hoặc chạy test chatbot. Chất lượng hiểu nghĩa của model
thật và hiệu quả bộ lọc thực tế vẫn chưa xác minh. Quyết định này chỉ duyệt tài liệu.

**Bước tiếp theo.** Khi được giao viết code riêng, bắt đầu U01 trong
[kế hoạch triển khai](units.md).

## Construction U01

Người dùng đã giao triển khai riêng U01 theo `units.md` trong phiên hiện tại.
Mốc nguồn trước thay đổi là `5e72a2d`, Git sạch. Phạm vi gồm FastAPI, cấu hình bắt buộc,
health, client Eureka, route gateway bật tùy chọn, runner Python và kiểm thử ranh giới.
Không triển khai DB, migration, lịch sử, API ghi, bộ lọc nội dung, LLM hoặc unit U02.

**Hành vi trước và sau.** Trước chưa có service Python hoặc route chatbot. Sau có route
qua gateway khi `CHATBOT_ENABLED=true`, được runner đặt khi bật `-WithChatbot`.
Danh sách rỗng chỉ dành cho fixture bật bằng `CHATBOT_U01_FIXTURE_ENABLED=true`,
có header `X-Chatbot-Fixture: U01`. Mặc định API trả 503, tránh trình bày lịch sử giả.
Không có key model hoặc DB được kiểm ở U01 vì chưa dùng các phụ thuộc này.

**Lựa chọn triển khai.** Route dùng bean có điều kiện để giữ nguyên danh sách route
YAML và chat seller. Python mặc định chỉ bind loopback, port 8092. Eureka REST đăng ký
STARTING rồi UP, heartbeat 30 giây, đăng ký lại sau 404 và hạ readiness khi renew lỗi.
Runner truyền môi trường được lọc, không sinh file lệnh chứa secret. Dừng bằng file
tín hiệu riêng, kiểm PID, thời điểm tạo và đường dẫn trước khi dừng hoặc buộc dừng.

**Kết quả theo từng tiêu chí U01 ngày 29/12/2026.**

| Tiêu chí | Kết quả và bằng chứng | Giới hạn |
|---|---|---|
| T01 · Thiếu token phải dừng trước bind | PASS. Test launcher với token thiếu/rỗng/khoảng trắng, kiểm không gọi dependency hoặc bind. Chạy subprocess cả hai runner khi thiếu token, không chạy build hay hạ tầng. | Không dùng giá trị mặc định Java cho Python. |
| T01 · Cấu hình và cổng bận | PASS. Kiểm port ngoài khoảng, host sai, URL sai, fixture sai kiểu, UUID sai và bind khi đã có listener. | Không cần model, key LLM hoặc DB ở U01. |
| T01 · Bật/tắt riêng | PASS. Test gateway khi tắt không có route chatbot, khi bật đủ 10 route gồm 9 route cũ. Runner chỉ gọi nhánh Python khi `-WithChatbot`, đặt route tắt tường minh khi không có switch. | Chưa chạy toàn bộ stack 11/12 service với hai chế độ runner. |
| T01 · Health và Eureka | PASS. Test offline lỗi đăng ký, lỗi heartbeat, hết hạn readiness, re-register sau 404. Tích hợp thật xác nhận UP, heartbeat định kỳ và DELETE đúng instance khi dừng. | Health U01 chưa có DB/migration, thuộc unit sau. |
| T02 · Token và danh tính ở service | PASS. Sai/thiếu token, token nội bộ, header trùng, thiếu/rỗng identity đều 401. Qua gateway thật, token không có userId không tận dụng được header giả. | Cần giữ cổng Python trong mạng vận hành. |
| T02 · JWT và vai trò qua gateway | PASS. Thiếu, sai, hết hạn, refresh token → 401, sai vai trò → 403. Buyer hợp lệ, kể cả gửi header giả, → 200 với fixture. Java kiểm thay header, giữ Bearer và đúng identity. | Dùng JWT tổng hợp ký cho môi trường thử riêng, chưa dùng tài khoản buyer thật. |
| Danh sách U01 và phạm vi | PASS. Fixture của hai buyer trả `data.items=[]`, `nextCursor=null`, có header fixture. Mặc định 503, không có endpoint ghi. Query thừa, userId và cursor giả bị từ chối. | Không có hội thoại để kiểm owner đọc/xóa, nội dung thuộc U02. |
| Route chat seller | PASS. Test gateway gọi `/api/v1/buyer/chat/conversations` tới backend seller giả, trả 200. | Chưa chạy nghiệp vụ chat trên seller-service thật. |
| Runner và dừng tiến trình | PASS. Tích hợp PowerShell thật kiểm start, readiness, từ chối PID có thời điểm tạo không khớp, dừng thường và giữ Python khác còn chạy. Metadata có UUID instance, PID, start time, đường dẫn và stop file riêng. | Nhánh cưỡng bức sau 15 giây chưa gây lỗi để kiểm thực tế. |
| Log, dependency và diff | PASS. Không có secret, owner hoặc query riêng trong log service của fixture. `pip check` đạt, không có SDK LLM. Kiểm cú pháp 5 script PowerShell, khoảng trắng cả file mới và diff tracked. | Có hai cảnh báo deprecation từ dependency Python, không gây lỗi test. |

Các lệnh đã chạy từ thư mục phù hợp

```powershell
# backend-microservice/chatbot-service/
.\.venv\Scripts\python.exe -m pytest -q -m boundary --tb=short
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -u tests/integration_u01.py
# backend-microservice/, JAVA_HOME trỏ JDK 17
.\gradlew.bat :api-gateway:test :api-gateway:bootJar :discovery-server:bootJar --no-daemon --max-workers=1
.\gradlew.bat :api-gateway:test --no-daemon --offline --max-workers=1
```

Kết quả cuối gồm **38/38 test Python, 4/4 test Java**, `pip check` đạt, build hai JAR
thành công và bài tích hợp U01 trên Eureka/gateway/Python thật đạt, gồm runner.
Gradle cần tải dependency thiếu cache, lần kiểm Java cuối dùng đúng cache trong môi
trường được cấp quyền. Lỗi bộ chặn mạng với self-pipe của asyncio Windows và lỗi đọc
`LASTEXITCODE` khi chạy ẩn đã được sửa và kiểm lại. Test runner cần quyền đọc CIM,
đã chạy lại thành công sau khi cấp quyền. Các tiến trình thử đều đã được dừng.

Kiểm tài liệu trước bàn giao đạt, gồm 21/21 test của trình kiểm tra, liên kết nội bộ
và `git diff --check`. File cache `.gradle` do Gradle ghi đã được khôi phục riêng về
bản ban đầu, không đưa vào thay đổi. Tại thời điểm bàn giao chưa commit hoặc phát hành.

**File thay đổi.** Tạo `backend-microservice/chatbot-service/` với mã U01, dependency
khóa, mẫu môi trường, README, pytest và bài thử tích hợp. Thêm `chatbot-runner.ps1`,
`ChatbotRouteConfig.java` cùng hai lớp test gateway. Cập nhật `run-all.ps1`,
`start-backend.ps1`, `stop-all.ps1` và bốn tài liệu `work`, `units`, `testing`, `runbook`.

**Review P0/P1.** Đã đối chiếu ranh giới token, identity, whitelist môi trường, log,
route cũ, readiness, stop ownership và việc không có thay đổi tiền, đơn hoặc dữ liệu.
Không có phát hiện chặn trong phạm vi kiểm chứng U01. Chưa áp dụng tiêu chí U02.

**Tự thử và hoàn tác.** Xem [README U01](../../../../backend-microservice/chatbot-service/README.md)
cho cách chạy bài tích hợp tự động, bật `-WithChatbot`, gọi API qua gateway bằng access
token buyer và dừng riêng Python. Để tắt, dừng instance bằng helper, gỡ switch,
khởi động lại gateway với `CHATBOT_ENABLED=false` và xóa biến fixture khỏi môi trường.
Không có DB/schema cần quay lui. Nếu muốn hoàn tác code, review diff và chỉ khôi phục
những file U01 nêu trên, giữ bộ thiết kế đã duyệt.

**Ghi nhận duyệt.** Chủ dự án xác nhận đã tự thử U01 và đạt trong phiên này, duyệt
kết quả và yêu cầu commit riêng phần U01. Trạng thái U01 là `DONE`, đã duyệt. Giữ
nguyên các giới hạn kiểm chứng đã báo ở trên. Commit chỉ gồm mã, test và tài liệu U01,
không gồm secret, môi trường Python hoặc thay đổi ngoài phạm vi. Chưa có quyền phát hành.

**Bước tiếp theo.** Sau commit U01, triển khai riêng U02 theo yêu cầu tiếp theo của chủ
dự án, dùng DB riêng `ecommerce_chatbot` và quy tắc lọc dữ liệu đã duyệt. Chưa làm U03.

## Construction U02

U01 đã được commit riêng tại `5d9975d`, gồm đúng 26 file đã rà, không có secret hoặc
`.venv`, working tree sạch sau commit. Chủ dự án giao tiếp riêng U02 trong phiên này.
Phạm vi U02 gồm migration 001, DB `ecommerce_chatbot`, bộ lọc thay đoạn nhạy cảm bằng
nhãn, tạo/đọc/xóa hội thoại và tin theo owner, phân trang, mốc 30 ngày và chống ghi lại
sau xóa. Gỡ fixture U01. Chưa triển khai quota, job dọn, LLM hoặc U03.

Test offline dùng SQLite riêng qua cùng migration. Test tích hợp MySQL chỉ dùng
container thử mới, DB `ecommerce_chatbot` và dữ liệu tổng hợp. Không đọc, reset hoặc
ghi DB của service khác. Môi trường DB của người dùng được giữ nguyên.

### Kết quả U02 sau khi tiếp tục ngày 30/12/2026

Đã đọc lại hồ sơ, units, trạng thái Git, diff tracked và file mới. Tiếp tục trên commit
`5d9975d`, giữ các thay đổi U02 đã có. Ca Unicode trước đó lỗi tại HTTP client khi
serialize surrogate, chưa đến được service. Đã sửa test gửi JSON escape nguyên dạng
qua HTTP và kiểm service trả 422. Không thay đổi hành vi để né lỗi test.

**Hành vi triển khai.** U02 dùng SQLAlchemy, PyMySQL và Alembic 001. Chỉ cho phép DB
`ecommerce_chatbot`, account và mật khẩu lấy từ môi trường, không có mặc định. Migration
chạy tường minh trước startup, không tự tạo bảng trong request. Health và runner kiểm
đúng revision 001. Fixture U01 đã gỡ, bật biến fixture cũ bị từ chối khi khởi động.

API tạo, danh sách, đọc tin, gửi tin và xóa dùng owner từ gateway. Cursor có chữ ký,
ràng buộc loại danh sách, owner và hội thoại. Chỉ lưu văn bản đã lọc, digest trên câu
đã lọc, không lưu bản gốc hoặc bản đồ phục hồi PII. Bộ lọc chỉ thay đoạn nhạy cảm bằng
nhãn, giữ nguyên phần còn lại, kiểm lại trước khi lưu và khi ghép ngữ cảnh.

**Quyết định kỹ thuật trong U02.** Chưa có LLM, phản hồi chạy thật là thông báo dịch vụ
“Tin nhắn đã được lưu. Tính năng trả lời tự động chưa được bật.”, `outcome=unavailable`,
`remainingToday=null`. Responder giả chỉ inject trong test. Không có biến bật model giả.
Khóa hội thoại và version bảo vệ ghi/xóa, unique request key chống lưu trùng cùng lượt.
Chưa có bảng quota, lease job, kiểm giới hạn tin hoặc vòng tool của U03/U04.

| Tiêu chí U02 | Kết quả và bằng chứng ngày 30/12/2026 |
|---|---|
| Migration 001 và DB riêng | PASS. Cùng Alembic chạy trên SQLite test và MySQL thật trong container riêng. Chạy upgrade hai lần vẫn giữ dữ liệu. Đúng 4 bảng `alembic_version`, `conversation`, `turn`, `message`. Tên DB khác bị chặn trước kết nối. |
| Tạo và lưu lịch sử thật | PASS. Qua gateway/Eureka/Python/MySQL thật, tạo hội thoại 201, gửi tin 200, đọc được dữ liệu đã lọc. Không còn header hoặc đường xử lý fixture U01. |
| T02 · Owner và header | PASS. Buyer khác không đọc, gửi tin, xóa hoặc replay hội thoại của A. UserId thừa trong body bị từ chối. Cursor khác owner/hội thoại trả 404, sửa chữ ký trả 422. MySQL phân biệt hoa thường cho owner. |
| Phân trang | PASS. Hội thoại có cùng thời điểm vẫn không trùng/mất bản ghi trên các trang. Tin lấy trang gần nhất trước, thứ tự trong trang tăng theo seq. Giới hạn 1–50, trường thừa và query trùng bị từ chối. |
| T04 · Đúng mốc 30 ngày | PASS. Ngày 29 đọc được, đúng `last_activity + 30 × 24 giờ` bị chặn dù không có job. Đọc và replay không gia hạn. Tin buyer mới được chấp nhận gia hạn. Kiểm trên đồng hồ giả và MySQL thật. |
| Xóa và ghi đến muộn | PASS. Xóa cascade tin/lượt trên MySQL. Phản hồi đang chờ khi hội thoại bị xóa không thể ghi lại hoặc tái tạo. Đọc/xóa lại trả 404. |
| Giao dịch đồng thời | PASS. Hai writer qua connection riêng của MySQL, tối đa một lượt running và lượt kia 409. Connection khác xóa trước khi hoàn tất thì complete trả 404, không còn tin/lượt của hội thoại đó. |
| T09 · Lọc sót và lọc nhầm | PASS trên bộ hồi quy. Dò điện thoại tách nhóm, Unicode/zero-width, email, token, tên và địa chỉ có nhãn. Giữ nguyên giá, cỡ, mã đơn và câu không nhạy cảm. Chạy lọc hai lần không đổi nhãn. |
| T09 · Câu nối tiếp và câu hỏi tự do | PASS. Responder giả nhận nguyên phần còn lại và lịch sử đã lọc. Giữ “đôi đó”, phủ định, so sánh và 650.000 đ. Không ép câu tự do thành schema tìm hàng. |
| Không lộ nội dung qua lỗi/log | PASS. Dấu PII vắng trong DB, phản hồi, ngữ cảnh gửi responder và log service. Lỗi bộ lọc hoặc ranh giới mơ hồ trả 422 an toàn, không ghi tin đầu vào. JSON key trùng, Unicode lỗi và body sai không phản chiếu dữ liệu. |
| Ranh giới U01 và vận hành | PASS. Chạy lại token/JWT/vai trò/header giả qua gateway thật, heartbeat và hủy đăng ký. PowerShell start/stop với DB được lọc qua environment đạt, kiểm PID và không dừng Python khác. |
| Đúng phạm vi | PASS. Chỉ migration 001, không có `daily_usage`, `job_lease`, scheduler, LLM, tool hoặc thay đổi DB service khác. U01 giữ nguyên commit riêng, U02 chưa commit. |

**Lệnh và kết quả đã chạy.** Từ thư mục `backend-microservice/chatbot-service/`

```powershell
.\.venv\Scripts\python.exe -m pytest -q -m "boundary or history" --tb=short
.\.venv\Scripts\python.exe -m pip check
# JAVA_HOME trỏ JDK 17, Docker và quyền CIM sẵn sàng
.\.venv\Scripts\python.exe -B -u tests/integration_u02.py
```

Kết quả mới quan sát được gồm **74/74 test Python**, `pip check` đạt, MySQL integration
và luồng gateway/Eureka/Python thật đạt. Bài thử chỉ tạo container mang nhãn riêng và DB
`ecommerce_chatbot`, mật khẩu ngẫu nhiên qua environment, cổng loopback tạm. Đã kiểm
đúng nhãn trước khi dừng container. Các tiến trình thử đều đã dừng. Không dùng kết quả
test cũ để kết luận lần tiếp tục này.

Từ gốc repo, kiểm tài liệu đạt 30 file, 325 liên kết nội bộ trước khi thêm kết quả này,
21/21 test trình kiểm tra tài liệu. `git diff --check`, `git diff --cached --check`,
kiểm file untracked và cú pháp hai script PowerShell liên quan đều đạt. Diff hiện chỉ
gồm U02, không stage thêm file, không commit U02, không chứa `.venv` hoặc secret.

**Review P0/P1.** Đã rà owner, collation MySQL, khóa giao dịch, version, cursor, hạn
lịch sử, cascade, log và scope DB. Không phát hiện lỗi chặn còn tồn tại trong phần đã
kiểm. Bộ lọc có giới hạn với tên không nhãn, số viết bằng chữ và cách diễn đạt mới,
không cam kết loại hết mọi PII. Ngữ cảnh ghép vượt giới hạn an toàn của bộ lọc sẽ bị
từ chối, chưa triển khai quản lý ngữ cảnh và chi phí của các unit sau.

**Chưa kiểm hoặc ngoài phạm vi.** Chưa chạy migration trên MySQL hiện có của chủ dự án,
chưa thử với tài khoản buyer thật, toàn stack 11/12 service hoặc backup/restore thực tế.
Chưa chạy model thật để đánh giá hiểu nghĩa. Vẫn có hai cảnh báo deprecation từ dependency
Python. Job dọn dữ liệu, quota và thu hồi lượt running sau crash thuộc U03, chưa có ở U02.
Đúng hạn thì API từ chối nhưng dữ liệu vật lý chờ job của U03, trừ khi owner xóa trước hạn.

**File thay đổi và tự thử.** Mã, migration, lock, mẫu môi trường và test ở
`backend-microservice/chatbot-service/`. Runner chỉ thêm whitelist biến DB chatbot.
Đồng bộ `work.md`, `units.md`, `testing.md`, `runbook.md` với trạng thái U02.
[README U02](../../../../backend-microservice/chatbot-service/README.md) có bước chuẩn bị
DB/account riêng, chạy migration, gọi qua gateway và chạy bài test MySQL cô lập.

**Hoàn tác.** Dừng chatbot và tắt route nếu cần, giữ nguyên DB và dữ liệu. Không dùng
fixture U01 thay lịch sử thật. Không tự downgrade xóa bảng, reset DB hoặc xóa volume.
Khôi phục binary tương thích schema hoặc snapshot đã duyệt trong nhiệm vụ riêng.

**Ghi nhận duyệt U02 ngày 30/12/2026.** Chủ dự án xác nhận “Tôi đã thử U02 và đạt”,
đánh dấu đã duyệt, yêu cầu commit riêng U02 rồi triển khai chỉ U03. U02 là `DONE`,
đã duyệt kết quả. Quyền commit chỉ gồm U02, không gồm công cụ/seed đang sửa riêng.
Sau commit U02 mới bắt đầu U03; chưa có quyền U04 hoặc phát hành. U01 giữ mốc `5d9975d`.

## Construction U03

Ngày 30/12/2026. U02 được chủ dự án tự thử, duyệt và commit riêng tại `b330674`.
Snapshot stage độc lập và working tree cùng đạt 74 test trước commit. Stage đã tách
riêng các dòng đường dẫn tools; không commit engine/tooling/seed đang sửa ngoài U02.

Chủ dự án giao “rồi làm U03. Chỉ U03”, là quyền triển khai unit đã mô tả trong units.
Áp dụng skill chatbot-service và chatbot-evaluation. Phạm vi migration 002, quota,
chống lặp, lease, token ledger, cleanup và metric; không LLM/tool/UI/SSE/chi phí tiền.

Thiết kế thực hiện: 20 tin/buyer/ngày theo UTC+7 (Asia/Ho_Chi_Minh), có cấu hình nguyên
dương. Giữ suất và tin/turn trong cùng transaction, replay trước quota, lưu remainingToday
để trả lại nguyên kết quả. Giữ suất sau lỗi đã commit và sau xóa hội thoại. Dùng giờ DB
cho production, clock inject chỉ trong test. Migration backfill số tin U02 đã nhận.
Token ledger giữ chỗ/quyết toán một lần theo turn, usage thiếu giữ dự trù tới hết ngày;
chưa phát sinh usage hãng trong U03. Lease turn 60 giây, job 60 giây, lô 100, quét lịch
sử mỗi giờ; job kiểm holder/hạn trước và sau xóa, rollback lô khi mất lease/lỗi.

| AC U03 | Bằng chứng cần đạt |
|---|---|
| U03-01 | Migration rỗng/001 → 002/idempotent, giữ lịch sử, backfill usage, gate schema. |
| U03-02 | Tin 20 được nhận/21 trả 429 + Retry-After; hai worker tranh suất cuối chỉ một thắng; qua ngày/config đổi, replay/body khác/xóa không reset quota. |
| U03-03 | Lease hết/turn lỗi/crash không ghi trả lời muộn, không gọi lại provider; reserve/settle token không lặp, unknown giữ dự trù. |
| U03-04 | Hai worker giành job, mất lease, renew hội thoại trước xóa, rollback lô và chạy lại; không xóa lịch sử còn hạn, không reset usage hôm nay. |
| U03-05 | Scheduler startup/shutdown, metric không chứa nội dung/ID, lỗi DB fail closed; test offline và MySQL test riêng, không chạm stack/data local. |

Kiểm bắt buộc: pytest boundary/history/limits offline; migration và tranh chấp với
hai connection trên MySQL cô lập; checker tài liệu/diff; tự review P0/P1. Chưa chạy
LLM thật, không migrate/reset DB chủ dự án hoặc commit U03 nếu chưa được giao.

### Tiếp tục sau gián đoạn và kết quả U03

Đã đọc lại work/units, status, diff và log Git theo yêu cầu mới nhất. U02 đã commit tại
`b330674`; không còn U02 chờ commit. Index rỗng khi tiếp tục. Giữ nguyên tooling/seed
và các thay đổi ngoài unit đang có. Quyền lượt này chỉ tiếp tục U03, chạy test và cập
nhật hồ sơ; **không stage/commit**, không U04.

Phần đã có trước gián đoạn: migration 002, quota/chống lặp, lease, token ledger,
maintenance/metrics, 115 test offline và integration MySQL/lifecycle cơ bản. Không viết
lại các phần đó. Phần hoàn thiện: thêm ca HTTP quota 20/21 qua gateway, kiểm lại fence
sau lọc trước ghi phản hồi, scheduler/fail-closed, unknown usage khi xóa, lỗi acquisition
job có metric và cleanup quota qua nửa đêm trên MySQL. Cập nhật tài liệu và lệnh test.

| AC U03 | Kết quả quan sát |
|---|---|
| U03-01 | **PASS** SQLite và MySQL riêng: từ rỗng/001 lên 002, chạy lại không nhân dữ liệu. Tin cũ giữ nguyên, daily_usage backfill đúng ngày UTC+7, turn running có lease. Sai revision bị chặn trước Eureka/job. |
| U03-02 | **PASS** Hai engine MySQL tranh suất 20 trên hai hội thoại: một nhận, một 429, accepted=20. Cùng key tranh nhau chỉ một admission. Qua gateway thật tin 20 nhận, 21 trả 429/Retry-After, replay nguyên kết quả, xóa không reset quota. Offline kiểm đổi hạn mức, nửa đêm, owner và rollback trước commit. |
| U03-03 | **PASS** Thu hồi turn quá lease, chặn reply/renew muộn, kiểm lại sau lọc. Reservation/settlement qua hai connection không cộng hai lần; unknown giữ dự trù, xóa không hoàn quota/token. Chưa có provider để tự replay hoặc phát sinh chi phí. |
| U03-04 | **PASS** Hai connection MySQL giành job chỉ một holder; takeover chặn holder cũ. Kiểm gia hạn trước cleanup, mất lease sau DELETE rollback thật và lượt tiếp chạy lại. Usage ngày cũ chờ turn running; usage hôm nay giữ nguyên. Offline có ca lỗi SQL giữa lô và recheck hạn ngay trước xóa. |
| U03-05 | **PASS** Scheduler dừng poll và chờ batch; schema lỗi không start worker; lỗi đóng worker vẫn đóng Eureka. DB quota lỗi trả 503 và không ghi turn/tin. Metric tên hữu hạn, không có nhãn ID hay nội dung. Gateway/JWT/header/owner và runner PID/heartbeat/deregister hồi quy đạt. |

Lệnh tại `backend-microservice/chatbot-service/`:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m '(boundary or history or limits) and not integration and not live' --tb=short
.\.venv\Scripts\python.exe -B -m pip check
# Chọn JDK phù hợp bằng tools/local/java.ps1 cho subprocess, không đổi Java toàn máy.
.\.venv\Scripts\python.exe -B -u tests/integration_u03.py
.\.venv\Scripts\python.exe -B -u tests/integration_u03.py --mysql-only
```

**122 test offline đạt**, pip check đạt. Full integration gồm MySQL 8.4 riêng,
Eureka/gateway/Python cổng tạm và PowerShell runner đạt. Lượt MySQL-only bổ sung xác
minh cleanup usage qua ngày đạt. Mọi container test được kiểm nhãn trước khi dừng;
tiến trình thử đều đã dừng. Không migrate/reset/seed hoặc restart DB/stack của chủ dự án.
Hai warning deprecation dependency Python còn như trước, không có test lỗi.

Tại root: 29 test seed, 14 test tooling, 21 test checker tài liệu, checker link/UTF-8
và diff đều đạt. Test tooling kiểm cả parse PowerShell và dispatch; không gọi LLM.

### Phạm vi file và review U03

- Service: `config`, `database`, `tables`, `history`, `app`, metadata unit Eureka;
  thêm `limits.py`, `maintenance.py`, `metrics.py`, migration `002_limits.py`.
  Migration 001 và bộ lọc U02 giữ nguyên, không thêm entity/service DB khác.
- Test: thêm `test_limits.py`, `mysql_limits.py`, `integration_u03.py`; cập nhật
  schema/remainingToday trong hồi quy history, conftest hỗ trợ revision, bài gateway
  nhận cờ kiểm U03. Sửa helper teardown để vẫn đóng resource khi worker lỗi.
- Tích hợp local bắt buộc cho U03: `dev.ps1` chỉ thêm marker limits và đổi đích test
  MySQL sang U03; helper `tools/local/chatbot-runner.ps1` chỉ thêm whitelist ba biến
  U03 và nhãn unit; manifest chatbot và adapter prepare đổi revision yêu cầu sang 002.
  Các file tools vốn chưa tracked chứa nhiều thay đổi trước đó: không stage cả thư
  mục khi chỉ muốn commit U03. Những thay đổi dọn thư mục/engine/seed khác ngoài các
  dòng vừa nêu vẫn thuộc công việc trước, không thuộc U03.
- Tài liệu: README chatbot, work/units/testing/runbook; README demo chỉ cập nhật trạng
  thái và revision U03. Các hunk `tools/local` trong README/test_boundary/runner test
  đã tồn tại do chuyển thư mục, không phải thay đổi nghiệp vụ U03.

Review P0/P1: quota và tin nằm cùng transaction, khóa hội thoại rồi usage, so owner
trước quota/replay. Không hoàn suất sau lỗi đã commit/xóa. Lease có holder UUID, kiểm
giờ DB và rollback khi hết hạn; không ghi lại hội thoại đã xóa. SQL/log không chứa chat
hoặc credential; metrics không có cardinality theo buyer. Không có thay đổi tiền,
saga, checkout, API Java, FE, tool hoặc SDK/provider. Không phát hiện lỗi chặn còn lại
trong phạm vi kiểm chứng. U03 là `AWAITING_REVIEW` kết quả, chưa tự ghi đã được duyệt.

### Vận hành, giới hạn và bàn giao U03

API giữ payload cũ; `remainingToday` của turn mới đổi từ null sang số nguyên không âm,
replay giữ nguyên snapshot (turn U02 cũ có thể null). Thêm 429 và Retry-After như thiết
kế đã duyệt. `/metrics` chỉ trực tiếp ở Python, gateway không công khai route này.
Ba cấu hình mới nằm trong README/runbook, không sửa `.env` hiện có.

Chưa chạy migration 002 trên MySQL đang dùng của chủ dự án; chưa deploy/restart bản
U03 trên stack đó. Khi tự thử, dừng chatbot cũ, backup rồi migrate bằng account DDL
riêng trước start U03. Không chạy U02/U03 cùng DB trong giai đoạn chuyển. Không có
LLM, tool, UI, SSE, giới hạn theo tiền hay đánh giá model thật. Chưa có baseline tải
hoặc SLA. Token ledger được kiểm bằng fixture, không phải bằng usage hãng thật.

Backfill chỉ đếm turn U02 còn trong DB; không thể phục hồi số tin đã xóa trước U03.
Job dọn theo lô, có thể còn backlog khi vượt trần mỗi lượt. Counter metric theo process,
daily_usage mới là dữ liệu quota bền vững. Thời hạn backup cần quản lý ngoài job này.

Hoàn tác: dừng nhận tin/worker, giữ bảng quota/lease/lịch sử. Không downgrade xóa dữ
liệu hoặc quay về binary U02 vốn từ chối schema 002; dùng binary tương thích 002 và
đối soát backup nếu cần trong nhiệm vụ riêng. Không commit hay stage U03 theo yêu cầu
mới nhất. Bước tiếp: chủ dự án review/tự thử U03. Không triển khai U04.

**Quyền commit bổ sung.** Sau các lượt trên, chủ dự án yêu cầu “giờ commit hết đi”,
cho phép commit U03 cùng tooling/seed/script root đang có. Quyền này thay yêu cầu
không commit trước đó, không cấp quyền deploy hoặc triển khai U04. U02 vẫn tách riêng
tại `b330674`. Kiểm lại trước commit: 122 test offline và pip check đạt; giữ bằng chứng
integration MySQL/gateway đã ghi, không chạy lại stack hoặc migrate DB để commit.
Chưa có xác nhận người dùng tự thử/duyệt U03, nên giữ `AWAITING_REVIEW` kết quả.

**Duyệt U03 và giao U04.** Chủ dự án yêu cầu đánh dấu U03 đã duyệt trong work/units,
rồi làm chỉ U04 đúng units.md, dùng LLM giả, không gọi API thật, chưa commit và không
sang U05. U03 là `DONE`, đã duyệt kết quả; mã U03/tooling hiện ở `586d9f6`. Quyết định
mới thay trạng thái chờ duyệt ở các đoạn lịch sử trước, không cấp quyền phát hành.

## Construction U04

Mốc bắt đầu `586d9f6`, working tree và index sạch. Dùng skill chatbot-service và
chatbot-evaluation; đối chiếu ADR-02/03, T05/T06 Claude và T09. Quyền triển khai do
chủ dự án cấp trực tiếp trong yêu cầu U04. Không tự mở API model, tool sản phẩm,
OpenAI, FE, SSE hoặc migration mới. API lịch sử/quota U03 vẫn chạy như cũ; việc ghép
API gửi tin với model và tool nghiệp vụ thuộc U05.

Phương án: hợp đồng trung lập, core điều phối với tool registry rỗng mặc định; test
inject tool tổng hợp và LLM giả. Adapter Claude riêng khóa anthropic 2.25.0, tắt retry
SDK và parallel tool use, kiểm request JSON thực ở transport giả, gom stream xong
mới parse/dispatch. Giới hạn 5 vòng tool, 1 call/vòng và 6 request kể cả tổng hợp cuối;
lần tổng hợp cuối không khai báo tools/tool_choice. Bộ lọc U02 dùng trước/sau mỗi
đường dữ liệu, không đưa SDK type vào core hoặc lưu raw tool. U03 ledger được ghép
qua guard nội bộ trước I/O, chưa thêm đường HTTP gọi LLM. Không dùng key thật.

| AC U04 | Kết quả cần chứng minh |
|---|---|
| U04-01 | Interface chung, LLM giả; SDK Claude và dependency khóa; provider/model/key sai bị từ chối an toàn, không fallback. |
| U04-02 | JSON và stream qua SDK thật/transport giả có cờ tắt parallel đúng vị trí ở mọi lần gọi có tool; tổng hợp cuối không tool/tool_choice; retry SDK bằng 0. |
| U04-03 | Chờ kết thúc hợp lệ, tool_result đúng call ID; JSON/schema/ID hỏng, multi-call và stream dở không thực thi tool. Usage tích lũy không cộng trùng, thiếu usage không coi miễn phí. |
| U04-04 | Tối đa 5 vòng/1 call mỗi vòng/6 lần gửi, chặn vòng 6, call ID/tên+tham số lặp, tool lạ; kiểm deadline/hủy và lỗi provider. |
| U04-05 | Lọc câu/historic/tool/output, giữ ngữ cảnh câu nối tiếp; prompt injection không đổi registry/quyền; không lộ key/raw body trong log/lỗi. |
| U04-06 | Guard U03 kiểm owner/lease/quota, reserve/settle/unknown và không ghi trả lời khi xóa/hết lease; hồi quy U01–U03 đạt, không mở POST gọi model hoặc tool U05. |

### Kết quả U04 và ghi nhận duyệt

Chủ dự án xác nhận “Tôi duyệt U04”, yêu cầu đánh dấu và commit riêng U04 trước khi
giao U05. U04 là `DONE`, đã duyệt kết quả. Không suy từ quyền này ra quyền gọi API thật
hoặc phát hành. Các giới hạn kiểm chứng bên dưới vẫn giữ nguyên.

| AC U04 | Kết quả đã quan sát |
|---|---|
| U04-01 | **PASS** Interface trung lập, FakeModel inject trong process; anthropic 2.25.0 và bảy dependency bổ sung được pin. Provider/model/key sai bị chặn, OpenAI không triển khai, không fallback. Key chỉ bắt buộc khi tạo adapter; API U03 chưa bật model. |
| U04-02 | **PASS** SDK thật với httpx2.MockTransport: JSON/stream, mọi request có tool đặt tool_choice auto + disable_parallel_tool_use=true, lần cuối bỏ tools/tool_choice. Retry SDK=0, không redirect/proxy, origin cố định, header chỉ dùng key fixture. |
| U04-03 | **PASS** Stream bị cắt/sai JSON/ID/multi-call không dispatch; đợi message_stop, giữ thứ tự block và tool_result đúng ID. Usage cumulative lấy giá trị cuối, cache cộng một lần; missing usage giữ dự trù. |
| U04-04 | **PASS** 5 vòng, 1 call/vòng, 6 request; chặn vòng 6, call ID/signature lặp, tool lạ và schema mở. Kiểm deadline, hủy, timeout/network/429/5xx, lỗi key/model; không retry hoặc đổi hãng. |
| U04-05 | **PASS trong fixture** Lọc input/history/tool/output, giữ giá/cỡ/câu nối tiếp. Chặn chuỗi nhạy cảm chia qua các trường và lịch sử/tool/reply, trường PII và metadata quyền. Registry không đổi theo prompt, không thực thi URL/tool lạ. Log/lỗi/warning không chứa key/payload fixture. Không suy ra hiểu nghĩa hoặc grounding model thật từ fixture. |
| U04-06 | **PASS trên SQLite test** Guard U03 kiểm owner/lease, reserve/settle/unknown; xóa hoặc mất lease chặn kết quả muộn, lỗi/hủy giữ suất, không ghi reply dở. 122 test U01–U03 hồi quy đạt; API hiện có vẫn trả trạng thái dịch vụ, không gọi model. |

Lệnh thực tế tại chatbot-service:

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q --strict-markers -m 'not integration and not live' --tb=short
.\.venv\Scripts\python.exe -B -m pip check
```

Tại root cũng chạy `dev.ps1 test -Suite chatbot`: **223 passed**, gồm **101 U04** và
122 hồi quy. Test chặn HTTP thật ở cả httpx/httpx2 và kiểm attempt tại teardown để SDK
không nuốt lỗi mạng. Mọi request tới hãng đều bị MockTransport chặn trong process;
không có key thật hoặc API trả phí. Pip check đạt. 14 test tooling, 29 test seed,
21 test checker tài liệu, checker link/UTF-8 và diff đạt. Còn một warning deprecation
OpenTelemetry từ dependency; warning serializer có raw payload đã bị chặn trong adapter.

Đối chiếu tài liệu hãng và source SDK pin: [release 2.25.0](https://github.com/anthropics/anthropic-sdk-python/releases/tag/v2.25.0),
[parallel tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use),
[streaming](https://platform.claude.com/docs/en/build-with-claude/streaming),
[SDK retry](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python).
Dependency mới cài riêng trong .venv, không sửa Python toàn máy. Không dùng key hãng
thật để kiểm model. Backend .gitignore có pattern crash dump core.*, nên module llm
thêm ngoại lệ !core.py để không bỏ sót core nguồn khi commit.

Review P0/P1: SDK chỉ nằm trong adapter, không nhận identity/header/URL từ model.
Tools mặc định rỗng, schema đóng, kiểm multi-call độc lập ở core và adapter trước
side effect. Raw SDK/tool chỉ ở RAM; warning serializer được tắt trong adapter, không
tắt validator. Guard không làm sống lại hội thoại bị xóa/hết hạn. Chưa phát hiện lỗi
chặn trong phạm vi U04 đã kiểm. Dev test selector thêm adapters để không bỏ nhóm mới.

**Chưa kiểm:** Claude/key/model thật, chất lượng hiểu nghĩa/grounding, tokenizer
hãng, mạng thực/latency/load; không chạy MySQL/gateway mới cho U04 vì chưa đổi schema
hoặc ghép model vào API. Input budget dùng byte UTF-8 + overhead bảo thủ, không khẳng
định tương đương tokenizer. Stream ở đây là giao thức nội bộ SDK, không phải SSE U08.
Không thêm tool catalog/seller/order hoặc FE. Không chạy stack/reset/migration thật.

**Hoàn tác:** bỏ dùng core/adapter, giữ API U03/schema 002 và dữ liệu. U04 không có
migration hoặc endpoint mới; không cần rollback DB. Commit riêng code, lock, test,
tài liệu U04 và ghi nhận duyệt U03/U04 theo yêu cầu. Sau commit mới bắt đầu U05.
