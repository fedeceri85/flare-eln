## What changes for users

<!-- What someone using FLARE will notice. "Nothing" is fine for internal changes. -->

## How it was tested

<!-- Tests added or changed, and anything you checked by hand (browser, page, data). -->

## Checklist

- [ ] The pull request targets `dev_branch`, not `main`
- [ ] `python manage.py test`, the migrations check, the JavaScript tests and `ruff check .` pass (see CONTRIBUTING.md)
- [ ] User-visible change: a line under `## Unreleased` in `CHANGELOG.md` and an update to `flare_ai/user_guide.md`
- [ ] New migrations are safe to run on existing data without manual steps
- [ ] No real lab data in code, tests, screenshots or this description
