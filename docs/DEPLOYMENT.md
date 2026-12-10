# Deployment

**Nothing here has been run.** Deploying needs your accounts, so the steps are
written for you to follow. Check current free-tier terms on each provider's own
pricing page before you commit — they change often, and anything quoted here was
read on 2026-12-10.

---

## What has to be true

- One web process. The API serves the built frontend, so there is one URL and
  no CORS between halves.
- About 600 MB of RAM. xgboost, lightgbm, shap and scikit-learn are heavy; the
  512 MB tiers are marginal.
- A writable disk for `var/aegisx.db`, or the demo resets on every restart.
- An image build from the `Dockerfile`, which already runs as a non-root user
  and carries a health check.

## Options

| Provider | Free tier | Persistent disk | Sleeps when idle | Verdict |
| --- | --- | --- | --- | --- |
| **Render** | 512 MB web service | paid only | yes, ~15 min; ~50 s cold start | **Recommended.** Simplest Docker deploy, real URL, no card for the free tier. |
| Fly.io | small shared-cpu VMs | yes, free volume | configurable | Best technically — persistent volume and no forced sleep — but asks for a card. |
| Railway | trial credit | yes | no | Easiest UX, but the free allowance expires rather than renewing. |
| Hugging Face Spaces | 16 GB, Docker SDK | ephemeral | no | Generous and no card. Public by default, and an odd home for a banking-shaped demo. |
| PythonAnywhere | yes | yes | no | No Docker, no ASGI. Would need rework. |
| Vercel / Netlify | yes | n/a | n/a | Frontend only. Serverless functions will not hold this model in memory. |

**Recommendation: Render**, because for a graded demo the thing that matters is
that the URL works when someone opens it, with the fewest accounts created. Its
two real costs are a cold start of roughly a minute after idling, and no
persistent disk on the free tier — so the SQLite file resets on redeploy. For
this prototype that is acceptable: the app reseeds demo data on startup.

If the cold start is unacceptable during a live review, Fly.io with a small
volume is the better choice and the only change is the provider.

---

## Render, click by click

1. Push the branch to GitHub (see below) — Render deploys from a repository.
2. Sign in at <https://render.com> with GitHub.
3. **New → Web Service**, pick the repository, branch `aegisx/rebuild`.
4. Runtime **Docker**. Render finds the `Dockerfile` at the root. Leave the
   build and start commands empty — the image defines them.
5. Instance type **Free**.
6. Add environment variables:

   | Key | Value |
   | --- | --- |
   | `AEGISX_ENV` | `production` |
   | `AEGISX_JWT_SECRET` | a fresh random string, 32+ chars (below) |
   | `AEGISX_DEMO_PASSWORD` | something other than the README default |

   The names matter and are easy to get wrong: the app reads them through
   pydantic-settings with an `AEGISX_` prefix, so they must match the field
   names in `backend/app/config.py` exactly. A variable spelled wrongly is
   not an error -- it is silently ignored and the insecure default is used.
   `/api/health` is the check: it names every setting still at a default.
   This went wrong on the first real deployment of this project, with
   `AEGISX_SECRET_KEY` instead of `AEGISX_JWT_SECRET`, leaving a public
   site signing tokens with a secret published in the repository.
   | `AEGISX_CORS_ORIGINS` | your Render URL, once you know it |

   Generate the secret locally and paste it:

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

7. **Create Web Service** and watch the build. First build takes several minutes
   because the ML wheels are large.
8. When it is live, open `https://<your-service>.onrender.com/api/health` and
   check `configuration_warnings` is empty. It will tell you what is wrong if
   anything is.
9. Set `AEGISX_CORS_ORIGINS` to the real URL and redeploy.
10. Sign in with `admin@aegisx.demo` and the password you set, then run one
    scenario from the attack simulator so the console is not empty.

    `AEGISX_DEMO_PASSWORD` is read only when a user is CREATED
    (`seed_if_empty` skips users that already exist), so changing it does not
    update an account that is already there. On Render's free tier that is
    harmless, because there is no persistent disk and every redeploy starts an
    empty database and reseeds. Anywhere with a real disk, you must clear the
    database or change the password through the application.

### Before you call it done

- [ ] `/api/health` reports `status: ok` and no configuration warnings.
- [ ] The research page shows real numbers, not a list of missing files. If it
      does, `results/*.json` was not committed — see below.
- [ ] Sign in works with your password, and **not** with `aegisx-demo-2026`.
- [ ] Run the benign control scenario and confirm it is approved.
- [ ] Open it on a phone.

## Committing the artefacts

`.gitignore` excludes `models/*.joblib` and `data/`, so a fresh clone cannot
serve the model or show the results. Before deploying, force-add just what the
server needs:

```powershell
git add -f models/fusion_model.joblib models/text_coercion.joblib models/MODEL_CARD.json frontend/public/models/coercion-linear.json results/*.json
```

That is about 25 MB, mostly the browser model. It is within GitHub's limits and
well under the 100 MB per-file cap. The raw datasets stay excluded — they are
redistributable only under their own licences, and the scripts refetch them.

## Pushing to GitHub

The work is on `aegisx/rebuild`, branched from `vedant`. Nothing has been
pushed.

```powershell
git push -u origin aegisx/rebuild
```

Open a pull request into `vedant` if you want the history reviewable, or merge
locally first if you would rather the demo deploy from your main branch.

## Rolling back

Render keeps previous deploys: **Deploys → the last good one → Redeploy**.
Because the free tier has no persistent disk, a rollback also resets the
database, which reseeds on boot. There is nothing in it worth keeping.

To roll back the code itself, every change is a separate commit:

```powershell
git revert <commit-sha>
```

## What must stay true wherever it runs

- It is labelled a research prototype on every screen, in a band that cannot be
  dismissed. Do not remove it.
- `AEGISX_DEMO_PASSWORD` is never the README default in a public deployment.
- `AEGISX_JWT_SECRET` is never committed, and never left at its default. The
  default is in the public repository, so anyone can forge an admin token
  against a deployment that still uses it.
- CORS stays restricted to your own origin, never `*`.

## The settings the app actually reads

Generated from `backend/app/config.py`. Anything not on this list is ignored
silently, whatever it is called.

| Variable | Default | Set it in production? |
| --- | --- | --- |
| `AEGISX_ENV` | `development` | yes — `production` |
| `AEGISX_JWT_SECRET` | an insecure placeholder | **yes, always** |
| `AEGISX_CORS_ORIGINS` | permissive for local work | yes — your own origin |
| `AEGISX_DATABASE_URL` | SQLite under `var/` | only if you have a real database |
| `AEGISX_JWT_ALGORITHM` | `HS256` | no |
| `AEGISX_ACCESS_TOKEN_MINUTES` | short-lived | no |
| `AEGISX_RATE_LIMIT_PER_MINUTE` | 120 | no — raise it only to run the load test |
| `AEGISX_LOGIN_RATE_LIMIT_PER_MINUTE` | 10 | no |
| `AEGISX_SEED_DEMO_DATA` | on | no |
| `AEGISX_RESULTS_DIR` / `AEGISX_MODELS_DIR` | repo paths | no |

`AEGISX_DEMO_PASSWORD` is read separately, in `backend/app/seed.py`, and only
when a user is first created.
