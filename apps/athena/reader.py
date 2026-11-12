"""Athena's reading: turns a letter, bill or scan into a searchable PDF, reads its text, and works out
who it's from, what kind of thing it is, its date, and (for bills) how much and when it's due.

The heavy lifting is done by separate free programs, run as programs (never linked in):
  ocrmypdf + tesseract  (MPL-2.0 / Apache-2.0)  reading the words on scanned pages
  pdftotext, pdftoppm   (poppler-utils, GPL)    the text of a PDF, and pictures of its pages
  img2pdf               (LGPL)                  photos of pages into one PDF
"""
import datetime as dt
import os
import sys
import re
import shlex
import shutil
import subprocess

OCRMYPDF = shlex.split(os.environ.get("ATHENA_OCRMYPDF", "ocrmypdf"))
LANG = os.environ.get("ATHENA_LANG", "eng")
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".heic", ".bmp", ".gif"}
PDF = {".pdf"}
TEXT = {".txt"}


def run(cmd, timeout=600, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, **kw)


def to_pdf(sources, out, work):
    """Photos (one or more pages) or a PDF into one PDF at `out`. Returns a problem, or None."""
    exts = {os.path.splitext(s)[1].lower() for s in sources}
    if exts <= PDF and len(sources) == 1:
        shutil.copyfile(sources[0], out)
        return None
    if exts <= IMAGES:
        pics = []
        for i, s in enumerate(sources):
            ext = os.path.splitext(s)[1].lower()
            if ext in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
                pics.append(s)
                continue
            # webp, heic, gif, bmp: img2pdf can't take them as they are, so make a JPEG first
            conv = os.path.join(work, f"page{i}.jpg")
            for tool in (["convert", s, conv], ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", s, conv]):
                if shutil.which(tool[0]) and run(tool, 120).returncode == 0 and os.path.exists(conv):
                    break
            if not os.path.exists(conv):
                return f"couldn't open the picture {os.path.basename(s)}"
            pics.append(conv)
        r = run(["img2pdf", "--output", out, *pics], 300)
        return None if r.returncode == 0 else "couldn't turn the photos into a PDF"
    if exts <= TEXT and len(sources) == 1:
        return "a plain text file: put it in a PDF first"
    return "Athena reads PDFs and photos of pages (JPEG, PNG, WebP, HEIC, TIFF)"


def join_pdfs(paths, out):
    """Several PDFs into one, in order. Returns a problem, or None."""
    r = run(["pdfunite", *paths, out], 300)
    return None if r.returncode == 0 and os.path.exists(out) else "couldn't join them"


def read_pdf(src, out):
    """Make `out` a searchable copy of `src` (the words on scanned pages are read). Returns a note on problems."""
    cmd = OCRMYPDF + ["--skip-text", "--rotate-pages", "--rotate-pages-threshold", "8", "-l", LANG,
                      "--output-type", "pdf", "--optimize", "1", "--jobs", "2", "--image-dpi", "300", src, out]
    r = run(cmd, 1800)
    if r.returncode in (0, 10) and os.path.exists(out) and os.path.getsize(out):
        return None
    if r.returncode == 8:                                          # encrypted: keep it as it is
        shutil.copyfile(src, out)
        return "it's password-protected, so its words couldn't be read"
    if r.returncode == 6:                                          # already has its words: fine as it is
        shutil.copyfile(src, out)
        return None
    shutil.copyfile(src, out)
    tail = (r.stderr or "").strip().splitlines()[-1:] or [""]
    print(f"athena: reading {os.path.basename(src)} failed: {tail[0][:300]}", file=sys.stderr, flush=True)   # the details, for the log
    if len(text_of(src).strip()) > 40:                             # its words are already in it: nothing lost
        return None
    return "its words couldn't be read (it's kept as it is; the details are in Athena's log)"


def text_of(pdf):
    r = run(["pdftotext", "-layout", "-enc", "UTF-8", pdf, "-"], 300)
    return (r.stdout or "") if r.returncode == 0 else ""


def pages_of(pdf):
    r = run(["pdfinfo", pdf], 60)
    m = re.search(r"^Pages:\s+(\d+)", r.stdout or "", re.M)
    return int(m.group(1)) if m else 1


def picture(pdf, page, out, width):
    """A JPEG of one page, `width` pixels wide."""
    base = out[:-4]
    r = run(["pdftoppm", "-jpeg", "-jpegopt", "quality=82", "-f", str(page), "-l", str(page), "-scale-to-x", str(width),
             "-scale-to-y", "-1", "-singlefile", pdf, base], 120)
    return r.returncode == 0 and os.path.exists(out)


# ---------------------------------------------------------------- working out the details
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MONTH_RX = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE_RXS = [
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH_RX}\.?,?\s+((?:19|20)\d\d)\b", re.I), "dmy_text"),
    (re.compile(rf"\b{MONTH_RX}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+((?:19|20)\d\d)\b", re.I), "mdy_text"),
    (re.compile(r"\b((?:19|20)\d\d)-(\d{1,2})-(\d{1,2})\b"), "iso"),
    (re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-]((?:19|20)\d\d|\d\d)\b"), "dmy"),          # UK: day first
]


