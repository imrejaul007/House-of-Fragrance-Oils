# Request and concurrency regression checks

The shared form guard rejects missing, duplicate, empty, non-ASCII and oversized CSRF values before constant-time comparison. The distinct one-time enquiry token now also rejects duplicate and malformed submissions before any processing. Valid tokens remain unchanged. Invalid requests must return HTTP 400 with no-store, rather than a server fault or a state change.

The isolated regression suite also runs twelve requests (six endpoints twice), with at most three workers and independent test clients. The database must be explicitly opted into tests and named with the _test suffix. It checks 200 status, staging noindex, response-size bounds, readiness and bounded FAQ results. Metrics collection is disabled. This is a small correctness/regression check, not a capacity estimate, denial-of-service test, production load test or service-level guarantee.

Run only against the standard disposable CI environment: `python -m unittest discover -s tests -p 'test_request_boundaries.py' -v`. No production or customer data is required. Real TLS, browser accessibility, production concurrency and recovery acceptance remain separate.
