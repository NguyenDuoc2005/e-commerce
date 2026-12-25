# Bản đồ mã nguồn marketplace

Đi từ hành vi cần thay đổi tới tuyến thật, service sở hữu, dữ liệu và bên gọi. Bảng dưới chọn
điểm vào và lớp test để đọc trước. Đối chiếu lại source khi bắt đầu việc mới.

## Cấu trúc và thứ tự đọc

- [Frontend](../../FE/package.json) dùng Vue 3, TypeScript và Vite.
  Theo [router](../../FE/src/routes/router.ts) → [pages](../../FE/src/pages) →
  [API client](../../FE/src/services/api) → [URL](../../FE/src/constants/url.ts) và
  [request](../../FE/src/services/request.ts). Xác định client thực tế từ import.
  Dùng [layout](../../FE/src/layout), [components](../../FE/src/components) và
  [EditorConfig](../../FE/.editorconfig) với 2 dấu cách, LF, tối đa 100 ký tự cho Vue/TS.
- [Danh sách module](../../backend-microservice/settings.gradle) và
  [build gốc](../../backend-microservice/build.gradle) xác định 11 ứng dụng Spring Boot 3.4.4,
  Spring Cloud 2024.0.1, Java 17 và một thư viện. [Wrapper](../../backend-microservice/gradle/wrapper/gradle-wrapper.properties)
  dùng Gradle 9.3.0. `discovery-server` cung cấp Eureka. Đối chiếu tên đích trong Feign và gateway.
- Theo controller → request/response hoặc DTO → service → repository, entity và SQL.
  Xem thêm `JdbcTemplate` ở order. Đọc cấu hình và migration của đúng module. Khi đổi API
  truy ngược tất cả nơi gọi, gồm FE. Khi đổi sự kiện đọc cả publisher và consumer.

## Xác thực và phân quyền

Đối chiếu [route của api-gateway](../../backend-microservice/api-gateway/src/main/resources/application.yml),
[AdminAuthorizationFilter](../../backend-microservice/api-gateway/src/main/java/com/ecommerce/gateway/security/AdminAuthorizationFilter.java) và `SecurityConfig` của service nhận.
Bộ lọc gateway bỏ qua kiểm tra vai trò với `OPTIONS`. Trên các tuyến dưới đây, kiểm tra JWT
`tokenType=ACCESS` và dùng identity do gateway thiết lập sau khi loại header do client gửi.

| Tuyến qua gateway | Điều kiện trong bộ lọc |
|---|---|
| `/api/v1/admin` và tuyến con, `/api/v1/notifications/email` | `ADMIN` |
| `/api/v1/seller` và tuyến con | `SELLER`, có `sellerId` và shop hoạt động |
| `/api/v1/buyer` và tuyến con, `/api/orders/…` | `USERS`, ngoại lệ callback `/api/orders/vnpay-return` phải kiểm riêng |

Trong `common-lib`, [TrustedRequestFilter](../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/security/TrustedRequestFilter.java)
kiểm `X-Gateway-Token` trên tuyến được bảo vệ, `X-Internal-Service-Token` trên `/internal/**`.
Riêng endpoint email chấp nhận một trong hai tại bộ lọc này. Feign dùng
[InternalServiceTokenInterceptor](../../backend-microservice/common-lib/src/main/java/com/ecommerce/common/security/InternalServiceTokenInterceptor.java). Kiểm tra đăng ký filter,
`X-User-Id`, `X-Seller-Id` và chủ sở hữu trong service. Không suy quyền từ tên URL.

## Nghiệp vụ, điểm vào và test

