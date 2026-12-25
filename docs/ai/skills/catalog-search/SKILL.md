---
name: catalog-search
description: "Dùng khi sửa sản phẩm, biến thể, outbox catalog, Debezium, mapping Elasticsearch hoặc tìm kiếm storefront. Kiểm tra khóa, tài liệu đầy đủ, xóa, bộ lọc và phân trang."
---

# Từ sản phẩm đến kết quả tìm kiếm

## Khi dùng và đầu vào

Xác định ID sản phẩm thử, trường hoặc thao tác thay đổi, kết quả lọc và sắp xếp kỳ vọng,
môi trường được phép dùng. Phân biệt thay đổi truy vấn với thay đổi nguồn dữ liệu hoặc mapping.
Tra [quy trình](../../workflow.md) và [runbook search](../../../../backend-microservice/search-pipeline/README.md).

## Theo đường ghi

1. Tìm phương thức bị tác động trong [CatalogProductService](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/service/CatalogProductService.java).
   Theo transaction từ cập nhật product, variant, trạng thái hoặc tồn tới `enqueue`.
   Đọc `buildSearchDocument` và `OutboxEventRepository`. Đối chiếu khóa ở cấp sản phẩm.
2. Với `ProductCreated` và `ProductUpdated`, kiểm tra đủ tài liệu, kể cả trường giữ nguyên.
   Khi `ProductDeleted`, kiểm tra payload null và cùng ID. Không gửi chuỗi văn bản `"null"`.
3. [Debezium](../../../../backend-microservice/search-pipeline/connectors/debezium-outbox-products.json)
   lấy key từ `aggregate_id`, chuyển payload rỗng thành tombstone.
   [Elasticsearch sink](../../../../backend-microservice/search-pipeline/connectors/elasticsearch-products-sink.json)
   dùng `key.ignore=false`, `write.method=INSERT` và `behavior.on.null.values=DELETE`.
   Không dựa vào cập nhật một phần. Phân biệt xóa sản phẩm với xóa bản ghi outbox.
4. Nếu đổi kiểu hoặc analyzer, so [mapping](../../../../backend-microservice/search-pipeline/elasticsearch)
   với tài liệu, query và response FE. Ghi cách tạo chỉ mục phiên bản mới, kiểm tra dữ liệu,
   đổi alias và quay lại. Không tự chạy reindex hoặc đổi alias khi chỉ được giao sửa code.

## Theo đường đọc

- [PublicCatalogController](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/controller/PublicCatalogController.java) tách `/api/v1/permitall/products`
  khỏi `/api/v1/permitall/products/search`. Kiểm tra [ElasticsearchProductSearchService](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/search/ElasticsearchProductSearchService.java)
  và [ElasticsearchProductSearchQueryBuilder](../../../../backend-microservice/catalog-service/src/main/java/com/ecommerce/catalog/search/ElasticsearchProductSearchQueryBuilder.java). Khi search lỗi, kiểm tra phản hồi
  503. Không chuyển âm thầm sang truy vấn MySQL. Checkout phải đọc lại giá và tồn từ catalog.
- Kiểm tra đường dẫn nested `attributes`, `variants` và `variants.selections`. Dùng sản phẩm
  có hai biến thể, mỗi biến thể thỏa một nửa điều kiện, để phát hiện ghép sai thuộc tính.
- Tại [ProductsView.vue](../../../../FE/src/pages/users/products/ProductsView.vue), kiểm tra hủy request cũ,
  facet trang đầu, đổi filter, sort, cursor và vòng đời PIT. Thử hai kết quả có cùng giá trị
  sắp xếp, chuyển trang không trùng hoặc mất ID, đổi bộ lọc khi phản hồi trước chưa về.

## Kiểm tra và bàn giao

Chạy [test catalog](../../commands.md). Chọn `SearchMappingContractTest`, `CatalogPublicProductSearchTest`,
`ElasticsearchProductSearchQueryBuilderTest`, `ElasticsearchProductSearchServiceTest` và
`SearchCursorCodecTest` theo phần thay đổi. Khi đổi connector, cần kiểm tra tạo → sửa → xóa
cùng ID trên môi trường cô lập, kể cả offset thấp. Đối chiếu nội dung trước và sau, DLQ, độ trễ
và alias đích. Connector RUNNING hoặc lag bằng 0 chưa chứng minh tài liệu đã bị xóa.
Báo riêng kết quả test và trạng thái đồng bộ thật. Nếu chưa chạy tích hợp, ghi **chưa xác minh**.
