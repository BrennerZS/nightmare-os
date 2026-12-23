# NIGHTMARE AI

Implemented: tool registry with risk levels (read, change, privileged); parameter validation (strict patterns, no leading dash, exact key set); role gate for privileged tools (owner or admin); human confirmation for change and privileged tools; commands built as argument lists and never passed to a shell; timeouts; hash-chained audit log (0600) that records denials too; user-controlled memory (0600, list and forget); provider interface with a null provider that says no model is configured; two offline intents (failed services, disk usage).

Reserved: tool names beginning with `shell.`, `security.disable`, `audit.disable`, `audit.clear` or `policy.weaken` cannot be registered, so the assistant cannot be given a way to switch off the security architecture through the registry. This is a registry rule; it does not stop code outside the registry.

Not implemented: any model, cloud provider, local model runner, voice, task planner, context manager, desktop integration, rollback. Status line: NIGHTMARE AI - PLANNED / NOT INSTALLED (as a model).

Tests: tests/sovereign/test_new_packages.py.
