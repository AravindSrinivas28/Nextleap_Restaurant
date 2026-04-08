# Project prompts log

This file lists **user prompts from every Cursor agent / chat session** tied to this workspace, not only the current conversation.

## How to refresh

From the repository root:

```bash
python scripts/sync_prompt_log.py
```

Cursor stores transcripts under `~/.cursor/projects/<workspace-slug>/agent-transcripts/`. The script derives `<workspace-slug>` from this repo’s path. Override with:

```bash
export CURSOR_AGENT_TRANSCRIPTS=/path/to/agent-transcripts
```

The block between the HTML comments below is **overwritten** on each sync.

**Ordering:** conversations are sorted by transcript file time (oldest first); within each conversation, prompts follow send order.

<!-- BEGIN_PROMPT_LOG_SYNC -->

*Consolidated from Cursor agent transcripts. Last sync: 2026-04-08 04:39 UTC*

## Prompt 1

**Source:** Cursor agent • conversation `a7f6dd39` (full id: `a7f6dd39-7e77-4bbc-b014-7ccc270ed32a`)

your task is to record all the prompt that I provide to build this project. create a promt.md file in Data folder and keep updating it evrytime when I input a prompt

---

## Prompt 2

**Source:** Cursor agent • conversation `a7f6dd39` (full id: `a7f6dd39-7e77-4bbc-b014-7ccc270ed32a`)

why is the prompt.md file not updating automatically. Should I be asking you every time to update it when I provide a prompt

---

## Prompt 3

**Source:** Cursor agent • conversation `a7f6dd39` (full id: `a7f6dd39-7e77-4bbc-b014-7ccc270ed32a`)

you are documenting only the prompts that are used in this particular agent. I all the prompts used in all agents within TaskZomato project to be documented

---

## Prompt 4

**Source:** Cursor agent • conversation `64c56f7e` (full id: `64c56f7e-cb76-480f-97e1-7607facb2674`)

ANalyse the @data/ProblemStatement.md from a Senior product manager at Zomato Point of view and let me know the Tru problem, JTBD, features to be built, prioritization matrix, system digram, success metrics, failure metrics and other PM tasks

---

## Prompt 5

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

analyse the @data/ProblemStatement.md and let me know your thoughts on this

---

## Prompt 6

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

create a phase wise architecture to implement this

---

## Prompt 7

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

Generate architecture in more detailed way for each phase and update the @docs/ARCHITECTURE.md

---

## Prompt 8

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

implement phase 0 as per @docs/ARCHITECTURE.md

---

## Prompt 9

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

implement phase 1 as per @docs/ARCHITECTURE.md

---

## Prompt 10

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

in which phase of the archotecture are you planning to use LLM. Use groq AI LLM. the API key is in .env

---

## Prompt 11

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

update the @docs/ARCHITECTURE.md to use Groq LLM. the api key is available at .env

---

## Prompt 12

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

switched to agent mode. go ahead

---

## Prompt 13

**Source:** Cursor agent • conversation `53e0fdc8` (full id: `53e0fdc8-9136-4ccb-b6ab-c7750ec884c0`)

how to copy or symlink .env to the root

---

<!-- END_PROMPT_LOG_SYNC -->