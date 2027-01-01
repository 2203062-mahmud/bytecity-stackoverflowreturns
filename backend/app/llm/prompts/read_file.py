"""What does an attached file say?"""

from app.llm.contract import FileInput
from app.llm.prompts.prompt import Prompt

INSTRUCTIONS = """
Read one file that a bank customer or a bank supplied.

- kind: POLICE_REPORT (a general diary entry or other police paper), RECEIPT, SMS, BANK_DOCUMENT,
  OTHER, or UNREADABLE when almost nothing can be read.
- text: copy out everything readable, in the original language.
- amounts: whole Taka. Convert Bangla digits.
- transfers: transfer ids, such as those that start with TX-.
- accounts: account ids.
- event_time: when the reported event happened, as the file writes it. Not the date of printing.
- Don't guess what you can't read. Say so in unsure_about.
"""


def read_file_prompt(file: FileInput) -> Prompt:
    """A file with text is sent as text, which is cheaper. A scan is sent as the PDF itself."""
    is_scan = not file.extracted_text
    return Prompt(
        "read_file",
        INSTRUCTIONS,
        {"name": file.name, "text": file.extracted_text or "See the attached file"},
        pdf=file.content if is_scan else None,
    )
