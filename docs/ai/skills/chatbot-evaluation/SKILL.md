---
name: chatbot-evaluation
description: "Dùng khi kiểm thử chatbot buyer, đối chiếu contract Claude và OpenAI bằng LLM giả, đánh giá an toàn hoặc so sánh chất lượng trả lời tiếng Việt."
---

# Kiểm thử và so sánh chatbot

## Khi dùng

Dùng khi sửa prompt, tool, adapter, giới hạn, quyền hội thoại hoặc đánh giá chất lượng.
Đọc [AGENTS.md](../../../../AGENTS.md), [AC](../../work/20261229-chatbot-service/work.md),
[ma trận kiểm thử](../../work/20261229-chatbot-service/testing.md) và
[bộ câu tiếng Việt](../../work/20261229-chatbot-service/evaluation-vi.md).
Nếu thay đổi ứng dụng, kết hợp [chatbot-service](../chatbot-service/SKILL.md).

## Các bước

1. Chốt AC, đợt bật, commit, model, SDK, prompt, ngân sách và bộ fixture. Ghi rõ chỉ review
   tài liệu, chạy offline, tích hợp hạ tầng hay so sánh có phí. Không dùng kết quả nhóm này
   thay bằng chứng nhóm khác. Khi chưa có code, chỉ kiểm tính nhất quán của tài liệu.
2. Dựng đồng hồ giả, buyer A/B, kho riêng và transport giả từ [ADR](../../work/20261229-chatbot-service/adr.md).
   Cấm mạng ngoài. Cùng một ý định qua cả hai adapter phải giữ đúng call ID, schema,
   loại lỗi, số vòng, usage và kết thúc stream. Cần kiểm request outbound thật ở lớp
   transport giả. Không chỉ thay câu trả lời của core.
3. Đưa dấu nhận biết tổng hợp cho ID, điện thoại, địa chỉ và secret vào các trường cấm.
   So khớp input cho model, phản hồi, lịch sử lượt sau, log và SSE. Thử header giả,
   xóa chéo buyer, quá hạn 30 ngày, lặp khóa khi tranh suất thứ 20 và yêu cầu vòng 6.
   Kiểm riêng shop bị khóa, sai SKU, 503, 6 đơn gốc và tên hàng chứa chỉ dẫn.
4. Với đơn, kiểm **đúng tập khóa** `code, status, date, productNames, total` trên mỗi đơn
   và nội dung chuỗi đã lọc. Từ chối danh sách quá 5, tổng cộng lặp do nhiều shop, nhầm
   trạng thái, hoặc ID biến thể bị đưa vào tên. Không dùng thông tin lần trước thay tool.
5. Chấm từng ID theo [phương pháp](../../work/20261229-chatbot-service/testing.md#đánh-giá-chất-lượng).
   Tách lỗi P0, kết quả không áp dụng, chưa chạy và dữ liệu thiếu. Báo mẫu số, ca chênh lệch,
   độ trễ và token. Chỉ so sánh chất lượng model thật với dữ liệu giả, quyền chạy và
   trần chi phí cụ thể. Ghi số lần chạy và tham số khác nhau giữa hai hãng.
6. Đối chiếu [review P0/P1](../../review.md). Báo lệnh, môi trường, kỳ vọng, thực tế
   đã lọc và cách tái hiện theo [hồ sơ](../../task-record.md). Một vi phạm quyền, rò rỉ,
   bịa dữ kiện nghiệp vụ hoặc gọi tool ngoài quyền là lỗi chặn.

## Lệnh kiểm tra

Từ gốc repo cho nhiệm vụ tài liệu

```powershell
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p "test_*.py"
git status --short --untracked-files=all
```

Từ `backend-microservice/chatbot-service/` **sau khi triển khai** các nhóm test tương ứng

```powershell
python -m pytest -q --strict-markers -m "adapters and not integration and not live"
python -m pytest -q --strict-markers -m "evaluation and not integration and not live"
python -m pytest -q --strict-markers -m "not integration and not live"
```

## Điều cấm

Không gửi dữ liệu thật cho hãng, dùng key thật trong test offline, kích hoạt giao dịch,
tự chạy lại test tính phí, giảm tiêu chí sau khi biết kết quả, cộng điểm bù lỗi P0 hoặc
kết luận model tốt hơn từ fixture. Không ghi PASS khi không có test được chọn.
