# DramaFlow 工作约定

技术 Spec 使用 Markdown，直接存放在 `docs/proposed/`、`docs/implemented/`、`docs/rejected/` 或 `docs/archived/`，目录保持扁平，文件名在迁移时保持不变

`Status` 与目录一致，只有 `proposed` 使用 `Decision: open | accepted`。实现并有验收证据后再移入 `implemented`，拒绝或归档写明原因，代码变更同步维护相关 Spec。可用时采用 `spec-lifecycle` Skill

每次 ArcReel 更新完成线上部署并通过发布后核验，按[上线通知](deploy/arcreel/README.md#上线通知)撰写一条 Markdown 更新日志，通过 DramaFlow Hermes 发到对应企微群，并核对发送回执
