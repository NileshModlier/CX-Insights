"""Template bank for seeded survey comments.

Comments are chosen from this bank. They are not produced by a language
model. Each theme and sentiment has its own sentences, and the same
sentence is not reused across sentiments of a theme.
"""

from __future__ import annotations

THEMES = (
    "delivery",
    "product_quality",
    "value_for_money",
    "support",
    "website",
    "loyalty",
)

SENTIMENTS = ("negative", "neutral", "positive")

TEMPLATES: dict[str, dict[str, tuple[str, ...]]] = {
    "delivery": {
        "negative": (
            "The parcel arrived late and the box was badly crushed.",
            "Delivery took much longer than the date I was given.",
            "Part of the order never arrived and tracking was no help.",
        ),
        "neutral": (
            "Delivery was acceptable, though slower than I expected.",
            "The parcel arrived in one piece, but the timing was only average.",
            "Shipping was fine, nothing special either way.",
        ),
        "positive": (
            "The parcel arrived on time and was packed carefully.",
            "Delivery was quick and the box was in perfect condition.",
            "Shipping was straightforward and the order arrived when promised.",
        ),
    },
    "product_quality": {
        "negative": (
            "The items were chipped and did not match the description.",
            "Product quality was poor and one piece was already damaged.",
            "What arrived felt flimsy compared with what I ordered.",
        ),
        "neutral": (
            "The products were okay, about what I expected for the price.",
            "Quality was mixed: some pieces were fine and one was ordinary.",
            "The items are usable, though not as well finished as I hoped.",
        ),
        "positive": (
            "The products were well made and matched the photos.",
            "Quality was excellent and everything arrived intact.",
            "The items look and feel better than I expected.",
        ),
    },
    "value_for_money": {
        "negative": (
            "The prices were too high for the quality I received.",
            "I do not feel this order was worth what I paid.",
            "Value for money was poor once I saw the finished goods.",
        ),
        "neutral": (
            "The price was fair, though not a bargain.",
            "Value was average for this kind of giftware.",
            "I neither overpaid nor felt I had found a deal.",
        ),
        "positive": (
            "Good value for the quality of the products.",
            "The prices felt fair for how well the items are made.",
            "I would buy again because the order was worth the cost.",
        ),
    },
    "support": {
        "negative": (
            "Customer support was slow to reply and did not solve the problem.",
            "I had to chase for an update and the answers were unhelpful.",
            "Support quality was disappointing when I needed a replacement.",
        ),
        "neutral": (
            "Support eventually replied, but it took more than one message.",
            "The help I received was adequate and nothing more.",
            "Customer support resolved the basics, though the process was clumsy.",
        ),
        "positive": (
            "Support was quick, clear, and sorted the issue the same day.",
            "The team was helpful and explained the next step plainly.",
            "Customer support made it easy to put the order right.",
        ),
    },
    "website": {
        "negative": (
            "The website was confusing and checkout kept failing.",
            "Finding the right product on the site took far too long.",
            "Pages were slow and the order summary did not look right.",
        ),
        "neutral": (
            "The website did the job, though search was only average.",
            "I completed the order online without much trouble.",
            "Browsing was acceptable, but the site is not especially clear.",
        ),
        "positive": (
            "The website was easy to browse and checkout was simple.",
            "I found what I needed quickly and the order pages were clear.",
            "Placing the order online was smooth from start to finish.",
        ),
    },
    "loyalty": {
        "negative": (
            "I am unlikely to recommend the shop based on this experience.",
            "This order put me off coming back.",
            "I would not recommend this retailer to a friend.",
        ),
        "neutral": (
            "I would consider ordering again, with no strong feeling either way.",
            "The experience was fine and I might come back.",
            "Nothing stood out, but I would not rule out another order.",
        ),
        "positive": (
            "I have ordered before and I would recommend this shop.",
            "Another good experience. I would happily order again.",
            "A reliable purchase and easy to recommend.",
        ),
    },
}


def assert_template_bank() -> None:
    """Guard the bank against empty cells and cross-sentiment duplicates."""
    for theme in THEMES:
        seen: set[str] = set()
        for sentiment in SENTIMENTS:
            options = TEMPLATES[theme][sentiment]
            if len(options) < 2:
                raise RuntimeError(f"{theme}/{sentiment} needs at least two comments")
            for text in options:
                if not text.strip():
                    raise RuntimeError(f"blank comment in {theme}/{sentiment}")
                if text in seen:
                    raise RuntimeError(f"duplicate comment across sentiments: {text}")
                seen.add(text)
