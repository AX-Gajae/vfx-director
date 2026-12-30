# Working rules

- This is **VFX Director**, a fork of yc9954/vfx-skills. Read README and route only the current stage.
- Never hardcode a user's home path. Resolve from `__file__`, explicit configuration, or tool discovery.
  The repository name contains a space: subprocesses must use argument arrays; quote shell paths.
- `.local/legacy` contains private historical projects, not publishable source. Inspect narrowly when needed.
  Preserve original assets, receipts, hash evidence, credentials, and nested repositories.
- Existing `film_state.json` is the project record. Don't fork a second state framework or rewrite old evidence.
- Paid submission requires real current user authorization for this exact scope and account.
  `job approve` only records that authority; a local JSON record cannot create it.
  Never call paid tools merely to test code. Unit tests mock the provider.
- `doctor`, route selection and status checks do not authorize uploads, new jobs or retries.
  Unknown submission: inspect service history, never blindly retry or erase the attempt ledger.
- Request-bound one-attempt receipts are safety guards, not a security boundary against the local file owner.
- The user-selected backend and full deliverable take precedence over skill examples.
  Don't replace a requested finished Higgsfield video with endless Blender/plugin tests.
- Follow the user's preparation method. Image-first work can proceed without Blender previs.
  Select previs only when requested or needed to resolve a concrete spatial/motion issue; keep its scope minimal.
- For skill edits read skill-creator and the target SKILL.md fully, follow required references,
  and run metadata/link validation plus bounded forward tests.
- Before commit: run tests, skill validation, and `tools/check_publish.py` after staging.
  Stage explicit source directories; never force-add `.local`, raw media or secrets.
- Report what was actually verified. GPU discovery, job success and physical/acting quality are separate facts.

## Finish the requested work

- Optimize time to a complete, verified result. Use the latest request to identify all outputs, locked
  choices and necessary checks. Reuse valid work. Go directly to the shortest authorized action
  that resolves an outstanding requirement, then continue until the complete scope is delivered.
- For a clear fix, perform the fix directly. Check the affected interval, its boundaries and the
  delivered version. Do not repeat sourcing, planning, rendering or analysis without a reason.
  When a method stalls, change the method. Keep working on independent outputs while one is blocked.
- Prediction and replay are optional research activities. Never wait for a forecast, a hypothetical
  preference or a simulated response to proceed. Apply live user instructions directly. Retain
  existing authorization boundaries, especially for paid, destructive or external operations.
- For multiple recorded outputs, `python vfx.py crew BACKEND next --state PATH` shows verified work
  and remaining gaps. Skip this command and any new bookkeeping when the next action is clear.
  Do not require the user to fill a template. A handoff or route alone does not finish a task.

## Production handoffs

- For stage selection use `python vfx.py crew BACKEND STAGE [--specialist NAME] [--state PATH]` for the current request.
  Read only the returned skill paths and relevant references. Use the named role's task and return fields.
  If delegation is requested and available, send that packet to the matching project agent.
  Otherwise perform the same role directly. Only the parent edits the production state.
- For a prediction request use review with the decision specialist. Keep later replies, known answers
  and future edits out of the input. Freeze the independent scoped packet before feedback.
  Label the first reply without seeing the forecast. Compare after recording.
  See [the evaluation protocol](docs/decision-method.ko.md). Never infer
  approval from a prediction, a scoped preference or the absence of reported defects.
- Keep project media and measurements in an ignored private folder. Use synthetic fixtures for tests.
  Inspect before writing. See [the production guide](docs/director.ko.md) for the state contract.
- Change stage ownership in config/crew.json, regenerate with tools/sync_agents.py, then validate.
  Do not hand-edit generated profiles or add permission overrides.
