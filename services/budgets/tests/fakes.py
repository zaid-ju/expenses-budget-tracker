# A fake database connection, so tests run without SQL Server.
# It remembers every SQL statement and returns the rows we give it in `results`.


class FakeCursor:
    def __init__(self, connection):
        self.connection = connection
        self.rows = []
        self.rowcount = 0

    def execute(self, sql, params=None):
        self.connection.executed.append((" ".join(sql.split()), params))
        if self.connection.fail_on and self.connection.fail_on in sql:
            raise RuntimeError("simulated failure")
        if self.connection.results:
            self.rows = self.connection.results.pop(0)
        else:
            self.rows = []
        self.rowcount = len(self.rows)

    def fetchone(self):
        if self.rows:
            return self.rows[0]
        return None

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, results=None, fail_on=None):
        self.results = results or []
        self.fail_on = fail_on
        self.executed = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True

    def all_sql(self):
        statements = []
        for sql, params in self.executed:
            statements.append(sql)
        return statements
