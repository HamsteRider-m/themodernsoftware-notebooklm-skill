# Failure Handling

## Hard stop conditions

Stop the run immediately when:
- `themodernsoftware.dev` is unreachable (DNS/network failure)
- NotebookLM authentication is invalid and cannot be refreshed

No automatic fallback source is used.

## Week-level failures

Mark only the affected week as `failed` when:
- one or more sources cannot be ingested
- generation command returns failure
- video download fails after artifact completion

Store failure details in:
- `weeks[].error`
- `weeks[].last_attempt_at`

## Retry policy

On rerun, prioritize weeks in:
- `failed`
- `video_pending`

Never overwrite completed outputs unless user explicitly requests regeneration.
