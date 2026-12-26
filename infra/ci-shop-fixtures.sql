-- Synthetic rows only in the disposable CI cluster. The runtime has no seed privileges.
DO $$
BEGIN
    IF current_database() <> 'shop_scope_test' THEN
        RAISE EXCEPTION 'Wrong fixture database';
    END IF;
END $$;
INSERT INTO accounts_user (id, phone_normalized, password, is_active)
SELECT lpad(n::text, 32, '0')::uuid, '+2547' || lpad(n::text, 8, '0'), '!', true
FROM generate_series(1, 3) n;

INSERT INTO shops_shop (id, name)
SELECT lpad(n::text, 32, '0')::uuid, 'Test shop ' || n
FROM generate_series(5, 7) n;

INSERT INTO shops_membership (id, user_id, shop_id, role, is_active)
SELECT gen_random_uuid(), lpad(u::text, 32, '0')::uuid,
       lpad(s::text, 32, '0')::uuid, role, active
FROM (VALUES (1, 5, 'owner', true), (1, 7, 'owner', true),
             (2, 5, 'attendant', true), (2, 6, 'attendant', false),
             (3, 6, 'owner', true), (3, 7, 'attendant', true)) AS fixture(u, s, role, active);
