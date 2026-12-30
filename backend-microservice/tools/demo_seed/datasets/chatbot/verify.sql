-- Fixture owners must be real demo buyers. Binary comparisons tolerate legacy collations.
SELECT 'chatbot_owner_violations', COUNT(*)
FROM conversation c LEFT JOIN ecommerce_user.customer u
ON CAST(c.owner_id AS BINARY)=CAST(u.id AS BINARY)
WHERE c.id LIKE 'cb000000-%' AND u.id IS NULL;

SELECT 'chatbot_retention_violations', COUNT(*) FROM conversation
WHERE id LIKE 'cb000000-%' AND expires_at-last_activity_at <> 2592000000;

SELECT 'chatbot_seed_turn_violations', COUNT(*) FROM turn
WHERE id LIKE 'cb000000-%' AND (state <> 'complete' OR outcome <> 'unavailable');
