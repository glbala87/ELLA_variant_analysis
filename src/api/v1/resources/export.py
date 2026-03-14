import logging

from api.util.util import authenticate, logger
from api.v1.resource import LogRequestResource
from flask import request, send_file
from sqlalchemy.orm import Session

from api.export.report_data import get_analysis_report_data
from api.export.excel_exporter import generate_excel_report

log = logging.getLogger(__name__)


class ExportAnalysisResource(LogRequestResource):
    @authenticate()
    @logger(exclude=True)
    def get(self, session: Session, analysis_id: int, **kwargs):
        """
        Exports an analysis report.

        Supports ?format=xlsx query parameter.

        ---
        summary: Export analysis report
        tags:
            - Export
        """
        export_format = request.args.get("format", "xlsx")
        if export_format != "xlsx":
            return {"message": "Unsupported format: {}. Use 'xlsx'.".format(export_format)}, 400

        report_data = get_analysis_report_data(session, analysis_id)
        if report_data is None:
            return {"message": "Analysis not found"}, 404

        excel_output = generate_excel_report(report_data)

        analysis_name = report_data["analysis"].get("name", "analysis_{}".format(analysis_id))
        # Sanitize filename
        safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in analysis_name)
        filename = "{}.xlsx".format(safe_name)

        return send_file(
            excel_output,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            attachment_filename=filename,
        )
