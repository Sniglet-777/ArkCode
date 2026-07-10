# Full20 Migration Log

## Phase 0 - Deterministic Baseline And Compatibility Gate

- Source reference: parent README and `s20_comprehensive/code.py` were verified
  as the canonical endpoint; direct parent tests cover only todo normalization
  and compaction tool-pair behavior.
- Target changes: deterministic FakeLLM test fixture, provider-isolation
  regression, conservative backslash path rejection, and existing lint/type
  corrections.
- Migration classification: existing formal implementation retained; no s20
  production code copied in this phase.
- Safety adaptation: policy rejects path syntax whose meaning differs between
  POSIX execution and Windows parsing.
- Baseline before repair: 288 passed, 2 failed, 5 deselected; ruff 2 findings;
  mypy 1 finding.
- Verification after repair: 291 passed, 5 deselected; ruff passed; mypy passed
  for 72 source files.
- Status: complete.

Future phase entries append here; completed entries are not rewritten to hide
failed attempts or safety-driven deviations from the teaching source.

## Phase 1 - Provider-Neutral Runtime And Bounded Recovery

- s20 source: `code.py:1942-2060` loop and `code.py:1208-1268` recovery.
- Target: `llm/models.py`, Anthropic/OpenAI adapters,
  `runtime/execution_scope.py`, cancellation, and the existing loop.
- Migration classification: split/adapt.
- Safety adaptation: provider dictionaries stay in adapters; runtime uses typed
  blocks. Execution checks cancellation, deadline, turn budget, and tool budget.
  The retry request factory rebuilds each request with the active fallback model.
- Compatibility: legacy block dictionaries remain accepted for one release by
  the model compatibility field; newly created runtime messages use typed blocks.
- Repair rounds: old private adapter helper restored at the adapter boundary;
  old identity-preserving wire tests retained; optional OpenAI import made lazy.
- Verification: adapter/runtime/recovery 62 passed; full non-Docker 298 passed,
  5 deselected; ruff and mypy passed (75 source files).
- Status: complete.
