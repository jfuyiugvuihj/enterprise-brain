-- Execute as the reporting view owner in a dedicated reporting database.
-- reader is a new LOGIN role with no inherited access or other memberships.
CREATE VIEW public.eb_ledger WITH (security_barrier = true) AS
    SELECT business_date, department, currency, amount
    FROM public.ledger_entries WHERE department COLLATE "C" = '财务部';
REVOKE ALL ON public.ledger_entries FROM PUBLIC, reader;
REVOKE ALL ON public.eb_ledger FROM PUBLIC, reader;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, reader;
GRANT USAGE ON SCHEMA public TO reader;
GRANT SELECT ON public.eb_ledger TO reader;
ALTER ROLE reader SET default_transaction_read_only = on;
