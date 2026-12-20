import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_dataset import generate, generate_image_labels
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

rows, logs, categories, csv_path = generate()
img_path = generate_image_labels()

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
pdf_path = os.path.join(OUT_DIR, "manufacturing_logs.pdf")

doc = SimpleDocTemplate(pdf_path, pagesize=letter,
                         topMargin=0.75 * inch, bottomMargin=0.75 * inch)
styles = getSampleStyleSheet()
title_style = styles["Title"]
heading_style = ParagraphStyle("BatchHeading", parent=styles["Heading2"], spaceBefore=14, spaceAfter=4)
meta_style = ParagraphStyle("Meta", parent=styles["Normal"], textColor="#555555", spaceAfter=6, fontSize=9)
body_style = ParagraphStyle("Body", parent=styles["Normal"], spaceAfter=4, leading=14)

story = []
story.append(Paragraph("Manufacturing Log Report", title_style))
story.append(Paragraph(
    "Facility: Ghaziabad Formulation Unit &nbsp;|&nbsp; Reporting Period: Batches B001-B050 "
    "&nbsp;|&nbsp; Document Type: Production &amp; Deviation Log", meta_style))
story.append(Spacer(1, 16))

for row in rows:
    bno = row["Batch No"]
    result = row["Result"]
    category = categories[bno]
    log_text = logs[bno]
    story.append(Paragraph(f"Batch {bno} &mdash; {result}", heading_style))
    story.append(Paragraph(f"Incident Category: {category}", meta_style))
    story.append(Paragraph(log_text, body_style))

doc.build(story)
print(f"Wrote PDF -> {pdf_path}")
print(f"CSV at -> {csv_path}")
print(f"Image labels at -> {img_path}")
