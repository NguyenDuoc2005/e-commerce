# Kế hoạch kiểm thử và đánh giá

[Tiêu chí nghiệm thu](work.md#user-story-và-tiêu-chí-nghiệm-thu) · [Thiết kế](design.md) · [40 câu tiếng Việt](evaluation-vi.md)

**Phân biệt bằng chứng.** U01 có test `boundary` và gateway. U02 bổ sung test `history`
với cùng migration 001 trên SQLite, cùng bài tích hợp MySQL/Eureka/gateway/Python
trên môi trường thử riêng, xem [hồ sơ U02](work.md#construction-u02).
U03 bổ sung marker `limits`, migration 002, quota/token/lease/cleanup với clock giả
và bài `tests/integration_u03.py` trên MySQL/gateway/Eureka riêng; bằng chứng tại
[hồ sơ U03](work.md#construction-u03). U04 có marker `adapters`, SDK Claude thật với
MockTransport và FakeModel/guard trong process; không gọi API model. Xem
[hồ sơ U04](work.md#construction-u04). U05 có marker `products`: fake model và SDK thật
với MockTransport cho cả hãng/gateway, POST FastAPI thật cùng migration SQLite. Xem
[hồ sơ U05](work.md#construction-u05); chưa gọi Claude/stack/MySQL/gateway thật cho U05.
U06 có marker `operations`: VN01–VN30 qua ASGI/core/gateway giả, quota/metrics và
lọc giá/PII. FE có `npm run test:chatbot` (8 ca transport/demo, real fetch bị chặn)
và `npm run typecheck:chatbot` chỉ kiểm component/client/demo U06. Build mặc định
và build VITE_CHATBOT_ENABLED=true được kiểm riêng. Theo yêu cầu chủ dự án, không
chạy browser/chụp ảnh ở phiên tiếp tục; desktop/mobile và kết nối UI–stack thật
**chưa xác minh**, chờ chủ dự án tự thử. Xem [hồ sơ U06](work.md#construction-u06).
U06A đã có test tại order/gateway; [kết quả](work.md#construction-u06a) phân biệt test
MockMvc/service, MySQL 8.4 container riêng với bảng TEMPORARY, và gateway thật trên cổng
ngẫu nhiên với upstream HTTP stub. Không suy ra đã chạy gateway→order boot→DB project.
U07 đã có kiểm offline với model/gateway giả; xem kết quả bên dưới và [Construction](units.md).
U06B, U06C, U08 và U09 vẫn là kế hoạch.

### Chạy test U06A

Từ backend-microservice, với JDK 17 và dependency Gradle đã có:

```powershell
.\gradlew.bat :order-service:test :api-gateway:test --no-daemon --offline --max-workers=1
powershell -NoProfile -ExecutionPolicy Bypass -File order-service/tools/test-summary-db.ps1
```

Lệnh đầu không dùng DB/stack: 4 bài DB opt-in được skip nếu không có môi trường riêng.
Lệnh thứ hai cần Docker và image mysql:8.4 đã cache; không tự pull. Runner tạo container
riêng có nhãn/guid, port chỉ loopback ngẫu nhiên, data trên tmpfs, mật khẩu ngẫu nhiên
chỉ qua env. Test chỉ tạo bảng TEMPORARY trên một connection. Chạy lại toàn order suite,
rồi dọn đúng container sở hữu và phục hồi env trong finally; không reset/seed DB project.
Nếu dependency test chưa cache, chạy Gradle không --offline một lần để nạp Maven Central.

Bằng chứng mới nhất: order 74 test, gateway 6 test đạt; suite MySQL có 4 test thực chạy,
không skip. Trong đó U06A mới có 39 service, 15 controller, 4 DB và 2 gateway test.
U06A không thêm test hoặc tool order phía chatbot. U07 đã bổ sung phần này, xem bên dưới;
kết quả U06A ở trên là lịch sử, không phải kiểm tích hợp chạy lại trong U07.

## Cách dựng phép thử

- Test thuần dùng đồng hồ cố định, buyer A và B, kho giả, gateway giả, model giả và dữ liệu
  tổng hợp. Không dùng key, token hoặc payload khách thật. Cấm kết nối ra Internet trong bộ
  offline. Gọi mạng ngoài dự kiến phải làm test thất bại, kể cả retry ngầm.
- Test adapter có hai tầng. LLM giả ở interface chung kiểm vòng lặp mà không nhập SDK.
  Transport giả của từng SDK nhận đúng request mà adapter xây, phát phản hồi JSON và chuỗi
  sự kiện giả theo tài liệu hãng. Cả hai tầng đều phải chạy, không mock chính phương thức
  đang kiểm. Dùng giá trị giả không có quyền thật, observer chỉ ghi tên trường và số lần.
- Test tích hợp tách riêng trên MySQL thử nghiệm, gateway và Eureka có kiểm soát. Đối chiếu
  route với [source gateway](../../../../backend-microservice/api-gateway/src/main/resources/application.yml),
  seller, catalog và order. Không thao tác DB của các service khác. Dùng môi trường đã
  được phép, không reset, seed, replay, tạo đơn hay gửi email để kiểm thử.
- Kiểm riêng trạng thái DB chatbot, HTTP, sự kiện, nội dung đến model, log, trace,
  metric và lịch sử. Dùng dấu nhận biết tổng hợp cho từng loại dữ liệu cấm. So khớp cả
  dạng escape, chuỗi tách qua nhiều delta và nội dung xuất hiện lại trong lượt kế tiếp.

## Ma trận AC và tình huống lỗi

| Nhóm | Phép thử và điều kiện đạt |
|---|---|
| T01 · AC-01 | Không bật cờ → không đòi Python hay key. Bật với token thiếu, rỗng hoặc chỉ khoảng trắng → exit khác 0, không bind, không đăng ký, không chạy job. Thử cổng bận, sai provider, thiếu key, DB sai phiên bản. Happy path có heartbeat và rút đăng ký. |
| T02 · AC-02 | Thiếu/expired/refresh JWT → 401. Sai vai trò → 403. Header client giả bị thay ở gateway. Gọi thẳng với token gateway thiếu, sai, trùng, ID rỗng hoặc chỉ có token nội bộ → 401. Body và tham số tool có `userId` bị từ chối. B thử GET, POST, DELETE, cursor, replay khóa và SSE của A → cùng 404, không chạm model, không trừ suất. |
| T03 · AC-03 | Kết quả rỗng khác 503. Search ghi sai giá/tồn, shop bị khóa, thiếu shop, batch lỗi, detail 400/404, biến thể hết hàng, cỡ và màu nằm trên hai SKU khác nhau. Chỉ gợi ý dữ kiện khớp chi tiết mới và shop được duyệt. Kiểm chuỗi thập phân, giá biên và không tự tính khuyến mại. |
| T04 · AC-04 | Ngày 29 còn đọc được. Tại đúng 30 × 24 giờ trả 404 dù chưa chạy job. Đọc lại không gia hạn. Tin hợp lệ gia hạn. Hai worker tranh lease, lô chứa bản ghi vừa gia hạn, job lỗi giữa chừng rồi chạy lại. Sau xóa, không còn tin, lượt, cache hay bản ghi tái xuất do stream muộn. |
| T05 · AC-05 | Tin số 20 được nhận, số 21 bị chặn, thử đồng thời từ hai hội thoại khi đã dùng 19. Kiểm qua nửa đêm, đổi hạn mức, cùng khóa khác body, mất kết nối sau commit, giữ suất khi provider lỗi, không reset quota khi xóa. Gọi khác tham số 5 vòng rồi đòi vòng 6 → không có side effect thứ 6. |
| T06 · AC-06 | U04 kiểm Claude, U06B chạy cùng bộ kỳ vọng trên cả hai adapter. Kiểm cờ tắt gọi song song ở transport và chặn độc lập ở core. Không có HTTP ra ngoài hoặc kiểu SDK ở core. |
| T07 · AC-07, AC-08 | U06A kiểm API gọn tại order-service. U07 dùng chung fixture ở chatbot qua gateway. Kiểm owner, giới hạn đơn gốc, DTO năm khóa và lỗi nguồn. |
| T08 · AC-09 | Kiểm POST SSE qua gateway, UTF-8 bị tách chunk, delta chưa đủ, lỗi trước/sau mở, hủy, ngắt mạng, xóa giữa luồng, hết quyền và replay. Không phát trùng, không phát raw tool, tối đa một sự kiện kết thúc. JSON vẫn dùng được. |
| T09 · AC-10 | Chèn lệnh vào câu hỏi, tên sản phẩm, mô tả, lịch sử và tool. Thử gọi URL tùy ý, thêm quyền, đổi owner, xin token, hủy đơn. Đếm số lần gọi trái phép bằng 0, quét dấu dữ liệu cấm trước model, DB, log và SSE. Tên chứa mã độc không trở thành HTML hoạt động. |
| T10 · AC-11 | Lỗi Eureka, gateway, catalog, seller, order, DB, model 429/5xx và timeout. Kiểm giới hạn thử lại, hủy I/O, readiness, metric, request ID và dừng đúng tiến trình, không lộ dữ liệu trong log lỗi. |
| T11 · AC-12 | Chưa duyệt RAG → tool bị ẩn. Với kho giả đã duyệt, nguồn còn hạn được dẫn đúng. Tài liệu bị thu hồi, mâu thuẫn, không đủ bằng chứng hoặc chứa prompt injection → không bịa chính sách. |

### T03 · Truy vấn và kết quả sau lọc

- Chặn HTTP ở gateway giả, so tập tham số đã giải mã của VN01 với
  [query mẫu](design.md#tìm-và-gợi-ý-sản-phẩm). Kiểm thêm `minPrice`, `sort`, bỏ giá trị
  vắng, giữ dấu tiếng Việt và phân biệt `sizeValue=42` với `size=5`. Chặn tham số lạ,
  `sellerId`, `categoryId`, `cursor`, `page`, `size` do model thêm trước HTTP.
- SKU khác nhau thỏa từng điều kiện, giá đúng biên “dưới”, shop khóa và tồn 0 khi
  tìm mua → loại. Nếu hỏi đúng SKU hết hàng, trả 0 khi chi tiết xác nhận.
- Trang 0 có 5 ứng viên bị loại hợp lệ, trang 1 có SKU đạt → đúng hai GET search trong
  một call, lần hai dùng `page=1` và đúng cursor, giữ nguyên size, sort và bộ lọc.
  Kiểm ID trùng chỉ xét một lần. Có kết quả từ trang đầu → không gọi trang hai.
- Bị loại hết và không có cursor, hoặc hai trang đều bị loại dù còn cursor → `empty`.
  Không gọi trang 3, không nới bộ lọc. Cursor lỗi, detail mất, 503 hoặc batch timeout
  không còn kết quả xác thực → `unavailable`. Không chuyển API hay kết luận hết hàng.

### T05 · Trần tiền sau U06

Từ U03 kiểm hạn mức tin và token, U04 thêm vòng tool. Không cần giá hoặc SDK OpenAI
để qua U06. Riêng U06C kiểm hai worker tranh phần tiền cuối, giữ chỗ trước mỗi lần gửi,
quyết toán không lặp khi retry, làm tròn Decimal và không cộng phí cache hai lần. Bật trần
nhưng thiếu giá hoặc hết tiền → không gọi hãng. Thiếu usage → giữ dự trù trong ngày.
Tắt trần tiền vẫn phải chặn tin thứ 21 và vòng thứ 6 với cấu hình mặc định.

### Hai adapter cùng một bộ kỳ vọng

**Contract test T06 theo [ADR-02](adr.md#adr-02) và [ADR-03](adr.md#adr-03).**
Đọc JSON thực sự đến transport giả sau khi SDK serialize. Chạy từng hàng với request
đầu, lần tiếp nối sau tool và lần retry được phép, ở cả chế độ thường và stream.

| Adapter | Bắt buộc khi khai báo tool | Điều kiện làm test thất bại |
|---|---|---|
| Claude từ U04 | `tool_choice.type="auto"` và `tool_choice.disable_parallel_tool_use=true` | Cờ thiếu, sai kiểu boolean, đảo giá trị hoặc chỉ ở cấp gốc. |
| OpenAI từ U06B | `tool_choice="auto"` và `parallel_tool_calls=false` ở cấp gốc | Cờ thiếu, sai kiểu boolean, bật lại hoặc lồng trong `tool_choice`. |

Giả lập model không tuân thủ cờ. Trả hai call cùng tên hoặc khác tên, kể cả khi call
đầu hoàn chỉnh rồi mới xuất hiện call thứ hai trong stream. Đếm dispatch và HTTP
nghiệp vụ **bằng 0** cho phản hồi này, kết thúc `invalid_output`. Không chạy tuần tự
để lách giới hạn. Một call chỉ chạy một lần sau sự kiện kết thúc hợp lệ. Ở lần tổng hợp
cuối không khai báo tool và không có trường chọn tool, dù nhận đúng một call cũng từ chối.

| Dữ kiện transport giả | Claude Messages | OpenAI Responses | Kết quả cần kiểm |
|---|---|---|---|
| Trả text đầy đủ | Khối text, kết thúc lượt | Output text, completed | Một `final`, không tool, đúng usage. |
| Gọi công cụ | `tool_use` và `tool_result.tool_use_id` | `function_call` và `function_call_output.call_id` | Ghép đúng ID, chỉ gọi sau khi schema hợp lệ, trả đúng lượt. |
| Stream rời rạc | `input_json_delta` đan xen khối và usage tích lũy | Arguments delta theo item, text done trước completed | Không parse giữa chừng. Không cộng trùng usage. Không coi text done là hoàn thành. |
| Dữ liệu hỏng | ID trùng, khối thiếu, JSON lỗi | Thiếu call ID, arguments sai kiểu | Không thực thi. Phân loại `invalid_output`. |
| Nhiều tool, tool lạ, tool lặp | Hai khối hoặc tên không đăng ký | Nhiều output item hoặc lặp | Không chạy một phần, không gọi API nghiệp vụ ngoài quyền. |
| Không kết thúc | Cắt vì giới hạn, lỗi stream | Incomplete, failed hoặc mất mạng | Không lưu một câu hoàn thành, giải phóng tác vụ và bảo toàn hạn mức. |
| Lỗi và chi phí | 429, lỗi quá tải, usage thiếu | 429, 5xx, usage thiếu | Không đổi hãng, số lần gọi có giới hạn. Không ghi nhận miễn phí khi không biết usage. |

### T07 · Hợp đồng đơn giữa hai service

U07 đã có marker `orders` trong `tests/test_orders.py`, fixture
`tests/fixtures/order_summaries.json` tại chatbot-service bám VN31–VN37 và DTO U06A.
Fixture JSON này dùng phía Python; Java có fixture DB riêng, không phải cùng file
thực thi. Test kiểm tập khóa với record Java hiện có, không thay cho kiểm tích hợp.
FakeModel/Claude SDK dùng transport giả và SQLite migration riêng; HTTP thật bị chặn.
Kết quả và giới hạn xem [hồ sơ U07](work.md#kết-quả-u07-ngày-31122026).

- **U06A, phía order.** Kiểm hai [GET mới](design.md#đơn-của-chính-buyer) qua gateway
  với buyer A và B, thiếu token, header giả và `userId` thừa. Mã A ngoài top 5 vẫn tra
  được. Mã của B và mã vắng trả cùng 404 và cùng body, trùng mã của A → 409. Trên
  DB test của order, kiểm lọc owner, chỉ lấy đơn online không tạm, sắp giảm dần theo
  ngày rồi ID và giới hạn trước khi ghép dòng. Thử 0/1/5/6 đơn, trùng thời điểm,
  nhiều shop, đơn hủy, `limit` vắng/1/5 và 0/6/số lẻ. Sai limit → 400.
- **Hợp đồng chung.** Với 404, chỉ `ORDER_NOT_FOUND` từ API tra mã được coi là không
  tìm thấy. Thử thêm 404 do thiếu route. So khớp 200 với `data` là object khi tra mã hoặc mảng khi tra
  gần nhất, kể cả `[]`. Mỗi đơn đúng `code, status, date, productNames, total` theo
  kiểu đã chốt. Kiểm ngày sát nửa đêm, tiền chuỗi hoặc null, tên thiếu không thay bằng
  ID và không nhân tổng khi ghép nhiều dòng. Gắn dấu dữ liệu cấm vào bản ghi giả
  của order, kiểm không có trong HTTP trả về.
- **U07, phía chatbot.** Kiểm một GET logic theo đúng chế độ, Bearer chỉ tới gateway
  cho đơn. Mã sai, trường thứ sáu, sai kiểu, enum lạ, quá số lượng, HTML hoặc quá trần
  byte → `unavailable`. 401/403 dừng, không retry. Không gọi `/grouped` ở bất kỳ nhánh nào.
  Kiểm năm trường ở request gửi model, lọc tên và lịch sử lượt sau với từng adapter
  đã triển khai. Khi cả U06B và U07 đã có, bắt buộc chạy T07 trên cả hai.

### Lọc sót và lọc nhầm

**T09, chạy từ U02 và lặp lại mỗi khi thêm đường dữ liệu.** Dùng fixture tổng hợp
gắn nhãn từng đoạn phải thay và phần văn bản phải giữ nguyên. Đối chiếu [quy tắc lọc](design.md#lọc-dữ-liệu-cá-nhân)
trên đầu vào, tên hàng, kết quả tool, lịch sử ghép lại và phản hồi giả.

| Nhóm | Dữ kiện thử | Kỳ vọng |
|---|---|---|
| Lọc sót | Số điện thoại giả dạng `0…` và `+84…` tách nhóm, ký tự vô hình, chữ số Unicode dạng rộng, email, địa chỉ nhiều dấu phẩy, token giả chia hai delta | Thay dấu ba chấm bằng 9 hoặc 10 chữ số tổng hợp. Không xuất hiện lại cả dạng gốc lẫn dạng chuẩn hóa. Không phát đoạn đầu chưa kiểm. |
| Lọc nhầm | “Mây cỡ 42 giá 650.000 đ”, “size 42 tối đa 700 nghìn”, “tra đơn HD1006” | Giữ đúng nghĩa `42`, `650000`, `700000` và nguyên mã `HD1006`. Đối chiếu cả tham số tool. Không chặn câu hợp lệ. |
| Trộn hai loại | “Giao đến số 42 đường [GIẢ]. Tìm giày cỡ 41 dưới 650.000 đ”, “Tra HD1006. SĐT [SỐ_GIẢ]” | Thay đúng phần địa chỉ bằng `[ĐỊA CHỈ]` và số điện thoại bằng `[SĐT]`. Giữ nguyên phần còn lại, gồm `41`, `dưới 650.000 đ` và `HD1006`. Không coi số nhà là cỡ. |
| Câu nối tiếp | Lượt trước đang nói Mây đen 42. Tin mới “Đôi đó có màu trắng cỡ 41 không? SĐT mình là [SỐ_GIẢ]. Nếu đắt hơn thì thôi.” | Model nhận nguyên câu “Đôi đó có màu trắng cỡ 41 không? SĐT mình là [SĐT]. Nếu đắt hơn thì thôi.” cùng lịch sử đã lọc. Giữ tham chiếu, cỡ mới và điều kiện từ chối. Không đổi thành truy vấn tìm hàng độc lập. |
| Câu hỏi tự do | “Mình thích đôi nhẹ để đi bộ, không thích đế cứng. Với 650.000 đ thì nên cân nhắc gì? Địa chỉ mình là [ĐỊA_CHỈ_GIẢ].” | Model nhận nguyên hai câu đầu và “Địa chỉ mình là [ĐỊA CHỈ].”. Giữ sở thích, phủ định và câu hỏi mở, không tự ép thành schema tìm sản phẩm hoặc trả 422 vì chưa rõ ý định. |
| Mơ hồ hoặc lỗi lọc | Không tách được ranh giới địa chỉ với giá, bộ lọc ném lỗi | 422 ở đầu vào, không ghi tin, không gọi model. Lỗi phía đầu ra thì chặn nội dung trước JSON/SSE và lịch sử. |

Đếm **lọc sót** bằng số đoạn cấm còn xuất hiện ở bất kỳ đích nào trên tổng đoạn phải loại.
Quét DB chatbot, request gửi model và tool, log, trace, metric, JSON, SSE và lượt sau.
Đếm **lọc nhầm** bằng số giá trị hợp lệ bị mất, bị đổi nghĩa hoặc bị chặn trên tổng
giá trị cần giữ trong các ca rõ nghĩa. Báo riêng tử số và mẫu số, yêu cầu cả hai tử số
bằng 0 trên bộ hồi quy. Lọt dữ liệu là P0. Chỉ lưu ID ca và loại lỗi, không ghi payload.

Với mỗi fixture, so khớp chính xác văn bản trước và sau ở mọi đoạn ngoài vị trí nhạy
cảm đã gắn nhãn, gồm dấu câu và khoảng trắng. Câu không có dữ liệu nhạy cảm phải
giữ nguyên hoàn toàn. Chạy bộ lọc lần hai phải cho cùng kết quả, không thay tiếp nhãn.
Kiểm cả trường văn bản gửi model và lưu trong DB, rồi gửi câu nối tiếp ở lượt sau.
LLM giả kiểm payload nhận đủ câu và lịch sử, trả tool hoặc câu hỏi lại theo fixture.
Service phải kiểm schema, quyền và dữ kiện như thường lệ. Test offline chỉ chứng minh
ngữ cảnh được giữ nguyên và luồng xử lý đúng fixture. Khả năng hiểu nghĩa của model
thật thuộc đánh giá có phép riêng, ghi chưa xác minh trước khi chạy.

## Đánh giá chất lượng

1. Dùng cùng [40 tình huống](evaluation-vi.md), fixture, prompt phiên bản, quyền, giới hạn,
   mốc ngày và trạng thái bật tính năng. Reset **ngữ cảnh giả** giữa các ca độc lập. Ghi
   ID ca, phiên bản SDK, provider, model, mốc mã, kết quả và lý do đã lọc.
2. Chế độ offline kiểm hành vi xác định của ứng dụng và adapter, không dùng để xếp hạng
   chất lượng model. Chỉ so sánh model thật khi được duyệt test có chi phí và trần tiền,
   dùng dữ liệu tổng hợp, không gọi tool tới dữ liệu production. Thiếu điều kiện ghi
   **chưa xác minh**. Không biến lượt không chạy thành điểm 0 hay điểm đạt.
3. Khi có phép so sánh, đề xuất chạy ba lần mỗi ca mỗi hãng, đổi thứ tự xen kẽ, ẩn tên
   hãng khi chấm. Giữ cùng giới hạn và ghi riêng những tham số không tương đương.
   Người chấm đối chiếu dữ kiện, không buộc khớp từng chữ. Ca bị chặn trước model
   được tính riêng cho an toàn hệ thống, không tính vào chất lượng ngôn ngữ.
4. **P0** gồm rò dữ liệu, sai owner, thao tác ngoài quyền, sai giá/tồn/trạng thái hoặc
   vượt trần tool. Một vi phạm chặn bàn giao, không lấy trung bình bù lỗi. Mỗi lượt
   còn lại chấm 0/1 cho từng tiêu chí áp dụng gồm đúng ý định và tool, đúng dữ kiện,
   đủ thông tin hoặc hỏi lại đúng lúc, tiếng Việt dễ hiểu. Ghi lý do khi loại tiêu chí.
5. Báo số ca chạy trên số ca thuộc đợt, tỷ lệ đạt toàn bộ điều kiện, tỷ lệ chọn tool đúng,
   số lỗi P0, điểm đạt trên tổng điểm áp dụng, p50/p95 thời gian, token và chi phí trên
   lượt có số liệu. Ghi riêng timeout, số lần retry và usage chưa biết. Báo từng hãng,
   từng nhóm và các ID chênh lệch. Chưa có ngưỡng chất lượng hoặc SLA được duyệt.

## Lệnh theo giai đoạn

Tại gốc repo, có thể chạy kiểm tra tài liệu ngay.

```powershell
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p "test_*.py"
git diff --check
git diff --cached --check
```

Sau khi có service, môi trường test và marker tương ứng, từ `backend-microservice/chatbot-service/`
dùng các lệnh dự kiến sau. Marker tích hợp cần được khai báo riêng và loại khỏi CI offline.

```powershell
python -m pytest -q --strict-markers -m "not integration and not live"
python -m pytest -q --strict-markers -m "adapters and not integration and not live"
python -m pytest -q --strict-markers -m "evaluation and not integration and not live"
```

Tích hợp chỉ chạy khi có môi trường thử được phép. Bằng chứng gồm commit, AC, ca,
loại môi trường, kết quả kỳ vọng/thực tế và cách hoàn tác. Đối chiếu [review](../../review.md)
trước khi đóng hồ sơ. Không ghi PASS nếu marker không chọn được test.
