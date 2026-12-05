# bill.py - patient bill / report screen used by the receptionist.
#
# What it does:
#   1. get_invoice_id()  -> finds the invoice that belongs to an appointment
#   2. fetch_bill()      -> reads everything the bill needs from the database
#   3. build_bill_html() -> turns that data into a clean, printable bill (HTML)
#   4. BillWindow        -> shows the bill on screen with Print / Print Preview / Save as PDF
#
# Printing is done with Qt's own print classes (QtPrintSupport) which ship with PyQt6,
# so no extra software or library has to be installed.

import os
from datetime import datetime
from html import escape

import pyodbc
from PyQt6 import QtWidgets
from PyQt6.QtCore import QMarginsF, QUrl
from PyQt6.QtGui import QPageLayout, QTextDocument
from PyQt6.QtPrintSupport import QPrintDialog, QPrintPreviewDialog, QPrinter
from PyQt6.QtWidgets import QDialog, QFileDialog, QMessageBox

CLINIC_NAME = "BookAMed"
CLINIC_TAGLINE = "Clinic Management System"
CURRENCY = "PKR"
GREEN = "#4E8F76"
DARK = "#2F4F43"
LIGHT = "#EAF3EE"
GREY = "#5B766B"


# ---------------------------------------------------------------- database part
def get_invoice_id(connection_string, appointment_id):
    """Returns the invoice_id of an appointment, or None if the doctor has not finished the consultation."""
    connection = pyodbc.connect(connection_string)
    cursor = connection.cursor()
    cursor.execute("""SELECT i.invoice_id
                      FROM INVOICE i
                      JOIN CONSULTATION c ON c.consultation_id = i.consultation_id
                      WHERE c.appointment_id = ?""", (appointment_id,))
    row = cursor.fetchone()
    connection.close()
    if row is None:
        return None
    return row[0]


def fetch_bill(connection_string, invoice_id):
    """Reads one invoice with the patient, doctor, visit and prescription details. Returns a dict."""
    connection = pyodbc.connect(connection_string)
    cursor = connection.cursor()

    cursor.execute("""SELECT i.invoice_id, i.total_amount, i.payment_status, cu.full_name,
                             a.ticket_number, a.appointment_id,
                             pu.cnic, pu.full_name, pu.gender, pu.date_of_birth, pu.phone,
                             du.full_name, sp.name,
                             s.slot_date, s.start_time,
                             c.consultation_id, c.diagnosis
                      FROM INVOICE i
                      JOIN CONSULTATION c ON c.consultation_id = i.consultation_id
                      JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                      JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                      JOIN DOCTOR_SCHEDULE d ON d.schedule_id = s.schedule_id
                      JOIN USERS pu ON pu.cnic = a.patient_id
                      JOIN USERS du ON du.cnic = d.doctor_id
                      JOIN DOCTOR doc ON doc.doctor_id = d.doctor_id
                      JOIN SPECIALIZATION sp ON sp.specialization_id = doc.specialization_id
                      LEFT JOIN USERS cu ON cu.cnic = i.cleared_by
                      WHERE i.invoice_id = ?""", (invoice_id,))
    row = cursor.fetchone()
    if row is None:
        connection.close()
        return None

    cursor.execute("""SELECT item_name, dosage, frequency, duration
                      FROM PRESCRIPTION_ITEM
                      WHERE consultation_id = ?""", (row[15],))
    medicines = [tuple(m) for m in cursor.fetchall()]
    connection.close()

    return {
        "invoice_id": row[0],
        "amount": float(row[1]),
        "status": str(row[2]),
        "cleared_by_name": row[3],
        "ticket": row[4],
        "appointment_id": row[5],
        "patient_cnic": row[6],
        "patient_name": row[7],
        "gender": row[8],
        "dob": row[9],
        "phone": row[10],
        "doctor": row[11],
        "specialization": row[12],
        "visit_date": row[13],
        "visit_time": row[14],
        "diagnosis": row[16],
        "medicines": medicines,
    }


# ---------------------------------------------------------------- HTML part
def _fmt_date(value, pattern="%d %b %Y"):
    try:
        return value.strftime(pattern)
    except AttributeError:
        return str(value) if value is not None else "-"


def _age(dob):
    try:
        today = datetime.now().date()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    except AttributeError:
        return None


