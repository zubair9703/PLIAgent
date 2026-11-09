# Claude Code implementation handoff

Created 2026-11-08. **Instruction package only; runtime migration not performed.**

Start Claude Code in this repository. It can read the root [CLAUDE.md](../CLAUDE.md)
and discover the project skills below. The filename uses Claude Code's documented
uppercase convention. These files guide development; they are not an Anthropic
runtime dependency and are not automatically sent to Astra.

## Requested changes and where they are specified

| User requirement | Detailed contract |
| --- | --- |
| Every input used to propose boxes | [Proposal input contract](../.claude/skills/powerline-box-proposal/references/input-contract.md) |
| Replace Code-Bridge with OpenAI API | [Migration contract](../.claude/skills/powerline-openai-migration/references/migration.md) |
| ReAct with all system, human, AI and tool messages | [Graph design](../.claude/skills/powerline-react-workflow/references/react-design.md), [complete message templates](../.claude/skills/powerline-react-workflow/references/messages.md) |
| Keep the developed workflow | [QA, review and export contract](../.claude/skills/powerline-qa-review-export/references/quality-workflow.md) |
| ML predictions followed by Astra correction and QA | [Detector contract](../.claude/skills/powerline-model-proposals/references/detector-contract.md) |
| Accept a new-class example and detect that class | [New-class contract](../.claude/skills/powerline-new-class/references/new-class-contract.md) |

## Current versus target

| Area | Current application | Requested implementation |
| --- | --- | --- |
| Inference | `AstraProvider` uses `codex_bridge.CodexClient` | Official OpenAI Python SDK, Responses API, API key |
| Lifecycle | `api.py` imports bridge graph driver | Package-owned deterministic async lifecycle |
| Orchestration | Predetermined LangGraph annotation/correction/QA nodes | LangGraph-controlled ReAct tool decisions with hard budgets |
| Context | Fresh inference thread; explicit payload per task | Persisted message journal and per-image ReAct history; isolated QA context |
| Existing boxes | Opt-in `correction_context=existing_boxes` | Included for corrections and detector refinement by default |
| Initial proposals | Astra or approved exact-image reuse | Exact reuse first; otherwise compatible detector then Astra, or Astra alone |
| New classes | Ten configured classes; no example-registration workflow | Versioned example registration and detection with the extended ontology |
| Approval | Staged candidates, visual QA and human review | Preserve those gates across every proposal source |
| Interfaces | Shared CLI/notebook async functions | Preserve interfaces and add model/example configuration |

No local detector weight files were found in the inspected project source/configuration
paths. Detector selection must remain explicit. Existing result files do not verify
the proposed API adapter or ReAct implementation.

## Recommended implementation order

1. `/powerline-openai-migration`: move deterministic lifecycle into the application,
   add the direct adapter, preserve the offline provider, verify cancellation and
   durable resume. Do not delete working bridge code before replacing its callers.
2. `/powerline-box-proposal`: extract one context builder from current prompts,
   preserve all knowledge and coordinate inputs, and define typed revision contracts.
3. `/powerline-react-workflow`: add model/tool edges, message persistence and bounded
   decisions. Run synthetic fixtures with mocked API responses before live calls.
4. `/powerline-qa-review-export`: preserve the initial baseline and conditional
   corrections, comparative QA, review, idempotent exports and notebook behavior.
5. `/powerline-model-proposals`: add a small optional detector adapter and class map;
   verify transforms and confidence provenance before handing boxes to Astra.
6. `/powerline-new-class`: add versioned registration and reference selection; verify
   the new class cannot be silently excluded by a detector with an older class set.
7. Run the offline suite and clean-kernel notebook, then an explicitly enabled direct
   API image smoke test. Compare quality on the same held-out samples and budgets.

These are implementation stages, not six autonomous runtime agents. Claude Code
skills do not replace the application's prompts or LangGraph tools.

All stages follow the coding criteria in [CLAUDE.md](../CLAUDE.md): simple, neat,
human-readable code; focused functions; descriptive names; explicit data flow;
minimal abstractions and dependencies; useful comments and consistent formatting.

## Existing material to preserve

[Agent guide](agent-guide.md), [workflow](workflow.md), [data contracts](data-contracts.md),
[existing-box context](existing-box-context.md), [correction regression](correction-regression.md)
and [jumper knowledge](jumper-knowledge.md) explain the working baseline. When
migration is implemented, update the architecture/interface docs, CLI help, notebook,
environment example and packaging together. Preserve historical experiment reports.

The existing ten class IDs, primary MPO frame handling, original-pixel coordinates,
exact reuse rules, separate candidates and approved-only exports remain requirements.
Similarity retrieval with DINOv3/Qdrant stays deferred.

## Acceptance scenarios

- No detector: annotate an image, request a crop, stage a correction, compare QA,
  and either approve or stop for persisted human review.
- Detector present: run it once for the configured view, preserve raw detections,
  let Astra repair a wrong class/extent and recover a missed object, then run QA.
- Worse correction: keep round 0 selected, retain the candidate as evidence, and
  show the selected baseline in the review preview.
- New class: register an approved example and explicit mappings, detect it on a
  different image using Astra, reject ambiguous lookalikes, and export the new ID.
- Unsupported detector class: record `not_supported`; never interpret no detector
  proposals as proof the new class is absent.
- Restart: interrupt after a tool result was durably saved; resume by run ID without
  repeating the tool mutation or duplicating annotations/exports.
- Human correction: validate original-pixel boxes, preserve decision provenance,
  refresh previews and export exactly the approved records.
- Notebook: execute offline in a fresh kernel, repeat cells and resume after kernel
  restart with the same canonical results as the CLI.

## Official format and API sources

Checked 2026-11-08; re-check supported SDK fields when implementing.

- [Claude Code project memory](https://code.claude.com/docs/en/memory) and
  [skills](https://code.claude.com/docs/en/skills): root instructions, project skill
  discovery, YAML frontmatter and on-demand supporting references.
- [GPT-6 Astra](https://developers.openai.com/api/docs/models/gpt-6-astra): model
  identifier, image input, reasoning, structured output and tool support.
- [OpenAI function calling](https://developers.openai.com/api/docs/guides/function-calling):
  Responses function-call items and correlated tool outputs.
- [Images and vision](https://developers.openai.com/api/docs/guides/images-vision):
  image content blocks and model-specific image-detail behavior.
- [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs),
  [conversation state](https://developers.openai.com/api/docs/guides/conversation-state)
  and [Fast mode](https://developers.openai.com/api/docs/guides/fast-mode): response
  format, explicit history and service-tier configuration.
- [LangGraph workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents)
  and [message types](https://docs.langchain.com/oss/python/langchain/messages): graph
  tool routing and role semantics.

The detailed budgets, detector interface, class-registration format and approval
rules in this package are project design decisions, not claims about built-in
capabilities supplied by those products.
