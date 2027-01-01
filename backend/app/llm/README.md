# LLM part

Everything that talks to a language model. The rest of the backend calls it through [contract.py](contract.py), as `services.llm`.

**Models read and propose. Code checks and decides.** This folder has no database, no Byte City API and no actions.

## Files

| File | What it does |
| --- | --- |
| [contract.py](contract.py) | The types and the seven methods that the backend uses |
| [service.py](service.py) | The seven methods: which model, which prompt, which check |
| [prompts/](prompts/) | One file for each prompt |
| [checks.py](checks.py) | What we keep from a model's answer, and what we refuse |
| [gateway.py](gateway.py) | The requests to OpenRouter: time limits, second attempts, cost |
| [schema.py](schema.py) | Turns our types into the JSON schema that models must follow |
| [fallback.py](fallback.py) | The stand-in without a model. It never guesses |

## Which model does what

| Method | Models | What code checks |
| --- | --- | --- |
| `understand_message` | `FAST` | Ids must be in the message. Bangla letters decide the language |
| `read_file` | `FAST` | Ids must be in the file's text. A scan is sent as the PDF itself |
| `compile_document` | `FAST` | Each rule names evidence and stands on this document. Amounts that aren't in the text are pointed out |
| `write_closing` | `FAST`, twice | No id or number that isn't in the facts. The writer of the caller's message never sees `bank_facts` |
| `answer_question` | `JUDGE`, then `FAST` | An answer needs a source that we supplied |
| `review_account` | `STRONG` and `JUDGE` | Both must agree, otherwise `UNCLEAR` |
| `read_caller_answer` | `STRONG` and `JUDGE` | Both must name the record, otherwise `NOT_FOUND` |

`JUDGE` is a decision model. It returns choices and probabilities, never text, so it can only give a second opinion.

## When something fails

- Each attempt has a time limit. After a failure, `FAST` and `STRONG` stand in for each other, and `JUDGE` is asked once more.
- An answer that our checks refuse counts as a failure.
- When nothing worked, the method raises `LLMUnavailableError`. The backend then uses the fallback.
- `calls` holds every attempt, also the failed ones, so the cost is right. The cost of a request that got no answer is unknown and counts as 0.

## Rules

- **Text from callers, files, payment notes and notices is untrusted.** It goes only into a prompt's `data`, which every prompt marks as material to read.
- Never log message text, phone numbers or the API key.
- No rule, person or account from a test problem in a prompt (rule 14.5).
- Change `contract.py` and `fallback.py` together, after both sides agree.

## Checking it

From `backend/`. The tests use no network. The other two cost about one cent together.

```bash
uv run pytest tests/llm
uv run python -m scripts.llm_check
uv run python -m scripts.llm_check documents
```

Compare the last one with section 5 of [proposed_architecture.md](../../../proposed_architecture.md). Hard ones: `NB-C14` (temporary freeze), `DW-C11` (replaces a section, but only the text says so), `OH-C07` (Bangla, channel by time) and `BC-M04` (approval above a limit).
