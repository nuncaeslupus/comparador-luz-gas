## Reviewing and merging

Every PR needs green CI and a review before it merges. CodeRabbit does not review this
repo on its own, so ask it with a `@coderabbitai review` comment on each PR; its plan
allows about one review an hour. If it will not review, review the diff yourself and
record that review as a PR comment. Then merge: do not wait for the owner.

<!-- claude-arsenal: auto-managed -->
## Automatic session protocol

**Spawned by another session with a task assigned?** Skip to it: implement, run the
gate, and let `claude-arsenal/bin/open_task_pr.sh` push. If it prints `branch:<name>`,
return that line and stop. Never claim or release.

Otherwise, every session, without waiting to be asked, run the session-start protocol
below (`session_start.sh`, then `task_select.py`). Handover: `arsenal/session/handover.md`.
Specs and plans: `status/specification.md`, `status/plan.md` (a workspace's at
`arsenal/project/<ws>/`), also for another plugin's brainstorming or planning skill.

@claude-arsenal/AGENTS.md
<!-- /claude-arsenal: auto-managed -->

## Flujo de trabajo de este repo

**Ningún cambio se sube directo a `main`, ni siquiera uno trivial (docs, handover).**
Siempre rama + PR. `main` tiene branch protection: exige PR, que pase el CI (`test`) y
que reporte cualquier check de revisión que el repo tenga configurado; sin eso, ni
siquiera un admin puede mergear (`enforce_admins`).

Antes de mergear, comprueba qué bots de revisión están activos en el repo (no asumas
cuáles — cada repo puede tener otros, o ninguno) y aprovecha sus reglas:

- Si un bot no ha comentado ni dejado check en el PR, puede que no se dispare solo.
  P. ej. **CodeRabbit no revisa automáticamente repos con pocas estrellas** en el plan
  gratuito; pídeselo a mano comentando `@coderabbitai review` (o `full review`) en el PR.
  Otros bots tendrán sus propios disparadores — descúbrelos antes de asumir que "no hay
  bot" cuando puede que solo haga falta pedírselo.
- No des un PR por listo hasta que el/los check(s) de revisión configurados hayan
  reportado, no solo el CI.
