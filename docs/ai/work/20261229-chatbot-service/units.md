# Construction · Kế hoạch triển khai theo unit

[Hồ sơ](work.md) · [Thiết kế](design.md) · [Kiểm thử](testing.md) · [Vận hành](runbook.md)

U01 đã được chủ dự án tự thử và duyệt, trạng thái `DONE` trong [hồ sơ](work.md#construction-u01).
U02 đã được chủ dự án tự thử và duyệt kết quả, xem [hồ sơ U02](work.md#construction-u02).
U03 đã được chủ dự án duyệt kết quả tại [hồ sơ U03](work.md#construction-u03).
U04 đã được chủ dự án duyệt kết quả, xem [hồ sơ U04](work.md#construction-u04).
U04 đã commit riêng `b2fd07f`, U05 đã duyệt và commit riêng `70e2c17`;
xem [hồ sơ U05](work.md#construction-u05). U06 đã được chủ dự án duyệt và commit riêng
`e76bd69` tại [hồ sơ U06](work.md#construction-u06); web nối backend/Claude thật vẫn
chưa xác minh. U06A đã được chủ dự án duyệt và yêu cầu commit riêng,
xem [hồ sơ U06A](work.md#construction-u06a); commit riêng `0758427` đã tồn tại.
U07 đã được chủ dự án duyệt, `DONE` trong phạm vi code/test offline và được giao commit riêng;
xem [kết quả U07](work.md#kết-quả-u07-ngày-31122026). Các unit khác vẫn là kế hoạch.
Marker `boundary`, `history`, `limits`, `adapters`, `products`, `operations` và cờ
`-WithChatbot` đã có. Mỗi unit phải kiểm được bằng dữ liệu giả hoặc hạ tầng test riêng.
Không cần tài khoản LLM trả phí để nghiệm thu CI.

Lệnh ngắn trong bảng chỉ dùng cho nhóm test offline. Khi có test tích hợp hoặc live
cùng marker, dùng bộ lọc `-m "(tên_nhóm) and not integration and not live"` như
[hướng dẫn chạy](testing.md#lệnh-theo-giai-đoạn). Các bước qua Eureka, MySQL và gateway
thật là kiểm tra riêng, không chạy tự động cùng lệnh offline.

## Thứ tự và điều kiện qua từng unit

| Unit và phụ thuộc | Phạm vi thay đổi khi triển khai | Chạy và chứng minh | Dừng hoặc quay lui |
|---|---|---|---|
| **U01 · Đường vào an toàn**. Không phụ thuộc | Tạo FastAPI, cấu hình bắt buộc, health, client Eureka, route gateway và cờ runner tùy chọn. Endpoint danh sách trả danh sách rỗng trong fixture, không tạo DB hoặc gọi model. | `python -m pytest -q -m boundary`. T01–T02 với gateway test và qua Eureka. Thiếu token → thoát trước bind. Sai token → 401. Buyer hợp lệ qua gateway → 200. Kiểm route chat seller vẫn giữ nguyên. | Không qua quyền thì chặn U02. Tắt cờ, gỡ route test và dừng đúng PID. Không để phản hồi giả hoạt động trong bản phát hành. |
| **U02 · Lịch sử** sau U01 | Migration 001, lọc dữ liệu, tạo, đọc, xóa và phân trang theo owner. Dùng phản hồi cố định trong test. | `python -m pytest -q -m history`. T02, T04 và phần lọc của T09. Kiểm hai buyer, cursor chéo, xóa khi đang ghi, hết hạn, lọc sót và lọc nhầm. | Tắt ghi. Quay lại binary tương thích, giữ bảng và dữ liệu. |
| **U03 · Hạn mức và job** sau U02 | Migration 002, mặc định 20 tin/buyer/ngày, khóa chống lặp, lease, bộ đếm token, job dọn và metric. | `python -m pytest -q -m limits`. T04–T05 với hai worker và đồng hồ giả. Kiểm mất lease, rollback lô và tin thứ 21. | Chặn nhận tin nếu không kiểm được hạn mức. Dừng worker lỗi, vẫn chặn đọc quá hạn. |
| **U04 · Core và Claude** sau U01, ghép U03 trước mở POST | Interface chung [ADR-02](adr.md#adr-02), LLM giả, khóa SDK Claude, tắt gọi song song, tối đa 5 vòng và 1 call mỗi vòng. Mặc định chưa mở tool. | `python -m pytest -q -m adapters`. T05, T06 phần Claude và T09 với transport giả, chặn mạng ngoài. Chọn provider chưa hỗ trợ → lỗi cấu hình. | Giữ POST chưa mở nếu schema, usage hay giới hạn sai. Không tự chuyển hãng. |
| **U05 · Gợi ý sản phẩm** sau U03–U04 | Thêm `search_products`, client catalog và seller qua gateway, kiểm giá và tồn cùng SKU. Ghép API gửi tin và lịch sử. | `python -m pytest -q -m products`. T03, T09 với truy vấn thực gửi, hai trang bị loại hết, shop khóa, 503, mô tả độc hại. | Loại tool khỏi danh sách nếu shop, SKU hoặc quyền chưa xác minh. Không dùng giá từ search. |
| **U06 · Hoàn tất đợt 1** sau U05 | UI buyer trong Vue, tách khỏi chat shop. Nối quota, xóa, lọc log, metrics, kiểm chạy/dừng đầy đủ. | `python -m pytest -q -m operations`. T01–T06, T09–T10 phần đợt 1 với Claude giả và VN01–VN30. Từ `FE/` chạy `npm run build`, kiểm trình duyệt và chụp ảnh đã che dữ liệu. | Tắt điểm vào FE trước, dừng nhận tin, giữ khả năng xóa và job theo runbook. |
| **U06A · API gọn tại order-service** sau U06, bắt buộc trước U07 | Hai GET [theo mã và gần nhất](design.md#đơn-của-chính-buyer), kiểm owner ngay trong truy vấn, giới hạn 5 đơn gốc và trả DTO đúng năm trường. Giữ API cũ. | Từ `backend-microservice/` chạy `.\gradlew.bat :order-service:test --no-daemon --offline --max-workers=1`. T02, T07 phía order, kiểm riêng truy vấn trên DB thử và route qua gateway. | Chặn U07 nếu chưa đạt. Tắt hai tool trước khi quay lui API mới. |
| **U06B · Adapter OpenAI** sau U06 | Khóa SDK OpenAI, dùng lại interface U04. Chọn model tường minh, tắt gọi song song. | `python -m pytest -q -m adapters`. T06 trên cả hai SDK với transport giả, T09 và bộ ca đã mở. Nếu đã có U07 hoặc U08, chạy lại cả T07 hoặc T08 tương ứng. | Giữ Claude mặc định. Không tự gửi lại sang hãng khác. |
| **U06C · Trần chi phí theo tiền** sau U06 | Migration 003, bảng giá có phiên bản, giữ và quyết toán tiền nguyên tử theo buyer/ngày. Giữ giới hạn tin, token và vòng. | `python -m pytest -q -m limits`. T05 phần tiền với giá giả, hai worker, retry, thiếu usage và thiếu giá. Kiểm nâng từ 002 trên DB thử. | Nếu bật trần mà không tính được tiền, dừng gọi hãng. Giữ bộ đếm khi quay lui. |
| **U07 · Đơn chỉ đọc** sau U06A | Hai too<br/>l chỉ gọi API gọn qua gateway bằng Bearer buyer, kiểm schema và lọc lại trước model. | `python -m pytest -q -m orders`. T02, T07 phía chatbot và T09 với fixture chung U06A, buyer khác, sáu đơn, nhiều shop và lỗi quá dung lượng. | Nếu sai quyền hoặc lộ trường thứ sáu, ngừng cả hai tool. Không chuyển sang `/grouped`. |
| **U08 · SSE** sau U06, ghép U07 để nghiệm thu đợt 2 | POST với content negotiation, client Vue đọc stream, hủy khi mất quyền, không gửi raw delta. | `python -m pytest -q -m streaming`. T08 và T10 qua gateway, ngắt trước/sau commit, xóa trong luồng. Chạy lại test JSON và FE. | Ngừng chào SSE, giữ JSON. Không tự gửi lại POST đã nhận. |
| **U09 · Chính sách** sau U08 và duyệt nguồn | Thêm truy xuất theo phiên bản, quyền xem, dẫn nguồn và đánh giá độ đúng. | `python -m pytest -q -m policy`. T11 và T09 với nguồn giả. Nguồn thật cần chủ tài liệu duyệt trước khi mở. | Tắt tool và cách ly phiên bản có vấn đề, giữ nguyên lịch sử đã lọc. |

U06 nghiệm thu được với Claude giả, không cần SDK hay key OpenAI hoặc trần tiền.
Theo yêu cầu tiếp tục của chủ dự án, không dùng browser/chụp ảnh để hoàn tất U06;
chủ dự án tự kiểm UI bằng mắt, phần desktop/mobile ghi chưa xác minh cho tới khi duyệt.
Demo UI local bật bằng `npm run demo:chatbot` (dev mode, localhost:6689/chatbot-demo),
mặc định tắt và không cần backend/key. Không mở fake model hoặc bỏ auth ở backend.
U06A, U06B và U06C có thể làm độc lập sau U06. Chỉ U06A chặn U07. So sánh hai hãng
có phí cần U06B, U06C và phê duyệt riêng.

U04 có thể kiểm thử độc lập với repo giả. Mỗi marker là tên nhóm test dự kiến cần tạo
cùng unit. Không có test được chọn là lỗi kế hoạch. Các unit sau chạy lại cả nhóm chịu
ảnh hưởng, nhất là quyền, giới hạn và dữ liệu lọc. Không bật U07–U09 ở đợt đầu.

## Mốc bàn giao

1. **Inception cho từng thay đổi.** Đối chiếu source tại commit mới, cập nhật quyết định
   về hợp đồng, quyền, DB, ngưỡng và rollback trong [hồ sơ](work.md). Duyệt trước code theo
   [workflow](../../workflow.md). Phê duyệt tài liệu hiện tại không thay thế quyết định đó.
2. **Construction.** Ghi test trước và sau, dependency, giả lập hay tích hợp, mã lỗi,
   kết quả từng AC và diff đúng phạm vi. Không kết luận test tích hợp từ fixture.
3. **Operations.** Qua [P0/P1](../../review.md), kiểm bằng chứng, tương thích ngược,
   ngưỡng vận hành và khả năng dừng riêng. Trình kết quả cho người phụ trách duyệt trước
   khi phát hành. Chưa có quyền deploy, seed dữ liệu hoặc gọi LLM thật.
