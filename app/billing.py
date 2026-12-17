"""Bill ka print-ready HTML. Format owner chunta hai: A4, A5, Letter, Thermal 80mm, Micro 58mm."""
import html
from datetime import timedelta, timezone

from .config import settings

FORMATS = {
    "a4": {"label": "A4 (210 x 297 mm)", "page": "A4", "margin": "12mm", "font": 13, "thermal": False, "width": "max-width:190mm;"},
    "a5": {"label": "A5 (148 x 210 mm)", "page": "A5", "margin": "8mm", "font": 11, "thermal": False, "width": "max-width:132mm;"},
    "letter": {"label": "Letter (8.5 x 11 in)", "page": "Letter", "margin": "12mm", "font": 13, "thermal": False, "width": "max-width:7.5in;"},
    "thermal80": {"label": "Thermal 80 mm (receipt roll)", "page": "80mm auto", "margin": "2mm", "font": 11, "thermal": True, "width": "width:74mm;"},
    "thermal58": {"label": "Micro / Thermal 58 mm", "page": "58mm auto", "margin": "1.5mm", "font": 10, "thermal": True, "width": "width:52mm;"},
}

CSS = """
@page { size: __PAGE__; margin: __MARGIN__; }
* { box-sizing: border-box; }
body { font-family: Arial, Helvetica, sans-serif; font-size: __FONT__px; color: #000; margin: 0 auto; __WIDTH__ }
h1 { font-size: __H1__px; margin: 0 0 2px; text-align: center; }
.c { text-align: center; } .r { text-align: right; } .b { font-weight: bold; }
.muted { color: #333; }
hr { border: 0; border-top: 1px dashed #000; margin: 6px 0; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 4px 3px; text-align: left; vertical-align: top; }
th { border-top: 1px solid #000; border-bottom: 1px solid #000; }
td.n, th.n { text-align: right; white-space: nowrap; }
.tot td { padding: 2px 3px; }
.grand td { border-top: 1px solid #000; border-bottom: 1px solid #000; font-weight: bold; font-size: 1.1em; }
.row { display: flex; justify-content: space-between; gap: 6px; }
.bar { background: #eee; padding: 8px; text-align: center; margin-bottom: 10px; }
.bar button { font-size: 15px; padding: 8px 18px; }
@media print { .bar { display: none; } }
"""


def _indian(whole: str) -> str:
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def inr(x: float) -> str:
    whole, frac = f"{abs(x):.2f}".split(".")
    return f"{'-' if x < 0 else ''}₹{_indian(whole)}.{frac}"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n: int) -> str:
    return _ONES[n] if n < 20 else _TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else "")


def _three(n: int) -> str:
    h, r = divmod(n, 100)
    s = f"{_ONES[h]} Hundred" if h else ""
    if r:
        s += (" " if s else "") + _two(r)
    return s


def _words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    for div, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand")):
        q, n = divmod(n, div)
        if q:
            parts.append(f"{_three(q)} {name}")
    if n:
        parts.append(_three(n))
    return " ".join(parts)


def rupees_in_words(amount: float) -> str:
    rupees, paise = divmod(round(amount * 100), 100)
    s = "Rupees " + _words(rupees)
    if paise:
        s += " and " + _words(paise) + " Paise"
    return s + " Only"


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def _when(t) -> str:
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return t.astimezone(timezone(timedelta(minutes=settings.utc_offset_minutes))).strftime("%d-%m-%Y %I:%M %p")


