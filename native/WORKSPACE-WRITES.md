# 原生工作记录与事务 / Native workspace writes / ワークスペースの更新

现有工作区不必重新初始化。将测试中使用的路径换成你自己的工作记录相对路径：

```sh
qiming log .qiming/work/w-0001.json '修复了报价数量回显' \
  --workspace-manifest .qiming/workspace.json --kind action --event-id quote-17
```

同一个事件 ID 配同一内容，重试不会重复追加，也不会覆盖首次记录的时间；同一 ID 的内容有变化则返回冲突。文件的其他字段保留。要记录到已有 Markdown 集合，用明确映射的 JSON 工作记录，不会改写正文。英文：append an event to a mapped JSON work record. 日本語：既存の作業記録にイベントを追加します。同じ ID と内容なら二重に追記しません。

### qiming.tool/1
- `log_event`: takes a file locator and event, plus explicit `intent_ref` (use `null` to derive it from the existing work record). Optional `expected_sha256` rejects a stale writer.
- `plan`: read the existing profile fingerprint and staged bytes. Return proposed operations and missing parents; do not create target files or directories.
- `apply`: apply a plan within its declared read-write roots. Recheck the profile, read guards, staged content and current file contents. Create/replace/remove are supported. A cooperative exclusive lock is shared with the legacy implementation.
- `reconcile`: use the returned `journal_ref` with `inspect`, `resume` or `rollback`. Post-interruption user edits are not overwritten. A real interrupted profile migration retains its marker until its own operation completes.
- `plan_migration`: stage compatible mapped-field changes before switching the profile; retain stable IDs, aliases, old fields and lifecycle. Changed source guards reject stale migrations.
- `record_redirect`: resolve the target, refuse self/cyclic/foreign/unresolved references, and persist a redirect with the shared transaction journal.
- `deletion_preview`, `delete_member`: explicit member identity and scope; apply only the matching preview and plan ID, preserve unrelated business files, remove owned history copies when their recorded fingerprints match, and rebuild the requested existing derived SQLite index. External backups remain listed limitations.
- `lock_status`, `lock_break`: a clock is not proof of a stale lock. Break only a proven dead local owner's lock, with that run ID and the matching hash. A live process, another host, an unrecognizable lock, or a changed lock is left untouched.

### Verification
With the unified executable and compatibility reference available, run:
```sh
python3 native/tests/worklog_parity.py /path/to/qiming skills/qiming/scripts/qiming.py
python3 native/tests/transactions_parity.py /path/to/qiming skills/qiming/scripts/qiming.py
python3 native/tests/locks_parity.py /path/to/qiming skills/qiming/scripts/qiming.py
python3 native/tests/lifecycle_parity.py /path/to/qiming skills/qiming/scripts/qiming.py
```
These are **test-only** Python oracles, not runtime dependencies. Run as a regular non-root Linux user so that a read-only test directory can cause an actual mid-operation error. All test data is synthetic; no real project files are touched.

The native Linux path checks the existing process with signal 0; it sends no terminating signal. This is a cooperating-process transaction protocol, not a universal filesystem lock against unrelated writers. Raw binary files are supported outside mapped authority collections. Mapped JSON, supported YAML and Markdown-frontmatter records are decoded and checked before writing original staged bytes; unsupported structures are rejected rather than rewritten. Automatic profile migration rewrites mapped JSON records only; relocating collections or converting codecs needs an explicit file move/conversion plan.

