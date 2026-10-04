import re
from sqlalchemy.orm import Session
from app.models.merchant import Merchant
from rapidfuzz import process, fuzz

def normalize_description(description: str):

    description = description.upper()

    description = re.sub(r"\d+", " ", description)

    description = re.sub(r"[^A-Z ]", " ", description)

    description = " ".join(description.split())

    return description

def find_merchant(description: str, db: Session):

    normalized = normalize_description(description)

    merchants = db.query(Merchant).all()

    for merchant in merchants:

        if merchant.normalized_name and merchant.normalized_name.upper() in text:

            return {
                "merchant": merchant.merchant_name,
                "category": merchant.category,
                "subcategory": merchant.subcategory,
            }

    return None


def lookup_merchant(description: str, db: Session):

    text = normalize_description(description)

    merchants = db.query(Merchant).all()

    for merchant in merchants:

        # Match normalized name
        if (
            merchant.normalized_name
            and merchant.normalized_name.upper() in text
        ):
            return merchant

        # Match aliases
        if merchant.aliases:

            for alias in merchant.aliases.split(";"):

                alias = alias.strip().upper()

                if alias and alias in text:
                    return merchant
        
    merchant = fuzzy_lookup(description, db)

    if merchant:
        return merchant

    return None


def fuzzy_lookup(description: str, db: Session):

    text = normalize_description(description)

    merchants = db.query(Merchant).all()

    choices = []

    merchant_map = {}

    for merchant in merchants:

        name = merchant.normalized_name.upper()

        choices.append(name)

        merchant_map[name] = merchant

        if merchant.aliases:

            for alias in merchant.aliases.split(";"):

                alias = alias.strip().upper()

                choices.append(alias)

                merchant_map[alias] = merchant

    result = process.extractOne(
        text,
        choices,
        scorer=fuzz.partial_ratio
    )

    if result:

        match, score, _ = result

        if score >= 80:

            return merchant_map[match]

    return None