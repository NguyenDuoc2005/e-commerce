---
name: backend-contract
description: "Dùng khi sửa API, DTO, Feign hoặc snapshot giữa các module của marketplace. Theo dấu bên cung cấp, bên gọi, xác thực, quyền sở hữu và tương thích."
---

# Thay đổi hợp đồng API

## Khi dùng và đầu vào

Dùng khi thay đổi đường dẫn, tham số, payload, kiểu dữ liệu hoặc lỗi mà một bên khác phụ thuộc.
Cần biết hành vi, người gọi, service sở hữu, tiêu chí chấp nhận và phạm vi được phép kiểm tra.
Tra [bản đồ](../../repository-map.md) và phân loại theo [quy trình](../../workflow.md).

## Các bước

1. Từ route và controller xác định method, tiền tố lớp, mapping phương thức, validation, mã HTTP,
   cấu trúc phản hồi và lỗi. Với API nội bộ, ghép cả `path` của Feign với mapping. Tìm bên gọi
   theo URL, tên phương thức và kiểu dữ liệu, kể cả alias cũ và client FE.
2. Kiểm tra `SecurityConfig`, bộ lọc gateway, header do hệ thống cấp và chủ sở hữu tại service.
   Giữ token nội bộ và giới hạn dữ liệu trả về. Không dùng chung entity hoặc đọc DB của bên khác.
3. Ghi khác biệt trước và sau cho mỗi trường. Nêu kiểu, bắt buộc hay tùy chọn, giá trị thiếu,
   số thập phân, ý nghĩa nghiệp vụ và cách phiên bản cũ phản ứng. Nếu không tương thích,
   bổ sung hỗ trợ phía nhận trước, chuyển bên gọi rồi mới gỡ hợp đồng cũ khi có bằng chứng.
4. Sau bước duyệt tương ứng, sửa đúng các phía bị tác động. Cập nhật test hợp đồng, kiểm tra
   cả việc giải mã dữ liệu và hành vi khi thiếu trường, sai quyền hoặc bên cung cấp trả lỗi.

## Ví dụ đối chiếu biến thể

- [InternalCatalogController](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/controller/InternalCatalogController.java) có `GET /internal/catalog/product-variants/{variantId}`
  và `/internal/catalog/product-details/{variantId}`. Cả hai gọi `variantSnapshot`.
  Đọc dữ liệu thực trả về kể cả khi phương thức khai báo `Object`.
- [CatalogVariantSnapshot](../../../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/catalog/CatalogVariantSnapshot.java) có `categoryId`, `sellerId`, danh sách `selections`,
  `salePrice` kiểu `BigDecimal`, `quantity` kiểu `Integer` và `status`. Constructor cũ có thể
  để `categoryId` bằng null. Thử cả dữ liệu thiếu trường và dữ liệu mới.
- Đối chiếu CatalogClient của [cart](../../../../backend-microservice/cart-service/src/main/java/com/ecommerce/cart/client/CatalogClient.java),
  [order](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/client/CatalogClient.java)
  và [promotion](../../../../backend-microservice/promotion-service/src/main/java/com/ecommerce/promotion/client/CatalogClient.java)
  dùng `/product-variants/{id}`. Kiểm cả [seller](../../../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/client/CatalogClient.java)
  dùng `/product-details/{id}`. Không thay đồng loạt mọi URL chỉ vì cùng dữ liệu.

## Kiểm tra và bàn giao

Chọn [lệnh theo module](../../commands.md). Với snapshot, đọc `InternalVariantSnapshotContractTest`
ở catalog, `CatalogClientContractTest` ở cả [order](../../../../backend-microservice/order-service/src/test/java/com/ecommerce/order/client/CatalogClientContractTest.java)
và [promotion](../../../../backend-microservice/promotion-service/src/test/java/com/ecommerce/promotion/client/CatalogClientContractTest.java),
`CartServiceImplTest` ở cart.
Kiểm tra kiểu bằng reflection chỉ bảo vệ một phần hợp đồng. Cần thêm bằng chứng về JSON, quyền
và logic sử dụng nếu phần đó thay đổi. Báo kết quả theo từng bên, thứ tự cập nhật,
điều kiện quay lui và những tích hợp **chưa xác minh**.
