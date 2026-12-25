# Quy trình AI-DLC

Bắt đầu từ [AGENTS.md](../../AGENTS.md). Mỗi pha trả lời một câu hỏi và để lại đủ bằng chứng
cho người tiếp theo. [Hồ sơ công việc](task-record.md) quy định nơi lưu và cách tiếp tục.

## Chọn độ sâu theo tác động

| Mức | Khi dùng | Cách thực hiện |
|---|---|---|
| Rút gọn | Việc nhỏ, tài liệu, lỗi rõ trong một module, không đổi quyền, tiền, tồn, hợp đồng hay dữ liệu dùng chung | Ghi mục tiêu, bằng chứng trước sửa, sửa hẹp, kiểm tra sau sửa và bàn giao trong phản hồi hoặc PR |
| Tính năng | Thêm hoặc thay đổi hành vi người dùng, kể cả chỉ một màn hình | Thực hiện ba pha, duyệt thiết kế trước khi viết code và duyệt kết quả trước khi phát hành |
| Rủi ro cao | Thay đổi quyền, giá, tồn, voucher, thanh toán, trạng thái đơn, chi trả, sự kiện, migration hoặc hợp đồng liên service | Dùng luồng tính năng, thêm kiểm tra bất biến nghiệp vụ, lỗi giữa chừng, gửi lại, tương thích và phục hồi |

Mức rủi ro cao ưu tiên hơn nhãn bugfix. Nếu chỉ được giao review, báo phát hiện có căn cứ,
không tự thực hiện tính năng. Khi rủi ro mới xuất hiện, quay lại đánh giá phần bị ảnh hưởng.

## 1. Inception — Cần giải quyết vấn đề gì?

1. Đọc yêu cầu mới nhất, trạng thái Git và hồ sơ đã có. Mô tả ai làm gì, hành vi hiện tại,
   hành vi cần đạt, phần loại trừ và điều còn **chưa xác minh**. Với lỗi, ghi đầu vào nhỏ nhất tái hiện được.
2. Theo dấu đường đi thật ở [bản đồ dự án](repository-map.md). Ghi service sở hữu quy tắc và DB,
   phía gọi, dữ liệu trao đổi, bên nhận sự kiện, cách xác thực và điểm thay đổi ở FE nếu có.
3. Viết tiêu chí `AC-1`, `AC-2` theo dạng *điều kiện → thao tác → kết quả quan sát được*.
   Gắn từng tiêu chí với cách kiểm tra, gồm cả hành vi phải giữ và tác động bị cấm khi thất bại.
4. Chọn phương án và giải thích lý do. Nêu thay đổi API, schema, cấu hình, sự kiện,
   cách chạy phiên bản cũ và mới cùng lúc, cách quay lui. Nếu có yêu cầu hiệu năng hoặc độ tin cậy,
   ghi chỉ số hiện có, cách đo và ngưỡng do yêu cầu hoặc hệ thống cung cấp. Không tự đặt SLA.
5. Chia thành các phần có thể kiểm tra độc lập. Mỗi phần có phạm vi file, tiêu chí,
   phụ thuộc, kiểm tra bắt buộc và cách xử lý khi sai. Xác định phần nhỏ nhất chạy xuyên luồng trước.

**Điểm duyệt thiết kế.** Với tính năng và việc rủi ro cao, trình phạm vi, tiêu chí, phương án,
rủi ro và kế hoạch kiểm tra. Ghi quyết định của người duyệt hoặc quyền tự chủ đã được cấp
cho đúng công việc. Nếu chưa có, ghi `AWAITING_REVIEW` trước khi sửa code. Không suy ra
đồng ý từ im lặng. Với việc rút gọn, dùng yêu cầu đã rõ làm phạm vi thực hiện.

## 2. Construction — Thay đổi có giải quyết đúng vấn đề?

1. Với từng phần, phân biệt lỗi có sẵn và lỗi mới bằng cùng đầu vào hoặc cùng test trước và sau.
   Nếu chưa chạy được, ghi chính xác điều suy ra từ mã nguồn và điều chưa kiểm chứng.
