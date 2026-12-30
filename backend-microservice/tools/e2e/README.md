# Kiểm thử E2E

E2E (end-to-end) kiểm tra một luồng đi qua nhiều thành phần thật: frontend hoặc API,
gateway, service và database. Khác với unit test dùng mock, E2E cần stack local và dữ
liệu phù hợp. Giữ từng flow riêng để dễ đọc và sửa; tất cả gọi qua `dev.ps1` ở gốc backend.

Chạy từ thư mục gốc repo:

```powershell
# Liệt kê các flow, không chạy kiểm thử.
.\backend-microservice\dev.ps1 e2e

# Kiểm tra health, search, đăng nhập demo, quyền xem lịch sử chatbot và route frontend.
.\backend-microservice\dev.ps1 e2e -Flow smoke

# Xem lệnh sẽ gọi, chưa chạy hay ghi dữ liệu.
.\backend-microservice\dev.ps1 e2e -Flow full -FlowParameters @{Label='CLEAN1'} -Plan
```

| Flow | Phạm vi |
|---|---|
| `smoke` | Kiểm tra nhanh stack demo; không tạo đơn, seed hoặc restart service. |
| `registration` | Đăng ký, đăng nhập và duyệt seller. |
| `catalog` | Sản phẩm, biến thể và truy vấn công khai. |
| `cart` | Thêm, sửa và xóa giỏ hàng. |
| `checkout` | Giá do server xác nhận, COD, callback VNPay local và chống xử lý lặp. |
| `order-payout` | Vòng đời đơn và khoản chi trả. |
| `promotion` | Voucher và chương trình khuyến mãi. |
| `social` | Đánh giá và tương tác buyer/seller. |
| `dispute` | Tranh chấp và xử lý đơn liên quan. |
| `report` | Báo cáo vi phạm. |
| `admin` | Các thao tác quản trị. |
| `full` | Điều phối các flow nghiệp vụ; còn tạm dừng seller/cart và Kafka Connect. |

Các flow ngoài `smoke` **ghi dữ liệu kiểm thử**, có thể đổi tồn kho, đơn và payout.
Chỉ chạy khi đã chủ động chọn môi trường thử. `full` dùng runtime demo từ `dev.ps1 up`
để restart service với cùng token; không dùng cho môi trường production.

Tham số riêng nằm trong `param(...)` đầu mỗi file `e2e-*-flow.ps1`. Truyền bằng
`-FlowParameters @{TênThamSố='giá trị'}`. Một số flow phụ thuộc kết quả hoặc tài khoản
của flow khác; các ID mặc định và tổng tiền kỳ vọng thuộc fixture cũ. `-Plan` chỉ xác
nhận lệnh đích, không xác nhận fixture hay kết quả nghiệp vụ. `CLEAN1`/`CLEAN2` là nhãn
dữ liệu kiểm thử, không yêu cầu runner xóa hoặc reset database.

Xem [công cụ backend](../README.md) và [dữ liệu demo](../demo_seed/README.md).
