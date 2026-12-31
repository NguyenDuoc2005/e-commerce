# Thiết kế chatbot cho buyer

[Hồ sơ và AC](work.md) · [ADR](adr.md) · [Test](testing.md) · [Runbook](runbook.md)

Catalog và seller dùng API hiện có. Hai GET tóm tắt đơn U06A đã được duyệt và commit
`0758427`; U07 đã có hai tool đơn mặc định tắt, đã được duyệt kết quả offline và giao commit riêng. Phần unit chưa
triển khai vẫn là hợp đồng dự kiến; xem trạng thái hiện tại trong hồ sơ/units.
Thông số kỹ thuật ngoài [quyết định đã duyệt](work.md#quyết-định-đã-duyệt) là đề xuất có thể hiệu chỉnh.

## Luồng tin nhắn

```mermaid
sequenceDiagram
    actor B as Buyer
    participant G as Gateway
    participant C as FastAPI
    participant D as ecommerce_chatbot
    participant L as Adapter LLM
    participant S as Catalog, Seller, Order
    B->>G: Gửi tin kèm access token và khóa chống lặp
    G->>G: Xác thực ACCESS, USERS và thay header
    G->>C: X-Gateway-Token, X-User-Id, Authorization
    C->>C: Kiểm tra ranh giới tin cậy và lọc đầu vào
    C->>D: Kiểm tra owner, hạn, khóa và giữ suất
    D-->>C: Lịch sử đã lọc và phiên bản hội thoại
    loop Tối đa 5 vòng có tool
        C->>L: Ngữ cảnh tối thiểu và schema được phép
        L-->>C: Kết thúc phản hồi, kiểm số call trước khi thực thi
        break Có từ hai call trở lên
            C-->>G: Dừng an toàn, không thực thi call nào
            G-->>B: Phản hồi đã lọc
        end
        opt Tool hợp lệ và còn ngân sách
            C->>G: GET cố định, chỉ chuyển Bearer khi đọc đơn
            G->>S: Định tuyến và xác thực theo API đích
            S-->>G: Dữ liệu nghiệp vụ
            G-->>C: Phản hồi HTTP
            C->>C: Kiểm chứng và chiếu sang trường cho phép
        end
    end
    C->>C: Kiểm chứng câu trả lời theo dữ kiện của lượt
    C->>D: Ghi khi owner, hạn, phiên bản và trạng thái còn hợp lệ
    C-->>G: JSON hoặc các sự kiện SSE đã kiểm tra
    G-->>B: Kết quả và request ID
```

Mỗi lượt có thể kết thúc ngay mà không gọi tool. Kết quả đã lọc của vòng trước đi vào
lần gọi model tiếp theo. Quy tắc kết thúc và xử lý nhiều tool nằm ở [ADR-03](adr.md#adr-03).
Không giữ transaction MySQL trong lúc chờ HTTP. Chat buyer–seller và bảng chat của seller giữ nguyên.

## Hợp đồng với Vue

Prefix `/api/v1/buyer/chatbot` giữ nguyên khi đi qua gateway. Mọi API dưới đây đòi Bearer
`ACCESS` với vai trò `USERS` ở gateway và kiểm tra tiếp tại service. JSON dùng UTF-8,
thời điểm trả về dùng ISO 8601 UTC. ID hội thoại và tin nhắn là UUID do server phát sinh.
Trả `X-Request-Id` và `Cache-Control: no-store`. Không trả header tin cậy ra client.

| Method và đường dẫn tương đối | Đầu vào | Phản hồi |
|---|---|---|
| `GET /quota` · U06 | Không query/body; buyer hiện tại từ gateway. | 200, `data` có `remainingToday`, `limit`, `retryAfterSeconds`. Chỉ đọc, không tạo quota row, trừ suất hoặc gia hạn lịch sử. |
| `POST /conversations` | Object rỗng. Từ chối trường thừa. | 201, `data` có `id`, `createdAt`, `lastActivityAt`, `expiresAt`. |
| `GET /conversations` | `limit` mặc định 20, từ 1 đến 50, `cursor` tùy chọn. | 200, `data.items` gồm metadata của chủ sở hữu, mới nhất trước và `data.nextCursor` có thể null. |
| `GET /conversations/{id}/messages` | Cùng giới hạn và cursor ràng buộc với owner và hội thoại. | 200, `data.items` theo trang lịch sử, mỗi tin có `id, role, text, createdAt`. Chỉ trả vai trò `user` hoặc `assistant`, sắp tăng theo thứ tự trong trang. |
| `POST /conversations/{id}/messages` | `Idempotency-Key` là UUID mới mỗi lượt. Body chỉ có `text` dạng chuỗi 1–2000 ký tự sau khi trim. | 200, `data` có `turnId, message, outcome, remainingToday`. Theo triển khai U05/U06, `message` là tin assistant, `outcome` thuộc `final, empty, unavailable`; hỏi lại/từ chối an toàn là text với `final`. |
| `DELETE /conversations/{id}` | Không body, chỉ chủ sở hữu. | 204 sau khi cam kết xóa. Lần gọi tiếp theo hoặc khác chủ trả 404. |
| Cùng POST tin nhắn, đợt 2 | Thêm `Accept: text/event-stream`. Cùng schema, khóa và hạn mức. | 200 SSE. Trước đợt 2 trả 406, không trừ suất. |

Danh sách hội thoại phân trang theo cặp `last_activity_at, id`. Tin nhắn dùng `seq`, lấy trang
gần nhất trước. Cursor mờ do server kiểm tra, không thể thay cho điều kiện owner. Không có
API nhận tùy ý provider, system prompt, role, số vòng, tên tool, URL hoặc định danh buyer.

**Ví dụ đầu vào** cho một hội thoại đã thuộc người gọi

```json
{"text":"Tìm giày đen cỡ 42 dưới 700 nghìn."}
```

**Ví dụ đầu ra** khi nguồn tìm kiếm tạm lỗi, với dữ liệu giả

```json
{
  "data": {
    "turnId": "7f561a5e-dba8-40bc-a558-4f08f665cf61",
    "message": {
      "id": "ad8e79b9-a422-4945-a09f-96ae99eb5ba1",
      "role": "assistant",
      "text": "Mình chưa tra được giá và tồn kho. Bạn thử lại sau nhé.",
      "createdAt": "2026-12-29T08:00:00Z"
    },
    "outcome": "unavailable",
    "remainingToday": 19
  }
}
```

Khi chưa thể tạo một câu trả lời an toàn, trả lỗi có `error.code`, `error.message` ngắn
và `requestId`. Gateway có thể từ chối với body rỗng. FE phải xử lý theo HTTP trước.

| HTTP | Nguyên nhân và hành vi |
|---|---|
| 400, 422 | Cursor, khóa, kiểu dữ liệu, nội dung trống hoặc trường thừa. Không phản chiếu giá trị đầu vào, kể cả trong lỗi validation của FastAPI. |
| 401, 403 | Token thiếu, sai, hết hạn hoặc thiếu danh tính → 401. Gateway xác thực được nhưng thiếu vai trò → 403. Không thử lại quyền bằng token dịch vụ. |
| 404 | Hội thoại không tồn tại, đã xóa, hết hạn hoặc khác chủ. Dùng cùng thân lỗi. |
| 409 | Lượt đang chạy, khóa cũ với nội dung khác hoặc lượt cũ đã bị hủy. Không khởi tạo thêm lượt. |
| 429 | Hết suất ngày hay vượt tốc độ. Kèm `Retry-After`. Không tính thêm lần bị chặn. |
| 502, 503, 504 | Hợp đồng upstream không hợp lệ, phụ thuộc chưa sẵn sàng hoặc hết thời gian khi không thể tạo phản hồi. Không trả stack trace hoặc body thô. |

### SSE đợt 2

Dùng POST qua `fetch` với Bearer và đọc stream. [EventSource chuẩn](https://developer.mozilla.org/en-US/docs/Web/API/EventSource/EventSource)
không có tùy chọn header tùy ý. Không gắn JWT vào URL. Tôn trọng cơ chế phiên của
[client hiện tại](../../../../FE/src/services/request.ts), tránh gửi lại POST vô điều kiện.
Kiểm quyền và giữ suất trước khi gửi header. Gateway phải chuyển từng sự kiện không đệm,
không cache hoặc ghi nội dung. Kiểm tra thực tế qua gateway ở T08.

| Sự kiện | Dữ liệu được phép |
|---|---|
| `start` | `turnId, requestId`. |
| `progress` | Tên bước cố định như `searching`, `checking`. Không lộ tham số hay kết quả thô. |
| `delta` | `seq, text` theo thứ tự, chỉ gửi đoạn đã qua bộ kiểm tra. |
| `done` | `messageId, outcome, remainingToday` sau khi lưu thành công. |
| `error` | `code, requestId` an toàn nếu đã mở stream. Không gửi `done` sau lỗi. |

Đề xuất gửi tiến độ ngay và chia văn bản đã kiểm chứng thành đoạn. Không phát thẳng delta
của hãng trước khi xác nhận dữ kiện, quyền và dữ liệu cá nhân. Ngắt trước commit → hủy
tác vụ, đánh dấu lượt bị hủy, không lưu trả lời dở. Nếu mất kết nối sau commit, dùng GET
lịch sử hoặc gửi lại cùng khóa để nhận kết quả đã lưu, không gọi lại model. Giữa các đoạn
kiểm tra tín hiệu xóa và hạn truy cập, ngừng gửi ngay khi mất quyền.

## Mô hình tin cậy

1. Thêm route tường minh tới `lb://chatbot-service`, giữ discovery locator tắt. Gateway
   xử lý preflight. [Filter gateway](../../../../backend-microservice/api-gateway/src/main/java/com/ecommerce/gateway/security/AdminAuthorizationFilter.java)
   thay header định danh. Đợt triển khai cần kiểm hợp đồng giữ `Authorization` qua gateway.
2. **Thiếu, rỗng hoặc chỉ có khoảng trắng ở `SECURITY_GATEWAY_TOKEN` thì thoát khác 0**
   trước khi bind cổng, chạy job hoặc đăng ký Eureka. Không có giá trị dự phòng, không
   lấy mặc định từ YAML Java. Khi chạy, đối chiếu `X-Gateway-Token` theo cách so sánh
   thời gian hằng như [TrustedRequestFilter](../../../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/security/TrustedRequestFilter.java).
   Yêu cầu duy nhất một giá trị hợp lệ cho từng header tin cậy và `X-User-Id` không rỗng.
   Không coi `X-Internal-Service-Token`, cookie, prompt hoặc ID từ body là quyền truy cập.
3. Chỉ expose gateway cho buyer. Hạn chế cổng service, health và metrics ở mạng vận hành.
   Bí mật gateway bị lộ sẽ làm mất ranh giới tin cậy. Xem [xử lý sự cố](runbook.md).
4. Trước mọi lần tìm, phân trang, ghi, stream, phát lại kết quả và xóa, truy vấn DB theo
   `owner_id` từ gateway cùng `conversation_id` và mốc hết hạn. Không dùng bộ nhớ chung
   giữa buyer. Khi gọi order, chỉ chuyển Bearer của request hiện tại đến gateway cố định.
   Tạo mới header cho từng đích, tắt redirect, không gửi Bearer buyer đến catalog hoặc hãng.
5. Tách chỉ dẫn hệ thống khỏi nội dung không tin cậy. Trước khi ghi hoặc đưa vào prompt,
   loại token, địa chỉ, điện thoại, email, thông tin thanh toán và định danh riêng tư khỏi
   cả tin mới, lịch sử và đầu ra. Dùng trường cho phép, chuẩn hóa Unicode và giới hạn độ dài.
   Nội dung không thể tách an toàn → trả mẫu yêu cầu diễn đạt lại ngay tại service.
   Không dựa vào một biểu thức chính quy hay lời hứa của model để bảo vệ dữ liệu.
6. Tên sản phẩm, mô tả, lịch sử và dữ liệu truy xuất có thể chèn chỉ dẫn. Bỏ HTML, mô tả
   không cần thiết, tên nghi chứa chỉ dẫn và liên kết tùy ý. Không tự tải URL. FE hiển thị
   text đã escape. Công cụ chỉ mở theo ý định hiện tại và đợt triển khai. Kiểm tra lại mọi
   tham số tại server. Chỉ trình bày giá, tồn và trạng thái được nguồn xác minh trong lượt này.

### Lọc dữ liệu cá nhân

**Đã duyệt cho U02.** Dùng chung bộ lọc có phiên bản ở các điểm nhận và phát dữ liệu.
Đầu vào thô chỉ ở bộ nhớ trong lúc xử lý. Tắt ghi body, query, mã đơn trong đường dẫn,
header và giá trị lỗi validation ở gateway, HTTP client, SDK, log và trace. Dùng tên route
mẫu, request ID, mã lỗi và số lượng tổng hợp để chẩn đoán.

1. Tạo bản so khớp Unicode NFKC, bỏ ký tự vô hình, chuẩn hóa khoảng trắng và chữ số,
   đối chiếu thêm bản không dấu cho nhãn tiếng Việt. Giữ vị trí tương ứng trên bản gốc
   trong lượt. Chỉ nối các nhóm số phân cách bởi khoảng trắng, dấu chấm, gạch hoặc
   ngoặc khi dò điện thoại, không nối tùy ý các số trong cả câu.
2. Tìm đoạn nhạy cảm trên cả hai bản. Đề xuất đánh dấu cụm `+84` hoặc `0` kèm 9–10
   chữ số sau khi bỏ dấu phân cách. Nếu có nhãn liên hệ thì loại cả cụm dù không khớp
   mẫu số. Dò email, chuỗi Bearer, JWT, khóa API và dãy số tài khoản/thẻ. Với nhãn như
   “tên người nhận”, “giao đến”, “địa chỉ”, “số … đường”, “phường” hoặc “SĐT”, lấy cả
   cụm đến ranh giới mệnh đề rõ ràng, gồm cả phần sau dấu phẩy thuộc địa chỉ. Gộp
   đoạn chồng lấn, thay đoạn nhạy cảm trên bản gốc bằng nhãn theo loại như `[SĐT]`,
   `[ĐỊA CHỈ]`, `[EMAIL]`, `[TOKEN]` hoặc `[THÔNG TIN CÁ NHÂN]` khi chồng nhiều loại.
   Không lưu bảng thay thế có thể khôi phục dữ liệu.
3. Giữ nguyên toàn bộ phần ngoài các đoạn đã thay, gồm từ ngữ, thứ tự, dấu câu,
   khoảng trắng, giá, cỡ, mã đơn, phủ định, so sánh và cách tham chiếu câu trước.
   Bản chuẩn hóa ở bước 1 chỉ phục vụ phát hiện và ánh xạ vị trí. Không dùng bản đó
   thay câu gốc, không tóm tắt hoặc dựng lại câu từ ý định hay trường đã trích xuất.
   `650.000 đ`, `cỡ 42` và `HD1006` phải giữ nguyên trong câu khi không thuộc đoạn
   nhạy cảm. Nếu trùng đoạn nghi nhạy cảm, ưu tiên che đoạn đó. Không coi số nhà là cỡ.
4. Đưa câu đã thay nhãn và lịch sử đã lọc tới LLM để model hiểu ý định, kể cả câu hỏi
   tự do và câu nối tiếp. Service tiếp tục xác thực quyền, schema và tham số tool,
   ví dụ giá Decimal, cỡ và mã buyer thực sự đã nêu. Việc kiểm tham số không viết lại
   câu lưu lịch sử hoặc câu gửi model. Kiểm lại trước khi tính digest, ghi lịch sử,
   tạo tham số tool và mỗi lần gửi model, kể cả lịch sử cũ, tên sản phẩm và kết quả
   tool. Ghép đủ đầu ra rồi lọc và kiểm dữ kiện trước khi lưu, trả JSON hoặc chia SSE.
   Không phát từng delta thô. Tên chứa chỉ dẫn độc hại vẫn bị loại theo quy tắc tool.
5. Nếu không xác định được ranh giới đoạn nhạy cảm hoặc bộ lọc lỗi, trả 422 với mẫu đề nghị nhập lại không kèm
   dữ liệu riêng, không lưu tin hay gọi model. Nếu phát hiện ở đầu ra, chặn nội dung đó,
   dùng mẫu an toàn. Không nhờ model khôi phục dữ liệu đã loại.

**Giới hạn.** Quy tắc có thể bỏ sót tên riêng không nhãn, tiếng lóng, số viết bằng chữ
hoặc dữ liệu chia qua nhiều tin. Dấu phân cách cũng có thể làm giá giống số điện thoại.
Quét lại cả ngữ cảnh ghép. Hỏi lại nếu không xác định được đoạn cần che. Câu nối tiếp,
câu hỏi tự do hoặc chưa rõ ý định vẫn được gửi model sau lọc khi ranh giới dữ liệu
nhạy cảm đã rõ. Kiểm không mất nghĩa trên [bộ thử T09](testing.md#lọc-sót-và-lọc-nhầm), theo dõi
riêng hai loại lỗi trên [bộ thử T09](testing.md#lọc-sót-và-lọc-nhầm). Kết quả trên dữ liệu
giả không bảo đảm lọc hết mọi cách diễn đạt ngoài thực tế.

## Contract tool

Các tên bên dưới là đề xuất. Chỉ cho phép object đúng schema, khóa ngoài danh sách bị từ chối.
Định danh phiên, request ID, thời hạn và quyền truy cập nằm trong service. Tool không nhận
`userId`, header, SQL, URL, token, cursor tùy ý hoặc lệnh ghi. Mỗi kết quả nội bộ có
`outcome` thuộc `ok, empty, unavailable, invalid, denied` và dữ liệu đã giảm thiểu.
Lỗi quyền dừng xử lý. Không đưa lỗi thô hay metadata vận hành vào model.

### Tìm và gợi ý sản phẩm

Tool chỉ nhận sáu trường tùy chọn trong bốn dòng đầu của bảng dưới. Cần ít nhất một
từ khóa hoặc điều kiện lọc, chỉ có `sort` thì hỏi lại. Sau khi lọc và kiểm kiểu,
gọi [GET /api/v1/permitall/products/search](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/controller/PublicCatalogController.java)
qua gateway. Đối chiếu [DTO nhận query](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/model/request/ElasticsearchProductSearchRequest.java)
và [cách dựng truy vấn](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/search/ElasticsearchProductSearchQueryBuilder.java).
Chỉ gửi tham số có giá trị, mã hóa URL từng giá trị. Không chuyển nguyên câu buyer.

| Nguồn | Query gửi catalog | Quy tắc |
|---|---|---|
| Từ khóa | `q` | Trim, tối đa 200 ký tự. Chỉ giữ từ khóa sản phẩm. |
| Màu, cỡ | `color`, `sizeValue` | Từng chuỗi tối đa 128 ký tự. Cỡ không đi vào `size`. |
| Giá VND | `minPrice`, `maxPrice` | Chuỗi thập phân không âm, min ≤ max. Catalog gồm cả hai biên. Với “dưới” hoặc “trên”, kiểm thêm điều kiện nghiêm ngặt ở chi tiết. |
| Thứ tự | `sort` | Nếu có, nhận `relevance, newest, price_asc, price_desc, rating_desc`. Khi bỏ qua, catalog chọn `relevance` nếu có từ khóa, còn lại `newest`. |
| Chatbot tự đặt | `page=0`, `size=5` | Đề xuất 5 thay cho mặc định 20 của DTO. Không gửi `cursor` ở trang đầu. |
| Chỉ khi đọc tiếp | `page=1`, `size=5`, `cursor` | Dùng nguyên `nextCursor` do catalog vừa trả, giữ bộ lọc và thứ tự cũ. |

Catalog nhận cả `categoryId` và `sellerId` nhưng tool đợt 1 không khai báo, không gửi
hai trường này. Từ chối tham số lạ, kể cả khi model tự thêm phân trang hoặc danh tính.
Ví dụ VN01 có query trước mã hóa `q=giày&color=đen&sizeValue=42&maxPrice=700000&page=0&size=5`.
Giá, màu và cỡ nằm trong các điều kiện `nested` riêng, nên có thể khớp trên các SKU khác nhau.
Dùng ba GET dưới `/api/v1/permitall` cho từng trang.

| Bước | Kiểm tra tại service |
|---|---|
| 1. `/products/search` | Đọc `items`, bỏ ID sản phẩm trùng trong lượt tìm. Chỉ giữ ID sản phẩm và shop để xác minh. Không trao PIT hoặc cursor cho model. |
| 2. [Kiểm shop](../../../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/service/SellerService.java) tại `/shops/by-ids?ids=…` | Gom ID duy nhất như [Vue](../../../../FE/src/services/api/seller/seller.api.ts). Khớp `data[].id` và `status=APPROVED`. Thiếu shop thì bỏ sản phẩm, lỗi cả batch thì báo chưa thể xác minh. |
| 3. [Kiểm biến thể](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/service/CatalogProductService.java) tại `/products/{id}` | Khớp sản phẩm, `sellerId` và `ACTIVE`. Trên **cùng một biến thể đang hoạt động** kiểm `selections` theo `axisName/value`, `salePrice` bằng Decimal và `quantity` nguyên. Không ghép cỡ của SKU này với giá hay màu của SKU khác. |

Kết quả cho model chỉ gồm tên sạch, màu, cỡ, giá bán VND dạng chuỗi thập phân và số lượng
đã xác minh. Nếu chỉ hỏi tìm mua, chỉ gợi ý biến thể còn hàng. Nếu hỏi tồn cụ thể,
được nói hết hàng khi đúng biến thể có số lượng 0. Thiếu dữ kiện không đồng nghĩa bằng 0.
Mức giá này chưa tính voucher hoặc ưu đãi checkout. Giới hạn ở ứng viên đã xét, tránh khẳng
định rẻ nhất toàn sàn. Không dùng giá chỉ mục hoặc tự chuyển sang API danh sách cũ khi 503.
Shop vẫn có thể bị khóa sau khi kiểm tra, nên xác nhận lại ở lượt tiếp theo.

**Khi không còn ứng viên.** Đề xuất giới hạn trong một lần gọi tool, không thêm vòng model.

- Search thành công nhưng không có ứng viên → `empty`. Nếu toàn bộ ứng viên đã được xét
  và bị loại do shop không đủ điều kiện, sai SKU hoặc hết hàng khi tìm mua, chỉ đọc thêm
  đúng một trang khi có [nextCursor](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/search/ElasticsearchProductSearchService.java)
  hợp lệ và còn thời gian. Nếu trang đầu có kết quả phù hợp thì dừng sau trang đó.
  Tối đa hai trang, 10 ứng viên.
- Hết cursor hoặc đã xét hai trang mà vẫn không còn kết quả hợp lệ → `empty`, trả
  “Mình chưa thấy mẫu phù hợp trong các kết quả đã kiểm tra. Bạn muốn đổi tiêu chí nào?”.
  Không kết luận hết hàng toàn sàn, không nới điều kiện, gọi lại cùng truy vấn hay đọc trang 3.
- Nếu không xác minh được vì 503, lỗi batch shop, detail thiếu hoặc lỗi, cursor hỏng
  hay hết thời gian, không tính đó là bị loại hợp lệ. Chỉ trả kết quả đã xác minh nếu
  có, nếu không thì `unavailable` và nói chưa kiểm tra được. Không tìm tiếp để che lỗi.

Để PIT còn mở tự hết hạn theo cấu hình catalog. Đo số PIT và tải trước phát hành.
Không cấp tool DELETE tổng quát. Nếu cần đóng chủ động, chỉ cho client catalog trong
service đóng đúng PIT do lượt này mở, sau khi duyệt bổ sung.

### Đơn của chính buyer

**Hiện trạng.** [Controller](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/controller/DonMuaController.java)
và [service](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/impl/DonMuaServiceImpl.java)
đã có `/grouped` lọc theo buyer nhưng trả toàn bộ lịch sử kèm thông tin giao hàng.
`/all/{code}` có kiểm quyền nhưng thiếu ngày tạo. `/{id}` là lịch sử trạng thái.
Giữ nguyên các hợp đồng này cho client cũ. Chatbot không gọi các đường dẫn trên.

**U06A trước U07.** Hai GET chỉ đọc trong `order-service` theo
[quy tắc hợp đồng](../../skills/backend-contract/SKILL.md). Cả hai đi qua
[route gateway](../../../../backend-microservice/api-gateway/src/main/resources/application.yml)
hiện có `/api/v1/buyer/orders/**`. Bảng dưới ghi đường dẫn tương đối sau `/api/v1/buyer/orders`.
U07 mới nối hai tool, chỉ chuyển Bearer của buyer trong request hiện tại.

Nguồn triển khai: [controller](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/controller/BuyerOrderSummaryController.java),
[service](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/BuyerOrderSummaryService.java),
[JDBC projection](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/repository/BuyerOrderSummaryRepository.java)
và [DTO năm trường](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/model/response/BuyerOrderSummary.java).
Thành công/lỗi ứng dụng trả Cache-Control no-store; lỗi có error.code và thông báo cố định,
không phản chiếu mã/query/SQL. Không nhận body GET, query lạ/trùng hoặc nhiều header identity.
SecurityConfig/TrustedRequestFilter và route gateway cũ giữ nguyên.

| Tool và đầu vào | GET ở order-service | Phản hồi dự kiến |
|---|---|---|
| `get_order_by_code(code)` | `/summaries/by-code/{code}`. Mã 1–64 ký tự chữ ASCII, số, gạch nối hoặc gạch dưới. | 200, `data` là một object. Khớp toàn mã, kể cả đơn ngoài 5 đơn gần nhất. Mã vắng hoặc khác chủ → cùng HTTP 404 và cùng thân lỗi. Trùng mã trong phạm vi của buyer → 409, không chọn đại. |
| `list_recent_orders(limit)` | `/summaries/recent?limit=5`. Số nguyên 1–5, bỏ qua tham số thì mặc định 5. | 200, `data` là mảng tối đa `limit` đơn gốc, không có đơn thì `[]`. Không phân trang. |

1. Gateway kiểm JWT và thay header giả. [Order](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/config/SecurityConfig.java)
   kiểm `X-Gateway-Token` qua
   [TrustedRequestFilter](../../../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/security/TrustedRequestFilter.java),
   lấy chủ sở hữu từ `X-User-Id` đã xác thực. Thiếu danh tính → 401. Không nhận ID buyer
   từ tham số hay model. Sai mã về cú pháp, limit sai kiểu/ngoài khoảng hoặc trường thừa → 400.
2. Trong **cả hai truy vấn** ràng buộc `orders.customer_id` bằng buyer tin cậy, chỉ đơn
   `ONLINE`, loại `LUU_TAM`. Tra mã thêm điều kiện bằng mã trong cùng truy vấn, không tra
   toàn hệ thống rồi lọc ở chatbot. Với danh sách, sắp `created_date DESC, id DESC` và
   áp `LIMIT` trên đơn gốc **trước** khi nối shop hoặc dòng hàng. Chỉ lấy tên sản phẩm
   thuộc tập đơn đã kiểm owner. Không truy vấn cột giao hàng hoặc thanh toán để làm DTO.
3. Chatbot chỉ cho tra mã buyer đã chỉ rõ, không suy mã từ model. Khi buyer muốn hơn
   5 đơn, chuẩn hóa ý định thành tối đa 5 và giải thích giới hạn. Từ chối call có
   `limit` vượt phạm vi. Mỗi lượt chỉ một chế độ và một lần tra logic, không ghép
   nhiều truy vấn để mở rộng danh sách. Không lưu body hoặc lấy đơn cũ từ lịch sử.

**DTO phản hồi U06A và dữ liệu cho model ở U07.** Mỗi đơn có đúng năm khóa sau.
Order tạo DTO gọn ngay tại nguồn. Tên lấy từ snapshot order_item.name tại DB order,
bỏ tên rỗng/không an toàn, không gọi catalog và không fallback ID biến thể. Khi snapshot
chưa có tên thì trả []. U07 mới kiểm lại kiểu, mã, số lượng và lọc tên trước khi cho
vào ngữ cảnh. Không gửi vỏ HTTP hoặc metadata nội bộ cho model.

DB legacy hiện lưu total_after_discount DOUBLE; API mới dùng JDBC getBigDecimal và
toPlainString, không tính/cộng tiền mới hoặc đổi schema. Cách đọc này không khôi phục
độ chính xác đã mất trước đó ở cột DOUBLE. Test riêng xác nhận cả DECIMAL và DOUBLE.

| Khóa | Nguồn và biến đổi |
|---|---|
| `code` | Chuỗi mã đơn gốc, không rỗng. Khi tra mã phải trùng giá trị yêu cầu. |
| `status` | Chuỗi trạng thái của đơn gốc. Đề xuất trả tên enum [OrderStatusConstant](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/constant/OrderStatusConstant.java), chatbot ánh xạ sang nhãn tiếng Việt, ví dụ `DANG_GIAO` → “Đang giao”. Không suy từ một shop. |
| `date` | Chuỗi `YYYY-MM-DD` giờ Việt Nam, đổi từ `created_date` mili giây tại [checkout](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/impl/CheckoutServiceImpl.java). |
| `productNames` | Mảng chuỗi tên sạch từ các dòng hàng thuộc đơn. Không thay bằng ID biến thể khi catalog lỗi. Không có tên an toàn thì trả `[]`. |
| `total` | `total_after_discount` của đơn gốc, đọc chính xác dạng Decimal, xuất chuỗi VND. Thiếu tổng thì trả null. Không cộng lại các dòng hoặc tổng shop. |

Mảng tên rỗng hoặc tổng null → nói chưa biết phần đó. Mã vắng hoặc khác chủ trả
`empty` với cùng câu “Không tìm thấy đơn phù hợp” khi API tra mã trả 404 kèm mã lỗi
đề xuất `ORDER_NOT_FOUND`. 404 sai định dạng hoặc sai route → `unavailable`.
Danh sách rỗng cũng là `empty`.
401/403 → `denied`, dừng, không retry. Thiếu hoặc thừa khóa, sai kiểu, enum lạ,
sai mã, quá số đơn, lỗi 409, vượt trần byte, timeout hay 5xx sau các lần thử hợp lệ
→ `unavailable`, không dùng dữ liệu dở hoặc chuyển sang `/grouped`. Không gửi tên khách,
ID, shop, địa chỉ, email, điện thoại, ghi chú, token hay chi tiết thanh toán cho model.

**Ví dụ dữ liệu duy nhất chuyển cho model về một đơn.** Với câu hỏi về trạng thái và tổng tiền HD1006,
service xác nhận mã trong câu hỏi, đối chiếu chủ sở hữu rồi chiếu đơn gốc theo fixture
[VN31](evaluation-vi.md). Trạng thái giao hàng không cho biết vị trí địa lý của kiện hàng.

```json
{
  "code": "HD1006",
  "status": "Đang giao",
  "date": "2026-12-26",
  "productNames": ["Giày Mây", "Giày Gió"],
  "total": "1370000"
}
```

Với danh sách gần nhất, trả mảng tối đa năm object cùng hình dạng. ID ghép lời gọi
do giao thức của hãng yêu cầu nằm ngoài object đơn hàng. Với câu hỏi và lịch sử,
che dữ liệu cá nhân bằng nhãn và giữ nguyên phần còn lại theo quy tắc lọc ở trên.
Kết quả tool và dữ liệu đơn gửi lại từ các lượt trước vẫn chỉ có năm trường đã duyệt.

### Chính sách đợt 3

`lookup_policy` chỉ đăng ký sau khi có kho được duyệt. Nhận `question` đã lọc và chủ đề
nằm trong danh mục. Chỉ tìm trong tài liệu công khai có phiên bản và thời gian hiệu lực.
Trả đoạn cần thiết, tiêu đề, phiên bản và tham chiếu được phép. Không cho model tự chỉ URL.
Nguồn thiếu, hết hạn hoặc mâu thuẫn → nêu chưa có căn cứ. Khi chưa bật, không tạo chỉ mục
hoặc gửi truy vấn tới dịch vụ truy xuất.

## Dữ liệu và vòng đời

MySQL `ecommerce_chatbot` có quyền riêng. Không liên kết khóa ngoại sang service khác.
Lưu thời gian UTC với độ chính xác đến mili giây. Các bảng và ràng buộc sau là thiết kế migration.

| Bảng | Cột chính và ràng buộc |
|---|---|
| `conversation` | `id` UUID khóa chính, `owner_id` chuỗi từ gateway, `created_at, last_activity_at, expires_at, version`. Index `(owner_id,last_activity_at,id)` và `(expires_at,id)`. |
| `turn` | `id, conversation_id, request_key, input_digest, state, lease_until, created_at, completed_at, outcome, remaining_today`. Duy nhất `(conversation_id,request_key)`. Trạng thái `running, complete, failed, cancelled`. Digest chỉ trên nội dung đã lọc. |
| `message` | `id, conversation_id, turn_id, seq, role, filtered_text, created_at`. Duy nhất `(conversation_id,seq)` và `(turn_id,role)`. FK ghép đảm bảo lượt thuộc hội thoại. Xóa cascade theo hội thoại cho lượt và tin. |
| `daily_usage` | Khóa `(owner_id,usage_day)`, `accepted, reserved_tokens, input_tokens, output_tokens`. Nếu giới hạn theo phút thì thêm `minute_start, minute_count`. Chỉ U06C thêm `reserved_cost, spent_cost`. Không có nội dung, không xóa theo hội thoại để tránh đặt lại hạn mức. |
| `job_lease` | `name` duy nhất, `holder, lease_until` cho job định kỳ. Không chứa nội dung hoặc ID buyer. |

**Đề xuất độ chính xác.** Tiền VND do API trả được giữ dưới dạng Decimal từ chuỗi hoặc
trình đọc JSON chính xác. Không tính lại tổng hoặc làm tròn giá gốc. Nếu bật ngân sách
theo tiền, dùng một đơn vị thống nhất theo bảng giá đã duyệt, `DECIMAL(20,8)` cho bộ đếm.
Làm tròn lên đến 8 chữ số thập phân khi giữ chỗ để không dự trù thấp. Đối chiếu chi phí
thực theo bảng giá, ghi rõ phần chưa biết khi thiếu usage.

**Đề xuất migration Alembic.** Bản 001 tạo hội thoại, lượt và tin, 002 tạo bộ đếm tin,
token và lease. Sau U06, riêng U06C thêm 003 cho hai cột tiền mặc định 0, giữ nguyên
suất đã dùng. Kiểm nâng từ rỗng, từ 002 và chạy lại trên DB test riêng.
Không tự tạo bảng lúc nhận request. Cách quay lui ở [runbook](runbook.md).

### Đồng thời và chống lặp

1. Kiểm danh tính, owner, hạn và nội dung. Khóa hàng hội thoại trong giao dịch ngắn.
   Cùng khóa và digest đã xong → đọc kết quả đã lọc, không trừ suất. Khác digest, lượt lỗi
   hoặc đang chạy → 409. Chỉ một lượt chạy trong mỗi hội thoại.
2. Trong cùng giao dịch, giữ suất bằng cập nhật có điều kiện trên `daily_usage` theo buyer
   và ngày. Tranh chấp giữa nhiều hội thoại vẫn dùng cùng bộ đếm. Tạo lượt, ghi tin buyer đã
   lọc, cập nhật hoạt động, phiên bản và thời điểm hết hạn. Rollback toàn bộ nếu không đủ suất.
3. Gọi tool và LLM ngoài giao dịch. Kết thúc chỉ ghi phản hồi đầy đủ nếu lượt còn chạy,
   owner và phiên bản còn khớp và hội thoại chưa hết hạn. Lỗi giữa chừng ghi trạng thái,
   không lưu delta. Thu hồi lượt quá lease, không tự gửi lại câu hỏi sang nhà cung cấp.
4. Tin được chấp nhận vẫn tính một suất khi lỗi sau commit. Gửi lại cùng khóa không tính thêm.
   Khi không biết usage thật, giữ phần ngân sách đã đặt đến cuối ngày và ghi metric thiếu usage.

### Xóa và hết hạn

- Khởi tạo mốc ở lúc tạo hội thoại. Đề xuất chỉ tin buyer mới được chấp nhận mới gia hạn.
  Đọc lại, retry cùng khóa, ping SSE và job không gia hạn. `expires_at = last_activity_at + 30 × 24 giờ`.
  Từ đúng mốc này chặn mọi lần dùng lịch sử, kể cả khi job chưa chạy.
- Chủ sở hữu xóa trong giao dịch theo owner và ID. Xóa cascade, hủy stream và ngữ cảnh
  tạm trên các worker. Lượt đang chạy phải kiểm tra lại DB trước khi phát hoặc lưu, không
  tạo lại bản ghi đã xóa. Không thể thu hồi đoạn đã gửi ra ngoài trước khi xóa.
- Job dọn dữ liệu mỗi giờ theo đề xuất. Một worker giành lease bằng cập nhật có điều kiện
  theo giờ DB. Quét index hạn theo lô 100, khóa và kiểm lại hạn trong giao dịch từng lô.
  Đã gia hạn thì bỏ qua. Mất lease thì dừng. Lỗi rollback lô hiện tại, lần sau quét tiếp
  an toàn. Xóa bộ đếm ngày cũ sau khi hết ngày và không còn lượt chạy cần quyết toán.
  Cảnh báo khi tồn bản ghi quá hạn hoặc job không chạy theo [runbook](runbook.md).
- Quy tắc 30 ngày áp dụng cho lịch sử trong hệ thống. Cần xác nhận riêng thời hạn backup
  và lưu giữ của hãng. Khi phục hồi backup, đối chiếu yêu cầu xóa, dọn bản quá hạn trước
  khi mở truy cập. Nếu chưa chứng minh được việc loại dữ liệu đã xóa, giữ bản phục hồi cô lập.
