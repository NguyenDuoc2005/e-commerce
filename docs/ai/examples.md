# Hai tình huống đi hết quy trình

Đây là diễn tập trên giấy để kiểm tra [cách chọn quy trình](workflow.md). Chỉ kết quả chạy
trên mã hiện có được ghi là đã quan sát. Chưa sửa giỏ hàng hoặc triển khai tính năng banner.
Các bước duyệt bên dưới là tình huống giả định.

## 1. Bug giỏ hàng lấy giá client khi thêm dòng mới

**Inception.** Người mua gửi `POST /api/v1/buyer/cart`. [CartController](../../backend-microservice/cart-service/src/main/java/com/ecommerce/cart/controller/CartController.java)
gán khách hàng từ `X-User-Id`. Trong [CartServiceImpl](../../backend-microservice/cart-service/src/main/java/com/ecommerce/cart/service/impl/CartServiceImpl.java),
`createCartDetail` dùng giá request khi tạo dòng, nhưng dùng giá catalog khi cộng vào dòng cũ.
Lỗi nằm ở một service nhưng liên quan tiền nên đi luồng **rủi ro cao**.
Đề xuất tính từ snapshot ở cả hai nhánh, giữ quyền người mua và thông tin shop.
Trước khi sửa, trình cách xử lý chính xác số tiền khi lưu qua kiểu dữ liệu hiện hữu.

| Tiêu chí | Dữ liệu và điều cần chứng minh | Bằng chứng hiện có |
|---|---|---|
| AC-1 | Giá catalog 125000.50, tồn 10, số lượng 2, client gửi giá 1. Dòng mới phải có giá 250001.0 và đúng shop | `FAIL` trong [CartServiceImplTest](../../backend-microservice/cart-service/src/test/java/com/ecommerce/cart/service/impl/CartServiceImplTest.java). Nhận 2.0, chưa đi qua assertion shop sau đó |
| AC-2 | Tồn 1, yêu cầu 2. Không lưu dòng | `PASS` với `doesNotSaveCartDetailWhenRequestedQuantityExceedsStock` |
| AC-3 | Tăng dòng cũ. Giá tính từ snapshot và tổng số lượng, không lưu khi cộng dồn vượt tồn | Cần bổ sung kiểm tra, **chưa xác minh** |

**Construction dự kiến.** Chạy lại [test theo lớp rồi module](commands.md), sửa ở cart sau khi
được duyệt, giữ assertion giá và thêm trường hợp client không gửi giá. Kiểm tra nếu đổi kiểu tiền
có ảnh hưởng schema hoặc JSON. Điều kiện `productVariant.quantity() <= quantity` còn từ chối mua
đúng bằng tồn. Tách quyết định nghiệp vụ này để tránh vô tình thay đổi quy tắc tồn khi sửa giá.

**Operations dự kiến.** Kiểm tra giá hiển thị sau khi tải lại, đối chiếu với snapshot lúc checkout.
Nếu phát hiện lệch tiền, dừng phát hành và đối soát các dòng đã lưu. Quay lui code không sửa dữ liệu cũ.
Kết luận cho bug hiện tại là chưa đạt AC-1. Không đóng bug bằng kết quả build frontend.

## 2. Tính năng nhỏ lọc banner quản trị theo vị trí

**Inception.** Giả sử yêu cầu gồm cả lọc phía server và bộ lọc trên màn hình quản trị.
[PlatformBannerController](../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/controller/PlatformBannerController.java) hiện trả `data` từ `list()` cho
`GET /api/v1/admin/banners`. [PlatformBannerService](../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/service/PlatformBannerService.java) đã lọc `position`
ở API công khai, kèm trạng thái và thời gian. Admin cần thấy cả banner ẩn hoặc chưa tới lịch.
Chọn tham số tùy chọn trên API admin để client cũ vẫn hoạt động. Không đổi schema, API công khai,
quyền hay hợp đồng nội bộ giữa các service. Đây là **tính năng**.

| Tiêu chí đề xuất | Cách kiểm tra dự kiến |
|---|---|
| AC-1 | Không gửi `position` hoặc gửi chuỗi trắng thì trả danh sách cũ, giữ `sortOrder` tăng rồi `createdAt` giảm và cấu trúc `data` |
| AC-2 | Lọc `HOME_HERO` không phân biệt hoa thường. Cả banner ẩn cùng vị trí vẫn có mặt. Không khớp trả mảng rỗng |
| AC-3 | API công khai giữ bộ lọc active và thời gian. Trên tuyến admin, thiếu token trả 401 và sai vai trò trả 403 qua gateway |
| AC-4 | Chọn, xóa và đổi bộ lọc nhanh. Kết quả cuối đúng lựa chọn, có trạng thái rỗng và lỗi. Sau lưu hoặc xóa vẫn giữ bộ lọc |

**Điểm duyệt.** Trình bốn tiêu chí và việc hỗ trợ client cũ. Nếu chưa có quyết định thực hiện,
bước kế tiếp là `AWAITING_REVIEW`. Không coi ví dụ này là quyền sửa ứng dụng.

**Construction dự kiến.** Làm phần seller trước, thêm test cho danh sách admin và hồi quy public.
Sau đó truyền tham số qua [getAdminBanners](../../FE/src/services/api/admin/banner.api.ts)
và [fetchBanners](../../FE/src/pages/admin/banner/PlatformBanners.vue). Chạy test seller, build FE,
kiểm tra qua gateway bằng tài khoản thử, ghi ảnh và kết quả từng tiêu chí. Các test banner
và tương tác trình duyệt này **chưa xác minh**.

**Operations dự kiến.** Trình kết quả để duyệt. Khi được phép phát hành, cập nhật server trước FE.
So sánh danh sách mặc định và kết quả có lọc bằng tài khoản quản trị. Nếu lệch, quay lui FE trước
để ngừng gửi tham số, rồi đánh giá quay lui server. Giữ nguyên dữ liệu banner.
