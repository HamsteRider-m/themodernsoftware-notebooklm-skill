# NotebookLM Deep Mode

## Language policy

Generate outputs in bilingual mode:
- Primary explanation in Simplified Chinese.
- Keep key terms and section labels with English counterparts.

## Ingestion protocol

1. Ensure `notebook_id` exists in `course.yaml`.
2. Add each week asset as a source using URL or local file path.
3. Record returned source IDs to `weeks.json`.
4. Wait until all week sources are ready before generation.

## Required outputs per week

1. Lesson plan (`lesson-plan.zh-en.md`)
2. Lecture notes (`lecture-notes.zh-en.md`)
3. Video overview artifact and downloaded `overview.mp4`

## Suggested generation order

1. Lesson plan first (provides structure)
2. Lecture notes second (expand structure)
3. Video last (reference the first two outputs)

## Quality gate

A week is complete only when all outputs exist and video is downloaded locally.
