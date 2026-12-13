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



def lookup_merchant(description: str, db: Session):

    text = f" {normalize_description(description)} "   # padded: matches must be whole words

    merchants = db.query(Merchant).all()

    for merchant in merchants:

        names = [merchant.normalized_name or ""]
        if merchant.aliases:
            names.extend(merchant.aliases.split(";"))

        for name in names:
            name = name.strip().upper()
            if name and f" {name} " in text:
                return merchant

    # fuzzy matching is off until the matcher is rewritten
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