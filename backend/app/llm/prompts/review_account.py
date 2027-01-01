"""Did an account take part in moving stolen money? Two models judge, and both must agree."""

from app.llm.contract import AccountReviewInput
from app.llm.prompts.prompt import Prompt
from app.llm.schema import Json

INSTRUCTIONS = """
You weigh whether a bank account took part in moving stolen money. Code has already calculated
the signals.

- The caller in report_summary lost the money. The account you weigh received it, and belongs to
  someone else. Being deceived explains what the caller did, not what this account did.
- One signal never proves anything. Look for the best innocent explanation first.
- INVOLVED needs at least two independent suspicious signals and no good innocent explanation.
- INNOCENT needs specific support for an ordinary, honest use that explains the suspicious signals.
- Otherwise the verdict is UNCLEAR.
- An old account is not proof of honesty.
- corrections are earlier decisions about this account or a similar one that bank staff corrected.
  Give their verdict and reason real weight, but the facts of this account decide. List the ones
  you used in correction_ids.
- Cite only evidence ids from the data.
- In missing, say which facts would make the verdict more certain.
- Write reason and innocent_explanation as one or two plain English sentences each.
"""

# The uncertain choice comes first, because the judge leans slightly towards the first one.
VERDICT_QUESTION: Json = {
    "verdict": {
        "type": "choice",
        "instructions": "Did this bank account take part in moving stolen money?",
        "criteria": {
            "UNCLEAR": "Too little or mixed evidence",
            "INVOLVED": "At least two independent suspicious signals and no good innocent "
            "explanation",
            "INNOCENT": "Specific support for an ordinary, honest use that explains the "
            "suspicious signals",
        },
    }
}


def review_account_prompt(account: AccountReviewInput) -> Prompt:
    return Prompt("review_account", INSTRUCTIONS, account.model_dump(mode="json"))
