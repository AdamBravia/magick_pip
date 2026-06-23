# Magick PIP

Performance Improvement Plan (PIP) module for ERPNext / Frappe HR **v16**.

- **Two start modes:** *Standalone* (start a PIP any time) or *From Performance
  Evaluation* (triggered from `magick_performance` when a manager's
  recommendation is PIP).
- **Auto-fetch contacts:** employee email and **line-manager email pulled from
  the employee's `Reports To`** record — no manual typing.
- **Flexible structure:** one child table (`PIP Area of Concern`) covers both a
  simple PIP (1–2 rows) and a structured one (Observed / Expected / Action Plan /
  Measurement per concern).
- **Google Workspace meeting automation:** *on hold / dormant.* Code ships but
  is disabled by default and requires Workspace admin (Domain-Wide Delegation)
  to enable. The app installs and runs fully without it.

---

## DocTypes
- `Performance Improvement Plan` (master)
- `PIP Area of Concern` (child)
- `PIP Review Meeting` (child)
- `PIP Settings` (single)

---

## Install on the trial ERP (Rancher backend)
Run inside the **backend** container, from the bench directory
(e.g. `/home/frappe/frappe-bench`):

```bash
bench get-app https://github.com/<your-username>/magick_pip.git
bench --site frontend install-app magick_pip
bench --site frontend migrate
bench --site frontend clear-cache
```

> **Multi-container note (the usual gotcha):** in frappe_docker the `frappe-bench`
> volume is shared across backend / scheduler / queue / websocket / nginx, so
> `get-app` once in the backend makes the app visible everywhere — just
> **restart the worker + scheduler pods** so they reload the new app. For a
> production image, bake the app in instead (add to `apps.json` and rebuild).

---

## Push this code to your GitHub (do this first)
Create an **empty** repo on GitHub (no README / license / .gitignore — avoids a
first-commit conflict), then from this folder:

```bash
cd magick_pip
git init
git add -A
git commit -m "Initial commit: PIP module"
git branch -M main
git remote add origin https://github.com/<your-username>/magick_pip.git
git push -u origin main
```

If the repo is private, `bench get-app` on the server needs read access — use a
token in the URL or an SSH deploy key on that container.

---

## Two things to wire after install
1. **From Performance Evaluation:** in
   `magick_pip/pip/doctype/performance_improvement_plan/performance_improvement_plan.py`,
   inside `create_pip_from_evaluation()`, set `ev.employee` (and the optional KRA
   loop) to your `magick_performance` evaluation DocType's fieldnames. Set the
   DocType name in **PIP Settings → Source Evaluation Doctype**. Then call
   `create_pip_from_evaluation(evaluation_name)` from the recommendation = PIP path.
2. **Standalone:** nothing to wire — just create a new *Performance Improvement
   Plan* and set Initiation Source = Standalone.

---

## Enabling Google meeting automation later (when you have Workspace admin)
1. Google Cloud Console → enable **Google Calendar API**.
2. Create a **Service Account** → JSON key → note the numeric **Client ID**.
3. Admin Console → Security → API controls → **Domain-Wide Delegation** → add
   the Client ID with scope `https://www.googleapis.com/auth/calendar`.
4. Provide the key — preferred: mount it as a secret and set
   `"pip_google_sa_key_path": "/path/to/sa-key.json"` in `site_config.json`
   (alternative: paste into PIP Settings → Service Account JSON, encrypted).
5. Install libs in **backend + worker/scheduler** containers:
   `pip install google-api-python-client google-auth`
6. PIP Settings → tick **Enable Google Integration**. The
   *Schedule PIP Review (Google Meet)* button then appears on the form; it
   creates a Calendar event with a Meet link and emails invites to the employee
   and line manager (organizer = line manager by default).
