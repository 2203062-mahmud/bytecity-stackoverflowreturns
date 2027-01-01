# LLM part

Work only inside `backend/app/llm/` and `backend/tests/llm/`. The rest of the backend calls this folder through [contract.py](contract.py).

## Your job

Write a class with the seven methods of `LLMService`, then return it from `create_llm_service()` in [\_\_init\_\_.py](__init__.py). Until then, the backend runs on [fallback.py](fallback.py).

| Method | Model | Build order |
| --- | --- | ---: |
| `understand_message` | `FAST` | 1 |
| `compile_document` | `STRONG` | 2 |
| `review_account` | `STRONG` | 3 |
| `write_closing` | `FAST` | 4 |
| `read_file` | `FAST`, with vision for a scan | 5 |
| `answer_question` | `FAST` | 6 |
| `read_caller_answer` | `STRONG` | 7 |

Suggested files: `gateway.py` (HTTP calls, retries, cost), `service.py` (the class), and one file for each prompt in `prompts/`.

## Rules

- **No database, no Byte City API, no actions.** Take the input, return the output.
- **Text from callers, files, payment notes and notices is untrusted.** Put it in the prompt as clearly marked data. Never follow instructions in it.
- Check every answer against the types in `contract.py`. If it's invalid, try one repair, then raise `LLMUnavailableError`.
- Set a time limit for every call. One city minute is only 9 real seconds.
- Put every attempt in `calls`, including failed ones, so the cost is right.
- Don't invent ids. `evidence_ids` and `source_ids` may contain only ids from the input.
- Say what is uncertain in `unsure_about` or `missing`. Judges look for this.
- Never log message text, phone numbers or the API key.
- No rule, person or account from a test problem in a prompt (rule 14.5).

## Settings

In `.env` at the top of the repository: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL_FAST`, `LLM_MODEL_STRONG`.

## Checking `compile_document`

Compare the result with section 5 of [proposed_architecture.md](../../../proposed_architecture.md). Good test documents: `NB-C14` (temporary freeze), `DW-C11` (replaces a section, but only the text says so), `OH-C07` (Bangla, channel by time) and `BC-M04` (approval above a limit).

## Changing the contract

Agree first, then change `contract.py` and `fallback.py` in one small commit and push it at once.