def build_bill_html(b, logo_path=None):
    """Builds the bill as HTML. Only uses tags/attributes Qt's rich-text engine understands (tables, font, bgcolor)."""
    paid = b["status"].lower() == "paid"
    status_text = "PAID" if paid else "PAYMENT PENDING"
    status_color = "#2E7D32" if paid else "#B26A00"
    amount = f"{CURRENCY} {b['amount']:,.2f}"
    e = lambda v: escape(str(v)) if v not in (None, "") else "-"

    age = _age(b["dob"])
    age_text = f"{age} yrs" if age is not None else "-"

    logo_html = ""
    if logo_path and os.path.exists(logo_path):
        logo_html = f'<img src="{QUrl.fromLocalFile(os.path.abspath(logo_path)).toString()}" width="46" height="50">'

    # ---- prescription (report) section
    if b["medicines"]:
        med_rows = ""
        for name, dosage, frequency, duration in b["medicines"]:
            med_rows += (f"<tr><td>{e(name)}</td><td>{e(dosage)}</td>"
                         f"<td>{e(frequency)}</td><td>{e(duration)}</td></tr>")
        medicines_html = f"""
        <p style="margin-top:18px; margin-bottom:4px; color:{DARK};"><b>Prescribed Medicines</b></p>
        <table width="100%" cellpadding="6" cellspacing="0" border="1" style="border-color:#C9DDD2;">
          <tr bgcolor="{LIGHT}"><td><b>Medicine</b></td><td><b>Dosage</b></td>
              <td><b>Frequency</b></td><td><b>Duration</b></td></tr>
          {med_rows}
        </table>"""
    else:
        medicines_html = ""

    diagnosis_html = ""
    if b["diagnosis"]:
        diagnosis_html = (f'<p style="margin-top:18px; margin-bottom:4px; color:{DARK};"><b>Diagnosis</b></p>'
                          f'<p style="margin-top:0px;">{e(b["diagnosis"])}</p>')

    received_by = ""
    if paid and b["cleared_by_name"]:
        received_by = f'<br>Payment received by: {e(b["cleared_by_name"])}'

    return f"""
<html><body style="font-family:'Segoe UI', Arial, sans-serif; font-size:10pt; color:#1F2D27;">

<table width="100%" cellpadding="0" cellspacing="0">
  <tr>
    <td width="60">{logo_html}</td>
    <td><span style="font-size:20pt; color:{GREEN};"><b>{CLINIC_NAME}</b></span><br>
        <span style="color:{GREY};">{CLINIC_TAGLINE}</span></td>
    <td align="right"><span style="font-size:18pt; color:{DARK};"><b>INVOICE / BILL</b></span><br>
        <span style="color:{GREY};">Invoice No: <b>#{e(b['invoice_id'])}</b><br>
        Ticket: {e(b['ticket'])}</span></td>
  </tr>
</table>
<hr style="color:{GREEN};">

<table width="100%" cellpadding="4" cellspacing="0">
  <tr>
    <td width="50%" valign="top">
      <p style="margin:0px; color:{GREY};"><b>BILLED TO</b></p>
      <p style="margin:2px 0px 0px 0px; font-size:12pt;"><b>{e(b['patient_name'])}</b></p>
      <p style="margin:0px;">CNIC: {e(b['patient_cnic'])}<br>
         Gender: {e(b['gender'])} &nbsp;|&nbsp; Age: {age_text}<br>
         Phone: {e(b['phone'])}</p>
    </td>
    <td width="50%" valign="top">
      <p style="margin:0px; color:{GREY};"><b>VISIT DETAILS</b></p>
      <p style="margin:2px 0px 0px 0px;">Doctor: <b>{e(b['doctor'])}</b><br>
         Specialization: {e(b['specialization'])}<br>
         Date: {_fmt_date(b['visit_date'])} at {_fmt_date(b['visit_time'], '%I:%M %p')}</p>
    </td>
  </tr>
</table>

{diagnosis_html}

<p style="margin-top:18px; margin-bottom:4px; color:{DARK};"><b>Charges</b></p>
<table width="100%" cellpadding="7" cellspacing="0" border="1" style="border-color:#C9DDD2;">
  <tr bgcolor="{GREEN}">
    <td><font color="white"><b>Description</b></font></td>
    <td align="right" width="25%"><font color="white"><b>Amount</b></font></td>
  </tr>
  <tr>
    <td>Consultation fee &mdash; {e(b['doctor'])} ({e(b['specialization'])})</td>
    <td align="right">{amount}</td>
  </tr>
  <tr bgcolor="{LIGHT}">
    <td align="right"><b>Total</b></td>
    <td align="right"><b>{amount}</b></td>
  </tr>
</table>

<p align="right" style="margin-top:14px;">
  Payment status: <span style="font-size:14pt; color:{status_color};"><b>{status_text}</b></span>
</p>

{medicines_html}

<hr style="color:#C9DDD2;">
<p style="color:{GREY}; font-size:8.5pt;">
  Printed on {datetime.now().strftime('%d %b %Y, %I:%M %p')}{received_by}<br>
  This is a computer-generated bill. Thank you for choosing {CLINIC_NAME}.
</p>
</body></html>
"""