def render_bill_html(b: dict, fmt: str, auto: bool = True) -> str:
    f = FORMATS[fmt]
    shop, tax, thermal = b["shop"], b["tax"], f["thermal"]
    css = (CSS.replace("__PAGE__", f["page"]).replace("__MARGIN__", f["margin"]).replace("__FONT__", str(f["font"]))
           .replace("__H1__", str(f["font"] + 5)).replace("__WIDTH__", f["width"]))

    head = [f"<h1>{_e(shop.get('name'))}</h1>"]
    if shop.get("address"):
        head.append(f'<div class="c muted">{_e(shop["address"])}</div>')
    if shop.get("phone"):
        head.append(f'<div class="c muted">Ph: {_e(shop["phone"])}</div>')
    if shop.get("gstin"):
        head.append(f'<div class="c b">GSTIN: {_e(shop["gstin"])}</div>')
    title = "TAX INVOICE" if tax else "BILL / CASH MEMO"

    cust = []
    if b["customer_name"]:
        cust.append(f'<div><b>Customer:</b> {_e(b["customer_name"])}</div>')
    if b["customer_phone"]:
        cust.append(f'<div><b>Phone:</b> {_e(b["customer_phone"])}</div>')
    if b["customer_gstin"]:
        cust.append(f'<div><b>GSTIN:</b> {_e(b["customer_gstin"])}</div>')
    if b["customer_address"]:
        cust.append(f'<div><b>Address:</b> {_e(b["customer_address"])}</div>')

    disc = b.get("discount_total", 0) or 0
    if thermal:
        blocks = []
        for n, it in enumerate(b["items"], 1):
            extra = ""
            if (it.get("discount_percent") or 0) > 0:
                extra = f' (MRP {inr(it["mrp"])}, -{it["discount_percent"]:g}%)'
            blocks.append(f'<div style="margin:3px 0"><div>{n}. {_e(it["name"])}</div>'
                          f'<div class="row muted"><span>{it["qty"]} x {inr(it["rate"])}{_e(extra)}</span>'
                          f'<span class="b">{inr(it["amount"])}</span></div></div>')
        items = "".join(blocks)
    else:
        show_d = disc > 0
        head_cols = ('<th>#</th><th>Item</th><th class="n">Qty</th>' + ('<th class="n">MRP</th><th class="n">Disc</th>' if show_d else "")
                     + '<th class="n">Rate</th><th class="n">Amount</th>')
        rows = []
        for n, it in enumerate(b["items"], 1):
            d = it.get("discount_percent") or 0
            cells = f'<td>{n}</td><td>{_e(it["name"])}</td><td class="n">{it["qty"]}</td>'
            if show_d:
                cells += f'<td class="n">{inr(it["mrp"])}</td><td class="n">{d:g}%</td>'
            cells += f'<td class="n">{inr(it["rate"])}</td><td class="n">{inr(it["amount"])}</td>'
            rows.append(f"<tr>{cells}</tr>")
        items = f'<table><tr>{head_cols}</tr>{"".join(rows)}</table>'

    tot = []
    if disc > 0:
        tot += [("MRP total", inr(b["total"] + disc)), ("Discount", "-" + inr(disc))]
    if tax:
        half = tax["gst_percent"] / 2
        tot += [("Taxable value", inr(tax["taxable"])), (f"CGST @ {half:g}%", inr(tax["cgst"])),
                (f"SGST @ {half:g}%", inr(tax["sgst"]))]
    totals = ('<table class="tot">' + "".join(f'<tr><td>{_e(k)}</td><td class="n">{v}</td></tr>' for k, v in tot)
              + f'<tr class="grand"><td>Total</td><td class="n">{inr(b["total"])}</td></tr></table>')

    parts = [
        '<div class="bar"><button onclick="window.print()">Print karo</button></div>',
        *head, "<hr>", f'<div class="c b">{title}</div>',
        f'<div class="row"><span><b>Bill No:</b> {_e(b["bill_no"])}</span><span>{_e(_when(b["created_at"]))}</span></div>',
        "<hr>", *cust, "<hr>" if cust else "", items, "<hr>" if thermal else "", totals,
        f'<div style="margin-top:6px"><b>{_e(rupees_in_words(b["total"]))}</b></div>',
    ]
    if disc > 0:
        parts.append(f'<div class="muted" style="margin-top:4px">Aapki bachat: {inr(disc)}</div>')
    if tax:
        parts.append('<div class="muted" style="margin-top:4px">Prices GST samet (inclusive) hain.</div>')
    if b["note"]:
        parts.append(f'<div style="margin-top:4px">Note: {_e(b["note"])}</div>')
    if shop.get("footer"):
        parts += ["<hr>", f'<div class="c muted">{_e(shop["footer"])}</div>']
    script = ("<script>window.addEventListener('load',function(){setTimeout(function(){window.print()},400)})</script>"
              if auto else "")
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Bill {_e(b["bill_no"])}</title><style>{css}</style></head><body>{"".join(parts)}{script}</body></html>')