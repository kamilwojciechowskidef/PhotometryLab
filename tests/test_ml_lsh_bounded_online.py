from photolab.ml_lsh_bounded_online import query_lsh


def test_sql_limits_to_eligible_corpus_before_order_and_limit():
    class Connection:
        def execute(self, query, params):
            self.query, self.params = query, params
            return self
        def fetchall(self):
            return [(2, 'digest')]
    connection = Connection()
    buckets = tuple(range(8))
    assert query_lsh(connection, buckets, [2, 4], 400) == [(2, 'digest')]
    assert connection.params[1:9] == buckets
    assert connection.params[9] == [2, 4]
    assert connection.params[10:18] == buckets
    assert connection.params[-1] == 400
    assert connection.query.index('file_id=ANY') < connection.query.index('LIMIT')
