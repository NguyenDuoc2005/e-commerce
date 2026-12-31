package com.ecommerce.order.repository;

import com.ecommerce.order.constant.OrderStatusConstant;
import com.ecommerce.order.constant.OrderTypeConstant;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.math.BigDecimal;
import java.util.List;

@Repository
public class BuyerOrderSummaryRepository {
    private static final int ONLINE = OrderTypeConstant.ONLINE.ordinal();
    private static final int DRAFT = OrderStatusConstant.LUU_TAM.ordinal();
    private static final String COLUMNS = """
            SELECT o.id, o.code, o.order_status, o.created_date, o.total_after_discount
            FROM orders o
            WHERE CAST(o.customer_id AS BINARY) = CAST(? AS BINARY)
              AND o.order_type = ? AND o.order_status <> ?
            """;
    private final JdbcTemplate jdbc;

    public BuyerOrderSummaryRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public List<Row> byCode(String owner, String code) {
        // A second row detects ambiguity without reading anybody else's orders.
        return rows(COLUMNS + """
                  AND CAST(o.code AS BINARY) = CAST(? AS BINARY)
                ORDER BY o.created_date DESC, o.id DESC LIMIT 2
                """, owner, ONLINE, DRAFT, code);
    }

    public List<Row> recent(String owner, int limit) {
        // Limit root orders before loading their item names. No join can multiply this list.
        return rows(COLUMNS + " ORDER BY o.created_date DESC, o.id DESC LIMIT ?",
                owner, ONLINE, DRAFT, limit);
    }

    public List<String> names(String owner, String id) {
        return jdbc.query("""
                SELECT oi.name
                FROM order_item oi JOIN orders o ON o.id = oi.order_id
                WHERE CAST(o.customer_id AS BINARY) = CAST(? AS BINARY)
                  AND o.order_type = ? AND o.order_status <> ?
                  AND o.id = ?
                ORDER BY oi.created_date, oi.id
                """, (rs, index) -> rs.getString("name"), owner, ONLINE, DRAFT, id);
    }

    private List<Row> rows(String sql, Object... args) {
        return jdbc.query(sql, (rs, index) -> new Row(rs.getString("id"), rs.getString("code"),
                rs.getObject("order_status", Integer.class), rs.getObject("created_date", Long.class),
                rs.getBigDecimal("total_after_discount")), args);
    }

    public record Row(String id, String code, Integer status, Long createdDate, BigDecimal total) {}
}
