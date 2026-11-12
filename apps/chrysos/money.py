"""Chrysos: reading bank statement files, tidying payee names, and guessing categories.

Bank files:   CSV from any UK bank app (Monzo, Starling, Barclays, HSBC, Lloyds, Halifax, Nationwide, NatWest,
              Santander, Revolut, Chase, First Direct, Amex, ...), OFX/QFX, and QIF.
Amounts are whole pence: negative is money out, positive is money in.
"""
import csv
import datetime as dt
import hashlib
import io
import re

# ---------------------------------------------------------------- the categories a new budget starts with
# (group, name, icon, kind)   kind: spend | income | transfer
DEFAULT_CATEGORIES = [
    ("Bills", "Rent or mortgage", "home", "spend"),
    ("Bills", "Council tax", "landmark", "spend"),
    ("Bills", "Energy", "bolt", "spend"),
    ("Bills", "Water", "drop", "spend"),
    ("Bills", "Phone & internet", "wifi", "spend"),
    ("Bills", "Insurance", "shield", "spend"),
    ("Bills", "Subscriptions", "repeat", "spend"),
    ("Everyday", "Groceries", "basket", "spend"),
    ("Everyday", "Eating out", "cup", "spend"),
    ("Everyday", "Transport", "bus", "spend"),
    ("Everyday", "Fuel", "fuel", "spend"),
    ("Everyday", "Shopping", "bag", "spend"),
    ("Everyday", "Health & beauty", "heart", "spend"),
    ("Life", "Fun & going out", "ticket", "spend"),
    ("Life", "Holidays", "plane", "spend"),
    ("Life", "Gifts", "gift", "spend"),
    ("Life", "Pets", "paw", "spend"),
    ("Life", "Home & garden", "sofa", "spend"),
    ("Money", "Savings", "piggy", "spend"),
    ("Money", "Paying off debt", "card", "spend"),
    ("Money", "Fees & charges", "receipt", "spend"),
    ("Money", "Cash", "cash", "spend"),
    ("Money", "Other", "dots", "spend"),
    ("Income", "Pay", "wallet", "income"),
    ("Income", "Other income", "plus", "income"),
    ("Moving money", "Between my accounts", "swap", "transfer"),
]

