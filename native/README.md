# Native Linux tools

From the repository root on Linux, build the release tools with Cargo and Python 3.11 or later.

```sh
python3 native/build.py
```

Each crate keeps its own `Cargo.lock`. The first build needs access to its locked dependencies. With the dependencies in Cargo's cache, use `python3 native/build.py --offline`. The script prints the SHA-256 and installation path of each executable.

The seed receives `skills/qiming/scripts/native-bin/qiming-scope` and `skills/qiming/scripts/native-bin/qiming-write`. Initialize a clean project from that seed to copy the executables into the project's own Skill under `scripts/native-bin/`. The reader implements `scope_check`, `search` and `handoff_summary`. The writer requires an explicitly selected isolated workspace.

For process-interruption tests, run `python3 native/build.py --offline --fault-test`. This builds the writer with the `fault-injection` Cargo feature in `native/target/fault-test/`, prints its path and leaves both installed release executables intact. Only the test writer pauses at a durable checkpoint when `QIMING_TEST_PAUSE` is `prepared` or `replaced`.

The two crate directories are siblings because the writer reuses the reader's workspace manifest and scope modules. Keep that layout when copying these sources.
