"""MySQL 8 reporting view, one short-lived read-only transaction."""


def read(spec, password, ca, start, end):
    import pymysql

    with pymysql.connect(host=spec.host, port=spec.port, database=spec.database,
                         user=spec.user, password=password, charset="utf8mb4",
                         ssl_ca=ca, ssl_verify_cert=True, ssl_verify_identity=True,
                         connect_timeout=4, read_timeout=7, write_timeout=4) as conn:
        with conn.cursor() as cursor:
            cursor.execute("SET SESSION MAX_EXECUTION_TIME = 5000, SESSION lock_wait_timeout = 2")
            cursor.execute("START TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT business_date, department, currency, SUM(amount), COUNT(*)
                FROM eb_ledger
                WHERE CAST(department AS BINARY) = CAST(%s AS BINARY)
                    AND business_date BETWEEN %s AND %s
                GROUP BY business_date, department, currency
                ORDER BY business_date LIMIT 367
            """, (spec.department, start, end))
            return cursor.fetchall()
