# Example: a README that lies

Run this from the repository root:

```sh
python3 -m proveit scan --root examples/demo --no-ledger
```

The README below says `docs/guide.md` exists. It does not. proveit prints CONTRADICTED for that
claim. Create the file, run again, and the verdict turns VERIFIED. Save a ledger before and after
and `drift` will show the repair.