# Well-known UK names -> category. Checked against the tidied payee (and the raw text), whole words, in order.
KNOWN = [
    ("Rent or mortgage", "lettings|letting agents?|landlord|\\brent\\b|mortgage|estate agents?"),
    ("Eating out", "uber eats|deliveroo|just eat|justeat|mcdonalds|mcdonald's|greggs|costa|starbucks|pret|nandos|wetherspoon|kfc|burger king|subway|domino|pizza hut|papa john|five guys|wagamama|leon|caffe nero|cafe|coffee|restaurant|takeaway|bar & grill|pub\\b"),
    ("Groceries", "tesco|sainsbury|asda|aldi|lidl|morrisons|co-?op|waitrose|m&s food|marks & spencer simply food|iceland|ocado|farmfoods|spar|budgens|one stop|costcutter|nisa|premier stores"),
    ("Fuel", "shell|bp\\b|esso|texaco|gulf|jet\\b|petrol|fuel|esso|murco|applegreen"),
    ("Transport", "tfl|trainline|gwr|great western|lner|avanti|crosscountry|southern rail|stagecoach|first bus|national express|megabus|uber\\b|bolt\\.eu|freenow|addison lee|parking|ringgo|paybyphone|justpark|dvla|ncp"),
    ("Subscriptions", "netflix|spotify|disney|apple\\.com|itunes|google \\*|youtube|prime video|amazon prime|now tv|nowtv|audible|xbox|playstation|nintendo|patreon|icloud|microsoft|adobe|dropbox|chatgpt|openai|anthropic|claude\\.ai|duolingo|gym|puregym|the gym|david lloyd|nuffield"),
    ("Energy", "octopus|british gas|edf|e\\.on|eon next|ovo|scottish ?power|sse\\b|shell energy|so energy|utility warehouse|bulb|energy\\b|electric(ity)?\\b|\\bgas\\b"),
    ("Water", "water"),
    ("Council tax", "council|council tax"),
    ("Phone & internet", "vodafone|\\bee\\b|\\bo2\\b|three\\.co|\\bthree\\b|virgin media|\\bbt\\b|bt group|sky\\b|giffgaff|plusnet|talktalk|smarty|lebara|voxi|id mobile|tesco mobile|hyperoptic|community fibre|zen internet|tv licen[cs]e|broadband|fibre\\b|telecom|mobile\\b"),
    ("Insurance", "aviva|admiral|direct line|lv=|\\blv\\b|axa|churchill|hastings|more ?than|esure|legal & general|royal london|vitality|bupa|insurance|petplan"),
    ("Health & beauty", "boots|superdrug|pharmacy|chemist|dentist|optician|specsavers|vision express|barber|hair|salon|nhs"),
    ("Pets", "pets at home|petplan|vet\\b|vets\\b|zooplus|jollyes"),
    ("Home & garden", "ikea|b&q|wickes|homebase|screwfix|toolstation|dunelm|the range|wilko|b & m|b&m|home bargains"),
    ("Shopping", "amazon|amzn|ebay|argos|currys|john lewis|primark|next\\b|h&m|zara|asos|tk ?maxx|sports direct|jd sports|very\\.co|shein|temu|vinted|etsy|apple store|game\\b|cex"),
    ("Fun & going out", "cinema|odeon|cineworld|vue\\b|ticketmaster|see tickets|eventbrite|steam|bowling|theatre|museum|national trust|english heritage|bet365|sky bet|paddy power|lottery"),
    ("Holidays", "airbnb|booking\\.com|expedia|easyjet|ryanair|jet2|british airways|tui|premier inn|travelodge|hotel|hostel|eurostar"),
    ("Cash", "cash withdrawal|atm|cashpoint|link atm|cash machine"),
    ("Fees & charges", "overdraft|interest charged|fee\\b|charge\\b|late payment"),
    ("Savings", "moneybox|trading ?212|vanguard|chip\\b|plum\\b|premium bonds|ns&i|nutmeg|freetrade|hargreaves|aj bell|isa\\b|savings"),
    ("Paying off debt", "klarna|clearpay|paypal pay in 3|barclaycard|american express|amex|capital one|aqua card|vanquis|loan|creditcard|credit card|student loans"),
]
KNOWN_RE = [(cat, re.compile(r"(?i)(?:^|[^a-z0-9])(?:" + pat + r")")) for cat, pat in KNOWN]
PAY_RE = re.compile(r"(?i)\b(salary|wages|payroll|pay\b|bacs.*(ltd|limited|plc)|hmrc refund)")

# ---------------------------------------------------------------- tidying what the bank calls a payee
STRIP = [
    r"^(?:card payment to|card purchase|purchase|pos|visa|vis|debit card|contactless|cnp|cpt|bp|bgc|so|dd|fpo|fpi|ddr|tfr (?:to|from)|tfr|bac|chq|faster payments? (?:to|from|receipt)|"
    r"direct debit (?:to|payment to)?|standing order (?:to)?|tfr (?:to|from)|bill payment (?:to|via faster payment to)?|payment to|payment from|transfer (?:to|from)|"
    r"online transaction|deb|cash|mobile payment to)\s+",
    r"\s+on\s+\d{1,2}(?:\s+|-)\w{3}(?:\s+\d{2,4})?.*$",            # "... ON 12 MAR"
    r"\s+\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?\b.*$",                # trailing dates
    r"\s+(?:gb|gbr|uk|ie|irl|us|usa|lux|nld|nl)\s*$",
    r"\s+\*+\d+.*$|\s+x{2,}\d+.*$|\s+card\s+\d+.*$",                # card numbers
    r"\s+ref(?:erence)?[:\s].*$",
    r"\s{2,}.*$",                                                     # the bank's padding, then a town
    r"\s+\d{3,}\b.*$",                                                # store numbers, references (and the town after them)
    r"\s+[a-z]{0,3}\d{3,}[a-z0-9]*$",
]
STRIP_RE = [re.compile(p, re.I) for p in STRIP]
SMALL = {"and", "of", "the", "for", "at", "to", "in", "on", "by", "&"}
KEEP_UPPER = {"BP", "EE", "O2", "BT", "TFL", "GWR", "LNER", "NHS", "HMRC", "DVLA", "TV", "UK", "ATM", "M&S", "B&Q", "H&M", "JD", "KFC", "ISA", "LV=", "NS&I",
              "AXA", "EDF", "SSE", "OVO", "AA", "RAC", "ASOS", "IKEA", "NCP", "DD", "AJ", "TK", "PC", "CEX"}


