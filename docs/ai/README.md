# AI-DLC cho marketplace e-commerce

Dùng [AGENTS.md](../../AGENTS.md) làm điểm vào cho AI. Tài liệu này giúp người giao việc chọn
đúng quy trình và biết mình cần nhận lại gì. Có thể bắt đầu bằng một yêu cầu tiếng Việt bình thường.

> **Ví dụ giao việc**
> Thêm bộ lọc vị trí cho danh sách banner quản trị. Khi bỏ lọc phải giữ danh sách cũ.
> Giữ nguyên API công khai. Trình phương án và cách kiểm tra trước khi sửa.

## Chọn lộ trình

| Việc được giao | Cách làm | Kết quả cần nhận |
|---|---|---|
| Giải thích hoặc review | Đọc mã và so sánh bằng chứng, giữ nguyên file nếu chỉ yêu cầu nhận xét | Kết luận kèm file, điều kiện tái hiện và giới hạn |
| Sửa tài liệu hoặc lỗi cục bộ ít rủi ro | Mô tả lỗi, sửa hẹp, kiểm tra lại | Bằng chứng trước và sau, diff, kết quả |
| Tính năng, kể cả tính năng nhỏ | [Inception → Construction → Operations](workflow.md) | Phạm vi được duyệt, thay đổi đã kiểm tra và hồ sơ bàn giao |
| Quyền truy cập, giá, tồn kho, voucher, saga, payout, sự kiện, schema hoặc hợp đồng nhiều service | Quy trình đầy đủ, xác định cả trường hợp lỗi và gửi lại | Bằng chứng cho từng ràng buộc, tương thích và cách đối soát khi hoàn tác |
| Tiếp tục việc dở | Đọc [hồ sơ công việc](task-record.md) và diff hiện tại | Pha đang làm, kiểm tra còn hiệu lực, việc cần làm tiếp |

Nếu có nhiều dấu hiệu, áp dụng mức rủi ro cao nhất của phần thực sự thay đổi.
Một yêu cầu sửa câu chữ trên màn hình thanh toán chỉ tác động nội dung hiển thị.

## Tra cứu theo nhu cầu

| Cần quyết định gì | Nguồn |
|---|---|
| Service nào sở hữu dữ liệu, tuyến nào và FE nào liên quan | [Bản đồ dự án](repository-map.md) |
| Cần chạy lệnh nào, có cần Docker, test nào thực sự tồn tại | [Lệnh và điều kiện chạy](commands.md) |
| Sai sót nào chặn bàn giao và cách ghi nhận | [Checklist review](review.md) |
| Cập nhật controller, DTO, snapshot, Feign và FE | [Hợp đồng API](skills/backend-contract/SKILL.md) |
| Cập nhật sản phẩm, đồng bộ chỉ mục, tìm kiếm và phân trang | [Catalog và search](skills/catalog-search/SKILL.md) |
| Kiểm tra tiền, COD, VNPay, tranh chấp và Kafka | [Checkout và payout](skills/checkout-payout/SKILL.md) |
| Thiết kế chatbot buyer, thêm tool hoặc tích hợp Python | [Hồ sơ chatbot](work/20261229-chatbot-service/work.md) và [skill service](skills/chatbot-service/SKILL.md) |
| Kiểm thử adapter, quyền và chất lượng trả lời tiếng Việt | [Đánh giá chatbot](skills/chatbot-evaluation/SKILL.md) |
| Hình dung đầu ra của một bug và một tính năng | [Hai tình huống đã đối chiếu mã nguồn](examples.md) |

Đọc trực tiếp các skill từ liên kết. Khi một thay đổi chạm nhiều luồng, kết hợp các mục cần thiết
trong cùng kế hoạch và cùng bộ bằng chứng. Không cần cài thêm công cụ để đọc và áp dụng.

## Thiết kế và cách duy trì

Đây là bản điều chỉnh cho repo, dựa trên [AI-DLC của AWS Labs](https://github.com/awslabs/aidlc-workflows)
và [cách chọn quy trình theo loại việc](https://github.com/awslabs/aidlc-workflows/blob/main/docs/guide/workflow-profiles.md).
Repo gom bước khởi tạo, khám phá và xác định nhu cầu vào Inception. Construction thực hiện từng phần
có thể kiểm tra. Operations bàn giao, phát hành khi được giao và thu nhận phản hồi.
AI trình phương án và bằng chứng. Người phụ trách quyết định phạm vi, quyền thực hiện và phát hành.
Ghi lại quyết định trong hồ sơ công việc. AI không tự duyệt thay con người.
Không có runtime, hook hay lệnh `/aidlc` được cài kèm.

Quy tắc chung nằm ở AGENTS, quy trình ở workflow, lệnh ở commands, chi tiết theo luồng ở skill.
Khi sửa hướng dẫn, sao lưu các file hiện có theo đường dẫn tương đối vào thư mục mới
`$HOME/ai-docs-backup/<repo>-<thời điểm>/` và đối chiếu SHA256. Nếu sandbox chặn ghi,
đặt bản sao hoặc tệp chờ cài dưới `ai-docs-pending/`, ghi rõ đích và không vượt quyền.
Cập nhật đúng nguồn, kiểm tra bản trỏ nếu có và chạy [kiểm tra tài liệu](commands.md).

Bản dùng chung gồm `AGENTS.md`, `CLAUDE.md` và `docs/ai/`. Các bản sao lưu và tệp chờ cài trên
máy cá nhân độc lập với bộ này. Xem [biên bản kiểm tra bản bàn giao](work/20261225-ai-dlc/work.md)
để biết những gì đã chạy trong lần soạn này.
