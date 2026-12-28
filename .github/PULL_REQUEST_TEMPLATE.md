<!--
One paragraph: what changes, why, how you tested it (what you ran and its result), and what goes live with the merge.

Before opening:
  - tests added or updated; `npm test` passes; the coverage floor in vitest.config.ts is never lowered
  - `npm run typecheck` and `npm run build` are clean
  - no secrets (.env, parameter values, *.sqlite); every product that trusts this service was considered; an error still stops the service
Link an issue of this repository with `Closes #N`.
-->
