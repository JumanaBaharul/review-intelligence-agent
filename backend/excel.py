from datetime import datetime
from io import BytesIO
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from backend.domain import Business, Review

INPUT = [
    "Review ID",
    "GBP Location ID",
    "Business Name",
    "Brand Name",
    "Business Category",
    "Review Text",
    "Star Rating",
    "Reviewer Name",
    "Review Date",
]
SUMMARY = [
    "Review ID",
    "Business Name",
    "Business Category",
    "Overall Sentiment",
    "Overall Sentiment Score",
    "Customer Experience",
    "Key Topics",
    "Positive Aspects",
    "Negative Aspects",
    "Customer Intent",
    "Complaint Category",
    "AI Analysis",
    "Processing Date",
]
DETAIL = [
    "Review ID",
    "Attribute",
    "Sentiment",
    "Customer Feedback",
    "Attribute ID",
    "Parent Attribute",
    "Attribute Category",
    "Sentiment Confidence",
    "Evidence / Review Text",
    "Attribute Importance",
    "Recommended Improvement Area",
]


def parse(data: bytes, b: Business):
    with ZipFile(BytesIO(data)) as z:
        if len(z.infolist()) > 128 or sum(x.file_size for x in z.infolist()) > 8000000:
            raise ValueError()
        for name in z.namelist():
            if any(
                x in name.lower() for x in ("vba", "externallink", "embedding", ".bin")
            ) or (name.endswith(".rels") and b"External" in z.read(name)):
                raise ValueError()
    w = load_workbook(BytesIO(data), read_only=True, keep_links=False)
    sheet = w.worksheets[0]
    sheet.reset_dimensions()
    it = sheet.iter_rows()
    headers = [c.value for c in next(it)]
    if len(set(headers)) != len(headers) or not {"Review ID", "Review Text"} <= set(
        headers
    ) <= set(INPUT):
        raise ValueError()
    out = []
    seen = set()
    for n, cells in enumerate(it, 2):
        if n > 101:
            raise ValueError()
        row = dict(zip(headers, [c.value for c in cells]))
        if not any(x is not None for x in row.values()):
            continue
        try:
            if len(cells) > len(headers) or any(
                c.data_type in ("f", "e") for c in cells
            ):
                raise ValueError()
            for h, v in zip(
                INPUT[1:5],
                [b.gbp_location_id, b.business_name, b.brand_name, b.business_category],
            ):
                if row.get(h) is not None and str(row[h]) != v:
                    raise ValueError()
            d = row.get("Review Date")
            if isinstance(d, datetime):
                d = (
                    d.date().isoformat()
                    if not d.time()
                    else d.isoformat(timespec="milliseconds") + "Z"
                )
            rid = row["Review ID"]
            if type(rid) is int:
                rid = str(rid)
            r = Review(
                business=b,
                review_id=rid,
                review_text=row["Review Text"],
                star_rating=row.get("Star Rating"),
                reviewer_name=row.get("Reviewer Name"),
                review_date=d,
                source="excel",
            )
            if rid in seen:
                out.append((n, None, "DUPLICATE"))
            else:
                out.append((n, r, None))
            seen.add(rid)
        except (KeyError, ValueError):
            out.append((n, None, "INVALID_ROW"))
    if not out:
        raise ValueError()
    return headers, out


def append(sh, values, row):
    sh.append(values)
    for column in range(1, len(values) + 1):
        cell = sh.cell(row, column)
        if isinstance(cell.value, str):
            cell.data_type = "s"
        cell.alignment = Alignment(vertical="top", wrap_text=True)
        if row == 1:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1849A9")
            sh.column_dimensions[get_column_letter(cell.column)].width = 28


def workbook(items: list[dict]) -> bytes:
    w = Workbook()
    w.properties.title = "ReviewLens • Sandbox • Model estimates uncalibrated"
    a = w.active
    a.title = "Review Summary"
    b = w.create_sheet("Attribute-Level Sentiment")
    append(a, SUMMARY, 1)
    append(b, DETAIL, 1)
    detail_row = 1
    join = "\n".join
    for summary_row, x in enumerate(items, 2):
        rid = x["review_id"]
        biz = x["business"]
        append(
            a,
            [
                rid,
                biz["business_name"],
                biz["business_category"],
                x["overall_sentiment"],
                x["overall_confidence"],
                x["customer_experience"],
                join(x["key_topics"]),
                join(x["positive_aspects"]),
                join(x["negative_aspects"]),
                x["customer_intent"],
                next(iter(x["complaint_categories"]), None),
                join([x["ai_analysis"], *x["recommended_improvement_areas"]]),
                datetime.fromisoformat(x["processed_at"]).replace(tzinfo=None),
            ],
            summary_row,
        )
        a.cell(summary_row, 13).number_format = 'yyyy-mm-dd hh:mm:ss "UTC"'
        for y in x["attributes"]:
            detail_row += 1
            append(
                b,
                [
                    rid,
                    y["attribute"],
                    y["sentiment"],
                    y["customer_feedback"],
                    y["attribute_id"],
                    y["parent_attribute"],
                    y["attribute_category"],
                    y["sentiment_confidence"],
                    join(q["quote"] for q in y["evidence"]),
                    y["importance"],
                    y["recommended_improvement_area"],
                ],
                detail_row,
            )
    for sh in (a, b):
        sh.freeze_panes = "B2"
        sh.auto_filter.ref = sh.dimensions
    stream = BytesIO()
    w.save(stream)
    return stream.getvalue()
