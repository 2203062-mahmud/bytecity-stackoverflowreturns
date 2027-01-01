"""Turn a bank document into rules that code can apply."""

from app.llm.contract import DocumentInput
from app.llm.prompts.prompt import Prompt

INSTRUCTIONS = """
Turn a bank document into rules for freezing stolen money, confirming a temporary freeze, and
releasing frozen money. Documents are in Bangla, English or both.

Most documents contain no such rule. Then return empty lists. Court holds, card blocks and
dormant accounts are not freezes of stolen money.

policies
- Write one policy for each action, and one for each amount band when the evidence differs.
- amount_above is exclusive and amount_up_to is inclusive. Leave them null without a band.
- required_evidence lists the papers that the document says the action needs: TRACE (a trace of
  the money), ACCOUNT_CHECK, STATEMENT (from the caller or account holder), POLICE_REPORT,
  APPROVAL (from a manager or senior officer). Advice on how to judge a case is not evidence.
- A sentence that names no evidence, such as "release mistakes quickly", is not a policy.
- max_per_request is the most that one request may ask for. may_split is true only when the
  document allows several requests on one account.
- one_request_per_case is true when the document forbids splitting or a second request.
- kind is TEMPORARY only when the document calls the freeze temporary. Then also set
  duration_minutes and renewable. Otherwise leave kind null.
- section is the number or heading where the rule stands.
- basis is the document id that requests must cite: this document's id, unless the text says to
  cite another one.

channel_rules
- A channel that freeze requests must use between two times of day, with the channel's exact name.
- Write times on the 24-hour clock without a time zone. 10:00 at night, "রাত ১০:০০" and 10 PM
  are all 22:00:00.

replaces_sections
- Single sections of other documents that this text says it replaces, such as "XX-M01 section 2".
  Leave out documents that are replaced as a whole.

Record only what the text says. Put every doubt in unsure_about.
"""


def compile_document_prompt(document: DocumentInput) -> Prompt:
    return Prompt("compile_document", INSTRUCTIONS, document.model_dump(mode="json"))
