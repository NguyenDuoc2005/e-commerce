---
name: checkout-payout
description: "Dùng khi thay đổi tính tiền, COD, VNPay, saga đơn hàng, tranh chấp hoặc chi trả qua Kafka. Kiểm tra nguồn giá, khóa chống lặp, bù trừ và đối soát."
---

# Checkout, bù trừ và chi trả

## Khi dùng và đầu vào

Ghi phương thức thanh toán, vai trò, giỏ hàng thử theo shop, tồn, voucher, trạng thái đơn,
sự kiện và số tiền kỳ vọng. Chọn các bước bị tác động. Áp dụng [mức rủi ro cao](../../workflow.md)
cho thay đổi nghiệp vụ. Không tạo đơn thật, hoàn tiền hoặc replay để kiểm tra tài liệu.

## 1. Xác định chủ sở hữu và nguồn tiền

- Từ [CheckoutView.vue](../../../../FE/src/pages/users/checkout/CheckoutView.vue) và
  [client thanh toán](../../../../FE/src/services/api/permitall/thanhtoan/thanhtoan.api.ts)
  tới `POST /api/orders/create` trong [CheckoutController](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/controller/CheckoutController.java).
  Controller gán customer từ `X-User-Id`. Kiểm tra cả gateway và chủ sở hữu dữ liệu.
- Theo `prepareAuthoritativeTotals` và `requireApplicableVoucher` trong
  [CheckoutServiceImpl](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/impl/CheckoutServiceImpl.java). Đối chiếu snapshot từng dòng, nhóm theo shop,
  trạng thái, số lượng, đơn giá, ưu đãi và tổng. Thử giá giả, hết tồn, voucher hết lượt,
  giới hạn giảm và làm tròn. Nếu đổi snapshot, dùng [skill hợp đồng](../backend-contract/SKILL.md).

## 2. Phân biệt nhánh thanh toán

| Nhánh | Điểm cần kiểm tra |
|---|---|
| COD `TIEN_MAT` | Thiếu `Idempotency-Key` trả 400. Theo [CheckoutIdempotencyCoordinator](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/CheckoutIdempotencyCoordinator.java). Cùng khách và khóa đang xử lý trả 409. Khi đã hoàn thành, đọc lại phản hồi theo ID đơn đã lưu. Thử gửi đồng thời và thử lại sau lỗi. |
| `VNPAY` | Kiểm tra khởi tạo và callback `/api/orders/vnpay-return` riêng. Đọc xác minh chữ ký, số tiền, mã đơn và trạng thái trước `commitPaidOrderSideEffects`. Thử callback sai, trùng, đến muộn và khi một bước đã thành công. Không suy cơ chế COD sang VNPay. |
| Giá trị khác | Đọc nhánh cuối của controller. Không mặc định mọi giá trị đều qua coordinator. |

Với COD, đối chiếu [OrderCheckoutSagaExecutor](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/OrderCheckoutSagaExecutor.java), [OrderSagaStepStatus](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/entity/OrderSagaStepStatus.java)
và [OrderSagaReconciliationJob](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/OrderSagaReconciliationJob.java). Mô phỏng lỗi sau `STOCK_DEDUCTED`,
`VOUCHER_APPLIED` và `CART_CLEARED` khi bước đó áp dụng. Ghi bước đã hoàn tất, trạng thái lưu,
bước cần bù và kết quả khi thử lại. `CART_CLEARED` chưa có API đảo ngược.
Không hứa khôi phục giỏ tự động. Đối chiếu [OrderStatusConstant](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/constant/OrderStatusConstant.java) trước khi chuyển trạng thái.

## 3. Theo sự kiện đến payout khi có liên quan

1. Tìm chỗ phát trong [SellerOrderServiceImpl](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/impl/SellerOrderServiceImpl.java) hoặc
   [DisputeService](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/DisputeService.java). Ghi sự kiện cùng giao dịch qua [OrderOutboxService](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/OrderOutboxService.java).
   [OrderOutboxPublisher](../../../../backend-microservice/order-service/src/main/java/com/ecommerce/order/service/OrderOutboxPublisher.java) đánh dấu `PUBLISHED` sau khi gửi, giữ `PENDING`
   khi gửi lỗi và xử lý loại aggregate không hỗ trợ riêng. Mô phỏng gửi xong nhưng chưa ghi trạng thái.
2. [OrderEventsConsumer](../../../../backend-microservice/payout-service/src/main/java/com/ecommerce/payout/service/OrderEventsConsumer.java) dùng group `payout-service-order-events`.
   Với `order.event.OrderSellerCompleted` kiểm `orderSellerId`. Với `order.event.DisputeResolved`
   kiểm `disputeId`. Đối chiếu dữ liệu trong payload với `findByEventKey`, không chỉ xem Kafka key.
3. Xem [KafkaConsumerConfig](../../../../backend-microservice/payout-service/src/main/java/com/ecommerce/payout/config/KafkaConsumerConfig.java) cho retry, lỗi loại trừ và topic gốc cộng `.DLT`.
   Kiểm tra payload lỗi, bản tin trùng và lỗi downstream. Ghi số lần tạo khoản phải thu,
   điều chỉnh và giải ngân cho cùng nghiệp vụ. Không tự phát lại sự kiện đã xử lý.

## Kiểm tra và bàn giao

Dùng [lệnh kiểm tra](../../commands.md) theo module. Với đơn hàng, xem `CheckoutServiceImplTest`,
`CheckoutIdempotencyCoordinatorTest`, `OrderCheckoutSagaExecutorTest` và `DisputeServiceTest`.
Với chi trả, xem `OrderEventsConsumerTest`, `PayoutServiceLifecycleTest` và
`PayoutServiceDisputeAdjustmentTest`. Với voucher, xem `VoucherServiceImplTest`.
Bàn giao bảng trước và sau cho tiền, đơn, tồn, voucher, sự kiện và khóa chống lặp.
Ghi riêng kiểm tra mock, tích hợp **chưa xác minh** và bước cần đối soát nếu quay lui.
