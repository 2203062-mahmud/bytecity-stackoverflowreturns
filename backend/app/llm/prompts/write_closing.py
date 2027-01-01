"""The two texts that close a case. They are written apart, so bank facts can't reach a caller."""

from app.llm.contract import ClosingInput
from app.llm.prompts.prompt import Prompt

CALLER_INSTRUCTIONS = """
Write the message that tells a bank customer how their case ended.

- Write in the given language: BANGLA is Bangla in Bangla letters, BANGLISH is Bangla in Latin
  letters, as in "Apnar taka ekhon block kora ache", with no Bangla letter at all. ENGLISH is
  English.
- Use 2 to 4 short, calm and kind sentences. No lists, no greeting by name.
- Use only the facts and next_steps in the data. Promise nothing else.
- Blocked money is not returned money. Never say that money was returned, recovered, refunded or
  saved: say that it is blocked and can't be moved.
- Copy every amount, time and id exactly, in digits.
- Explain a result in plain words. Don't repeat code words written in capitals.
"""

BANK_INSTRUCTIONS = """
Write the closing report of a fraud case for bank staff.

- Write 2 to 4 factual English sentences.
- Use only the facts in the data. Say what is unknown.
- caller_facts and next_steps speak to the customer. Write about "the customer", never "you".
- Copy every amount, time and id exactly, in digits.
"""


def caller_message_prompt(closing: ClosingInput) -> Prompt:
    data = closing.model_dump(mode="json", include={"language", "caller_facts", "next_steps"})
    return Prompt("write_closing_message", CALLER_INSTRUCTIONS, data)


def bank_report_prompt(closing: ClosingInput) -> Prompt:
    data = closing.model_dump(mode="json", exclude={"language"})
    return Prompt("write_closing_report", BANK_INSTRUCTIONS, data)
