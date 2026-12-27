# Claude Code instructions: DeWarmte Stooklijnanalyse

This file applies to the entire repository. Read `AGENTS.md` first and treat it as the canonical, detailed maintenance guide. If `AGENTS.md` is absent, follow the safeguards below and inspect the code before changing anything. If these files conflict, stop and explain the conflict rather than silently choosing.

## Project context
- GitHub repository: `promuta/DeWarmte-Stooklijnanalyse`.
- Home Assistant custom integration: `custom_components/dewarmte_stooklijn/`.
- Distribution through HACS; validation through HACS, hassfest and repository tests.
- Purpose: analyze heating curves (stooklijn) and offer recommendations for DeWarmte heat pumps.
- User-facing labels and documentation are in Dutch; code identifiers can remain English.

## Non-negotiable safety and compatibility rules
1. Keep the integration **read-only** toward the heat pump. Never add commands that change heat-pump setpoints, modes or operating state. The existing **Herbereken** action may recalculate analysis data.
2. Preserve existing entity IDs, unique IDs, configuration keys, units and migration behavior unless an explicit migration is requested.
3. Do not modify unrelated dashboards or write directly into Home Assistant `.storage` files.
4. Keep calculation logic independently testable in pure Python where possible; avoid unnecessary dependencies.
5. Do not invent Home Assistant APIs. Verify integration interfaces against the target Home Assistant version, particularly Lovelace/dashboard internals. Clearly distinguish syntax/unit tests from a real Home Assistant runtime test.
6. Never change the version number or publish a release unless requested.

## Before making changes
- Read `AGENTS.md`, `README.md`, `custom_components/dewarmte_stooklijn/manifest.json`, the relevant implementation and its tests.
- Inspect the current git status and diff; do not overwrite unrelated local edits.
- State the affected files, compatibility risks and expected behavior.

## Dashboard conventions
- Keep the dashboard read-only except for the existing **Herbereken** action.
- Preserve the four views: **Nu**, **Stooklijn**, **Analyse**, **Status**, unless the user asks otherwise.
- Resolve actual entity IDs from the integration/registry rather than assuming fixed installation-specific names.
- Dashboard registration must not prevent the underlying analysis integration from starting if it fails.
- Avoid unsupported assumptions about internal `lovelace` collections, abstract methods and frontend panel APIs; add tests or a version-specific validation plan.

## Sensors, calculations and units
- Keep power measurements in W where the dashboard calls for instantaneous power, not kWh.
- Temperature differences may be displayed in °C numerically, but must not be treated as absolute temperatures or converted with a 273.15 offset.
- Preserve user-configured minimum heat-pump modulation and its fallback behavior; verify the configuration flow, translations and displayed source of the value.
- For formula changes, update both tests and the README explanation, including assumptions and units.

## Manifest and HACS
- Keep `manifest.json` valid and its keys in the order expected by hassfest.
- Declare Home Assistant component dependencies actually used by the code (`dependencies` or `after_dependencies` as appropriate); check Lovelace/frontend usage carefully.
- Keep root `hacs.json` minimal and valid; do not add unsupported options.
- Do not assume a successful HACS or hassfest run proves the dashboard works at runtime.

## Validation before proposing a commit
Run, where supported by the repository environment:

```bash
python3 -m compileall -q custom_components/dewarmte_stooklijn
python3 -m pytest -q tests
python3 -m json.tool custom_components/dewarmte_stooklijn/manifest.json >/dev/null
python3 -m json.tool hacs.json >/dev/null
```

Review `git diff --check` and `git diff`. Report what was actually run, what passed, and what could not be tested. For dashboard changes, include a Home Assistant restart and log verification checklist. Do not claim end-to-end validation without a running Home Assistant instance.

## Change delivery
- Prefer focused patches over rewriting whole files.
- Update Dutch documentation and translations when behavior or options change.
- Explain breaking changes, migration steps and any required release/version bump.
- Never force-push, delete user data or publish releases without explicit authorization.