def tidy_payee(raw):
    """'CARD PAYMENT TO TESCO STORES 3297 ON 12 MAR' -> 'Tesco Stores'."""
    s = re.sub(r"\s+", " ", str(raw or "")).strip()
    orig = s
    for _ in range(2):
        for r in STRIP_RE:
            s = r.sub("", s).strip(" ,.-*/")
    s = re.sub(r"(?i)^(sq|sumup|zettle|izettle|paypal|pp|sp|tst|crv|ws|gc)\s*\*\s*", "", s)   # card-machine prefixes: SQ *THE CAFE
    s = s.split("*")[0].strip() or s.replace("*", " ").strip()
    if not s:
        s = orig
    if s.isupper() or s.islower():
        words = []
        for i, w in enumerate(s.split()):
            if w.upper() in KEEP_UPPER:
                words.append(w.upper())
            elif i and w.lower() in SMALL:
                words.append(w.lower())
            else:
                words.append(w[:1].upper() + w[1:].lower())
        s = " ".join(words)
    return s[:80] or "Unknown"


def payee_key(name):
    """What makes two payees 'the same' for learning: lower case, letters only, first 3 words."""
    w = re.sub(r"[^a-z0-9& ]+", " ", str(name or "").lower()).split()
    return " ".join(w[:3])


def guess_category(payee, raw, amount, cats_by_name):
    """A category id from the well-known list, or None. (What you've taught it comes first; the caller checks that.)"""
    text = f"{payee} {raw}"
    if amount > 0:
        if PAY_RE.search(text):
            return cats_by_name.get("pay")
        return None
    for cat, rx in KNOWN_RE:
        if rx.search(text):
            return cats_by_name.get(cat.lower())
    return None


# ---------------------------------------------------------------- dates and amounts as banks write them
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(s, us=False):
    s = str(s or "").strip().strip('"')
    if not s:
        return None
    s = re.sub(r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$", "", s).strip()
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{8})(\d{6})?(\.\d+)?(\[.*\])?", s)      # OFX: 20250312 or 20250312120000[0:GMT]
        if m:
            y, mo, d = int(s[:4]), int(s[4:6]), int(s[6:8])
        else:
            m = re.fullmatch(r"(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})", s)
            if m:
                a, b, y = map(int, m.groups())
                d, mo = (b, a) if us else (a, b)
                if mo > 12 and d <= 12:
                    d, mo = mo, d
            else:
                m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[-/ ]([A-Za-z]{3})[A-Za-z]*[-/ ,]*(\d{2,4})", s)
                if m:
                    d, mo, y = int(m.group(1)), MONTHS.get(m.group(2).lower()), int(m.group(3))
                else:
                    m = re.fullmatch(r"([A-Za-z]{3})[A-Za-z]* (\d{1,2}),? (\d{4})", s)
                    if not m:
                        return None
                    mo, d, y = MONTHS.get(m.group(1).lower()), int(m.group(2)), int(m.group(3))
                if not mo:
                    return None
    if y < 100:
        y += 2000
    try:
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


def parse_pence(s):
    """'£1,234.56' -> 123456; '(12.30)' and '12.30 DR' -> -1230; '' -> None."""
    s = str(s or "").strip().strip('"')
    if not s:
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if re.search(r"(?i)\s*(dr|d)$", s):
        neg, s = True, re.sub(r"(?i)\s*(dr|d)$", "", s)
    s = re.sub(r"(?i)\s*(cr|c)$", "", s)
    s = s.replace("£", "").replace("GBP", "").replace(",", "").replace(" ", "").replace("−", "-")
    if s.startswith("+"):
        s = s[1:]
    if s.startswith("-"):
        neg, s = not neg, s[1:]
    if not re.fullmatch(r"\d+(\.\d{1,4})?|\.\d{1,4}", s):
        return None
    p = round(float(s) * 100)
    return -p if neg else p


def money(p):
    p = int(p or 0)
    return ("-" if p < 0 else "") + f"£{abs(p) / 100:,.2f}"


