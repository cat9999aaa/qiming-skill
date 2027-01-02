#!/usr/bin/env python3
"""Exercise native search on disposable authority files. Optional paired CLI benchmark."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import statistics
import subprocess
import tempfile
import time


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def invoke(binary, manifest, op="search", *, code=0, **args):
    req = dict(protocol="qiming.tool/1", request_id="test", workspace_manifest=str(manifest), op=op, args=args)
    proc = subprocess.run([binary, "--stdin"], input=json.dumps(req).encode(), capture_output=True,
                          cwd=manifest.parent, timeout=30)
    assert proc.returncode == code, (op, proc.returncode, proc.stdout[:500], proc.stderr[:500])
    response = json.loads(proc.stdout)
    if code == 3:
        return response["diagnostics"][0]["code"]
    return response["result"]


def fixture(root, count):
    base, records = root / ".qiming", root / "records"
    base.mkdir()
    records.mkdir()
    manifest = base / "workspace.json"
    write(manifest, dict(protocol="qiming.workspace/1", workspace_id="test", profile="profile.json",
                         roots={"project": {"location": "..", "access": "read-only"}}))
    mapping = {k: {"source": "/" + k} for k in
               ("id", "scope", "type", "summary", "category", "lifecycle", "review_after")}
    mapping["name"] = {"source": "/title"}
    profile = dict(protocol="qiming.profile/1", mappings={"record": mapping},
                   retrieval={"index_path": "derived/cache.sqlite"},
                   collections={"docs": dict(root="project", directory="records", pattern="**/*.json",
                                             codec="json", mapping="record")})
    write(base / "profile.json", profile)
    for i in range(count):
        write(records / f"{i}.json", dict(
            id=f"id{i:04}", title=f"Record {i}", summary="Straße" if i % 20 == 0 else "Other",
            category="note" if i % 2 == 0 else "event", type="entry", scope="internal" if i == 1 else "workspace",
            lifecycle="archived" if i == 2 else "active", review_after="2000-01-01",
            body="body-only-例" if i == 0 else "source text", alternate=f"Alt {i}"))
    return manifest, records, profile, base / "derived/cache.sqlite"


def comparable(result):
    cov = {k: v for k, v in result["coverage"].items() if k not in ("index_hits", "source_fallbacks")}
    return result["items"], result["next_cursor"], cov


def contract(binary):
    with tempfile.TemporaryDirectory() as tmp:
        manifest, files, profile, cache = fixture(Path(tmp), 8)

        def query(**kwargs):
            return invoke(binary, manifest, **kwargs)

        cases = [{}, {"query": "STRASSE"}, {"query": "body-only-例"},
                 {"scope_ids": ["internal"]}, {"categories": ["note"]}, {"types": ["other"]},
                 {"ref": {"workspace_id": "test", "id": "id0004"}}, {"include_history": True}, {"limit": 2}]
        expected = [query(**case) for case in cases]
        assert expected[1]["items"][0]["match"] == "metadata"
        assert expected[2]["items"][0]["match"] == "text"
        assert not cache.exists()
        query(op="reindex")
        pristine = cache.read_bytes()
        assert b"body-only-" not in pristine
        with closing(sqlite3.connect(cache)) as db:
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)
            assert db.execute("select count(*) from records").fetchone() == (8,)
        for case, direct in zip(cases, expected):
            indexed = query(**case)
            assert comparable(indexed) == comparable(direct), case
            assert not indexed["warnings"] and indexed["coverage"]["index_hits"] == 8
        assert cache.read_bytes() == pristine
        cursor = expected[-1]["next_cursor"]
        assert query(limit=2, cursor=cursor)["items"]
        # Equal length and restored mtime must still invalidate a cached row.
        path = files / "0.json"
        old, st = path.read_bytes(), path.stat()
        path.write_bytes(old.replace(b"Record 0", b"Edited 0"))
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
        edited = query(query="Edited 0")
        assert len(edited["items"]) == 1 and edited["coverage"]["index_hits"] == 7
        assert edited["coverage"]["source_fallbacks"] == 1 and not query(query="Record 0")["items"]
        assert query(limit=2, cursor=cursor, code=3) == "STALE_CURSOR"
        path.unlink()
        assert not query(query="Edited 0")["items"] and query()["coverage"]["visited"] == 7
        write(path, {"id": "new", "title": "Added"})
        assert query(query="Added")["items"][0]["id"] == "new"
        path.write_bytes(b'{"id":')
        assert query(code=4)["coverage"]["errors"]
        path.write_bytes(old)
        redirect = manifest.parent / "redirects.json"
        write(redirect, {"test:id0000": {}})
        assert not query(query="STRASSE")["items"]
        redirect.unlink()
        custom = manifest.parent / "profile.json"
        before = custom.read_bytes()
        profile["mappings"]["record"]["name"]["source"] = "/alternate"
        write(custom, profile)
        mapped = query(query="Alt 0")
        assert mapped["items"][0]["name"] == "Alt 0" and not mapped["coverage"].get("index_hits")
        custom.write_bytes(before)
        with closing(sqlite3.connect(cache)) as db:
            db.execute("UPDATE search_v1 SET metadata='{}'")
            db.commit()
        assert comparable(query()) == comparable(expected[0])
        cache.write_bytes(b"not a database")
        assert comparable(query()) == comparable(expected[0])
        assert cache.read_bytes() == b"not a database"
        cache.unlink()
        assert comparable(query()) == comparable(expected[0]) and not cache.exists()
        query(op="reindex")
        assert query()["coverage"]["index_hits"] == 8
        # Partial coverage and uncached collections still participate in search.
        notes = files.parent / "notes"
        notes.mkdir()
        (notes / "mapped.md").write_text("---\nid: front\ntitle: Heading\n---\nparagraph", encoding="utf-8")
        (notes / "plain.md").write_text("no front matter", encoding="utf-8")
        profile = json.loads(custom.read_text(encoding="utf-8"))
        profile["collections"]["notes"] = dict(root="project", directory="notes", pattern="**/*.md",
                                               codec="markdown-frontmatter", mapping="record")
        write(custom, profile)
        mixed = query(code=4, query="paragraph")
        assert mixed["items"][0]["id"] == "front" and mixed["coverage"]["skipped_count"] == 1
        query(op="reindex", collections=["docs"])
        partial = query(code=4, query="paragraph")
        assert comparable(partial) == comparable(mixed) and partial["coverage"]["index_hits"] == 8
        query(op="reindex", code=4)
        rebuilt = query(code=4, query="paragraph")
        assert comparable(rebuilt) == comparable(mixed) and rebuilt["coverage"]["index_hits"] == 9


def benchmark(binary, baseline, count, rounds):
    with tempfile.TemporaryDirectory() as tmp:
        manifest, _, _, cache = fixture(Path(tmp), count)
        report = {}
        executables = {"baseline": baseline, "candidate": binary}
        reference = comparable(invoke(baseline, manifest, query="STRASSE"))
        for name, exe in executables.items():
            before = time.perf_counter_ns()
            invoke(exe, manifest, "reindex")
            elapsed = (time.perf_counter_ns() - before) / 1e6
            result = invoke(exe, manifest, query="STRASSE")
            assert comparable(result) == reference
            if name == "baseline":
                from_old_index = invoke(binary, manifest, query="STRASSE")
                assert comparable(from_old_index) == reference
            report[name] = {"reindex_ms": round(elapsed, 3), "bytes": cache.stat().st_size,
                            "hits": result["coverage"].get("index_hits", 0), "warnings": result["warnings"]}
        # Same authority files, same compatible SQLite database, alternating process order.
        samples = {name: [] for name in executables}
        for i in range(rounds):
            for name in (reversed(executables) if i % 2 else executables):
                start = time.perf_counter_ns()
                result = invoke(executables[name], manifest, query="STRASSE")
                samples[name].append((time.perf_counter_ns() - start) / 1e6)
                assert comparable(result) == reference
        for name, values in samples.items():
            report[name]["median_ms"] = round(statistics.median(values), 3)
        return {"records": count, "rounds": rounds, "matched": reference[2]["matched"], **report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--records", type=int, default=201)
    parser.add_argument("--rounds", type=int, default=7)
    args = parser.parse_args()
    candidate = args.binary.resolve()
    contract(candidate)
    print("PASS indexed search, mapped metadata, fallback and invalidation")
    if args.baseline:
        print(json.dumps(benchmark(candidate, args.baseline.resolve(), args.records, args.rounds)))
