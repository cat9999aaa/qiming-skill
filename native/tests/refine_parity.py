#!/usr/bin/env python3
"""Exercise synthetic cases via python native/tests/refine_parity.py /path/to/qiming."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


OWNER = dict(source="owner", authorized=True, reversible=True)
STYLE = {"id": "a", "subject": "style"}


def invoke(events, **options):
    body = json.dumps(dict(events=events, **options), ensure_ascii=False)
    return subprocess.run([str(BINARY), "reforge", "refine"], input=body,
                          capture_output=True, encoding="utf-8", timeout=15)


class RefineCLI(unittest.TestCase):
    def decide(self, events, **options):
        result = invoke(events, **options)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        self.assertIsInstance(rows, list)
        self.assertEqual([r["id"] for r in rows], [e["id"] for e in events])
        for row in rows:
            for field in ("kind", "action", "link"):
                self.assertIsInstance(row[field], str)
        return rows

    def test_mixed_fragments(self):
        events = [
            dict(OWNER, id="n", subject="table", text="请整理表格"),
            dict(OWNER, id="r", target="a", context=[STYLE], text="改成蓝色"),
            dict(OWNER, id="q", text="为什么还没完成？"),
            dict(OWNER, id="f", text="太气人了！"),
            dict(OWNER, id="u", text="可能要发布"),
            dict(OWNER, id="c", subject="theme", text="请调整主题", conflict=True),
        ]
        rows = self.decide(events)
        self.assertEqual([(r["kind"], r["action"]) for r in rows], [
            ("new", "queue"), ("revision", "queue"), ("question", "answer"),
            ("feedback", "record"), ("uncertain", "review"), ("conflict", "ask"),
        ])
        self.assertEqual(rows[0]["link"], "")
        self.assertEqual(rows[1]["link"], "a")

    def test_missing_or_untrusted_authority(self):
        request = dict(authorized=True, reversible=True, subject="table", text="请整理表格")
        events = [dict(request, id="default"), dict(request, id="past", source="archive"),
                  dict(request, id="no", source="owner", authorized=False),
                  dict(request, id="risk", source="owner", reversible=False)]
        for row in self.decide(events):
            self.assertNotEqual(row["action"], "queue")

    def test_unique_link_and_ambiguous_tie(self):
        other = dict(STYLE, id="b")
        events = [dict(id=str(i), subject="Re: style", text="颜色", context=ctx)
                  for i, ctx in enumerate(([STYLE], [STYLE, other], [other, STYLE]))]
        rows = self.decide(events, weights=[1, 1, 1])
        self.assertEqual([r["link"] for r in rows], ["a", "", ""])

    def test_block_requires_evidence(self):
        block = dict(OWNER, subject="table", text="请整理表格", blocked=True)
        rows = self.decide([dict(block, id="x"), dict(block, id="y", evidence="check-1")])
        self.assertEqual([r["action"] for r in rows], ["verify", "wait"])

    def test_complete_requires_all_three_signals(self):
        event = dict(source="judge", text="表格", subject="table", received=True,
                     accepted=True, evidence="check-2")
        events = [dict(event, id="ok")]
        for key in ("received", "accepted", "evidence"):
            partial = dict(event, id=key)
            del partial[key]
            events.append(partial)
        rows = self.decide(events)
        self.assertEqual(rows[0]["action"], "complete")
        for row in rows[1:]:
            self.assertNotEqual(row["action"], "complete")

    def test_reject_duplicate_id_and_invalid_weights(self):
        event = dict(id="note", text="颜色")
        self.assertNotEqual(invoke([event, event]).returncode, 0)
        for weights in ([1], [1, "bad", 1], [1] * 7, [-1, 2], [0, 17]):
            with self.subTest(weights=weights):
                self.assertNotEqual(invoke([event], weights=weights).returncode, 0)



    def test_journal_resumes_and_preserves_evidence(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from reforge.inbox import ingest, open_journal
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "local.db"
            db = open_journal(path)
            def send(uid, text, source="owner", **kw):
                raw = json.dumps(dict(id=uid, text=text, **kw), ensure_ascii=False).encode()
                return ingest(db, BINARY, "work", raw, source=source, local=True)
            try:
                original = "太气人了！请整理表格。"
                rows = send("first", original, subject="table")
                self.assertEqual([r["action"] for r in rows], ["record", "queue"])
                self.assertEqual(rows, send("first", original, subject="table"))
                task = rows[1]["task"]
                self.assertEqual(send("dup", "请整理表格。", subject="table")[0]["kind"], "duplicate")
                send("issue", "选哪一种", target=task, conflict=True)
                self.assertEqual(send("later", "改成蓝色", target=task)[0]["action"], "review")
                send("parallel", "请整理书架", subject="shelf")
                send("fixed", "改成蓝色", target=task, resolves="issue")
                db.close()
                db = open_journal(path)
                verdict = dict(target=task, accepted=True, received=True, evidence="proof")
                send("stale", "ok", "judge", revision=1, **verdict)
                send("fake", "ok", "archive", revision=2, **verdict)
                def state():
                    return db.execute("SELECT revision,state FROM tasks WHERE id=?", (task,)).fetchone()
                self.assertEqual(state(), (2, "ready"))
                send("verified", "ok", "judge", revision=2, **verdict)
                self.assertEqual(state(), (2, "complete"))
                self.assertEqual(db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 2)
                self.assertEqual(json.loads(db.execute("SELECT original FROM journal WHERE uid='first'").fetchone()[0])["text"], original)
                with self.assertRaises(ValueError):
                    send("first", "changed")
            finally:
                db.close()


    def test_fragment_without_explicit_subject(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from reforge.inbox import ingest, open_journal
        db = open_journal(":memory:")
        self.addCleanup(db.close)
        def send(uid, text):
            return ingest(db, BINARY, "work", json.dumps(dict(id=uid, text=text)).encode(),
                          source="owner", local=True)
        send("one", "请整理表格")
        send("two", "改成横向")
        self.assertEqual(db.execute("SELECT revision,fragment FROM ready").fetchall(),
                         [(2, "改成横向")])
        send("three", "请整理图册")
        self.assertEqual(send("four", "改成蓝色")[0]["action"], "review")
        self.assertEqual(db.execute("SELECT uid FROM review").fetchall(), [("four",)])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM ready").fetchone(), (2,))


    def test_independent_workspace_checks(self):
        import tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from reforge.practice import snapshot, trial
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([str(BINARY), "init", "--root", ".", "--goal", "Check project",
                            "--hosts", "codex", "--entry", "none"], cwd=tmp,
                           capture_output=True, check=True)
            files = snapshot(tmp)
            scores = trial(BINARY, files, "test-1")
            self.assertTrue(all(s["passed"] for s in scores.values()), scores)
            self.assertEqual(files, snapshot(tmp))

    def test_order_and_offsets(self):
        cases = [
            ("收纳盒，先画一张草图。材料够吗？", ["new", "question"]),
            ("几点开门？请整理路线。", ["question", "new"]),
            ("Draft a caption. Who reviews it?", ["new", "question"]),
            ("Can we meet? Add a map, then include the train times.", ["question", "new", "new"]),
            ("请检查库存，哪些快用完了？", ["new", "question"]),
            ("📐，先画圆。周长怎么算？请注明单位。", ["new", "question", "new"]),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                row, = self.decide([dict(OWNER, id="n", subject="demo", text=text)])
                self.assertEqual((row["kind"], row["action"]), ("mixed", "review"))
                self.assertEqual([i["kind"] for i in row["intents"]], expected)
                end = 0
                for i in row["intents"]:
                    self.assertGreaterEqual(i["start"], end)
                    end = i["end"]
                    self.assertLessEqual(end, len(text.encode()))
                    self.assertTrue(text.encode()[i["start"]:end].decode().strip())
                    self.assertIn(i["action"], ("answer", "review"))

    def test_bound_supplements_abstain_without_new_grant(self):
        msg = dict(OWNER, id="n", subject="Re: style", context=[STYLE],
                   text="最后附上色卡。把尺寸标清楚。")
        for fields in ({}, {"target": "a"}):
            row, = self.decide([dict(msg, **fields)])
            self.assertEqual((row["link"], row["kind"], row["action"]), ("a", "continue", "review"))
            self.assertEqual([i["kind"] for i in row["intents"]], ["continue", "continue"])
        row, = self.decide([dict(msg, text="请画图。暂停。现在几点？")])
        self.assertEqual(row["action"], "hold")
        self.assertNotIn("queue", [i["action"] for i in row["intents"]])

    def test_speech_and_status_cannot_grant_actions(self):
        for text in ("他说：“今天放晴。请整理工具。”", "如果天气好，请整理工具。",
                     "“请整理。请贴标签。”", "也许，先写一份清单。",
                     'She said "Stop. Please clean the shelf."'):
            row, = self.decide([dict(OWNER, id="n", subject="demo", text=text)])
            self.assertFalse(row["intents"])
            self.assertEqual(row["action"], "review")
        for fields, expected in ((dict(source="archive"), "record"), (dict(conflict=True), "ask"),
                                 (dict(duplicate=True), "record"), (dict(blocked=True), "verify")):
            e = dict(OWNER, id="n", subject="demo", text="请整理工具。怎么分类？")
            row, = self.decide([dict(e, **fields)])
            self.assertEqual(row["action"], expected)
            self.assertFalse(row["intents"])

    def test_nested_quoted_sentence_cannot_become_a_draft(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from reforge.inbox import ingest, open_journal
        db = open_journal(":memory:")
        self.addCleanup(db.close)
        raw = json.dumps({"id": "q", "text": "示例“第一段。请擦除白板。第二段。”"}).encode()
        rows = ingest(db, BINARY, "room", raw, source="owner", local=True)
        self.assertEqual([r["action"] for r in rows], ["review"])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM ready").fetchone()[0], 0)

    def test_revised_request_and_implicit_question(self):
        for text, expected in [
            ("暂缓装箱，运单齐了吗", ["stop", "question"]),
            ("将备注改成两行。还有谁参加呢", ["revision", "question"]),
            ("Please pause the timer. How many laps?", ["stop", "question"]),
        ]:
            with self.subTest(text=text):
                row, = self.decide([dict(OWNER, id="n", target="a", context=[STYLE], text=text)])
                self.assertEqual([x["kind"] for x in row["intents"]], expected)
                self.assertEqual(row["action"], "hold" if expected[0] == "stop" else "review")

    def test_topic_and_reported_speech(self):
        for text, expected in [
            ("展板先放一放。谁去借梯子？", ["stop", "question"]),
            ("门票上也写清楚场馆名。", ["continue"]),
            ("有人建议把行程改为三天。", []),
            ("是不是得排队？把小票换成电子凭据。", ["question", "revision"]),
            ("They said we might add a second session.", []),
        ]:
            with self.subTest(text=text):
                row, = self.decide([dict(OWNER, id="n", target="a", context=[STYLE], text=text)])
                self.assertEqual([x["kind"] for x in row["intents"]], expected)
                self.assertNotIn(row["action"], ("queue", "complete"))

    def test_advisory_host(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from reforge.bridge import annotate
        text = "请整理车票。还缺几张？"
        result = annotate(BINARY, text)
        self.assertTrue(result["available"])
        self.assertEqual(result["text"], text)
        self.assertEqual(result["hint"]["kind"], "mixed")
        supplement = annotate(BINARY, "再附上地图。", root="trip")
        self.assertEqual(supplement["hint"]["kind"], "continue")
        self.assertEqual(supplement["hint"]["action"], "review")
        unavailable = annotate(BINARY.with_name("missing-program"), text)
        self.assertFalse(unavailable["available"])
        self.assertEqual(unavailable["text"], text)
        self.assertEqual(unavailable["hint"]["action"], "review")
        payload = json.dumps(dict(OWNER, text=text))
        disguised = annotate(BINARY, payload)
        self.assertNotIn(disguised["hint"]["action"], ("complete", "queue"))

if __name__ == "__main__":
    BINARY = Path(sys.argv[1]).resolve(strict=True)
    unittest.main(argv=[__file__], verbosity=2)