2. Sửa trong module sở hữu nghiệp vụ. Đổi hợp đồng thì cập nhật các phía liên quan.
   Với thay đổi không tương thích, lập thứ tự chuyển đổi tránh khoảng thời gian bên gọi dùng
   hợp đồng mà bên nhận chưa hỗ trợ. Tách việc gỡ hợp đồng cũ đến khi các bên đã chuyển xong.
3. Kiểm tra từ hẹp đến rộng theo [lệnh và điều kiện](commands.md). Với thay đổi xuyên service,
   kiểm từng phía rồi kiểm tra luồng nối chúng. Ghi rõ test dùng mock, dữ liệu cố định hay dịch vụ thật.
4. Áp dụng [review P0/P1](review.md). Đối chiếu tiêu chí với diff, lệnh, kết quả và tác động thực.
   Khi test lỗi, tìm nguyên nhân, sửa trong phạm vi và chạy lại phần mất hiệu lực. Không hạ điều kiện
   test để đổi kết quả. Không tiếp tục phần phụ thuộc vào kết quả đã sai.
5. Cập nhật hồ sơ sau mỗi phần. Khi có thay đổi ngoài kế hoạch, ghi chênh lệch và xem quyền
   hiện tại có bao phủ không. Chỉ xin quyết định cho phần mới cần duyệt.

**Điều kiện bàn giao.** Mỗi tiêu chí có kết quả riêng. Được bàn giao phần đã làm cùng
`BLOCKED` nếu thiếu bằng chứng bắt buộc. Chỉ đề xuất phát hành khi các kiểm tra cần thiết đạt,
các lỗi chặn đã được xử lý và có phương án khôi phục phù hợp.

## 3. Operations — Vận hành và phục hồi thế nào?

| Thời điểm | Việc thực hiện trong phạm vi được giao |
|---|---|
| Bàn giao | Ghi hành vi thay đổi, API/schema/config, thứ tự cập nhật service, bằng chứng, giới hạn và cách hoàn tác. Nếu chỉ giao code hoặc tài liệu, dừng ở kết quả có thể review. |
| Duyệt kết quả | Trước merge hoặc phát hành, người phụ trách xem tiêu chí, kết quả và rủi ro còn lại. Ghi quyền cho hành động và môi trường cụ thể. Quyền làm tính năng không bao gồm quyền deploy. |
| Trước phát hành | Đối chiếu runbook môi trường, phiên bản có thể quay lại, tính tương thích dữ liệu, chỉ số trước thay đổi và điều kiện dừng. Quy trình production bên ngoài repo hiện **chưa xác minh**. |
| Sau phát hành được phép | Kiểm tra health, một đường thành công và một đường lỗi trong phạm vi cho phép. Kiểm tra thêm dấu hiệu theo luồng bên dưới. Ghi thời điểm, phiên bản, kết quả và người tiếp nhận. |
| Khi bất thường | Dừng bước gây thêm tác động, giữ bằng chứng đã loại thông tin nhạy cảm. Dùng phương án phục hồi được phép, đối soát rồi chạy lại kiểm tra. Ghi phản hồi và việc còn lại. |

- **Catalog** — Đối chiếu ID, nội dung và xóa sản phẩm giữa nguồn và chỉ mục. Xem độ trễ, DLQ,
  lỗi tìm kiếm và alias. Không đổi alias nếu chưa xác nhận dữ liệu đích.
- **Order và payout** — So số đơn, lượng tồn, voucher, bước bù trừ, trạng thái outbox và số lần
  ghi tiền cho cùng khóa. Khi lệch tiền hoặc phát sinh ghi trùng, dừng phát hành và đối soát trước khi thử lại.
- **FE và gateway** — Kiểm tra tuyến thực, đúng vai trò, người không có quyền, trạng thái rỗng
  và lỗi dịch vụ. Xác minh trình duyệt cũ còn dùng được API trong thời gian chuyển đổi nếu liên quan.

Quay về phiên bản code cũ không hoàn tác giao dịch đã ghi. Không tự hoàn tiền, replay,
xóa dữ liệu hay gửi lại email. Nếu thiếu quyền hoặc runbook, ghi rõ bước chưa thực hiện.