| Module | Điểm vào cần đọc | Lớp test hoặc giới hạn |
|---|---|---|
| `auth-service` | [AuthController](../../backend-microservice/auth-service/src/main/java/com/ecommerce/auth/controller/AuthController.java) xử lý login và refresh | Chưa thấy test Java trong module |
| `user-service` | [ProfileController](../../backend-microservice/user-service/src/main/java/com/ecommerce/user/controller/ProfileController.java) dùng `/api/v1/permitall/profile` | Kiểm tra quyền theo từng thao tác, chưa thấy test Java |
| `cart-service` | [CartController](../../backend-microservice/cart-service/src/main/java/com/ecommerce/cart/controller/CartController.java) → [CartServiceImpl](../../backend-microservice/cart-service/src/main/java/com/ecommerce/cart/service/impl/CartServiceImpl.java) | `CartServiceImplTest` kiểm giá snapshot và thiếu tồn |
| `catalog-service` | [PublicCatalogController](../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/controller/PublicCatalogController.java), [CatalogProductService](../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/service/CatalogProductService.java), [mapping](../../backend-microservice/search-pipeline/elasticsearch) | `CatalogProductAttributeRulesTest`, `ProductAggregateValidatorTest`, `ProductSchemaContractTest`, `InternalVariantSnapshotContractTest` và [nhóm search](skills/catalog-search/SKILL.md) |
| `promotion-service` | [VoucherServiceImpl](../../backend-microservice/promotion-service/src/main/java/com/ecommerce/promotion/service/impl/VoucherServiceImpl.java), [FlashSaleService](../../backend-microservice/promotion-service/src/main/java/com/ecommerce/promotion/service/FlashSaleService.java) | `VoucherServiceImplTest`, `FlashSaleServiceTest`, `CatalogClientContractTest` |
| `order-service` | [CheckoutController](../../backend-microservice/order-service/src/main/java/com/ecommerce/order/controller/CheckoutController.java), [SellerOrderServiceImpl](../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/impl/SellerOrderServiceImpl.java), [DisputeService](../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/DisputeService.java) | `CatalogClientContractTest`, `SellerOrderSoldCountTest`, `DisputeServiceTest` và [nhóm checkout](skills/checkout-payout/SKILL.md) |
| `payout-service` | [OrderEventsConsumer](../../backend-microservice/payout-service/src/main/java/com/ecommerce/payout/service/OrderEventsConsumer.java) → [PayoutService](../../backend-microservice/payout-service/src/main/java/com/ecommerce/payout/service/PayoutService.java) | `OrderEventsConsumerTest`, `PayoutServiceLifecycleTest`, `PayoutServiceDisputeAdjustmentTest`, `EventReplayServiceTest`, `PayoutDltReconciliationJobTest` |
| `seller-service` | [SellerController](../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/controller/SellerController.java), [PlatformBannerController](../../backend-microservice/seller-service/src/main/java/com/ecommerce/seller/controller/PlatformBannerController.java), [FE banner](../../FE/src/pages/admin/banner/PlatformBanners.vue) | `ChatServiceTest`, `ReportServiceTest`, `ReviewModerationTest`. Chưa thấy test riêng cho banner |
| `notification-service` | [EmailEventConsumer](../../backend-microservice/notification-service/src/main/java/com/ecommerce/notification/messaging/EmailEventConsumer.java) nhận và gửi email | Chưa thấy chống lặp ngay trong consumer này hoặc test Java trong module |

Test nằm ở `src/test/java` của từng module. Chưa thấy test Java riêng cho gateway, discovery
và common-lib. Test trùng tên ở order và promotion cần được kiểm tra ở cả hai module.
Dùng [lệnh theo phạm vi](commands.md) và đọc assertion trước khi kết luận.

## Những điểm dễ hiểu nhầm

- Giá ở nhánh thêm dòng mới của giỏ hàng còn lấy từ request. Checkout còn phép tính dùng
  `double`. Xem [ví dụ tái hiện](examples.md). Quy tắc về tiền trong AGENTS là tiêu chí review.
- [Kiến trúc cũ](../../ARCHITECTURE.md) và [báo cáo hệ thống](../../HE_THONG_HIEN_TAI_MARKETPLACE.md)
  có giá trị lịch sử. Dùng settings và source để xác định module, đặc biệt seller và payout.
- Đối chiếu [README frontend](../../FE/README.md) với package.json trước khi chạy lint hay type-check.
  [README backend](../../backend-microservice/README.md) còn đường dẫn `BE/`. Xem
  [runner](../../backend-microservice/start-backend.ps1) và [Compose](../../backend-microservice/docker-compose.yml)
  để xác định service và cổng local. Đọc [hướng dẫn migration catalog](../../backend-microservice/catalog-service/src/main/resources/db/migration/manual/README.md)
  trước khi lập kế hoạch đổi schema.
- Chưa thấy cấu hình CI trong repo, quy ước MapStruct, Testcontainers hay plugin Checkstyle,
  Spotless, PMD hoặc JaCoCo trong Gradle đã khảo sát. CI bên ngoài và quy trình production
  **chưa xác minh**.
