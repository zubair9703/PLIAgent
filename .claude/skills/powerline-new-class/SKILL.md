---
name: powerline-new-class
description: Add a user-labeled example as a versioned new class, then detect it through Astra reference context or a compatible detector without renumbering existing labels.
---

# Register an example and enable its class

Read [the new-class contract](references/new-class-contract.md). Treat example
registration and target-image annotation as separate, auditable operations.

1. Accept a source image, explicit example box, class definition and export mappings.
   If identity/extent is ambiguous, obtain the user's correction rather than guess.
2. Validate source hash, primary frame, geometry, class semantics and ID uniqueness.
3. Write a new immutable ontology/reference version and a stable registration ID.
   Repeating the same registration must not create another class or example.
4. Include its definition, labeled example and available counterexamples in Astra's
   proposal/correction/QA context for new runs.
5. Mark detector coverage explicitly. An older closed-set detector cannot acquire a
   new class by adding a name to its class map; use Astra for uncovered classes.
6. Test detection on separate targets, absence and confusing classes, review routing,
   exact-reuse invalidation, export mappings and persisted-run version isolation.

Do not claim reliable generalization from one example or claim model training
occurred. Keep the original ten class identities unchanged.
