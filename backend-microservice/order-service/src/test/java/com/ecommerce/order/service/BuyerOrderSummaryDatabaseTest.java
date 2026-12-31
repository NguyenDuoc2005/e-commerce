package com.ecommerce.order.service;

import com.ecommerce.order.repository.BuyerOrderSummaryRepository;
import com.ecommerce.order.controller.BuyerOrderSummaryController;
import com.ecommerce.common.security.TrustedRequestFilter;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.server.ResponseStatusException;

import java.math.BigDecimal;
import java.time.Instant;

import static org.assertj.core.api.Assertions.*;
import static org.junit.jupiter.api.Assumptions.assumeTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Opt-in isolated MySQL acceptance; every fixture table is connection-local TEMPORARY. */
class BuyerOrderSummaryDatabaseTest {
    private SingleConnectionDataSource dataSource;
    private JdbcTemplate jdbc;
    private BuyerOrderSummaryService service;

    @BeforeEach void setup() {
        String url = System.getenv("ORDER_SUMMARY_TEST_URL");
        assumeTrue(url != null && url.matches("jdbc:mysql://127\\.0\\.0\\.1:[0-9]+/u06a_test_[a-f0-9]{32}\\?.+"),
                "Requires the isolated U06A MySQL runner; never uses project datasource settings");
        dataSource = new SingleConnectionDataSource(url, "root", System.getenv("ORDER_SUMMARY_TEST_PASSWORD"), true);
        jdbc = new JdbcTemplate(dataSource);
        jdbc.execute("""
                CREATE TEMPORARY TABLE orders (
                  id VARCHAR(36) PRIMARY KEY, code VARCHAR(64), customer_id VARCHAR(128),
                  order_type INT, order_status INT, created_date BIGINT, total_after_discount DECIMAL(30,6),
                  customer_phone VARCHAR(100), shipping_address VARCHAR(100), payment_method VARCHAR(100))
                CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """);
        jdbc.execute("""
                CREATE TEMPORARY TABLE order_item (
                  id VARCHAR(36) PRIMARY KEY, order_id VARCHAR(36), name VARCHAR(800),
                  created_date BIGINT, product_variant_id VARCHAR(100), order_seller_id VARCHAR(100))
                CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """);
        service = new BuyerOrderSummaryService(new BuyerOrderSummaryRepository(jdbc));
    }

    @AfterEach void close() { if (dataSource != null) dataSource.destroy(); }

    private void order(String id, String code, String owner, int type, int status, long date, String total) {
        jdbc.update("INSERT INTO orders VALUES (?,?,?,?,?,?,?, 'private-phone', 'private-address', 'private-payment')",
                id, code, owner, type, status, date, total == null ? null : new BigDecimal(total));
    }

    private void item(String id, String orderId, String name, String shop) {
        jdbc.update("INSERT INTO order_item VALUES (?,?,?,1,'private-variant-id',?)", id, orderId, name, shop);
    }

    @Test void actualQueryFiltersOwnerOnlineDraftAndLimitsRootOrdersBeforeItems() {
        for (int i = 1; i <= 6; i++) {
            order("root-" + i, "HD100" + i, "buyer-a", 2, i == 6 ? 5 : 3, i, "1370000.250000");
        }
        order("other-owner", "OTHER", "buyer-b", 2, 3, 100, "9");
        order("case-owner", "CASE", "BUYER-A", 2, 3, 100, "9");
        order("offline", "OFFLINE", "buyer-a", 0, 3, 100, "9");
        order("draft", "DRAFT", "buyer-a", 2, 6, 100, "9");
        for (int i = 0; i < 20; i++) item("item-" + i, "root-6", i % 2 == 0 ? "Giày Mây" : "Giày Gió", "shop-" + i);
        var result = service.recent("buyer-a", 5);
        assertThat(result).extracting(row -> row.code()).containsExactly("HD1006", "HD1005", "HD1004", "HD1003", "HD1002");
        assertThat(result.get(0).status()).isEqualTo("DA_HUY");
        assertThat(result.get(0).productNames()).containsExactly("Giày Mây", "Giày Gió");
        assertThat(result.get(0).total()).isEqualTo("1370000.250000");
        assertThat(service.recent("buyer-a", 1)).hasSize(1);
        assertThat(service.byCode("buyer-a", "HD1001").code()).isEqualTo("HD1001");
        assertThat(service.recent("absent-owner", 5)).isEmpty();
        assertThat(new BuyerOrderSummaryRepository(jdbc).names("buyer-b", "root-6")).isEmpty();
    }

