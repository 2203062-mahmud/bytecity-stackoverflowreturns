"""Does a caller's later answer fit the bank's records? Two models compare them."""

from app.llm.contract import CallerAnswerInput
from app.llm.prompts.prompt import Prompt
from app.llm.schema import Json

INSTRUCTIONS = """
A bank asked a customer about an account, to check that they really know it. Split the answer into
separate claims, and compare each claim with the bank's records.

- SUPPORTED: the claim is specific, and its amount (when given), direction and purpose all agree
  with one record.
- CONTRADICTED: a record shows the same kind of payment, with a different amount or direction.
- NOT_FOUND: anything else, including vague claims.

A wrong SUPPORTED lets a thief take the money. When in doubt, don't use it.

- direction is seen from the account: OUT left it, IN arrived.
- asked_at is the current time, for words like "yesterday".
- Use only record ids from the data.
"""


def caller_answer_prompt(answer: CallerAnswerInput) -> Prompt:
    return Prompt("read_caller_answer", INSTRUCTIONS, answer.model_dump(mode="json"))


def record_questions(answer: CallerAnswerInput) -> Json:
    """One question for each record, named after its id."""
    return {
        record.id: {
            "type": "noul",
            "instructions": f"Does `text` make a specific claim that matches the transfer "
            f"`records[{position}]` in amount, direction and purpose? Other claims in `text` may "
            "be about other transfers or wrong.",
        }
        for position, record in enumerate(answer.records)
    }
