-- Snapshot customer on test_requests so requests survive hard-delete of customers row.
-- Safe to re-run.

ALTER TABLE test_requests
    ADD COLUMN IF NOT EXISTS snapshot_customer_name TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_address TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_contact_person TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_contact_number TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_email TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_gst_number TEXT,
    ADD COLUMN IF NOT EXISTS snapshot_contacts_json TEXT;

UPDATE test_requests tr
   SET snapshot_customer_name = COALESCE(tr.snapshot_customer_name, c.customer_name),
       snapshot_address = COALESCE(tr.snapshot_address, c.address),
       snapshot_contact_person = COALESCE(tr.snapshot_contact_person, c.contact_person),
       snapshot_contact_number = COALESCE(tr.snapshot_contact_number, c.contact_number),
       snapshot_email = COALESCE(tr.snapshot_email, c.email),
       snapshot_gst_number = COALESCE(tr.snapshot_gst_number, c.gst_number)
  FROM customers c
 WHERE tr.customer_id = c.id
   AND tr.snapshot_customer_name IS NULL;

ALTER TABLE test_requests
    ALTER COLUMN customer_id DROP NOT NULL;

ALTER TABLE test_requests
    DROP CONSTRAINT IF EXISTS test_requests_customer_id_fkey;

ALTER TABLE test_requests
    ADD CONSTRAINT test_requests_customer_id_fkey
        FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL;