# ---------------------------------------------------------------- window part
class BillWindow(QtWidgets.QMainWindow):
    """Shows the bill on screen. Buttons: Back, Print, Print Preview, Save as PDF."""

    def __init__(self, cnic, name, on_logout, invoice_id, connection_string):
        super(BillWindow, self).__init__()
        self.cnic = cnic
        self.name = name
        self.on_logout = on_logout
        self.setWindowTitle("Patient Bill")

        data = fetch_bill(connection_string, invoice_id)
        if data is None:
            QMessageBox.warning(self, "Bill", "This invoice could not be found.")
        self.bill_data = data
        logo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
        self.html = build_bill_html(data, logo) if data else "<p>Invoice not found.</p>"

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # --- top bar with the buttons
        bar = QtWidgets.QHBoxLayout()
        self.backbtn = QtWidgets.QPushButton("Back")
        self.previewbtn = QtWidgets.QPushButton("Print Preview")
        self.pdfbtn = QtWidgets.QPushButton("Save as PDF")
        self.printbtn = QtWidgets.QPushButton("Print Bill")
        for button in (self.backbtn, self.previewbtn, self.pdfbtn, self.printbtn):
            button.setMinimumHeight(42)
            button.setMinimumWidth(130)
        self.printbtn.setStyleSheet(
            "QPushButton { background-color: #4E8F76; color: white; border: 1px solid #3F7A63; font-weight: bold; }"
            "QPushButton:hover { background-color: #3F7A63; }"
            "QPushButton:pressed { background-color: #336651; }")
        title = QtWidgets.QLabel("Patient Bill")
        title.setStyleSheet("font-size: 20pt; font-weight: 600;")
        bar.addWidget(self.backbtn)
        bar.addSpacing(12)
        bar.addWidget(title)
        bar.addStretch()
        bar.addWidget(self.previewbtn)
        bar.addWidget(self.pdfbtn)
        bar.addWidget(self.printbtn)
        root.addLayout(bar)

        # --- the bill itself (white "paper" in the middle of the screen)
        self.viewer = QtWidgets.QTextBrowser()
        self.viewer.setHtml(self.html)
        self.viewer.setStyleSheet("QTextBrowser { background-color: white; border: 1px solid #C9DDD2; padding: 12px; }")
        root.addWidget(self.viewer, 1)

        can_print = data is not None
        for button in (self.previewbtn, self.pdfbtn, self.printbtn):
            button.setEnabled(can_print)

        self.backbtn.clicked.connect(self.go_back)
        self.printbtn.clicked.connect(self.print_bill)
        self.previewbtn.clicked.connect(self.preview_bill)
        self.pdfbtn.clicked.connect(self.save_pdf)

    # ---- printing helpers
    def _new_printer(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
        return printer

    def _paint(self, printer):
        document = QTextDocument()
        document.setHtml(self.html)
        document.print(printer)

    def print_bill(self):
        printer = self._new_printer()
        dialog = QPrintDialog(printer, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._paint(printer)

    def preview_bill(self):
        printer = self._new_printer()
        preview = QPrintPreviewDialog(printer, self)
        preview.paintRequested.connect(self._paint)
        preview.exec()

    def save_pdf(self):
        default_name = f"Bill_{self.bill_data['invoice_id']}_{self.bill_data['patient_name'].replace(' ', '_')}.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Save bill as PDF", default_name, "PDF files (*.pdf)")
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        printer = self._new_printer()
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(path)
        self._paint(printer)
        QMessageBox.information(self, "Saved", f"The bill was saved to:\n{path}")

    def go_back(self):
        from receptionist import ReceptionistWindow  # imported here to avoid a circular import
        self.back_form = ReceptionistWindow(self.cnic, self.name, self.on_logout)
        self.back_form.show()
        self.close()
