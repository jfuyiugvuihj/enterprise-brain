"""PostgreSQL reporting view, one short-lived read-only transaction."""
import psycopg


def read(spec, password, ca, start, end):
    with psycopg.connect(host=spec.host, port=spec.port, dbname=spec.database,
                         user=spec.user, password=password, connect_timeout=4,
                         sslmode="verify-full", sslrootcert=ca,
                         options="-c default_transaction_read_only=on -c statement_timeout=5000"
                                 " -c lock_timeout=2000 -c search_path=pg_catalog") as conn:
        return conn.execute("""
            SELECT business_date, department, currency, SUM(amount), COUNT(*)
            FROM public.eb_ledger
            WHERE department = %s AND business_date BETWEEN %s AND %s
            GROUP BY business_date, department, currency
            ORDER BY business_date LIMIT 367
        """, (spec.department, start, end)).fetchall()
