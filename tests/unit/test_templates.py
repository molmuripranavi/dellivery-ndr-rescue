from string import Formatter

import pytest

from app.conversation.templates import _TEXT
from app.safety.output_guard import Violation, find_violations

# These are sent only after the TMS confirms, or exist to refuse a promise.
SUCCESS = {
    "done_reattempt",
    "done_address",
    "done_prepaid",
    "done_prepaid_no_link",
    "already_booked",
}


@pytest.mark.parametrize("key", _TEXT)
def test_every_template_is_complete_and_safe(key):
    versions = _TEXT[key]
    assert len(versions) == 4 and all(versions)
    fields = [{name for _, name, _, _ in Formatter().parse(text) if name} for text in versions]
    assert all(found == fields[0] for found in fields), "languages must use the same values"
    if key != "no_promise":
        for text in versions:
            problems = find_violations(text, write_confirmed=key in SUCCESS)
            assert problems <= {Violation.CONTACT_OR_LINK} if "{link}" in text else not problems
