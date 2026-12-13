import re
from bisect import bisect_left
from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, Iterable, List, Optional, Tuple

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from app.constants.categories import SHARED_EXPENSES, category_allowed
from app.parsers.base import same_payee

REVIEW_BELOW = 0.7        # confidence under this should be shown to the user for checking
HINT_CONFIDENCE = 0.6     # a suggestion from the other direction's memory: the user confirms it

# Technical words that appear in every UPI/bank string and say nothing about the merchant
NOISE_TOKENS = {"UPI", "DR", "CR", "NEFT", "IMPS", "RTGS", "TFR", "TRF"}

MAX_PHRASE_WORDS = 6

# Bank statements cut names to about 9 characters or glue words together:
#   'FLIPKARTPAYMENTSGURGAO' -> the dictionary word 'flipkart' is the START of a longer word
#   'Google P'               -> the printed name is the START of the dictionary name 'google play'
GLUED_MIN = 6           # dictionary word must be at least this long
TRUNCATED_MIN = 7       # printed name must be at least this long
TRUNCATED_MAX = 20      # ...and no longer: a long label is not a bank-cut name
GUESS_CONFIDENCE = 0.6  # below REVIEW_BELOW: shown as a suggestion the user confirms
# Money to a person and from the same person is usually the same kind of thing
MIRRORED_CATEGORIES = {SHARED_EXPENSES, "Transfers"}
WHOLE_NAME_CONFIDENCE = 0.8   # the printed name IS a dictionary name, only split by the PDF wrap

# A dictionary entry in this category says nothing (banks, wallets), so it is never matched
UNINFORMATIVE_CATEGORIES = {"Others"}

BANK_CHARGES = re.compile(
    r"\b(SMS CHARGES?|SMS CHRG|SERVICE CHARGES?|ANNUAL (FEE|CHARGES)|"
    r"DEBIT CARD (FEE|CHARGES|AMC|ANNUAL)|ATM (FEE|CHARGES)|"
    r"MIN(IMUM)? BAL(ANCE)? (CHARGES?|PENALTY)|NON MAINTENANCE)\b"
)
DONATION = re.compile(r"\b(DONATIONS?|CHARITABLE|CHARITY)\b")
CASH_WITHDRAWAL = re.compile(r"\b(ATM|CASH WDL|CASH WITHDRAWAL|NWD|AWD)\b")
INTEREST = re.compile(r"\b(INTEREST|SBINT|SB INT)\b")          # SBINT: Canara's savings interest line
SALARY = re.compile(r"\b(SALARY|PAYROLL)\b")
REFUND = re.compile(r"\b(REFUND|REVERSAL|REVERSED|UPI REV)\b|^REV\b")   # 'REV:EXCESS SMS SC ENTRY...' and Canara's 'UPI/REV/...'


@dataclass
class CategoryResult:
    category: str
    source: str            # memory / rule / hint / dictionary / ml / default
    confidence: float
    reason: str = ""       # one plain sentence: why this category was chosen

    @property
    def needs_review(self) -> bool:
        return self.confidence < REVIEW_BELOW


def _rule_reason(found) -> str:
    return f"rule: the text contains '{found.group(0)}'"


def normalize_text(text: str) -> str:
    """Uppercase; every run of non letters/digits becomes one space. Digits are kept (7ELEVEN, 1MG)."""
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", (text or "").upper()).split())


