# AI usage note

AI assistance was used to scaffold the repository, review edge cases, and draft the report structure. No external person contributed. The final implementation uses only Python standard-library code and the named NYC Open Data source; no model call is made during the reproducible run.

One AI-generated mistake caught during verification: the first metric implementation divided all alerts by the number of injected rows. A dropped-column mutation correctly alerts every row, so it reported a 20.0 detection rate. The test run exposed that impossible value; scoring was corrected to intersect alerts with the injector's ground-truth row labels and to treat batch mutations explicitly. A second bug used `max(counter)` instead of `max(counter.values())` in the date-format statistic; the exception was caught before results were accepted.
