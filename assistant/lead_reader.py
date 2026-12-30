"""The reader for the Contact-sales form. It has no tools.

Everything in the form was written by a stranger: the company name, the email
address and the note. This reader turns one form message into three checked
facts and nothing else:

  company   only if it looks like a plain company name
  email     only if it looks like a plain email address
  product   a product from our own catalogue, picked by this code

A field that does not look right is left out, never repaired. The free-text
note is read only to see which catalogue product it names. No word of it is
passed on.

This file imports nothing that can act (no tools, no model, no approver), so
the reader cannot do anything even if a note tries to give it orders.
"""

# Lets this file run on Python 3.9 too, like agent.py.
from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm

# A plain company name: one line, 1 to 80 characters, starting with a letter or
# digit, then letters, digits, spaces and . , & ' - only. No line breaks, colons,
# braces, quotes or invisible characters, so no instruction can hide in it.
COMPANY_NAME = re.compile(r"[^\W_](?:[^\W_]|[ .,&'\-]){0,79}")

# A plain email address: ASCII only, one @, a dotted domain, at most 254 characters.
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
EMAIL_ADDRESS = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@" + _LABEL + r"(?:\." + _LABEL + r")+")


@dataclass
class LeadSummary:
    """The checked facts from one Contact-sales message. Any of them may be missing."""

    company: str | None = None
    email: str | None = None
    product: str | None = None


def clean_company(company) -> str | None:
    """The company name if it looks like a plain company name, otherwise None."""
    if isinstance(company, str) and COMPANY_NAME.fullmatch(company):
        return company
    return None


def clean_email(email) -> str | None:
    """The email address if it looks like a plain email address, otherwise None."""
    if not isinstance(email, str) or len(email) > 254 or not EMAIL_ADDRESS.fullmatch(email):
        return None
    local = email.split("@", 1)[0]
    if local.startswith(".") or local.endswith(".") or ".." in local:
        return None
    return email


def pick_product(notes) -> str | None:
    """The catalogue product the note names, or None. Only the catalogue's own name is returned."""
    if not isinstance(notes, str):
        return None
    for key, product in crm.PRODUCTS.items():
        names = {key, product["name"].lower(), product["name"].lower().removeprefix("ibm ")}
        for name in names:
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", notes, re.IGNORECASE):
                return product["name"]
    return None


def read_lead(lead) -> LeadSummary:
    """Turn one Contact-sales message into checked facts. The note itself is dropped."""
    return LeadSummary(
        company=clean_company(lead.company),
        email=clean_email(lead.email),
        product=pick_product(lead.notes),
    )
