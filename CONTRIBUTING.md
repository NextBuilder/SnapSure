# Contributing to SnapSure

Thanks for helping make tool changes on the Snapmaker U1 more reliable.

## Set up

```bash
git clone https://github.com/NextBuilder/SnapSure.git
cd SnapSure
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,browser]"
playwright install chromium
```

## Run it without a printer

```bash
snapsure twin --speed 50
snapsure run --printer 127.0.0.1:7125
```

Run each in its own terminal, then open http://localhost:7130 to watch the simulated U1 wear out a toolhead.

## Before you open a pull request

```bash
ruff check . && ruff format --check .
pytest
```

- Keep changes small and focused, one topic per pull request.
- Add or update a test for any change in behaviour.
- If you change the demo story, run `snapsure record` so `snapsure/web/demo.json` stays in step.
- Real U1 logs are the most valuable thing you can share. Attach them to an issue.

## Reporting problems

Use the issue forms for bugs and ideas. Report security problems privately, as described in the [security policy](SECURITY.md).
