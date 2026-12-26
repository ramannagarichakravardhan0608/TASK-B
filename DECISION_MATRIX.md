# Decision matrix

| component/check | family | measurement-backed choice | auditability / maintenance |
|---|---|---|---|
| required columns and types | rule/schema | rules: deterministic, zero clean false alarms in fixture | strongest audit trail; schema version must be reviewed |
| date format and date ordering | rule + statistical | rules catch row violations; statistics catch new format share | easy to explain; baseline window must be refreshed |
| coordinate bounds / swapped lat-lon | rule + statistical | both are cheap and high-signal | deterministic geography assumption |
| exact duplicates | rule | key uniqueness is exact | deterministic; key semantics must be documented |
| near duplicates | statistical | token similarity plus same agency/time | threshold tuning required; alert explains matched fields |
| agency null spikes | statistical + rule | batch rate comparison is cheaper than row LLM review | needs a stable baseline by agency |
| ZIP/borough consistency | rule + learned frequencies | reference pairs are inspectable | geography changes require reference refresh |
| complaint/descriptor consistency | rule + statistical | known pairs and rare-pair support | taxonomy drift needs review |
| resolution/status contradiction | rule + LLM sample | lexical rules are cheap; LLM only adjudicates ambiguous text | LLM explanation helps, but is non-deterministic in production |
| PII in free text | rule + LLM sample | regex catches common patterns; review samples misses | patterns are auditable; names are inherently harder |
| batch routing | hybrid | cheap checks first, expensive review only on flags/sample | explicit cost gate and traceable lineage |
