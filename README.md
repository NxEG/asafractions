# asafractions

Static site published at https://nxeg.github.io/asafractions/ . Every HTML file here is
generated; edit the generator, not the pages.

## How publishing works

The site publishes through GitHub Actions, not from a branch. Pages is set to
`build_type: workflow`, and `.github/workflows/deploy.yml` is the only path to the live site:

1. `check` job: `tests/guard_cases.py`, `scripts/check_structured_data.py`,
   `scripts/check_content.py`, `scripts/check_sitemaps.py`.
2. Then `configure-pages` and `upload-pages-artifact`.
3. `deploy` job (`needs: check`): `actions/deploy-pages`.

A failing guard stops the run before the artifact is uploaded, so the deploy job never
starts and the live site keeps whatever it already had. That is deliberate: there is no
way to publish content that fails a check.

`.github/workflows/structured-data.yml` is the nightly sweep (03:58 UTC) of the same checks.
It does not trigger on push, so there is only one light per push.

## If publishing stops working

Publishing depends on `deploy.yml` itself. If that workflow breaks - bad YAML, a permissions
problem, or Actions trouble - the site cannot publish at all until it is fixed. The site keeps
serving the last successful deployment, so nothing goes offline; it just stops updating.

### Rollback to branch publishing, about 30 seconds

Settings: **Settings -> Pages -> Build and deployment -> Source: Deploy from a branch**,
branch `main`, folder `/`, Save. The next push to `main` then publishes the branch directly,
with no checks in front of it.

Or with a token that has admin on this repo:

```
curl -X PUT \
  -H "Authorization: Bearer $TOKEN" \
  -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/NxEG/asafractions/pages \
  -d '{"build_type":"legacy","source":{"branch":"main","path":"/"}}'
```

Remember that a branch rollback removes the guard: whatever is on `main` goes live. Run the
four scripts above by hand before pushing until the workflow is fixed, then switch back with
`{"build_type":"workflow"}`.

**Also disable `deploy.yml` while the site is back on a branch.** It keeps triggering on every
push, and once the branch build is what publishes, a green run there no longer means the site
went live - it is a light wired to nothing, and someone will trust it. Either

```
gh workflow disable deploy.yml
```

or rename the file to `deploy.yml.off`. Re-enable it (or restore the name) when you switch the
source back to GitHub Actions.

## Checks worth running before any push

```
python3 tests/guard_cases.py
python3 scripts/check_structured_data.py --root .
python3 scripts/check_content.py --root .
python3 scripts/check_sitemaps.py
```
