"""CSV / Excel se copy kiya hua text padhna. Header ke naam flexible hain, delimiter apne aap pehchana jaata hai."""
import csv
import io
import re

MAX_ROWS = 2000

ALIASES = {
    "name": {"name", "naam", "product", "productname", "item", "itemname", "productnaam"},
    "brand": {"brand", "company", "make"},
    "category": {"category", "categorie", "type", "vibhag"},
    "size": {"size", "spec", "specification"},
    "unit": {"unit", "uom"},
    "price": {"price", "mrp", "rate", "sellingprice", "keemat", "dam"},
    "stock": {"stock", "qty", "quantity", "stockqty", "maal"},
    "low_stock_limit": {"lowstock", "lowstocklimit", "limit", "minstock", "reorderlevel"},
    "description": {"description", "details", "note", "notes"},
}
UNITS = {"piece": "piece", "pieces": "piece", "pcs": "piece", "pc": "piece", "nos": "piece", "no": "piece",
         "meter": "meter", "metre": "meter", "mtr": "meter", "m": "meter", "kg": "kg", "kgs": "kg", "kilo": "kg",
         "box": "box", "coil": "coil", "roll": "coil"}

TEMPLATE = (
    "name,brand,category,size,unit,price,stock,low_stock_limit,description\n"
    "CPVC Elbow,Astral,Pipes,3/4 inch,piece,45,100,20,\n"
    "Wire 1.5 sqmm 90m,Havells,Electrical,90 m,coil,1850,10,3,FR copper wire\n"
    "Wash Basin Tap,Jaquar,Sanitary,,piece,650,15,5,\n"
)


class BadFile(ValueError):
    """Poori file ki dikkat (header galat, khali, bahut badi). Ek row ki galti alag se errors mein aati hai."""


def _num(v: str) -> float:
    t = re.sub(r"[₹,\s]|rs\.?|inr", "", v.strip(), flags=re.I)
    try:
        return float(t)
    except ValueError:
        raise ValueError(f"'{v}' number nahi hai")


def _whole(v: str, label: str) -> int:
    n = _num(v)
    if n != int(n) or n < 0:
        raise ValueError(f"{label} 0 ya usse bada poora number hona chahiye")
    return int(n)


def parse_csv(text: str) -> tuple[list[dict], list[dict]]:
    """(rows, errors). rows mein category abhi naam ke roop mein hai, database se milan baad mein hota hai."""
    text = (text or "").lstrip("\ufeff")
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    if not first:
        raise BadFile("File khali hai")
    delim = max((",", ";", "\t"), key=first.count)          # Excel se copy karo to tab, CSV mein comma
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    header = next((r for r in reader if any(c.strip() for c in r)), None)
    if header is None:
        raise BadFile("File khali hai")
    cols: dict[str, int] = {}
    for i, h in enumerate(header):
        key = re.sub(r"[^a-z0-9]", "", h.lower())
        for field, names in ALIASES.items():
            if key in names and field not in cols:
                cols[field] = i
    missing = [f for f in ("name", "category", "price") if f not in cols]
    if missing:
        raise BadFile("Pehli line (header) mein ye columns chahiye: name, category, price. Nahi mile: " + ", ".join(missing))

    rows: list[dict] = []
    errors: list[dict] = []
    for r in reader:
        if not any(c.strip() for c in r):
            continue
        if len(rows) + len(errors) >= MAX_ROWS:
            raise BadFile(f"Ek baar mein {MAX_ROWS} se zyada products nahi. File do hisson mein baant lo.")
        line = reader.line_num

        def cell(f: str, r=r) -> str:
            i = cols.get(f)
            return r[i].strip() if i is not None and i < len(r) else ""

        try:
            name = cell("name")
            if not name:
                raise ValueError("naam khali hai")
            if len(name) > 200:
                raise ValueError("naam bahut lamba hai")
            if not cell("category"):
                raise ValueError("category khali hai")
            price = _num(cell("price")) if cell("price") else 0.0
            if not 0 < price <= 1_000_000:
                raise ValueError("price 0 se zyada (aur 10 lakh se kam) hona chahiye")
            unit = None
            if cell("unit"):
                unit = UNITS.get(cell("unit").lower().strip("."))
                if not unit:
                    raise ValueError(f"unit '{cell('unit')}' galat hai (piece, meter, kg, box ya coil)")
            rows.append({
                "line": line, "name": name, "brand": cell("brand")[:100], "category": cell("category"),
                "size": cell("size")[:60], "unit": unit, "price": round(price, 2),
                "stock": _whole(cell("stock"), "stock") if cell("stock") else None,
                "low_stock_limit": _whole(cell("low_stock_limit"), "low stock limit") if cell("low_stock_limit") else None,
                "description": cell("description"),
            })
        except ValueError as e:
            errors.append({"row": line, "message": str(e)})
    if not rows and not errors:
        raise BadFile("Header ke neeche koi product nahi mila")
    return rows, errors