# ---------------------------------------------------------------- the files
def sniff(raw):
    """'ofx' | 'qif' | 'csv' from the file's first bytes."""
    head = raw[:4000].decode("latin-1", "replace").lower()
    if "<ofx" in head or "ofxheader" in head or "<stmttrn>" in head:
        return "ofx"
    if re.search(r"^!type:", head.strip(), re.M) or re.match(r"\s*!(type|account|option)", head):
        return "qif"
    return "csv"


def text_of(raw):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def read_ofx(raw):
    t = text_of(raw)
    out = []
    acct = re.search(r"(?is)<acctid>\s*([^<\r\n]+)", t)
    for block in re.findall(r"(?is)<stmttrn>(.*?)(?:</stmttrn>|(?=<stmttrn>)|</banktranlist>)", t):
        def tag(n):
            m = re.search(rf"(?is)<{n}>\s*([^<\r\n]*)", block)
            return m.group(1).strip() if m else ""
        amt, date = parse_pence(tag("trnamt")), parse_date(tag("dtposted"))
        if amt is None or not date:
            continue
        name, memo = tag("name"), tag("memo")
        out.append({"date": date, "amount": amt, "raw": (name + (" " + memo if memo and memo.lower() not in name.lower() else "")).strip() or memo,
                    "ext": tag("fitid"), "note": ""})
    return {"format": "OFX", "rows": out, "account": acct.group(1).strip()[-4:] if acct else ""}


def read_qif(raw):
    out, cur = [], {}
    us = False
    lines = text_of(raw).splitlines()
    # QIF dates are usually UK style from UK banks; if any day-first reading fails but month-first works, it's US
    for ln in lines:
        if ln[:1] == "D":
            m = re.match(r"D(\d{1,2})[/.-](\d{1,2})", ln.strip())
            if m and int(m.group(2)) > 12:
                us = True
                break
    for ln in lines + ["^"]:
        ln = ln.rstrip()
        if not ln:
            continue
        k, v = ln[0], ln[1:].strip()
        if k == "^":
            if cur.get("date") and cur.get("amount") is not None:
                out.append({"date": cur["date"], "amount": cur["amount"], "raw": cur.get("payee") or cur.get("memo") or "", "ext": "",
                            "note": cur.get("memo", "") if cur.get("payee") else ""})
            cur = {}
        elif k == "D":
            cur["date"] = parse_date(v.replace("'", "/"), us)
        elif k in ("T", "U") and "amount" not in cur:
            cur["amount"] = parse_pence(v)
        elif k == "P":
            cur["payee"] = v
        elif k == "M":
            cur["memo"] = v
    return {"format": "QIF", "rows": out, "account": ""}


# column names banks use -> what they are (first match wins, so the most specific come first)
COLS = {
    "date": ["completed date", "transaction date", "date posted", "posting date", "booking date", "value date", "date", "started date", "created"],
    "payee": ["counter party", "counterparty", "name", "merchant", "payee", "transaction description", "description", "details", "narrative", "memo", "reference"],
    "amount": ["amount (gbp)", "amount(gbp)", "amount gbp", "billing amount", "amount", "value", "net amount"],
    "out": ["debit amount", "paid out", "money out", "debit", "withdrawals", "withdrawal", "out", "spent"],
    "in": ["credit amount", "paid in", "money in", "credit", "deposits", "deposit", "in", "received"],
    "ref": ["reference", "notes", "notes and #tags", "memo", "description"],
    "id": ["transaction id", "fitid", "id"],
    "state": ["state", "status"],
    "type": ["type", "transaction type"],
}


def guess_columns(header):
    h = [re.sub(r"\s+", " ", (c or "").strip().lower()) for c in header]
    got = {}
    for role in ("date", "amount", "out", "in", "payee", "id", "state", "type", "ref"):
        for name in COLS[role]:
            if name in h:
                i = h.index(name)
                if i not in got.values() or role in ("ref", "type"):
                    got[role] = i
                    break
    # Monzo has both "Name" and "Description": Name is the shop. Barclays has only "Memo".
    if "ref" in got and got.get("ref") == got.get("payee"):
        del got["ref"]
    if "out" in got and "in" in got and "amount" in got and h[got["amount"]] in ("amount",) and "money out" in h:
        del got["out"], got["in"]            # Monzo: "Amount" already has the sign
    return got


