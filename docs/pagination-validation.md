# TJK pagination validation

The collector reads the pagination form from the official TJK page and submits its observed fields to the observed DataRows endpoint. Before submission, it increments the hidden `PageNumber` by one, preserving the other form fields such as `Sort`. The unit test verifies that the first-page form (`PageNumber=1`) is submitted as page 2. A live crawl must still verify that subsequent responses have distinct content hashes and records; HTTP 429 responses are rate limits, not evidence of an empty archive.
