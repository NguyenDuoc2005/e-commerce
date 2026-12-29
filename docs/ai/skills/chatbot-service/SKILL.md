---
name: chatbot-service
description: "Dùng khi thiết kế hoặc triển khai chatbot buyer bằng FastAPI trong marketplace, thêm tool, đổi adapter LLM, dữ liệu hội thoại, SSE, quyền hoặc runner Python."
---

# Chatbot buyer và công cụ nghiệp vụ

## Khi dùng

Áp dụng cho `backend-microservice/chatbot-service/` và đường vào `/api/v1/buyer/chatbot/**`.
Chat buyer–seller ở `seller-service` là luồng riêng. Đọc [AGENTS.md](../../../../AGENTS.md),
[hồ sơ và phạm vi duyệt](../../work/20261229-chatbot-service/work.md) cùng [quy trình](../../workflow.md).
Hồ sơ hiện là thiết kế. Kiểm tra file thật và quyền được giao trước khi triển khai.

## Các bước

1. Xác định đợt và [unit](../../work/20261229-chatbot-service/units.md), điều kiện chấp nhận,
   dữ liệu đi ra ngoài, đường lỗi và cách tắt thay đổi. Nếu chỉ giao tài liệu, giữ nguyên
   Python, Java, FE, lockfile, migration, runner và cấu hình.
2. Đọc [thiết kế](../../work/20261229-chatbot-service/design.md) và đối chiếu gateway,
   [filter](../../../../backend-microservice/api-gateway/src/main/java/com/ecommerce/gateway/security/AdminAuthorizationFilter.java),
   [TrustedRequestFilter](../../../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/security/TrustedRequestFilter.java)
   và API đích. Đổi hợp đồng thì dùng thêm [backend-contract](../backend-contract/SKILL.md).
   Chưa có `SECURITY_GATEWAY_TOKEN` hợp lệ phải dừng trước bind. Mọi route bảo vệ kiểm
   `X-Gateway-Token`, `X-User-Id` và owner của từng hội thoại kể cả SSE và replay.
3. Với vòng đời Python, theo [runbook](../../work/20261229-chatbot-service/runbook.md).
   Chạy riêng ngoài Gradle, chỉ bật với `-WithChatbot`. Kiểm cả khi tắt cờ, cổng 8092 bận,
   mất heartbeat, migration sai phiên bản và dừng đúng tiến trình. Thay đổi lưu trữ phải
   giữ quyền xóa, mốc 30 ngày, job dọn và chống ghi lại sau xóa.
4. Khi sửa adapter, đối chiếu lại tài liệu hãng và phiên bản trong [ADR](../../work/20261229-chatbot-service/adr.md).
   Chuyển đổi trong adapter, không để SDK đi vào core. Giữ mặc định đã duyệt, mọi giới hạn
   kể cả khi retry và kiểm tra usage ở cuối stream.
5. Khi thêm tool, thực hiện các bước dưới đây. Gắn AC và ca âm trước khi mở tool.
   Cuối cùng dùng [chatbot-evaluation](../chatbot-evaluation/SKILL.md) và ghi bằng chứng
   thực tế, giới hạn và rollback theo [mẫu](../../task-record.md).

## Thêm một tool

- Xác định câu hỏi cần trả lời, schema đầu vào đóng, quyền, endpoint GET cố định, nguồn
  sự thật, hạn thời gian, tập trường cho LLM và phản ứng khi không có dữ liệu. Không tạo
  tool nếu tool hiện có giải quyết cùng ý định. Chỉ đăng ký ở đợt cho phép.
- Ràng buộc tham số với ý định buyer. Service giữ quyền, header và địa chỉ. Thử tham số
  thừa, ID khác chủ, dữ liệu chèn lệnh, body quá lớn và kết quả cũ. Hành vi khi lỗi phải
  phân biệt rỗng, bị từ chối và không xác minh được.
- Với sản phẩm, xem [catalog-search](../catalog-search/SKILL.md). Ghép shop `APPROVED`
  qua batch, kiểm màu, cỡ, giá Decimal và lượng tồn trên cùng SKU. Với đơn, Bearer chỉ đến
  gateway đọc đơn của chính buyer. Tối đa 5 đơn gần nhất hoặc một mã, chỉ chiếu năm trường
  theo [hợp đồng](../../work/20261229-chatbot-service/design.md#đơn-của-chính-buyer).
- Giữ 20 tin/người/ngày mặc định, không quá 5 vòng tool, không thực thi JSON dở hoặc call
  lặp. Bổ sung fixture cho cả hai adapter, kiểm output thật trước SSE, log và DB.
  Ghi cách tắt tool độc lập khi có lỗi.

## Kiểm tra

Từ gốc repo, chạy kiểm tra tài liệu ngay khi sửa skill.

```powershell
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p "test_*.py"
git diff --check
git diff --cached --check
```

Khi service và marker đã tồn tại, từ thư mục chatbot dùng các lệnh dự kiến sau.
Chọn thêm marker đúng unit. Thiếu test hoặc điều kiện tích hợp bắt buộc thì ghi `BLOCKED`.

```powershell
python -m pytest -q --strict-markers -m "not integration and not live"
python -m pytest -q --strict-markers -m "(boundary or limits or adapters) and not integration and not live"
```

## Điều cấm

Không nhận danh tính từ client hoặc model. Không dùng bí mật dự phòng, đọc DB service khác,
đăng ký URL tùy ý, thêm tool ghi giao dịch, nhúng key vào lệnh, log hoặc prompt, đưa raw
tool vào lịch sử, hoặc gọi model trả phí để chạy unit test. Không biến duyệt tài liệu
thành quyền viết code, nạp dữ liệu, khởi động stack hay deploy.
