#!/usr/bin/env python3
"""Check a draft against the house copy rules before it goes anywhere.

usage: check_copy.py ad-text|ad-image|lead|email|sequence|contract|report|outsider|script|message|client-script FILE
Prints one line per problem (rule id first) and exits 1 if any.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copy_rules  # noqa: E402

KINDS = {
    "ad-text": lambda t: copy_rules.ad_problems(t, "text"),
    "ad-image": lambda t: copy_rules.ad_problems(t, "image"),
    "lead": copy_rules.lead_followup_problems,
    "report": copy_rules.report_problems,
    "outsider": lambda t: copy_rules.report_problems(t, outsider=True),
    "email": copy_rules.email_problems,
    "script": copy_rules.script_problems,
    "message": copy_rules.message_problems,
    "client-script": copy_rules.client_script_problems,
    "sequence": copy_rules.sequence_problems,
    "contract": copy_rules.contract_problems,
}


def main(argv):
    if len(argv) != 3 or argv[1] not in KINDS:
        print(__doc__.strip())
        return 2
    problems = KINDS[argv[1]](open(argv[2], encoding="utf-8").read())
    for p in problems:
        print(p)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