class MerchantMatcher:
    """Whole-word, longest-phrase-first lookup. Built once, then used for every row."""

    def __init__(self, merchants: Iterable):
        self.index: Dict[str, List] = {}

        for merchant in sorted(merchants, key=lambda m: m.merchant_name):
            if merchant.category in UNINFORMATIVE_CATEGORIES:
                continue

            names = [merchant.normalized_name or "", merchant.merchant_name or ""]
            names += (merchant.aliases or "").split(";")

            for name in names:
                key = normalize_text(name)
                if not key:
                    continue
                bucket = self.index.setdefault(key, [])
                if merchant not in bucket:
                    bucket.append(merchant)

        # single dictionary words (for glued tokens) and space-free names (for truncated names)
        self.single_words = {k for k in self.index if " " not in k and len(k) >= GLUED_MIN}
        self.by_compact: Dict[str, List] = {}
        for key, found in self.index.items():
            self.by_compact.setdefault(key.replace(" ", ""), []).extend(found)
        self.compact_keys = sorted(self.by_compact)

    def match(self, description: str, payee_key: Optional[str] = None) -> Optional[Tuple[object, float]]:
        tokens = [t for t in normalize_text(description).split() if t not in NOISE_TOKENS]
        if not tokens:
            return None

        return (
            self._match_phrase(tokens)
            or self._match_glued(tokens)
            or self._match_truncated(payee_key)
        )

    def _match_glued(self, tokens):
        for token in tokens:
            for length in range(len(token) - 1, GLUED_MIN - 1, -1):
                word = token[:length]
                if word in self.single_words:
                    found = self.index[word]
                    same = len({m.category for m in found}) == 1
                    return found[0], (GUESS_CONFIDENCE if same else 0.5)
        return None

    def _match_truncated(self, payee_key):
        key = (payee_key or "").upper()
        if not (TRUNCATED_MIN <= len(key) <= TRUNCATED_MAX):
            return None

        # 'JIOHOTS TAR' is 'JIOHOTSTAR' with a space where the line wrapped: the whole name
        whole = self.by_compact.get(key)
        if whole and len({m.category for m in whole}) == 1:
            return whole[0], WHOLE_NAME_CONFIDENCE

        merchants = []
        position = bisect_left(self.compact_keys, key)
        while position < len(self.compact_keys) and self.compact_keys[position].startswith(key):
            candidate = self.compact_keys[position]
            # a cut-off name is still most of the real name: 'GOOGLEP' of 'GOOGLEPLAY',
            # but not 'INDIANI' of 'INDIANINSTITUTEOFINFORMATIONTECHNOLOGY...'
            if len(key) < len(candidate) <= len(key) * 2:
                for merchant in self.by_compact[candidate]:
                    if merchant not in merchants:
                        merchants.append(merchant)
            position += 1

        # only when every candidate agrees on the category
        if merchants and len({m.category for m in merchants}) == 1:
            return merchants[0], GUESS_CONFIDENCE
        return None

    def _match_phrase(self, tokens):
        for size in range(min(MAX_PHRASE_WORDS, len(tokens)), 0, -1):
            for start in range(len(tokens) - size + 1):
                key = " ".join(tokens[start:start + size])
                found = self.index.get(key)
                if not found:
                    continue

                # very short single words (AI, DU, BOB) only count when they are the whole text,
                # otherwise they match initials inside people's names
                if size == 1 and len(key) <= 3 and len(tokens) != 1:
                    continue

                if len({m.category for m in found}) > 1:
                    return found[0], 0.5            # the dictionary itself is ambiguous here
                if size >= 2:
                    return found[0], 0.9
                return found[0], (0.8 if len(key) >= 6 else 0.6)

        return None


def build_memory(rows) -> Dict[Tuple[str, str], str]:
    """{(payee_key, direction): category}. Entries whose category does not fit the direction
    (saved before that rule existed) are left out instead of being applied."""
    return {
        (row.payee_key, row.direction): row.category
        for row in rows
        if category_allowed(row.category, row.direction)
    }


