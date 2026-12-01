"""Default small-business chart of accounts.

Keywords drive the deterministic keyword categoriser used by the mock provider
and give real LLMs extra context. Users can edit everything via the API/UI.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account
from app.services.audit import log_event

DEFAULT_ACCOUNTS: list[dict] = [
    {"code": "4000", "name": "Sales Revenue", "type": "revenue",
     "description": "Income from selling products or services to customers.",
     "keywords": ["stripe payout", "square payout", "shopify payout", "customer payment", "invoice payment",
                  "sales", "deposit from client", "payment received", "client payment"]},
    {"code": "4100", "name": "Consulting Revenue", "type": "revenue",
     "description": "Fees earned from consulting or professional services.",
     "keywords": ["consulting fee", "retainer", "advisory", "professional services income"]},
    {"code": "4900", "name": "Interest Income", "type": "revenue",
     "description": "Interest earned on bank balances.",
     "keywords": ["interest paid", "interest earned", "interest credit"]},
    {"code": "5000", "name": "Cost of Goods Sold", "type": "cogs",
     "description": "Direct cost of inventory and materials sold.",
     "keywords": ["wholesale", "inventory", "supplier", "materials", "packaging", "uline", "alibaba"]},
    {"code": "6000", "name": "Advertising & Marketing", "type": "expense",
     "description": "Ads, sponsorships and marketing services.",
     "keywords": ["google ads", "facebk", "facebook ads", "meta ads", "linkedin ads", "mailchimp",
                  "advertising", "marketing", "canva"]},
    {"code": "6100", "name": "Bank Fees", "type": "expense",
     "description": "Bank service charges, wire fees and payment processing fees.",
     "keywords": ["service charge", "wire fee", "monthly fee", "overdraft", "stripe fee", "bank fee",
                  "processing fee"]},
    {"code": "6200", "name": "Meals", "type": "expense",
     "description": "Business meals with clients or staff.",
     "keywords": ["restaurant", "cafe", "coffee", "starbucks", "doordash", "grubhub", "uber eats",
                  "bistro", "pizza", "diner", "catering"]},
    {"code": "6300", "name": "Office Supplies", "type": "expense",
     "description": "Consumable office supplies and small equipment.",
     "keywords": ["staples", "office depot", "officemax", "paper", "toner", "office supplies"]},
    {"code": "6400", "name": "Rent", "type": "expense",
     "description": "Office, warehouse or coworking rent.",
     "keywords": ["rent", "lease", "wework", "regus", "property management"]},
    {"code": "6500", "name": "Software & Subscriptions", "type": "expense",
     "description": "SaaS tools, hosting and software licences.",
     "keywords": ["adobe", "github", "slack", "zoom", "google workspace", "gsuite", "microsoft", "aws",
                  "amazon web services", "notion", "dropbox", "atlassian", "figma", "digitalocean",
                  "openai", "anthropic", "subscription", "saas", "heroku", "intuit"]},
    {"code": "6600", "name": "Travel", "type": "expense",
     "description": "Airfare, lodging and ground transport for business travel.",
     "keywords": ["airline", "airlines", "delta", "united air", "southwest", "hotel", "marriott",
                  "hilton", "airbnb", "uber trip", "lyft", "taxi", "amtrak", "expedia"]},
    {"code": "6700", "name": "Utilities", "type": "expense",
     "description": "Electricity, water, internet and phone service.",
     "keywords": ["electric", "power", "water utility", "internet", "comcast", "verizon", "at&t",
                  "t-mobile", "pg&e", "utility"]},
    {"code": "6800", "name": "Professional Fees", "type": "expense",
     "description": "Accounting, legal and contractor services.",
     "keywords": ["cpa", "accounting", "legal", "law firm", "attorney", "bookkeeping", "upwork",
                  "fiverr", "contractor"]},
    {"code": "6900", "name": "Insurance", "type": "expense",
     "description": "Business insurance premiums.",
     "keywords": ["insurance", "premium", "hiscox", "state farm", "geico", "liability policy"]},
    {"code": "7000", "name": "Payroll", "type": "expense",
     "description": "Wages, salaries and payroll provider charges.",
     "keywords": ["payroll", "gusto", "adp", "salary", "wages", "paychex"]},
    {"code": "7100", "name": "Shipping & Postage", "type": "expense",
     "description": "Courier and postage costs.",
     "keywords": ["usps", "fedex", "ups", "dhl", "postage", "shipping", "stamps.com", "shippo"]},
    {"code": "7200", "name": "Taxes & Licenses", "type": "expense",
     "description": "Business licences, permits and non-income taxes.",
     "keywords": ["license", "permit", "franchise tax", "secretary of state", "business tax"]},
    {"code": "9999", "name": "Uncategorized", "type": "expense",
     "description": "Fallback when no account fits; always requires review.",
     "keywords": []},
]

UNCATEGORIZED_CODE = "9999"


def seed_accounts(db: Session) -> int:
    existing = set(db.scalars(select(Account.code)))
    created = 0
    for spec in DEFAULT_ACCOUNTS:
        if spec["code"] not in existing:
            db.add(Account(**spec))
            created += 1
    if created:
        db.flush()
        log_event(db, actor="system", event_type="accounts.seeded", payload={"created": created})
    return created


def active_accounts(db: Session) -> list[Account]:
    return list(db.scalars(select(Account).where(Account.active.is_(True)).order_by(Account.code)))
