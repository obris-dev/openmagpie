"""Shared database backend constraints.

Relational backends cap the number of host parameters (bind values) in a
single statement, so a query with a huge `id__in=[...]` / bulk list fails at
execution once it exceeds that ceiling. The app runs on PostgreSQL, which
allows 65535 per statement. So id lists are chunked with
`itertools.batched(ids, ID_IN_CHUNK, strict=False)` to stay well under it. This is about the per-STATEMENT parameter count, NOT peak memory:
the caller still materializes the full list, so bound that separately (e.g.
DIGEST_MAX_BATCH_ITEMS).
"""

# Far under PostgreSQL's 65535 with room for the statement's other binds,
# large enough that chunking is rare (a source batch is at most 1000).
# watches.runs._ENQUEUE_CHUNK is a different limit (rows per INSERT, each row
# binding several columns), so it stays separate and smaller; any new id-list
# chunking should import this.
ID_IN_CHUNK = 5000