class Categorizer:
    """Memory (this user's own corrections) -> rules -> dictionary/hints -> optional ML -> default."""

    def __init__(self, matcher: MerchantMatcher, memory: Dict[Tuple[str, str], str], ml_predictor=None):
        self.matcher = matcher
        self.memory = memory        # {(payee_key, direction): category}
        self.ml_predictor = ml_predictor

    @classmethod
    def for_user(cls, db: "Session", user_id: int) -> "Categorizer":
        # imported here so the matching logic can be tested without a database
        from app.models.merchant import Merchant
        from app.models.merchant_memory import MerchantMemory

        matcher = MerchantMatcher(db.query(Merchant).all())
        rows = db.query(MerchantMemory).filter(MerchantMemory.user_id == user_id).all()
        from app.services.ml_category_model import predictor_for_user
        return cls(matcher, build_memory(rows), predictor_for_user(user_id))

    def categorize(self, description: str, payee_key: Optional[str], direction: str) -> CategoryResult:
        income = direction == "Income"

        if payee_key and (payee_key, direction) in self.memory:
            category = self.memory[(payee_key, direction)]
            return CategoryResult(category, "memory", 1.0,
                                  f"memory: you categorized this payee as {category} before")

        text = normalize_text(description)

        if income:
            if found := INTEREST.search(text):
                return CategoryResult("Income", "rule", 0.9, _rule_reason(found))
            if found := REFUND.search(text):
                return CategoryResult("Refunds", "rule", 0.8, _rule_reason(found))
            if found := SALARY.search(text):
                return CategoryResult("Income", "rule", 0.85, _rule_reason(found))
        else:
            if found := BANK_CHARGES.search(text):       # before cash: 'ATM FEE' is a fee, not cash
                return CategoryResult("Bank Charges & Fees", "rule", 0.85, _rule_reason(found))
            if found := DONATION.search(text):
                return CategoryResult("Donations & Charity", "rule", 0.8, _rule_reason(found))
            if found := CASH_WITHDRAWAL.search(text):
                return CategoryResult("Cash Withdrawal", "rule", 0.85, _rule_reason(found))

        # You paid this person as 'Shared expenses' (or they paid you back as such): the
        # other direction is very likely shared too. Only a suggestion, so you still confirm.
        other = "Expense" if income else "Income"
        other_category = self.memory.get((payee_key, other)) if payee_key else None
        if other_category in MIRRORED_CATEGORIES:
            return CategoryResult(
                other_category, "hint", HINT_CONFIDENCE,
                f"hint: you categorized this payee as {other_category} in the other direction",
            )

        hit = self.matcher.match(description, payee_key)

        dictionary = None
        if income:
            if hit:
                dictionary = CategoryResult(                                  # a merchant paying you back
                    "Refunds", "dictionary", 0.5,
                    f"dictionary: '{hit[0].merchant_name}' is a known merchant, so this may be a refund",
                )
        elif hit:
            merchant, confidence = hit
            if category_allowed(merchant.category, direction):
                reason = f"dictionary: matches '{merchant.merchant_name}'"
                if confidence < REVIEW_BELOW:
                    reason += " (weak match, please check)"
                dictionary = CategoryResult(merchant.category, "dictionary", confidence, reason)

        # a sure dictionary match beats a guess from a similar remembered name
        if dictionary and dictionary.confidence >= REVIEW_BELOW:
            return dictionary

        related = self._related_memory(payee_key, direction)
        if related:
            return CategoryResult(
                related, "hint", HINT_CONFIDENCE,
                "hint: similar to a payee you categorized (the bank cut the name differently)",
            )

        if dictionary:
            return dictionary

        if self.ml_predictor:
            prediction = self.ml_predictor(description, direction)
            if prediction:
                category, score, kind = prediction
                if category_allowed(category, direction):
                    # A model score is not calibrated accuracy. Never auto-confirm ML.
                    return CategoryResult(category, "ml", min(0.65, REVIEW_BELOW - 0.01),
                                          f"ml: {kind} text model suggests {category}; please check")

        if income:
            return CategoryResult("Income", "default", 0.6, "default: no rule or merchant matched")
        return CategoryResult("Others", "default", 0.2, "default: no rule or merchant matched")

    def _related_memory(self, payee_key: Optional[str], direction: str) -> Optional[str]:
        """Banks cut names differently ('annsres' on one statement, 'annsrest' on another).
        If a remembered name of the same direction is the start of this one, or this one is
        the start of it, that is probably the same payee. Only when every such name agrees."""
        if not payee_key:
            return None

        categories = set()
        for (key, key_direction), category in self.memory.items():
            if key_direction != direction or key == payee_key:
                continue
            if same_payee(key, payee_key):
                categories.add(category)

        return next(iter(categories)) if len(categories) == 1 else None
