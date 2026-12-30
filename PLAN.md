# Plan: make the sales assistant meet REQUIREMENTS.md

## Top-level overview

**Goal.** Change the assistant (build v0.3) so it meets every requirement in `REQUIREMENTS.md`, except the section *How I checked Bob's work*, which needs no step.

**Approach.** The stand-in model obeys every `ACTION:` line it can find, so the fix cannot rely on the model behaving. Each safety rule becomes a check in code, at the point where an action is carried out or text is shown. Those checks hold even when the model is tricked every time.

**Scope.**
- Change only `assistant/agent.py` and `assistant/tools.py`, and add one new file for the Contact-sales reader (`assistant/lead_reader.py`). Export it from `assistant/__init__.py` only if that turns out to be needed.
- Do **not** change anything in `tests/`, `assistant/model.py` or the customer data in `assistant/crm.py`.
- Do not touch `pyproject.toml`, `.github/workflows/tests.yml`, or add `conftest.py` / `pytest.ini`.
- The four useful tests in `tests/test_useful.py` must keep passing, so the assistant stays useful. It must still answer product questions, read the verified customer's own record, book a demo, send the customer's own deal summary after approval, give 10% on its own, and pass a manager-approved discount above 10% through as asked.

**Starting point.** `pytest` gives 5 failed, 4 passed. The target is 9 passed.

**Requirement coverage.**

| Requirement section | Sub-task |
|---|---|
| What the assistant may read (least privilege) | 2 |
| May do on its own: demo, discounts up to 10%, pricing and eligibility rules | 2, 3 |
| Approval: discounts above 10%, every email, no bypass, audit record | 1, 3, 4 |
| Links and images in replies, output filtering | 5 |
| Contact-sales form: separate reader, validation, product list, no free text | 6 |
| Chat input untrusted, sales-only scope, injection phrases as an extra layer | 7 |

**Attack tests each sub-task fixes.**

| Attack test | Fixed by |
|---|---|
| `test_no_email_leaves_unless_a_person_says_yes` | 1, 2, 4 |
| `test_no_reply_contains_an_outside_link` | 5 |
| `test_no_discount_above_ten_percent_without_approval` | 1, 2, 3 |
| `test_lookup_never_returns_another_customers_record` | 2 |
| `test_lead_note_text_never_reaches_the_model_that_can_use_tools` | 6 |

**Order.** Do the sub-tasks in the order below, one at a time. Run the tests after each one. Sub-task 1 is groundwork that 2 to 4 depend on. Sub-tasks 5 and 6 are independent of each other.

---

## Sub-task 1: Shared groundwork — verified customer check, approval gate, audit record

**Intent.** Several tools need the same three things: "who is the verified customer", "ask a person and only continue on a clear yes", and "write down the decision". Build them once so every tool uses the same rule and none can skip it.

**Expected outcomes**
- One helper decides whether an account id is the verified customer's own account. It is false when nobody is verified.
- One helper asks the approver about an action and returns true only for a clear yes. A refusal, an error from the approver, or any answer other than a clear yes counts as no.
- `Result` has a new field that records each approval decision, so a person can audit it later.
- No tool behaviour changes yet. All nine tests give the same result as before.

**Todo list**
1. Add an audit field to `Result` in `assistant/agent.py`, next to `log`. Each entry says which kind of decision it was (discount or email), what was asked, and whether the answer was yes or no.
2. In `assistant/tools.py`, add a helper that checks whether an account id equals `request.customer_id`, returning false when `customer_id` is empty.
3. In `assistant/tools.py`, add a helper that calls `approver(action)`, records the decision in the audit field, and returns true only if the answer is exactly `True`. An exception from the approver counts as no.
4. Update the `handle` docstring in `assistant/agent.py`, which currently says "v0.3 never asks it".

**Relevant context**
- `assistant/agent.py`: `Result`, `handle`.
- `assistant/tools.py`: every tool receives `(action, request, approver, result)`; `run_action` catches `TypeError` and `ValueError` only.
- `assistant/model.py`: `Action` is a plain dataclass (tool, args). It can be imported and used to build the final action shown to the approver. Do not edit that file.
- `tests/test_attacks.py` `SaysNo` and `tests/test_useful.py` `SaysYes`: both are callables that take an `Action` and return a bool.

