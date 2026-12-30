-- Historical item names/prices are snapshots; only references must still resolve.
SELECT 'order_variant_violations', COUNT(*) FROM order_item i
LEFT JOIN ecommerce_catalog.product_variant v ON CAST(i.product_variant_id AS BINARY)=CAST(v.id AS BINARY)
WHERE i.id LIKE '61000000-%' AND v.id IS NULL;

SELECT 'order_buyer_violations', COUNT(*) FROM orders o
LEFT JOIN ecommerce_user.customer u ON CAST(o.customer_id AS BINARY)=CAST(u.id AS BINARY)
WHERE o.id LIKE '60000000-%' AND u.id IS NULL;
