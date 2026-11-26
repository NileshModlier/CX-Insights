"""Two prompts. A difference between them sends the comment to review."""

from __future__ import annotations

PROMPT_A = """You label one customer comment from a retail survey.
Choose the single theme that best matches the comment.
Themes:
- delivery: shipping, courier, tracking, arrival time, or the condition of the parcel in transit
- quality: the product itself, its materials, its finish, or a mismatch with the description
- value: price, cost, or whether the purchase was worth the money
- support: contact with a person on the support team
- website: the site, the app, search, or checkout
- returns: a refund, an exchange, or sending goods back
- other: no specific theme above, including general praise or a comment with no clear topic
Return the theme, a confidence from 0 to 1, and a one-sentence rationale.
"""

PROMPT_B = """Read the customer comment and name the main subject the customer is talking about.
Use exactly one of: delivery, quality, value, support, website, returns, other.
delivery means the shipment. quality means the goods. value means the price.
support means a staff reply. website means the online store.
returns means a refund or sending an item back. other means anything else.
Ignore courtesy. Set confidence from 0 to 1 and give a one-sentence rationale.
"""