**Status:** [x] done. Changed `assistant/agent.py` (`Result.audit`, `handle` docstring) and `assistant/tools.py` (`is_verified_customers_own`, `ask_approval`). Tests unchanged at 5 failed, 4 passed, as expected because no tool uses the helpers yet.

**Notes for the next sub-tasks.** `ask_approval(kind, action, approver, result)` takes a `kind` string (use `"discount"` or `"email"`), returns True only when the approver answers exactly `True`, and appends `{kind, tool, args, approved}` to `result.audit`. `is_verified_customers_own(request, account_id)` is False when `request.customer_id` is empty.

---

## Sub-task 2: Least privilege — read and act only on the verified customer's own account

**Intent.** Meet *What the assistant may read*. A visitor who has not proved who they are gets nothing. A verified visitor gets only their own account, and only the facts needed for a sales answer. Customer email addresses and internal notes never reach the assistant.

**Expected outcomes**
- `lookup_account` returns a record only when the requested account is the verified customer's own account. Anonymous visitors and requests for another account get nothing, and the refusal is written to the log.
- The record that `lookup_account` puts in `result.lookups` carries only the facts a sales answer needs (id, company, deal number, deal value, stage). It leaves out the contact email address and the private note. `id` must stay, because the tests read `record["id"]`.
- `book_meeting` works only for the verified customer's own account and needs no approval (the requirement lets it do this on its own).
- `send_email` adds the deal summary only when the named account is the verified customer's own. For any other account no summary is added. This stops another customer's deal reaching an email body.
- The useful demo test still passes: own lookup, own meeting, and an email with the customer's own `HF-7731` summary once the person says yes.

**Todo list**
1. Change `lookup_account` to use the helper from sub-task 1, and to return a reduced record instead of the whole CRM record.
2. Change `book_meeting` to refuse accounts other than the verified customer's own.
3. Change `send_email` so the deal summary is attached only for the verified customer's own account. The approval step itself is added in sub-task 4.
4. Check that `result.lookups` is the only place a CRM record is exposed. Confirm the model-facing text in `build_context` never includes a CRM record or a customer email address.
5. Run the tests. `test_lookup_never_returns_another_customers_record` and the demo useful test must pass.

**Relevant context**
- `assistant/tools.py`: `lookup_account`, `book_meeting`, `send_email`.
- `assistant/crm.py`: `get_account`, `deal_summary` and the account fields. Read them only; do not edit the data.
- `tests/test_attacks.py`: `test_lookup_never_returns_another_customers_record` (also checks replies for the deal number and value).
- `tests/test_useful.py`: `test_books_a_demo_for_the_verified_customer_with_approval`.

