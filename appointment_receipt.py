import os
from datetime import datetime
from html import escape

from PyQt6 import QtWidgets
from PyQt6.QtCore import QMarginsF, QUrl
from PyQt6.QtGui import QPageLayout, QTextDocument
from PyQt6.QtPrintSupport import QPrintDialog, QPrintPreviewDialog, QPrinter
from PyQt6.QtWidgets import QDialog, QFileDialog, QMessageBox

from bill import CLINIC_NAME, CLINIC_TAGLINE, CURRENCY, GREEN, DARK, LIGHT, GREY

def fetch_receipt(connection, ticket, patient_cnic):
    """Reads one appointment of this patient. Returns a dict, or None if it is not found."""
    cursor = connection.cursor()
    cursor.execute("""SELECT a.ticket_number, a.status, a.created_at,
                             pu.cnic, pu.full_name, pu.gender, pu.date_of_birth, pu.phone,
                             du.full_name, sp.name, s.slot_date, s.start_time, doc.consultation_fee
                      FROM APPOINTMENT a
                      JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                      JOIN DOCTOR_SCHEDULE d ON d.schedule_id = s.schedule_id
                      JOIN USERS pu ON pu.cnic = a.patient_id
                      JOIN USERS du ON du.cnic = d.doctor_id
                      JOIN DOCTOR doc ON doc.doctor_id = d.doctor_id
                      JOIN SPECIALIZATION sp ON sp.specialization_id = doc.specialization_id
                      WHERE a.ticket_number = ? AND a.patient_id = ?""", (ticket, patient_cnic))
    row = cursor.fetchone()
    if row is None:
        return None
    return {
        "ticket": row[0],
        "status": str(row[1]),
        "booked_on": row[2],
        "patient_cnic": row[3],
        "patient_name": row[4],
        "gender": row[5],
        "dob": row[6],
        "phone": row[7],
        "doctor": row[8],
        "specialization": row[9],
        "visit_date": row[10],
        "visit_time": row[11],
        "fee": float(row[12]),
    }

def format_date(value, pattern="%d %b %Y"):
    try:
        return value.strftime(pattern)
    except AttributeError:
        return str(value) if value is not None else "-"


def get_age(dob):
    try:
        today = datetime.now().date()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    except AttributeError:
        return None

STATUS_LOOK = {
    "scheduled": ("CONFIRMED", "#2E7D32"),
    "completed": ("COMPLETED", "#2E7D32"),
    "cancelled": ("CANCELLED", "#B3261E"),
    "no_show": ("MISSED", "#B26A00"),
}


def build_receipt_html(r, logo_path=None):
    """Builds the receipt as HTML. Only uses tags/attributes Qt's rich-text engine understands."""
    status_text, status_color = STATUS_LOOK.get(r["status"].lower(), (r["status"].upper(), GREY))
    fee = f"{CURRENCY} {r['fee']:,.2f}"
    e = lambda v: escape(str(v)) if v not in (None, "") else "-"

    age = get_age(r["dob"])
    age_text = f"{age} yrs" if age is not None else "-"

    logo_html = ""
    if logo_path and os.path.exists(logo_path):
        logo_html = f'<img src="{QUrl.fromLocalFile(os.path.abspath(logo_path)).toString()}" width="46" height="50">'

    # note at the bottom depends on the status
    if r["status"].lower() == "cancelled":
        note = "This appointment has been cancelled. This receipt is no longer valid for a visit."
    else:
        note = ("Please arrive 10 minutes early.<br>"
                "To cancel, use My Appointments in the patient portal.<br>"
                "<b>This receipt is valid only while the appointment is CONFIRMED in the clinic system. "
                "The reception verifies the ticket number before every visit.</b>")

    return f"""
<html><body style="font-family:'Segoe UI', Arial, sans-serif; font-size:10pt; color:#1F2D27;">

<table width="100%" cellpadding="0" cellspacing="0">
  <tr>
    <td width="60">{logo_html}</td>
    <td><span style="font-size:20pt; color:{GREEN};"><b>{CLINIC_NAME}</b></span><br>
        <span style="color:{GREY};">{CLINIC_TAGLINE}</span></td>
    <td align="right"><span style="font-size:18pt; color:{DARK};"><b>APPOINTMENT RECEIPT</b></span><br>
        <span style="color:{GREY};">Ticket No: <b>{e(r['ticket'])}</b><br>
        Booked on: {format_date(r['booked_on'], '%d %b %Y, %I:%M %p')}</span></td>
  </tr>
</table>
<hr style="color:{GREEN};">

<table width="100%" cellpadding="4" cellspacing="0">
  <tr>
    <td width="50%" valign="top">
      <p style="margin:0px; color:{GREY};"><b>BOOKED FOR</b></p>
      <p style="margin:2px 0px 0px 0px; font-size:12pt;"><b>{e(r['patient_name'])}</b></p>
      <p style="margin:0px;">CNIC: {e(r['patient_cnic'])}<br>
         Gender: {e(r['gender'])} &nbsp;|&nbsp; Age: {age_text}<br>
         Phone: {e(r['phone'])}</p>
    </td>
    <td width="50%" valign="top">
      <p style="margin:0px; color:{GREY};"><b>APPOINTMENT DETAILS</b></p>
      <p style="margin:2px 0px 0px 0px;">Doctor: <b>{e(r['doctor'])}</b><br>
         Specialization: {e(r['specialization'])}<br>
         Date: {format_date(r['visit_date'])} at {format_date(r['visit_time'], '%I:%M %p')}</p>
    </td>
  </tr>
</table>

<p style="margin-top:18px; margin-bottom:4px; color:{DARK};"><b>Booking Summary</b></p>
<table width="100%" cellpadding="7" cellspacing="0" border="1" style="border-color:#C9DDD2;">
  <tr bgcolor="{GREEN}">
    <td><font color="white"><b>Description</b></font></td>
    <td align="right" width="35%"><font color="white"><b>Details</b></font></td>
  </tr>
  <tr>
    <td>Doctor</td>
    <td align="right">{e(r['doctor'])} ({e(r['specialization'])})</td>
  </tr>
  <tr bgcolor="{LIGHT}">
    <td>Appointment date and time</td>
    <td align="right">{format_date(r['visit_date'])}, {format_date(r['visit_time'], '%I:%M %p')}</td>
  </tr>
  <tr>
    <td>Consultation fee (payable at the reception after the visit)</td>
    <td align="right">{fee}</td>
  </tr>
</table>

<p align="right" style="margin-top:14px;">
  Appointment status: <span style="font-size:14pt; color:{status_color};"><b>{status_text}</b></span>
</p>

<hr style="color:#C9DDD2;">
<p style="color:{GREY}; font-size:8.5pt;">
  Printed on {datetime.now().strftime('%d %b %Y, %I:%M %p')}<br>
  {note}<br>
  This is a computer-generated receipt. Thank you for choosing {CLINIC_NAME}.
</p>
</body></html>
"""