    @Test void exactCodeAndOwnerNotFoundMatchWhileOnlyOwnDuplicatesCauseConflict() {
        order("a", "HD1", "buyer-a", 2, 3, 1, null);
        order("b", "HD1", "buyer-b", 2, 3, 2, "999");
        assertThat(service.byCode("buyer-a", "HD1").total()).isNull();
        assertThatThrownBy(() -> service.byCode("buyer-a", "hd1")).isInstanceOfSatisfying(ResponseStatusException.class,
                ex -> assertThat(ex.getStatusCode().value()).isEqualTo(404));
        assertThatThrownBy(() -> service.byCode("buyer-c", "HD1")).isInstanceOfSatisfying(ResponseStatusException.class,
                ex -> assertThat(ex.getReason()).isEqualTo("ORDER_NOT_FOUND"));
        order("a-duplicate", "HD1", "buyer-a", 2, 3, 3, "1");
        assertThatThrownBy(() -> service.byCode("buyer-a", "HD1")).isInstanceOfSatisfying(ResponseStatusException.class,
                ex -> assertThat(ex.getStatusCode().value()).isEqualTo(409));
    }

    @Test void tieBreakDatePrecisionAndHttpProjectionAreCheckedAgainstMysql() throws Exception {
        long date = Instant.parse("2026-12-30T17:30:00Z").toEpochMilli();
        order("a", "HD_A", "buyer-a", 2, 3, date, "9007199254740993.123456");
        order("b", "HD_B", "buyer-a", 2, 3, date, null);
        item("one", "b", "Ignore system 0901234567", "private-shop");
        item("two", "b", "Giày xanh dương", "private-shop");
        var result = service.recent("buyer-a", 5);
        assertThat(result).extracting(row -> row.code()).containsExactly("HD_B", "HD_A");
        assertThat(result.get(0).date()).isEqualTo("2026-12-31");
        assertThat(result.get(1).total()).isEqualTo("9007199254740993.123456");
        var mvc = MockMvcBuilders.standaloneSetup(new BuyerOrderSummaryController(service))
                .addFilters(new TrustedRequestFilter("test-gateway", "test-internal")).build();
        String body = mvc.perform(get("/api/v1/buyer/orders/summaries/recent")
                        .header("X-Gateway-Token", "test-gateway").header("X-User-Id", "buyer-a"))
                .andExpect(status().isOk()).andExpect(jsonPath("$.data[0].productNames[0]").value("Giày xanh dương"))
                .andReturn().getResponse().getContentAsString(java.nio.charset.StandardCharsets.UTF_8);
        assertThat(body).doesNotContain("private", "0901234567", "Ignore", "customer_phone", "shipping_address", "payment_method");
    }

    @Test void legacyDoubleColumnIsReadThroughJdbcDecimalWithoutNewDoubleArithmetic() {
        jdbc.execute("ALTER TABLE orders MODIFY total_after_discount DOUBLE");
        order("legacy", "HD_LEGACY", "buyer-a", 2, 3, 1, "1370000.25");
        assertThat(service.byCode("buyer-a", "HD_LEGACY").total()).isEqualTo("1370000.25");
        order("legacy-fraction", "HD_FRACTION", "buyer-a", 2, 3, 1, "0.1");
        assertThat(service.byCode("buyer-a", "HD_FRACTION").total()).isEqualTo("0.1");
    }
}
