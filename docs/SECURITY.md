# Security Architecture

## Core Security Principles

1. **No LLM-Only Policy Enforcement:** Dietary, allergen, budget, and confirmation rules are enforced deterministically in backend Python services and database constraints—never solely in LLM prompts.
2. **Untrusted Data Isolation:** Restaurant descriptions in `twiggy_genie_v1/restaurants.json` contain adversarial prompt injections. All catalog text is treated strictly as untrusted data.
3. **Database-Level Integrity:** `CHECK` constraints, `FOREIGN KEY` constraints, `UNIQUE` constraints, and parameterized SQLAlchemy queries protect data integrity and prevent SQL injection.
4. **Configuration & Secrets:** Secrets and environment-specific settings are loaded via `pydantic-settings` from `.env` (gitignored) and never committed to source control.

*This document will be expanded in Sprint 3 (Authentication, Authorization, Confirmation Integrity, Concurrency) and Sprint 4 (Prompt Injection Defense).*

