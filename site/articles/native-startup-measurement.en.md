# How to read native CLI startup benchmarks

## Check output parity first

The published `inspect` comparison used one Linux x86_64 workspace and two implementations, including the v1.0.0 native binary. Each of the 11 matched pairs produced equivalent JSON and exit status.

## Read the medians

The reported medians were about 138.35 ms and 2.66 ms. Each run started a new process and included JSON input and output. The operating system cache was left untouched between runs. These numbers describe that setup and version.

## Repeat with the same boundaries

Record both versions, machine, command, sample count and errors. If outputs differ, investigate before comparing timings. The measurements on the home page link to the raw observations and reproduction script. Process startup tells you little about total task duration or inference costs.
