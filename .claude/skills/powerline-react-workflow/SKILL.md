---
name: powerline-react-workflow
description: Implement this project's bounded LangGraph ReAct loop, allowed inspection tools, complete message roles, durable tool journal, cancellation and human-review resume.
---

# Build bounded visual ReAct

Read the [graph design](references/react-design.md) and
[message templates](references/messages.md). Read the proposal and QA skills only
when changing those contracts.

1. Keep the shared lifecycle outside the graph and all annotation decisions inside
   LangGraph. Use explicit model, dispatch, validation, QA and review nodes.
2. Implement only the allowed tools and enforce their typed arguments, view IDs,
   selected revision IDs and per-image budgets in Python.
3. Preserve all system/human/AI/tool message records and function-call IDs. Keep
   large content in filesystem artifacts; hydrate images transiently for requests.
4. Separate ReAct turns from correction rounds. A tool inspection does not itself
   replace boxes or consume a correction; a submitted correction attempt does.
5. Save tool intent/result atomically before advancing. Replayed calls return the
   saved result rather than repeating mutations.
6. Let structural checks and comparative visual QA decide promotion. Astra cannot
   approve an image by issuing a tool call or writing an optimistic final message.
7. Verify all stop, cancel, restart and human-decision paths with a mocked provider.

Request brief evidence summaries and tool arguments, never hidden reasoning traces.
Do not add a second orchestration loop around LangGraph.
