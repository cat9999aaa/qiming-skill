# Detect a coding agent retry loop offline

## Define the failure

A parser omits a required field twice. The same model made both attempts on the same task without progress. Give that error a short fingerprint so your record can omit the request body.

## Run a local example

```
printf '%s\n' '[{"task":"parse","scope":"dev","model":"a","fingerprint":"missing","kind":"reasoning_error","progress":false},{"task":"parse","scope":"dev","model":"a","fingerprint":"missing","kind":"reasoning_error","progress":false}]' | qiming reforge route - a b --threshold 2
```

Here `a` and `b` stand for available models. Expect `next_model` to be `b`. Reforge only returns a recommendation. No model runs and no account settings change.

## Try a control

Set the second `progress` to `true` and rerun. The recommendation should disappear. Track a permission denial or a missing input separately. Neither identifies a reasoning failure.
