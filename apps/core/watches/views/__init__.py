"""The watches app's HTTP views, one module per subject (imported from
there, never re-exported here): `watch` (a watch's own CRUD), `actions` (one
step: add at a rank, edit, remove, what its input map can name),
`step_test` (a step's Send a test), `audit` (runs and deliveries),
`run_detail` (one run), `summary` (the watch summary and its range),
`backfill` (backfill submit, status and list), `bower` (connect-bower)."""
