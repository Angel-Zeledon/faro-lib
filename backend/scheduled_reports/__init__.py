"""Scheduled management reports by email.

The routes (CRUD, preview, run history, unsubscribe) are
`api/v1/scheduled_reports.py`. This package holds the schema, the
worker pass that claims due schedules and builds the reports, and the
`scheduled_report` email kind the outbox drain sends. See
docs/rust-migration.md, "Scheduled reports".
"""
