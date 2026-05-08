# 项目协作规范

## 1) Git 分支规范

- `main`：可发布主干，禁止直接提交。
- `feat/P{阶段号}-{编号}-{功能名}`：新功能分支。
- `fix/P{阶段号}-{编号}-{问题名}`：缺陷修复分支。
- `chore/P0-{编号}-{事项名}`：工程类变更（脚手架、CI、文档、模板）。

命名示例：

- `feat/P1-001-tariff-engine-core`
- `feat/P3-002-ocr-cloud-adapter`
- `fix/P4-003-dashboard-state-sync`
- `chore/P0-002-pr-template`

## 2) 小功能分支强约束（必须遵守）

- 一个分支只做一个小功能，不混做其他任务。
- 一个 PR 只合并一个目标，不夹带无关改动。
- 分支改动范围必须可描述、可回滚、可测试。
- 未通过验收与测试，禁止合并到 `main`。

## 3) 提交规范（Conventional Commits）

提交格式：

`<type>(<scope>): <subject>`

常用 `type`：

- `feat`：新增功能
- `fix`：修复问题
- `chore`：工程维护
- `docs`：文档更新
- `test`：测试相关
- `refactor`：重构（不改变外部行为）

示例：

- `feat(engine): add stepped tariff calculation`
- `fix(ocr): handle empty text block fallback`
- `chore(repo): add pull request template`

## 4) 合并门禁

- PR 模板检查项全部完成。
- 关联任务卡状态为“Ready to Merge”。
- 至少 1 人审阅通过（你我协作时默认双方确认）。
- 相关测试全部通过。

## 5) 推荐流程

1. 从 `main` 拉取最新代码。
2. 新建功能分支并开发。
3. 本地自测通过后发起 PR。
4. 代码评审 + 修订。
5. 合并到 `main`，关闭对应任务卡。

