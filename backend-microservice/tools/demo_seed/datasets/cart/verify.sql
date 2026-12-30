SELECT 'cart_variant_violations', COUNT(*) FROM cart_detail d
LEFT JOIN ecommerce_catalog.product_variant v ON CAST(d.product_variant_id AS BINARY)=CAST(v.id AS BINARY)
WHERE d.id LIKE '51000000-%' AND v.id IS NULL;

SELECT 'cart_shop_violations', COUNT(*) FROM cart_detail d
JOIN ecommerce_catalog.product_variant v ON CAST(d.product_variant_id AS BINARY)=CAST(v.id AS BINARY)
JOIN ecommerce_catalog.product p ON CAST(v.product_id AS BINARY)=CAST(p.id AS BINARY)
WHERE d.id LIKE '51000000-%' AND CAST(d.seller_id AS BINARY) <> CAST(p.seller_id AS BINARY);