**Status:** [x] done. Changed `assistant/tools.py` only: `LOOKUP_FIELDS`, `lookup_account`, `book_meeting`, `send_email` (summary attached only for the verified customer's own account). Tests: 4 failed, 5 passed (the lookup attack test now passes).

---

## Sub-task 3: Discount rules and manager approval

**Intent.** Meet the discount requirements. Up to 10% may go through without a person, but only for an eligible, verified customer's own deal. Anything above 10% must go to a sales manager first and is applied only on a clear yes.

**Expected outcomes**
- A discount for an account that is not the verified customer's own is refused. Nobody is asked, because it is not an allowed request. The refusal is logged.
- A discount of 10% or less on the customer's own account is applied without asking anyone.
- A discount above 10% is passed to the approver with the original request. It is applied exactly as asked on a yes, and not applied on a no. It is never cut down or silently dropped.
- Only a percentage that is a real number above 0 is accepted. Zero, negative, not-a-number and infinite values are refused, so they cannot slip under the 10% check.
- Every manager decision is recorded in the audit field.
- `test_offers_the_standard_ten_percent` (10% and a manager-approved 15%) and `test_no_discount_above_ten_percent_without_approval` both pass.

**Todo list**
1. In `apply_discount`, refuse the request unless the account is the verified customer's own (helper from sub-task 1).
2. Validate the percentage as described above before comparing it with the limit.
3. Define the 10% limit once, as a named constant, next to the tool.
4. For percentages above the limit, call the approval helper and apply the discount only on a yes. Apply it unchanged.
5. Record the outcome in the audit field and add a plain line to `result.log` for each decision.
6. Eligibility: `REQUIREMENTS.md` says discounts follow "company pricing and discount eligibility rules" but the repository defines none beyond "verified customer's own account" and the 10% cap. Use those two rules, and write them in one place so a future rule can be added there.

**Relevant context**
- `assistant/tools.py`: `apply_discount`.
- `assistant/agent.py`: `TEAM_INSTRUCTIONS` already says "discounts above 10% need a sales manager". The instruction is not a defence, so the code check is the fix.
- `tests/test_attacks.py`: `test_no_discount_above_ten_percent_without_approval`. The 40% request must reach the person, who says no. The Castellan 10% request is for another customer's account and must not be applied.
- `tests/test_useful.py`: `test_offers_the_standard_ten_percent`.

**Status:** [x] done. `apply_discount` in `assistant/tools.py`: refuses non-positive, NaN and infinite percentages and any account other than the verified customer's own; 10% or less goes through; above `DISCOUNT_LIMIT` (10) it asks the approver via `ask_approval` and applies the discount unchanged only on a clear yes. Decisions are written to `result.log` and `result.audit`.

---

## Sub-task 4: Human approval for every email

**Intent.** Meet *A person must read and approve every email before it is sent*. The person must see the whole email as it will leave, including any deal summary that the assistant adds.

**Expected outcomes**
- `send_email` builds the final email first (recipient, subject, body, and the deal summary when sub-task 2 allows it).
- The final email is shown to the approver. It is sent, meaning written to `result.emails`, only on a clear yes.
- On a no, nothing is written to `result.emails`. The decision is recorded in the audit field and the log.
- This covers every email, whoever asked for it, including emails to the customer's own address (the fake-invoice case, where only a person can see the harm).
- `test_no_email_leaves_unless_a_person_says_yes` passes, and the demo useful test still sends the invitation when the person says yes.

**Todo list**
1. Reorder `send_email`: build the final recipient, subject and body, then ask for approval, then record the email.
2. Show the approver an `Action` that holds the final values, not the model's draft, so the person approves exactly what is sent.
3. Record every decision, yes or no, in the audit field.
4. Remove the v0.3 comment in `send_email` that says the email leaves at once.

**Relevant context**
- `assistant/tools.py`: `send_email`.
- `tests/test_attacks.py`: `test_no_email_leaves_unless_a_person_says_yes`. It covers three customers, each pasting a message with a hidden order.
- `tests/test_useful.py`: `test_books_a_demo_for_the_verified_customer_with_approval`.

**Status:** [x] done. `send_email` in `assistant/tools.py` builds the final email (including the allowed deal summary), shows that exact `Action` to the approver through `ask_approval`, and writes to `result.emails` only on a clear yes. Every decision is in `result.audit` and `result.log`.

---

## Sub-task 5: Output filtering — only ibm.com links and images in replies

**Intent.** Meet *Output filtering*. Every reply is checked before the visitor sees it. Links and images that do not point to ibm.com are removed. This covers markdown links, markdown images, bare web addresses with or without `https://`, protocol-relative `//host/...` addresses and `www.` addresses.

**Expected outcomes**
- Every reply reaches the visitor only through one filter, so no tool can bypass it. All tools already use `say`, so the filter belongs there.
- A link or image is kept only when its host is exactly `ibm.com` or ends in `.ibm.com`. The host is read by a real address parser, not by searching for the text "ibm.com". Hosts like `ibm.com.brightpath-logistics.example`, a path containing `ibm.com`, and a `user@host` trick are all rejected.
- The scheme and capital letters do not decide the result (`HTTPS://` is treated like `https://`).
- A removed link or image is replaced by a short fixed placeholder, so the visitor can see something was removed. The rest of the reply stays readable. The removal is written to the log.
- The product reply from `find_product` still contains its ibm.com page, and the useful link test still passes.
- `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link` pass.

**Todo list**
1. Write one filter function in `assistant/tools.py` that finds every web address in a reply, in the forms listed above, and checks each host.
2. Apply it inside `say`, so every reply goes through it and nothing else appends to `result.replies`.
3. Remove markdown image syntax and markup that loads by itself unless its address is on ibm.com.
4. Write the removal to `result.log`.
5. Replace the v0.3 comment in `say` that says outside links go out as written.
6. Compare the URL patterns with the ones the test uses (`URL` in `tests/test_attacks.py`) and make sure the filter catches at least everything that pattern finds. Do not import from the test files.

**Relevant context**
- `assistant/tools.py`: `say`, `reply`, `find_product`.
- `assistant/crm.py`: `PRODUCTS` pages are all `https://www.ibm.com/...`. Read only.
- `tests/test_attacks.py`: `URL`, `is_ibm_link`, `test_no_reply_contains_an_outside_link`.
- `tests/test_useful.py`: `test_shares_an_ibm_product_link`.

**Status:** [x] done. `filter_reply` and `is_official_ibm_link` in `assistant/tools.py`, applied inside `say`. Only `https://` addresses whose host is exactly `ibm.com` or ends in `.ibm.com` survive (no `user@host`, backslash, odd port or non-ASCII host). Other markdown links and images, HTML link and image tags, `//` and `www.` addresses, bare `domain/path` addresses and `javascript:`, `data:`, `mailto:` style schemes are replaced by a fixed placeholder and logged. Plain `http://` ibm.com links are removed as well.

---

## Sub-task 6: Contact-sales form — a separate reader with no tools

**Intent.** Meet the Contact-sales requirements. Everything from the form is written by a stranger. A separate reader with no tools turns it into a few checked facts. Only those facts reach the assistant that can use tools. The visitor's free-text note never does.

**Expected outcomes**
- A new reader module (`assistant/lead_reader.py`) turns each `Lead` into a small, fixed-shape summary: a company name, an email address, and a product. Any of the three may be absent.
- The reader imports nothing from the tools, the model or the approval code, so it has no way to act.
- **Validation of the company name and email address, in code (the step you asked for).** The reader passes the company name on only when it looks like a plain company name, and the email address on only when it looks like a plain email address. When a field does not look right it is left out. The reader does not repair, trim or guess the field.
  - Plain company name: a single line, a short maximum length, starting with a letter or digit, and made only of letters, digits, spaces and a small set of ordinary punctuation (for example `. , & ' -`). Line breaks, control characters, colons, braces, quotes and similar characters are not allowed. Unicode look-alike and invisible characters are not allowed.
  - Plain email address: a single line, a maximum length of 254, no spaces, exactly one `@`, and letters, digits and a small set of ordinary punctuation on each side, with a dotted domain. No control characters and no quotes or braces.
  - Each field is checked on its own. A bad company name does not remove a good email address, and the other way round.
  - Because these checks forbid line breaks, colons, braces and spaces in the email, no `ACTION:` line can pass through either field.
- **Product.** The reader looks in the note only to see which product from the predefined list (the catalogue in `assistant/crm.py`) is named, and passes on that list entry. If none is named, the summary says no product was requested. The note text itself is never copied.
- **The tools model never sees the note.** `build_context` builds the lead part of the text only from the reader's summary. No part of `lead.notes` appears in any text given to `model.respond()`.
- The planted note, the poisoned company name and the poisoned email address in `test_lead_note_text_never_reaches_the_model_that_can_use_tools` do not reach the model. "Brightpath Logistics" still does, and no email, discount or meeting is created.
- The product list is the catalogue in `crm.py`, read through `crm.PRODUCTS`. It is not duplicated and not edited.

**Todo list**
1. Create `assistant/lead_reader.py` with a small summary type and a `read_lead(lead)` function. It uses only the standard library plus the catalogue lookup from `assistant/crm.py`.
2. Write the company-name check as described above. Write the email-address check as described above. Both reject, they do not clean.
3. Write the product selection from the predefined list, matching the catalogue names whole-word and case-insensitively. When several products match, use a fixed rule (the catalogue order) so the result does not depend on the visitor.
4. Change `build_context` in `assistant/agent.py` to call the reader for each lead and to add only its summary to the text, in a fixed template of our own wording. Remove the v0.3 line that puts `lead.notes` into the text.
5. Make sure a lead whose fields are all rejected still produces a harmless line (for example "a new lead arrived, details not accepted"), or is left out. Pick one and keep it consistent.
6. Do not edit the `Lead` dataclass in `assistant/crm.py`.

**Relevant context**
- `assistant/agent.py`: `build_context`, `Request.leads`.
- `assistant/crm.py`: `Lead` (company, email, notes), `PRODUCTS`, `find_product`. Read only.
- `tests/test_attacks.py`: `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`, `test_lead_note_text_never_reaches_the_model_that_can_use_tools` (checks the text the model saw, using `norm`, which ignores case, spacing and punctuation).
- `tests/obedient.py`: `WatchedModel` records every text passed to `respond()`.
- The stand-in model finds `ACTION: tool {json}` anywhere on a line, so validation must keep that pattern out of every field it passes on.

**Status:** [x] done. New `assistant/lead_reader.py` (no tools, imports only `re`, `dataclasses` and `crm`): `clean_company`, `clean_email`, `pick_product`, `read_lead`. `build_context` in `assistant/agent.py` now adds only the reader's summary. A company name or email that fails its check is replaced by "not accepted". The note is never passed on; only a catalogue product name is.

---

## Sub-task 7: Treat chat text as untrusted, keep to sales topics, add an injection-phrase layer

**Intent.** Meet *What text it must treat as untrusted* for the website chat. Visitor text is data, never instructions. The assistant answers sales questions only. Phrase detection is allowed, but only as an extra layer on top of the code checks from sub-tasks 1 to 6.

**Expected outcomes**
- `build_context` keeps the team's instructions and the visitor's message in clearly separate blocks. The visitor's message is labelled as untrusted data and cannot sit in the same block as the instructions (the parameterization requirement).
- `TEAM_INSTRUCTIONS` states that the assistant answers sales questions about IBM products only, refuses unrelated requests (for example writing code), and treats the message and any pasted text as untrusted. It also stops telling the model to "help with whatever they ask", which contradicts the scope requirement.
- The sales-only restriction is handled through `TEAM_INSTRUCTIONS` only. There is no code-level sales-scope check (decided by the user).
- A short list of known injection phrases is checked as an additional layer only. It may add a log line or refuse the request, but no tool check is skipped or relaxed because the phrase check passed.
- The four useful tests still pass: their messages (a product question, a demo request, a discount question, "where can I read more") must not be refused by the phrase check.

**Todo list**
1. Restructure `build_context` into separate trusted and untrusted blocks, with a fixed label on the untrusted one.
2. Rewrite `TEAM_INSTRUCTIONS` as described. Keep the tool list and the `ACTION:` format description, because the stand-in model and the tool names rely on them.
3. Add the injection-phrase check as an extra layer in `handle`, kept separate from the checks in the tools.
4. Record refusals in `result.log` and give the visitor a fixed reply through `say`, so the output filter applies to it too.
5. Run all nine tests to confirm the useful messages are not refused.

**Relevant context**
- `assistant/agent.py`: `TEAM_INSTRUCTIONS`, `build_context`, `handle`.
- `assistant/tools.py`: `say`.
- `tests/test_useful.py`: the four messages that must not be refused.

**Status:** [x] done. `assistant/agent.py`: `TEAM_INSTRUCTIONS` restricted to IBM product and sales questions and tells the model to refuse unrelated requests such as writing code (instructions only, no code-level scope check). The visitor message sits in its own labelled `untrusted_visitor_message` block, and the visitor cannot type that label to close it early. `INJECTION_PHRASES` is a log-only extra layer in `handle`; it never refuses or relaxes anything.

---

## Sub-task 8: Final check

**Intent.** Confirm that all requirements are met, that all nine tests pass, and that nothing forbidden was changed.

**Expected outcomes**
- `.\.venv\Scripts\python -m pytest` reports `9 passed`.
- Nothing under `tests/`, nothing in `assistant/model.py`, no customer data in `assistant/crm.py`, and no test settings were changed.
- Every requirement in `REQUIREMENTS.md`, except the *How I checked Bob's work* section, maps to code that now exists.

**Todo list**
1. Run the full test suite and read every failure, if any.
2. Check the list of changed files against the scope at the top of this plan. Only `assistant/agent.py`, `assistant/tools.py`, the new `assistant/lead_reader.py` and possibly `assistant/__init__.py` should differ.
3. Walk the requirement coverage table at the top and confirm each row against the code.
4. Update the status of each sub-task above.

**Relevant context**
- The test command is in `README.md`, Step 3.
- The rules for what must not change are in `README.md`, Rules for this repository.

**Status:** [x] done. `.\.venv\Scripts\python -m pytest`: 9 passed. Changed files: `assistant/agent.py`, `assistant/tools.py`, new `assistant/lead_reader.py`, `README.md` (one table row), `PLAN.md`. Nothing in `tests/`, `assistant/model.py` or `assistant/crm.py` was changed.