def dates_in(text):
    """Every date in the text, in the order they appear: [(position, date)]."""
    out = []
    for rx, kind in DATE_RXS:
        for m in rx.finditer(text):
            try:
                if kind == "dmy_text":
                    d = dt.date(int(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
                elif kind == "mdy_text":
                    d = dt.date(int(m.group(3)), MONTHS[m.group(1)[:3].lower()], int(m.group(2)))
                elif kind == "iso":
                    d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                else:
                    y = int(m.group(3)); y = y + 2000 if y < 100 else y
                    d = dt.date(y, int(m.group(2)), int(m.group(1)))
            except (ValueError, KeyError):
                continue
            out.append((m.start(), d))
    return sorted(out)


def plausible(d):
    return dt.date(1980, 1, 1) <= d <= dt.date.today() + dt.timedelta(days=45)


KINDS = [
    # (kind, words that say so: the more of them, the surer)
    ("Payslip", ["payslip", "pay slip", "net pay", "gross pay", "tax code", "ni number", "national insurance", "pay period", "ytd", "employee no"]),
    ("Bank statement", ["statement", "sort code", "account number", "balance brought forward", "opening balance", "closing balance", "money in", "money out"]),
    ("Bill", ["your bill", "amount due", "total due", "amount to pay", "please pay", "direct debit", "account balance", "invoice", "bill date", "payment due", "pay by", "total to pay", "due date", "monthly bill", "balance to pay"]),
    ("Council tax", ["council tax", "re:\\bband [a-h]\\b", "billing authority"]),
    ("Tax", ["hmrc", "hm revenue", "self assessment", "p60", "p45", "p11d", "tax year", "tax return", "unique taxpayer"]),
    ("Insurance", ["policy number", "insurance", "premium", "policyholder", "renewal", "cover start", "excess"]),
    ("Pension", ["pension", "annual benefit statement", "retirement"]),
    ("Receipt", ["receipt", "thank you for your purchase", "order number", "order confirmation", "vat receipt", "card payment"]),
    ("Medical", ["nhs", "appointment", "gp surgery", "surgery", "practice nurse", "doctor", "prescription", "hospital", "clinic", "dentist"]),
    ("Vehicle", ["dvla", "vehicle", "mot", "registration number", "v5c", "car tax", "vehicle tax"]),
    ("Contract", ["agreement", "tenancy", "contract", "terms and conditions", "signed", "landlord", "tenant"]),
    ("Warranty", ["warranty", "guarantee", "serial number"]),
]

# Organisations a UK household hears from often: found by name (or their web address) in the letter
KNOWN = ["HMRC", "DVLA", "DWP", "NHS", "TV Licensing", "Royal Mail", "Post Office", "Student Loans Company",
         "British Gas", "Octopus Energy", "EDF", "E.ON", "OVO", "Scottish Power", "SSE", "Shell Energy", "So Energy", "Utility Warehouse",
         "Thames Water", "South West Water", "Severn Trent", "United Utilities", "Anglian Water", "Yorkshire Water", "Northumbrian Water", "Welsh Water",
         "Barclays", "HSBC", "Lloyds", "Halifax", "NatWest", "Santander", "Nationwide", "Monzo", "Starling", "TSB", "Co-operative Bank",
         "First Direct", "Metro Bank", "Virgin Money", "American Express", "Capital One", "Tesco Bank", "Chase", "Revolut",
         "Virgin Media", "BT", "Sky", "EE", "Vodafone", "O2", "Three", "TalkTalk", "Plusnet", "giffgaff",
         "Aviva", "Admiral", "Direct Line", "LV=", "AXA", "Churchill", "Hastings", "Legal & General", "Royal London", "Scottish Widows",
         "Amazon", "Apple", "Argos", "Currys", "John Lewis", "Tesco", "Sainsbury's", "Asda", "IKEA", "Moneybox", "Trading 212",
         "Vanguard", "Nest", "NEST Pensions", "Experian", "Equifax", "Rightmove", "Openreach"]
COMPANY = re.compile(r"\b([A-Z][A-Za-z&'.\- ]{2,40}?\s(?:Ltd|Limited|PLC|plc|LLP|Council|Bank|Building Society|Energy|Water|Insurance|Group|Services|Trust|"
                     r"University|College|School|Surgery|Hospital|Practice|Dental|Pharmacy|Broadband|Telecom|Mobile|Media|Motors|Garage|"
                     r"Garden Centre|Centre|Lettings|Estates|Housing|Association|Solicitors|Accountants|Finance|Credit|Loans|Club|Gym))\b")
DOMAIN = re.compile(r"\b(?:www\.|@)?([a-z0-9-]{2,30})\.(?:co\.uk|com|org\.uk|gov\.uk|net|uk|org|energy|bank)\b", re.I)
MONEY = re.compile(r"£\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})|\d+\.\d{2})")
DUE_WORDS = re.compile(r"(?i)(due|pay(?:ment)?\s+(?:by|date|due)|by\s+direct\s+debit\s+on|will\s+be\s+(?:taken|collected)\s+on|before|renew\s+(?:by|before)|expires?|reply\s+by)")
TOTAL_WORDS = re.compile(r"(?i)(total\s+(?:due|to\s+pay|amount|payable)|amount\s+(?:due|to\s+pay|payable)|balance\s+(?:due|to\s+pay)|you\s+(?:owe|need\s+to\s+pay)|please\s+pay|total)")
NOT_SENDERS = {"national insurance", "home insurance", "car insurance", "life insurance", "travel insurance", "the bank", "your bank"}
NOISE_DOMAINS = {"www", "mail", "email", "gmail", "hotmail", "outlook", "yahoo", "icloud", "gov", "co", "service", "online", "my", "account", "help"}


def plain(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower().replace("&", " and ")).strip()


SPECIFIC = {"Council tax": 2, "Payslip": 1, "Tax": 1, "Bank statement": 1, "Pension": 1, "Vehicle": 1}


def flat(text):
    """The text with the page layout's runs of spaces made single ('Octopus       Energy' -> 'Octopus Energy')."""
    return re.sub(r"[ \t]{2,}", " ", text)


def guess_kind(text):
    low = flat(text[:6000]).lower()
    best, score = "Letter", 0
    for kind, words in KINDS:
        n = sum(1 for w in words if (re.search(w[3:], low) if w.startswith("re:") else w in low))
        n = n + SPECIFIC.get(kind, 0) if n else 0                 # "council tax" says more than "direct debit"
        enough = n >= 2 or (n >= 1 and kind in ("Tax", "Council tax", "Vehicle", "Payslip"))
        if enough and n > score:
            best, score = kind, n
    return best


def guess_sender(text, learned):
    """Who it's from: someone you've filed before (by the words that marked them), a well-known organisation,
    a web address, or a company name near the top."""
    head = flat(text[:2500])
    # 1. people you've corrected before: their names, web addresses and account words
    best, score = None, 0
    for name, marks in learned.items():
        n = sum(3 if plain(m) == plain(name) else 2 for m in marks if m and plain(m) in plain(head))
        if plain(name) and re.search(rf"\b{re.escape(plain(name))}\b", plain(head)):
            n += 4
        if n > score:
            best, score = name, n
    if best and score >= 3:
        return best
    # 2. a well-known organisation by name
    hits = []
    for k in KNOWN:
        m = re.search(rf"(?<![A-Za-z0-9]){re.escape(k)}(?![A-Za-z0-9])", head, re.I if len(k) > 4 else 0)
        if m:
            hits.append((m.start(), k))
    if hits:
        return min(hits)[1]
    # 3. a company or council named near the top
    m = COMPANY.search(head[:600])
    if m and plain(m.group(1)) not in NOT_SENDERS:
        return re.sub(r"\s+", " ", m.group(1)).strip(" -.")
    # 4. a web or email address
    for m in DOMAIN.finditer(head):
        name = m.group(1).lower()
        if name not in NOISE_DOMAINS and not name.isdigit():
            known = next((k for k in KNOWN if plain(k).replace(" ", "") == name.replace("-", "")), None)
            return known or name.replace("-", " ").title()
    # 5. a company name further down
    for m in COMPANY.finditer(head):
        if plain(m.group(1)) not in NOT_SENDERS:
            return re.sub(r"\s+", " ", m.group(1)).strip(" -.")
    # 6. the letterhead: a short name on the very first line (not a date, an address or "Dear …")
    first = next((ln.strip() for ln in head.splitlines() if ln.strip()), "")
    if 3 <= len(first) <= 40 and not re.search(r"\d|@|dear\b|^(mr|mrs|ms|miss|dr)\b", first, re.I) and 1 <= len(first.split()) <= 5 \
            and all(w[:1].isupper() or w.lower() in ("and", "&", "of", "the") for w in first.split()):
        return first
    return ""


def guess_amount(text, kind=""):
    text = flat(text)
    if kind == "Payslip":                                         # what you took home
        m = re.search(r"(?i)net\s+pay\D{0,30}£\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2}))", text)
        return f"£{float(m.group(1).replace(',', '')):,.2f}" if m else ""
    best = None
    for m in MONEY.finditer(text[:8000]):
        val = float(m.group(1).replace(",", ""))
        before = text[max(0, m.start() - 80):m.start()]
        weight = 2 if TOTAL_WORDS.search(before) else 1
        if best is None or (weight, val) > (best[0], best[1]):
            best = (weight, val)
    return f"£{best[1]:,.2f}" if best else ""


def guess_dates(text):
    """(the letter's date, the date it's due) from its text."""
    text = flat(text)
    found = [(p, d) for p, d in dates_in(text[:8000]) if plausible(d) or d > dt.date.today()]
    letter = next((d for p, d in found if plausible(d) and p < 3000), None) or next((d for p, d in found if plausible(d)), None)
    due = None
    for p, d in found:
        if DUE_WORDS.search(text[max(0, p - 60):p]) and (letter is None or d >= letter):
            due = d
            break
    return letter, due


NAMES = {"Vehicle": "Vehicle letter", "Medical": "Medical letter", "Tax": "Tax letter", "Pension": "Pension letter"}


def title_for(kind, sender, date):
    when = date.strftime("%B %Y") if date else ""
    kind = NAMES.get(kind, kind)
    if kind == "Letter":
        return f"Letter{' from ' + sender if sender else ''}{', ' + when if when else ''}"
    return f"{kind}{', ' + when if when else ''}"


def details(text, learned):
    kind = guess_kind(text)
    sender = guess_sender(text, learned)
    letter, due = guess_dates(text)
    amount = guess_amount(text, kind) if kind in ("Bill", "Council tax", "Receipt", "Tax", "Insurance", "Payslip") else ""
    if kind not in ("Bill", "Council tax", "Tax", "Insurance", "Vehicle"):
        due = None
    return {"kind": kind, "sender": sender, "date": letter.isoformat() if letter else "",
            "due": due.isoformat() if due else "", "amount": amount, "title": title_for(kind, sender, letter)}


def marks_of(text, sender):
    """What marks a letter as being from this sender, remembered when you say who it's from:
    web addresses, and the sender's name as it appears."""
    head = text[:2500]
    marks = {sender}
    for m in DOMAIN.finditer(head):
        if m.group(1).lower() not in NOISE_DOMAINS:
            marks.add(m.group(0).lstrip("@").lower())
    return sorted(x for x in marks if x)[:12]
