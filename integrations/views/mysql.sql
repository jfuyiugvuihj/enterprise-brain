-- Run under a dedicated reporting owner, separate from the query account.
-- Bind the new reader account to the application subnet before granting access.
CREATE SQL SECURITY DEFINER VIEW eb_ledger AS
    SELECT business_date, department, currency, amount
    FROM ledger_entries WHERE CAST(department AS BINARY) = CAST('财务部' AS BINARY);
GRANT SELECT ON accounts.eb_ledger TO 'reader'@'10.213.19.%';
