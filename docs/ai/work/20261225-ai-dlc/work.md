# Bàn giao hướng dẫn AI-DLC ngày 25/12/2026

**Trạng thái** — `DONE` cho bộ hướng dẫn, pha Operations. Mốc đối chiếu `203f40a` cùng các
file hướng dẫn trong working tree. Người giao việc yêu cầu tự quyết, làm đến khi xong,
bỏ kế hoạch tìm kiếm cũ và giữ nguyên code ứng dụng. Không có quyền phát hành trong nhiệm vụ này.

## Inception

Chọn bản Markdown theo [hướng dẫn AWS Labs](https://github.com/awslabs/aidlc-workflows)
và [workflow profiles](https://github.com/awslabs/aidlc-workflows/blob/main/docs/guide/workflow-profiles.md).
Một FE, nhiều service có hợp đồng và giao dịch phân tán cần đường kiểm tra khác nhau.
Gom việc khảo sát vào Inception, dùng ba pha và điều chỉnh độ sâu theo rủi ro.
Giữ một điểm vào và ba skill có bằng chứng sử dụng trong mã. Không cài runtime hay hook.

## Construction và kiểm chứng

| Tiêu chí bàn giao | Bằng chứng | Kết quả |
|---|---|---|
| AC-1. Hướng dẫn chạy độc lập với máy đã soạn | [AGENTS.md](../../../../AGENTS.md), [CLAUDE.md](../../../../CLAUDE.md) trỏ về nguồn chính, [mục lục](../../README.md). Kiểm tra lại bản dùng chung trong bản sao repo không có dữ liệu chờ cài | `PASS` |
| AC-2. Chọn đúng quy trình và người duyệt | [Hai diễn tập](../../examples.md) phân biệt bug liên quan tiền với tính năng lọc banner. Kiểm tra tiêu chí, quyền thực hiện, điều kiện dừng và cách phục hồi | `PASS` cho diễn tập |
| AC-3. Đối chiếu lệnh và cấu trúc | [Trình kiểm tra](../../check_docs.py), [21 kiểm thử](../../tests/test_check_docs.py), Git diff và kiểm tra YAML của 3 skill cùng 3 tệp trỏ bằng SnakeYAML 2.3 | `PASS` |
| AC-4. Kiểm chứng lệnh ứng dụng mà không sửa ứng dụng | Thử các lệnh trong [commands](../../commands.md) trên bản sao tạm, đối chiếu mã nguồn và ghi cả kết quả lỗi bên dưới | `PASS` cho việc kiểm chứng lệnh |

Đã sao lưu 17 file trước lần hoàn thiện và đối chiếu SHA256. Hai báo cáo thiết lập trước đây
tham chiếu bản sao trên máy cá nhân, chứa kết quả đã cũ. Giữ chúng trong bản sao lưu và thay bằng
biên bản này. Không đưa bản sao hoặc thông tin riêng của máy vào bộ dùng chung.

### Kết quả ứng dụng tại thời điểm bàn giao

Dùng mã nguồn được Git quản lý và dependency FE sẵn có, bỏ qua cấu hình môi trường riêng,
không khởi động các service thật. Đây là kết quả của bản sao kiểm tra, không bảo đảm cho môi trường khác.

| Phép thử | Quan sát |
|---|---|
| JDK 17, Gradle offline, toàn bộ test với `--continue` | `FAIL`. 95 test, 94 đạt, 1 lỗi assertion, không bỏ qua. Catalog 43/43, order 16/16, payout 13/13, promotion 9/9, seller 12/12, cart 1/2 |
| Chạy riêng lớp và module cart | `FAIL`. `CartServiceImplTest.ignoresClientPriceAndUsesCatalogPriceStockAndSellerSnapshot` kỳ vọng 250001.0 nhưng nhận 2.0. Xem [tình huống giỏ hàng](../../examples.md) |
| Chạy lại nhóm catalog, promotion, seller và nhóm order, payout | Gradle thành công, các task test báo `UP-TO-DATE`. Không đếm thêm lượt test |
| FE development | `PASS` cho HTTP 200 ở `/` trên loopback cổng 6688, có Vite client. Đã dừng tiến trình thử |
| FE build | `PASS` với cảnh báo font Inter chưa phân giải khi build và chunk lớn |
| FE build:stage | `FAIL` tại `tsc -b`, gồm TS2307 ở import Vue, TS2339 với `LOGIN` trong request.ts và TS2305 với `login` trong authentication.action.ts. Chưa tới bước Vite stage |

## Operations

Không sửa lỗi ứng dụng trong nhiệm vụ tài liệu. Hai nhóm lỗi trên cần được theo dõi riêng trước
khi kết luận ứng dụng đủ điều kiện phát hành. Kiểm thử E2E, DB, Kafka, chỉ mục thật, thanh toán,
CI bên ngoài và tự nhận skill của công cụ **chưa xác minh**. Trình kiểm tra skill của công cụ
thiếu PyYAML nên đã dùng SnakeYAML và các kiểm thử của repo để xác thực metadata.
Không deploy, seed, replay hoặc gửi email.

Có thể sử dụng ngay từ [trang bắt đầu](../../README.md). Khi cần hoàn tác, dùng manifest của đúng
lần sao lưu, so diff hiện tại, khôi phục từng file đã có và chỉ gỡ file mới thuộc đợt đó sau khi
xác định không có thay đổi tiếp theo. Kiểm tra lại liên kết và trạng thái Git. Giữ bản sao lịch sử
và giữ nguyên yêu cầu bỏ kế hoạch tìm kiếm cũ.
