# PUBLISH.md — Phase 7 runsheet (the PyPI publish is [Rajat]'s)

Everything below is ordered and checkbox-shaped (the P8_DEPLOY pattern): when every box
is ticked, `action.yml`'s PyPI mode unlocks and external repos can
`pip install` the gate. **Authored ≠ executed is already honest here:** `uv build` is
proven locally (see Phase 0), the publish itself needs your account.

## Phase 0 — decisions (5 min, no account needed)

- [ ] **The name is taken.** Checked live 2026-12-02 via the PyPI JSON API:
      `evalops` is **TAKEN** (v0.0.6, summary "evalops - TGSC"); **`evalops-gate` is
      AVAILABLE** (404). Decide the distribution name:
      - **Lean (my default): publish as `evalops-gate`, keep the import `evalops`.**
        One line in `pyproject.toml` (`name = "evalops-gate"`); CLI command and
        `import evalops` stay unchanged (the beautifulsoup4/bs4 pattern). Honest caveat:
        installing BOTH `evalops` (TGSC) and `evalops-gate` in one venv could collide if
        their import package is also `evalops` — unlikely to matter, worth knowing.
      - Alternative: rename everything (`evalops_gate` import too) — more churn, zero
        collision risk.
- [ ] Confirm the license. `LICENSE` is MIT under your name (the portfolio-friendly
      default). If you want something else, change it BEFORE the first publish —
      a published license is a promise.

## Phase 1 — account + token (10 min, once)

- [ ] PyPI account at https://pypi.org/account/register/ (use your GitHub email), enable 2FA.
- [ ] Create an API token (scope: "entire account" for the FIRST upload; after the project
      exists, replace it with a project-scoped token — least privilege).
- [ ] Do NOT commit the token anywhere. It lives in your shell for one command.

## Phase 2 — build + publish (10 min)

```bash
cd evalops
# if Phase 0 chose evalops-gate: edit pyproject.toml name first, then:
uv build                 # [PROVEN locally 2026-12-02: wheel + sdist build clean]
uv publish --token pypi-XXXX...
```

- [ ] `uv build` green (dist/ has .whl + .tar.gz)
- [ ] `uv publish` green
- [ ] **Verify from a THROWAWAY venv** (the fresh-clone discipline, package edition):
      ```bash
      uv venv /tmp/evalops-check && cd /tmp/evalops-check
      uv pip install evalops-gate            # or evalops if you somehow got the name
      .venv/bin/evalops --version            # prints the published version
      ```
- [ ] Tag the commit: `git tag evalops-v0.1.0 && git push origin evalops-v0.1.0`

## Phase 3 — what the publish unlocks (15 min, same day)

- [ ] `action.yml` PyPI mode: replace the fail-loudly placeholder in the
      `evalops-path: ""` branch with `pip install <published-name>` + run. (It was built
      to FAIL until this exact moment — a gate that cannot run must not pass.)
- [ ] README "GitHub Action" snippet: un-comment the external-repo usage line.
- [ ] `ci-narration.yml`'s Action step: optionally drop `evalops-path` on one gate to
      dogfood the PyPI mode in our own CI.

## Not publish-shaped (parked, not forgotten)

- Postgres CI leg (`EVALOPS_DATABASE_URL` is wired; a real PG service container in CI is
  a later walk).
- OTel/auto ingest into `candidates add` (named next rung in the README).
