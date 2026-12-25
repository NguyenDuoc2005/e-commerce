# Hồ sơ công việc và cách tiếp tục

Mục đích là để người khác biết vì sao chọn phương án, đã kiểm tra gì và cần làm gì tiếp.
Dùng cùng một hồ sơ suốt [ba pha](workflow.md). Xem [ví dụ](examples.md) và
[biên bản hoàn thiện hướng dẫn](work/20261225-ai-dlc/work.md).

## Ghi ở đâu

- **Rút gọn** — Ghi nhiệm vụ, bằng chứng trước và sau, giới hạn và kết luận trong phản hồi hoặc PR.
  Không tạo thư mục cho một lần đọc mã, review hay sửa nhỏ.
- **Tính năng hoặc rủi ro cao** — Nếu đã có ticket hoặc hồ sơ được chỉ định, cập nhật ngay tại đó.
  Nếu cần lưu trong repo, dùng `docs/ai/work/<task-id>/work.md`. Chọn mã ổn định từ ticket
  hoặc ngày và tên ngắn, ví dụ `20261225-ai-dlc`. Nếu phạm vi chỉ cho phép trả lời, ghi trong phiên.
- Khi cần tách tài liệu thiết kế, quyết định hay kết quả dài, đặt cạnh hồ sơ chính và liên kết từ đó.
  Chỉ tạo file khi có nội dung. Không sao chép log thô, dữ liệu khách hàng, token hay cấu hình bí mật.

## Thông tin cần giữ

| Mục | Ghi gì để có thể kiểm chứng |
|---|---|
| Trạng thái hiện tại | Thời điểm cập nhật, mốc mã nguồn và thay đổi chưa commit liên quan, pha, trạng thái, phần đang làm và bước tiếp |
| Inception | Hành vi cũ và mới, phạm vi loại trừ, mức rủi ro và lý do, nguồn đối chiếu, tiêu chí chấp nhận, phương án đã chọn và phụ thuộc |
| Quyết định | Ai quyết định, lúc nào, căn cứ trong phiên hoặc PR, phạm vi và điều kiện. Ghi cả điều chỉnh hoặc từ chối, giữ lịch sử đã có |
| Construction | Mỗi dòng ứng với một tiêu chí, nêu phần thay đổi, đầu vào, lệnh và thư mục chạy hoặc thao tác, kỳ vọng, kết quả thực, bằng chứng và trạng thái |
| Operations | Phạm vi bàn giao, rủi ro còn lại, điều kiện dừng, cách hoàn tác hoặc đối soát, quyền phát hành và kết quả sau phát hành nếu có |

Không biến giả định thành quyết định của con người. Quyền tự thực hiện đã cấp chỉ có hiệu lực
trong phạm vi cụ thể. Nếu chưa được giao phát hành, ghi rõ chưa phát hành.

## Trạng thái và bằng chứng

- `IN_PROGRESS` khi đang làm hoặc đang sửa theo kết quả kiểm tra.
- `AWAITING_REVIEW` khi cần quyết định của người phụ trách. Nêu rõ phần cần duyệt và tác động.
- `BLOCKED` khi thiếu điều kiện bắt buộc hoặc còn lỗi chặn chưa thể xử lý. Ghi nguyên nhân,
  cách gỡ và các phần độc lập đã làm được.
- `DONE` khi đạt điều kiện bàn giao trong [AGENTS.md](../../AGENTS.md) cho phạm vi đã giao.
  `CANCELLED` khi công việc bị hủy. Ghi những thay đổi còn tồn tại và lý do dừng.

Đánh giá từng kiểm tra riêng. `PASS` cần có kết quả quan sát đúng kỳ vọng. `FAIL` là đã chạy
nhưng kết quả sai. `BLOCKED` là chưa thực hiện được, ghi **chưa xác minh** và điều kiện thiếu.
`NOT_APPLICABLE` chỉ dùng khi có lý do nằm ngoài phạm vi. Một lỗi có sẵn vẫn là `FAIL`.
Nếu lỗi làm mất khả năng xác nhận tiêu chí bắt buộc thì chưa được đóng công việc.

## Tiếp tục sau gián đoạn

Đọc yêu cầu mới nhất, hồ sơ và diff hiện tại, kể cả file mới. Đối chiếu mốc kiểm tra, mã,
dữ liệu thử và cấu hình. Đánh dấu kết quả cũ bị ảnh hưởng, chạy lại đúng phần đó.
Giữ nguyên quyết định còn hiệu lực. Nếu phạm vi thay đổi, quay lại Inception cho phần mới.
Nếu đang dở ở thao tác có tác dụng phụ, kiểm tra trạng thái đã ghi trước khi cân nhắc thử lại.
