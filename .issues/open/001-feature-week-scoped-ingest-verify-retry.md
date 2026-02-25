# [Feature] Week-scoped NotebookLM pipeline (verify+retry+fallback)

**Issue ID**: #001
**Status**: Open
**Priority**: High | Medium | Low
**Created**: 2026-02-25
**Updated**: 2026-02-25
**Assignee**: Unassigned
**Labels**: feature, enhancement

---

## 描述

Upgrade the skill to: (1) create one NotebookLM notebook per week, (2) ingest sources with ready-verified evidence, (3) retry failures with backoff and explicit reporting, (4) prefer direct URL ingest and fallback to download+upload only when needed, (5) incremental diff per week, (6) reclassify new inputs by course sections (Slides/Reading/Assignment), and (7) treat external GitHub/YouTube search as optional enrichment only when course materials are insufficient or blocked.

## 需求背景

The current one-notebook or whole-course ingest mixes weeks, hides blocked/login-only assets, and cannot reliably prove what was successfully ingested. Week-scoped ingestion with verification gates reduces context pollution and makes failures actionable.

## 用户故事

As a learner, I want each week to be a self-contained NotebookLM project with verified sources and reproducible outputs, so that I can study reliably even when some materials require login or fail to import.

## 功能需求

### 基本功能

1. **功能点 1**
   - 子功能 1.1
   - 子功能 1.2

2. **功能点 2**
   - 子功能 2.1
   - 子功能 2.2

### 高级功能（可选）

3. **功能点 3**
   - 子功能 3.1

## 技术方案

### 1. 架构设计

[描述整体架构设计]

### 2. 数据结构

```rust
pub struct NewFeature {
    // 字段定义
}
```

### 3. API 设计

```rust
impl NewFeature {
    pub fn new() -> Self { }
    pub async fn do_something(&self) -> Result<()> { }
}
```

## 实现计划

### Phase 1: 基础功能（估计 X 小时）
- [ ] 任务 1
- [ ] 任务 2

### Phase 2: 高级功能（估计 X 小时）
- [ ] 任务 1
- [ ] 任务 2

### Phase 3: 优化和测试（估计 X 小时）
- [ ] 性能优化
- [ ] 单元测试
- [ ] 集成测试

## 相关文件

- `path/to/new/file.rs` (新增)
- `path/to/modified/file.rs` (修改)

## 相关 Issue

- Depends on: #001
- Related: #001

## 进展记录

### 2026-02-25 HH:MM
- [ ] 完成需求分析
- [ ] 完成技术设计
- [ ] 实现基础功能
- [ ] 实现高级功能
- [ ] 编写测试
- [ ] 更新文档

## 验收标准

- [ ] 功能正常工作
- [ ] 性能满足要求
- [ ] 测试覆盖率 > 80%
- [ ] 文档完善
- [ ] Code Review 通过

---

## 备注

### 参考资料

- [相关文档链接]
- [类似功能实现]

### 讨论记录

[记录讨论要点]
