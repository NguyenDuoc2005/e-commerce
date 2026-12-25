# Bản sao và tệp chờ cài

Bộ chính dùng ngay qua [AGENTS.md](../AGENTS.md) và [docs/ai](../docs/ai/README.md).
Sandbox chặn ghi vào thư mục sao lưu ở home và chỉ cho đọc `.agents/` tại gốc.
Các đích dưới đây tính từ gốc repo, trừ đường dẫn bắt đầu bằng `$HOME`.

| Nội dung trong `ai-docs-pending/` | Đích cần chép khi có quyền |
|---|---|
| `backups/` với nguyên tên từng thư mục con | `$HOME/ai-docs-backup/` |
| `.agents/skills/backend-contract/SKILL.md` | `.agents/skills/backend-contract/SKILL.md` |
| `.agents/skills/catalog-search/SKILL.md` | `.agents/skills/catalog-search/SKILL.md` |
| `.agents/skills/checkout-payout/SKILL.md` | `.agents/skills/checkout-payout/SKILL.md` |

Bản ngay trước lần hoàn thiện là `backups/e-commerce-20261225-151451-final/`, có `manifest.json`
để đối chiếu SHA256. Bản AGENTS ban đầu ở `backups/e-commerce-20261225-144142/`.
Bản kế hoạch tìm kiếm đã bỏ theo yêu cầu nằm trong `backups/e-commerce-20261225-145341-remove-search-plan/`.
Giữ nguyên các bản trung gian. Không coi bản cũ là hướng dẫn hiện hành.

Ba tệp chờ cài chỉ trỏ về nguồn trong `docs/ai/skills/`. So sánh trước khi chép, không ghi đè
tệp khác nội dung. Khi cài xong, chạy [kiểm tra tài liệu](../docs/ai/commands.md) và mở phiên
mới để xác nhận công cụ nhận đúng skill. Tự nhận skill hiện **chưa xác minh**.
