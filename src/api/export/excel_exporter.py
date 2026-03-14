"""Excel report exporter using xlsxwriter."""
import io
import logging

import xlsxwriter

log = logging.getLogger(__name__)


def generate_excel_report(report_data):
    """
    Generates an Excel report for an analysis.

    Args:
        report_data: dict returned by get_analysis_report_data()

    Returns:
        BytesIO object containing the Excel workbook
    """
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {"in_memory": True})

    # Define formats
    header_format = workbook.add_format({
        "bold": True,
        "bg_color": "#4472C4",
        "font_color": "white",
        "border": 1,
    })
    label_format = workbook.add_format({"bold": True})
    wrap_format = workbook.add_format({"text_wrap": True, "valign": "top"})

    analysis = report_data["analysis"]
    variants = report_data["variants"]
    samples = report_data["samples"]

    # -------------------------------------------------------------------------
    # Sheet 1: Summary
    # -------------------------------------------------------------------------
    summary_sheet = workbook.add_worksheet("Summary")
    summary_sheet.set_column("A:A", 20)
    summary_sheet.set_column("B:B", 50)

    summary_rows = [
        ("Analysis Name", analysis.get("name", "")),
        ("Genepanel", "{} {}".format(
            analysis.get("genepanel_name", ""),
            analysis.get("genepanel_version", ""),
        )),
        ("Date", analysis.get("date_deposited", "")),
        ("Samples", ", ".join(samples)),
    ]

    for row_idx, (label, value) in enumerate(summary_rows):
        summary_sheet.write(row_idx, 0, label, label_format)
        summary_sheet.write(row_idx, 1, value)

    # -------------------------------------------------------------------------
    # Sheet 2: Variants
    # -------------------------------------------------------------------------
    variants_sheet = workbook.add_worksheet("Variants")

    variant_headers = [
        "Chromosome",
        "Position",
        "Gene",
        "Transcript",
        "HGVSc",
        "HGVSp",
        "Classification",
        "Frequency",
    ]

    # Set column widths
    col_widths = [14, 12, 14, 20, 30, 30, 16, 14]
    for col_idx, width in enumerate(col_widths):
        variants_sheet.set_column(col_idx, col_idx, width)

    # Write headers
    for col_idx, header in enumerate(variant_headers):
        variants_sheet.write(0, col_idx, header, header_format)

    # Write variant data
    for row_idx, variant in enumerate(variants, start=1):
        variants_sheet.write(row_idx, 0, variant.get("chromosome", ""))
        variants_sheet.write(row_idx, 1, variant.get("position", ""))
        variants_sheet.write(row_idx, 2, variant.get("gene", ""))
        variants_sheet.write(row_idx, 3, variant.get("transcript", ""))
        variants_sheet.write(row_idx, 4, variant.get("hgvsc", ""))
        variants_sheet.write(row_idx, 5, variant.get("hgvsp", ""))
        variants_sheet.write(row_idx, 6, variant.get("classification", ""))
        variants_sheet.write(row_idx, 7, variant.get("frequency", ""))

    # -------------------------------------------------------------------------
    # Sheet 3: Assessments
    # -------------------------------------------------------------------------
    assessments_sheet = workbook.add_worksheet("Assessments")

    assessment_headers = [
        "Gene",
        "HGVSc",
        "Classification",
        "Assessment",
    ]

    assessment_col_widths = [14, 30, 16, 80]
    for col_idx, width in enumerate(assessment_col_widths):
        assessments_sheet.set_column(col_idx, col_idx, width)

    for col_idx, header in enumerate(assessment_headers):
        assessments_sheet.write(0, col_idx, header, header_format)

    for row_idx, variant in enumerate(variants, start=1):
        assessments_sheet.write(row_idx, 0, variant.get("gene", ""))
        assessments_sheet.write(row_idx, 1, variant.get("hgvsc", ""))
        assessments_sheet.write(row_idx, 2, variant.get("classification", ""))
        assessments_sheet.write(row_idx, 3, variant.get("assessment_text", ""), wrap_format)

    workbook.close()
    output.seek(0)
    return output
