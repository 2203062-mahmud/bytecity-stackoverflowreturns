"""Answer a customer's question from the bank's own documents and notices."""

from app.llm.contract import QuestionInput
from app.llm.prompts.prompt import Prompt
from app.llm.schema import Json

INSTRUCTIONS = """
Answer a bank customer's question using only the sources in the data.

- A NOTICE is newer than a BANK_DOCUMENT. Where they differ, the notice is right.
- If the sources don't answer the question, set found to false and say so kindly.
- Write in the given language: BANGLA is Bangla in Bangla letters, BANGLISH is Bangla in Latin
  letters, ENGLISH is English.
- Use 1 to 3 short sentences. asked_at is the current time.
- List in source_ids the sources that your answer comes from.
"""


def answer_question_prompt(question: QuestionInput) -> Prompt:
    return Prompt("answer_question", INSTRUCTIONS, question.model_dump(mode="json"))


def source_questions(question: QuestionInput) -> Json:
    """One question for each source, named after its id."""
    return {
        source.id: {
            "type": "noul",
            "instructions": f"Does `sources[{position}]` contain information that helps answer "
            "the customer's question in `text`?",
        }
        for position, source in enumerate(question.sources)
    }