def read_csv(raw, mapping=None):
    t = text_of(raw)
    sample = t[:5000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = [r for r in csv.reader(io.StringIO(t), dialect) if any(c.strip() for c in r)]
    if not rows:
        return {"format": "CSV", "rows": [], "header": [], "mapping": {}, "problem": "That file is empty."}
    # the header is the first row that names a date column (Nationwide puts account details above it)
    hi = 0
    for i, r in enumerate(rows[:15]):
        low = [c.strip().lower() for c in r]
        if any("date" in c for c in low) and len(r) >= 3:
            hi = i
            break
    else:
        hi = -1                                                  # no header (HSBC): date, description, amount
    header = rows[hi] if hi >= 0 else [f"Column {i + 1}" for i in range(len(rows[0]))]
    body = rows[hi + 1:] if hi >= 0 else rows
    m = dict(mapping) if mapping else (guess_columns(header) if hi >= 0 else {})
    if hi < 0 and not mapping:
        # no header: find the date column and the amount column by what's in them
        for i in range(len(header)):
            vals = [r[i] for r in body[:10] if i < len(r)]
            if "date" not in m and vals and all(parse_date(v) for v in vals):
                m["date"] = i
            elif "amount" not in m and vals and all(parse_pence(v) is not None for v in vals):
                m["amount"] = i
            elif "payee" not in m and vals and any(re.search(r"[A-Za-z]{3}", v) for v in vals):
                m["payee"] = i
    # US-style dates only if a value proves it (a "day" over 12 in second place)
    us = False
    if "date" in m:
        for r in body[:200]:
            v = r[m["date"]] if m["date"] < len(r) else ""
            g = re.match(r"\s*(\d{1,2})[/.-](\d{1,2})[/.-]", v)
            if g and int(g.group(2)) > 12:
                us = True
                break
    out, problem = [], ""
    if "date" not in m or not ({"amount", "out", "in"} & set(m)):
        problem = "Couldn't tell which columns are the date and the amount. Pick them below."
    else:
        for r in body:
            get = lambda k: (r[m[k]] if k in m and m[k] < len(r) else "").strip()
            date = parse_date(get("date"), us)
            if not date:
                continue
            st = get("state").upper()
            if st and st not in ("COMPLETED", "COMPLETE", "SETTLED", "POSTED", "BOOKED", "CLEARED", "PAID"):
                continue                                         # Revolut: declined, reverted and pending ones
            if "amount" in m and get("amount"):
                amt = parse_pence(get("amount"))
            else:
                o, i = parse_pence(get("out")), parse_pence(get("in"))
                if o is None and i is None:
                    continue
                amt = (i or 0) - abs(o or 0)
            if amt is None:
                continue
            payee = get("payee")
            ref = get("ref") if "ref" in m and m.get("ref") != m.get("payee") else ""
            out.append({"date": date, "amount": amt, "raw": payee or ref, "ext": get("id"), "note": ref if payee and ref and ref.lower() not in payee.lower() else ""})
    return {"format": "CSV", "rows": out, "header": header, "mapping": m, "problem": problem, "sample": body[:3]}


def read_file(raw, mapping=None):
    kind = sniff(raw)
    r = read_ofx(raw) if kind == "ofx" else read_qif(raw) if kind == "qif" else read_csv(raw, mapping)
    # a card statement lists spending as positive amounts: if nearly everything is "in", flip them
    rows = r["rows"]
    if len(rows) >= 5 and r.get("format") == "CSV" and "amount" in (r.get("mapping") or {}):
        pos = sum(1 for x in rows if x["amount"] > 0)
        hdr = " ".join(r.get("header") or []).lower()
        if pos / len(rows) > 0.85 and ("amex" in hdr or "card" in hdr or "billing amount" in hdr or "extended details" in hdr):
            for x in rows:
                x["amount"] = -x["amount"]
            r["flipped"] = True
    # the same payment twice on one day is real (two coffees): number them so they aren't mistaken for duplicates
    seen = {}
    for x in rows:
        k = (x["date"], x["amount"], x["raw"].lower())
        seen[k] = seen.get(k, 0) + 1
        if not x.get("ext"):
            x["ext"] = "h:" + hashlib.sha1(f"{x['date']}|{x['amount']}|{x['raw'].lower()}|{seen[k]}".encode()).hexdigest()[:20]
        x["payee"] = tidy_payee(x["raw"])
    return r
