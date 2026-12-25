# Review trước khi bàn giao

Đọc diff và hành vi gọi đến phần thay đổi. Chọn các mục liên quan, kiểm tra trường hợp thành công,
thất bại và điều **không được xảy ra**. Với mỗi phát hiện, ghi mức, file và dòng hoặc phương thức,
điều kiện tái hiện, tác động, hướng sửa và cách kiểm tra lại. Ưu tiên lỗi có bằng chứng.

## P0 — Chặn merge

- **Quyền và dữ liệu** — Thử thiếu token, token sai loại, sai vai trò, seller chưa hoạt động,
  giả mạo header và truy cập ID của người khác. Kiểm tra gateway, `SecurityConfig`, bộ lọc tin cậy
  và kiểm tra chủ sở hữu tại service. Không mở `/internal/**` cho client.
- **Bí mật** — Không trả hash mật khẩu, lộ JWT, token nội bộ, thông tin VNPay, SMTP hay dữ liệu
  thanh toán qua DTO, lỗi, log, ảnh, tài liệu, cấu hình FE hoặc commit.
- **Giá, tồn và khuyến mãi** — Server quyết định từ snapshot và kiểm tra voucher. Thử giá giả,
  số lượng bằng và vượt tồn, voucher hết lượt, hết hạn và hai yêu cầu đồng thời. Kiểm tra tổng dòng,
  giảm giá, phí, hoa hồng, hoàn tiền và payout. Không thêm phép tính tiền bằng `float` hay `double`.
- **Đơn hàng và chi trả** — Đối chiếu `OrderStatusConstant`, `OrderSagaStepStatus` và vòng đời
  tranh chấp. Chặn chuyển trạng thái sai, trừ tồn, dùng voucher, hoàn tiền hoặc chi trả trùng.
  Kiểm tra khi gửi lại sau timeout và khi một bước đã ghi thành công rồi bước tiếp theo lỗi.
- **Nhất quán** — Không ghi trực tiếp DB của service khác. Không làm mất sự kiện khi commit
  hoặc phát sự kiện cho giao dịch đã rollback. Nếu thay đổi có thể làm mất dữ liệu, xác định
  biện pháp phục hồi và bằng chứng tương thích trước khi tiếp tục.

## P1 — Phải xử lý hoặc ghi quyết định về rủi ro còn lại

| Khi thay đổi | Bằng chứng cần xem |
|---|---|
| API, DTO, Feign, schema | Kiểu, null, validation, HTTP status, lỗi và tương thích giữa các phiên bản. Không trả entity lộ trường nội bộ. Kiểm cả bên gọi và bên nhận theo [skill hợp đồng](skills/backend-contract/SKILL.md). |
| Sản phẩm, biến thể, tìm kiếm | Kiểm tra cùng ID, đủ trường, xóa đúng tài liệu, truy vấn nested, phân trang, trường hợp chỉ mục chậm hoặc lỗi. Xem [skill catalog](skills/catalog-search/SKILL.md). |
| Kafka và email | So topic, group, key, payload, duplicate, retry, DLT và dữ liệu lỗi với cấu hình từng consumer. Không suy diễn gửi email hoặc payout đồng bộ với commit DB. |
| Checkout, promotion, payout | Cần test ở module tương ứng cho tiền, số lượng, chống lặp và bù trừ bị tác động. Xem [skill thanh toán](skills/checkout-payout/SKILL.md). |
| FE | Kiểm đúng vai trò, loading, không có dữ liệu, lỗi, thử lại, thao tác liên tiếp, dữ liệu cũ sau đổi bộ lọc. Cung cấp ảnh phù hợp đã che dữ liệu nhạy cảm. |

Nâng lên P0 nếu hậu quả thuộc nhóm chặn merge. Một quyết định chấp nhận rủi ro không biến
kiểm tra thất bại thành đạt. Khi thiếu bằng chứng bắt buộc, áp dụng [quy tắc trạng thái](task-record.md).

## Kết luận review

Tách lỗi mới khỏi hạn chế đã có. Báo rõ kiểm tra đã chạy và phần chưa xác minh ngay cả khi
không có phát hiện. Bỏ qua đổi tên, encoding legacy, file sinh tự động, log và thay đổi ngoài phạm vi
trừ khi có tác động trực tiếp đến bảo mật hoặc dữ liệu. Không áp công cụ lint mới cho một bản sửa hẹp.