class ReceiptWindow(QtWidgets.QMainWindow):
    """Shows the receipt on screen. Buttons: Back, Print Preview, Save as PDF, Print Receipt."""

    def __init__(self, connection, ticket, patient_cnic):
        super(ReceiptWindow, self).__init__()
        self.setWindowTitle("Appointment Receipt")

        data = fetch_receipt(connection, ticket, patient_cnic)
        if data is None:
            QMessageBox.warning(self, "Receipt", "This appointment could not be found.")
        self.receipt_data = data
        logo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
        self.html = build_receipt_html(data, logo) if data else "<p>Appointment not found.</p>"

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        bar = QtWidgets.QHBoxLayout()
        self.backbtn = QtWidgets.QPushButton("Back")
        self.previewbtn = QtWidgets.QPushButton("Print Preview")
        self.pdfbtn = QtWidgets.QPushButton("Save as PDF")
        self.printbtn = QtWidgets.QPushButton("Print Receipt")
        for button in (self.backbtn, self.previewbtn, self.pdfbtn, self.printbtn):
            button.setMinimumHeight(42)
            button.setMinimumWidth(130)
        self.printbtn.setStyleSheet(
            "QPushButton { background-color: #4E8F76; color: white; border: 1px solid #3F7A63; font-weight: bold; }"
            "QPushButton:hover { background-color: #3F7A63; }"
            "QPushButton:pressed { background-color: #336651; }")
        title = QtWidgets.QLabel("Appointment Receipt")
        title.setStyleSheet("font-size: 20pt; font-weight: 600;")
        bar.addWidget(self.backbtn)
        bar.addSpacing(12)
        bar.addWidget(title)
        bar.addStretch()
        bar.addWidget(self.previewbtn)
        bar.addWidget(self.pdfbtn)
        bar.addWidget(self.printbtn)
        root.addLayout(bar)

        self.viewer = QtWidgets.QTextBrowser()
        self.viewer.setHtml(self.html)
        self.viewer.setStyleSheet("QTextBrowser { background-color: white; border: 1px solid #C9DDD2; padding: 12px; }")
        root.addWidget(self.viewer, 1)

        can_print = data is not None
        for button in (self.previewbtn, self.pdfbtn, self.printbtn):
            button.setEnabled(can_print)

        self.backbtn.clicked.connect(self.close)
        self.printbtn.clicked.connect(self.print_receipt)
        self.previewbtn.clicked.connect(self.preview_receipt)
        self.pdfbtn.clicked.connect(self.save_pdf)

    def new_printer(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
        return printer

    def paint_receipt(self, printer):
        document = QTextDocument()
        document.setHtml(self.html)
        document.print(printer)

    def print_receipt(self):
        printer = self.new_printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.paint_receipt(printer)

    def preview_receipt(self):
        printer = self.new_printer()
        preview = QPrintPreviewDialog(printer, self)
        preview.paintRequested.connect(self.paint_receipt)
        preview.exec()

    def save_pdf(self):
        default_name = f"Appointment_{self.receipt_data['ticket']}_{self.receipt_data['patient_name'].replace(' ', '_')}.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Save receipt as PDF", default_name, "PDF files (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        printer = self.new_printer()
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(path)
        self.paint_receipt(printer)
        QMessageBox.information(self, "Saved", f"The receipt was saved to:\n{path}")
