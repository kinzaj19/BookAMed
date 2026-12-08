from contextlib import contextmanager
from datetime import datetime

import pyodbc
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QDate, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import QHeaderView, QMessageBox, QTableWidgetItem

import bill

server = r'localhost\SQLEXPRESS'
database = 'ClinicDB'
use_windows_authentication = True
username = 'sa'
password = 'Fall2022.dbms'

if use_windows_authentication:
    connection_string = f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={database};Trusted_Connection=yes;'
else:
    connection_string = f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={database};UID={username};PWD={password}'


# ---------------------------------------------------------------- database helpers
# Every query in this file goes through one of these three helpers.

def fetch_all(query, params=()):
    """Runs a SELECT and returns every row."""
    connection = pyodbc.connect(connection_string)
    rows = connection.cursor().execute(query, params).fetchall()
    connection.close()
    return rows


def fetch_one(query, params=()):
    """Runs a SELECT and returns the first row (or None if there is no row)."""
    connection = pyodbc.connect(connection_string)
    row = connection.cursor().execute(query, params).fetchone()
    connection.close()
    return row


@contextmanager
def transaction():
    """Used for everything that changes data:

        with transaction() as cursor:
            cursor.execute(...)
            cursor.execute(...)

    All the statements inside the 'with' are saved together (commit).
    If any of them fails, none of them are saved (rollback) and the error is raised again.
    """
    connection = pyodbc.connect(connection_string)
    try:
        yield connection.cursor()
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def find_invoice(appointment_id):
    """Returns (invoice_id, total_amount, payment_status) of an appointment, or None if there is no invoice yet."""
    return fetch_one("""SELECT i.invoice_id, i.total_amount, i.payment_status
                        FROM INVOICE i
                        JOIN CONSULTATION c ON c.consultation_id = i.consultation_id
                        WHERE c.appointment_id = ?""", (appointment_id,))


def pay_invoice(invoice_id, receptionist_cnic):
    """Marks an invoice as paid. Returns False if it was not pending (someone else already paid it)."""
    with transaction() as cursor:
        cursor.execute("""UPDATE INVOICE SET payment_status = 'paid', paid_at = GETDATE(), cleared_by = ?
                          WHERE invoice_id = ? AND payment_status = 'pending'""",
                       (receptionist_cnic, invoice_id))
        return cursor.rowcount == 1


# ---------------------------------------------------------------- dashboard
class ReceptionistWindow(QtWidgets.QMainWindow):
    def __init__(self, cnic, name, on_logout):
        super(ReceptionistWindow, self).__init__()
        self.cnic = cnic
        self.name = name
        self.on_logout = on_logout

        uic.loadUi('Receptionist.ui', self)

        self.welcome.setText("Good Morning " + self.name)
        # smaller heading font so every column title fits inside its column
        self.app_table.horizontalHeader().setStyleSheet(
            "QHeaderView::section { background-color: #E9F1ED; border: none; border-bottom: 1px solid #C9DDD2;"
            " padding: 8px 4px; font-weight: bold; font-size: 9pt; }")
        self.view_date.setDate(QDate.currentDate())
        self.populate_app()

        self.logout.clicked.connect(self.go_logout)
        self.bookbtn.clicked.connect(self.open_book)
        self.paybtn.clicked.connect(self.open_payment)
        self.billbtn.clicked.connect(self.open_bill)
        self.vitalsbtn.clicked.connect(self.open_vitals)
        self.detailsbtn.clicked.connect(self.open_details)
        self.cancelbtn.clicked.connect(self.open_cancel)

        self.searchbtn.clicked.connect(self.search_patients)
        self.search_box.returnPressed.connect(self.search_patients)
        self.clearsearchbtn.clicked.connect(self.clear_search)
        self.view_date.dateChanged.connect(self.change_date)

    # Columns shared by the "today" view and the search view. The first six are the ones
    # the receptionist actions read (appointment id, patient id, patient name, ..., status).
    APPOINTMENT_COLUMNS = """a.appointment_id, a.patient_id, pu.full_name, du.full_name,
                                   s.start_time, a.status, s.slot_date, i.payment_status, sp.name"""
    APPOINTMENT_JOINS = """FROM APPOINTMENT a
                            JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                            JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                            JOIN USERS pu ON pu.cnic = a.patient_id
                            JOIN USERS du ON du.cnic = sc.doctor_id
                            JOIN DOCTOR d ON d.doctor_id = sc.doctor_id
                            JOIN SPECIALIZATION sp ON sp.specialization_id = d.specialization_id
                            LEFT JOIN CONSULTATION c ON c.appointment_id = a.appointment_id
                            LEFT JOIN INVOICE i ON i.consultation_id = c.consultation_id"""

    def populate_app(self):
        """Fills the table with the appointments of the date chosen in the calendar (today by default),
        and the three counters (the counters always describe today)."""
        chosen = self.view_date.date()
        rows = fetch_all(f"""SELECT {self.APPOINTMENT_COLUMNS}
                            {self.APPOINTMENT_JOINS}
                            WHERE s.slot_date = ?
                            ORDER BY s.start_time""", (chosen.toPyDate(),))
        today = fetch_one("""SELECT COUNT(*), COALESCE(SUM(CASE WHEN a.status = 'completed' THEN 1 ELSE 0 END), 0)
                             FROM APPOINTMENT a
                             JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                             WHERE s.slot_date = CONVERT(DATE, GETDATE())""")
        pending = fetch_one("SELECT COUNT(*) FROM INVOICE WHERE payment_status = 'pending'")[0]

        if chosen == QDate.currentDate():
            self.lbl_59.setText("Today's Appointments")
        else:
            self.lbl_59.setText(f"Appointments on {chosen.toString('dd MMM yyyy')}")
        self.fill_table(rows)

        self.lbl_today_count.setText(str(today[0]))
        self.lbl_completed_count.setText(str(today[1]))
        self.lbl_pending_count.setText(str(pending))

    def change_date(self):
        """The receptionist picked a date in the calendar: leave any patient search and show that day."""
        self.search_box.clear()
        self.populate_app()

    def fill_table(self, rows):
        """Shows appointment rows in the table (used by both the today view and the search view)."""
        self.app_table.setRowCount(0)
        for row_index, row in enumerate(rows):
            self.app_table.insertRow(row_index)
            payment = "No invoice" if row[7] is None else str(row[7]).capitalize()
            values = [row[0], row[1], row[2], row[3], row[8], row[4].strftime("%I:%M %p"), row[5],
                      row[6].strftime("%d %b %Y"), payment]
            for col_index, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))   # hover to read the whole field
                if col_index == 8 and row[7] == 'pending':
                    item.setForeground(QColor("#B3261E"))
                elif col_index == 8 and row[7] == 'paid':
                    item.setForeground(QColor("#2E7D32"))
                self.app_table.setItem(row_index, col_index, item)

        self.fit_columns()

    def fit_columns(self):
        """Sizes the columns to their content, never narrower than the column title,
        and squeezes the widest columns when the table is too narrow (hover shows the full text)."""
        table = self.app_table
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.resizeColumnsToContents()

        title_font = QFont(header.font())
        title_font.setPointSize(9)
        title_font.setBold(True)
        metrics = QFontMetrics(title_font)
        count = table.columnCount()
        minimum = [metrics.horizontalAdvance(table.horizontalHeaderItem(c).text()) + 22 for c in range(count)]
        widths = [max(table.columnWidth(c), minimum[c]) for c in range(count)]

        available = table.viewport().width()
        # too wide: squeeze the long text columns first (ids, name, doctor, specialization),
        # the short ones (time, status, date, payment) keep their full width
        for group in ((0, 1, 2, 3, 4), range(count)):
            over = sum(widths) - available
            spare = sum(widths[c] - minimum[c] for c in group)
            if over > 0 and spare > 0:
                cut = min(1.0, over / spare)
                for c in group:
                    widths[c] = round(widths[c] - (widths[c] - minimum[c]) * cut)
        if sum(widths) < available:
            extra = (available - sum(widths)) // count
            widths = [w + extra for w in widths]

        for column, width in enumerate(widths):
            table.setColumnWidth(column, width)

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.fit_columns)   # after the window has its final size

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_columns()

    def search_patients(self):
        """Looks up patients by name or CNIC and lists all their appointments with the payment status.
        The normal actions (details, cancel, payment, bill, vitals) then work on the selected row."""
        term = self.search_box.text().strip()
        if term == "":
            self.clear_search()
            return

        like = f"%{term}%"
        patients = fetch_all("""SELECT u.cnic FROM USERS u
                                JOIN PATIENT p ON p.patient_id = u.cnic
                                WHERE u.full_name LIKE ? OR u.cnic LIKE ?""", (like, like))
        if not patients:
            QMessageBox.information(self, "Search Patient", "No registered patient matches this search.")
            return

        rows = fetch_all(f"""SELECT TOP 300 {self.APPOINTMENT_COLUMNS}
                            {self.APPOINTMENT_JOINS}
                            WHERE pu.full_name LIKE ? OR a.patient_id LIKE ?
                            ORDER BY s.slot_date DESC, s.start_time DESC""", (like, like))

        self.lbl_59.setText(f"Search results for \"{term}\"")
        self.fill_table(rows)
        if not rows:
            QMessageBox.information(self, "Search Patient",
                                    f"{len(patients)} patient(s) found, but none has any appointments yet.")

    def clear_search(self):
        """Back to today's appointments."""
        self.search_box.clear()
        self.view_date.blockSignals(True)
        self.view_date.setDate(QDate.currentDate())
        self.view_date.blockSignals(False)
        self.populate_app()

    def selected_row(self, title):
        """Row number of the highlighted appointment, or None (with a message) if nothing is selected."""
        row = self.app_table.currentRow()
        if row < 0:
            QMessageBox.information(self, title, "Please select an appointment first.")
            return None
        return row

    def cell(self, row, column):
        return self.app_table.item(row, column).text()

    def process_payment(self):
        # Quick "collect the money" popup (the Payment button opens the full payment screen instead).
        row = self.selected_row("Process Payment")
        if row is None:
            return
        patient_name = self.cell(row, 2)

        invoice = find_invoice(int(self.cell(row, 0)))
        if invoice is None:
            QMessageBox.information(self, "Process Payment", "There is no invoice for this appointment yet.")
            return
        if invoice[2] != 'pending':
            QMessageBox.information(self, "Process Payment", "This invoice has already been paid.")
            return

        answer = QMessageBox.question(self, "Confirm payment",
                                      f"Collect {invoice[1]:.2f} from {patient_name}?")
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            paid = pay_invoice(invoice[0], self.cnic)
        except Exception as e:
            QMessageBox.critical(self, "Database error", f"The payment was not saved.\n\n{e}")
            return

        if paid:
            QMessageBox.information(self, "Payment received", "The invoice has been marked as paid.")
        else:
            QMessageBox.warning(self, "Process Payment", "This invoice was just cleared by someone else.")
        self.populate_app()

    def open_book(self):
        self.book_form = BookAppointment(self.cnic, self.name, self.on_logout)
        self.book_form.show()
        self.close()

    def open_vitals(self):
        row = self.selected_row("Add Vitals")
        if row is None:
            return
        self.vitals_form = VitalsWindow(self.cnic, self.name, self.on_logout,
                                        self.cell(row, 0), self.cell(row, 1), self.cell(row, 2))
        self.vitals_form.show()
        self.close()

    def open_details(self):
        row = self.selected_row("Appointment Details")
        if row is None:
            return
        self.details_form = AppointmentDetails(self.cnic, self.name, self.on_logout, int(self.cell(row, 0)))
        self.details_form.show()
        self.close()

    def open_cancel(self):
        row = self.selected_row("Cancel Appointment")
        if row is None:
            return
        if self.cell(row, 6) != 'scheduled':
            QMessageBox.information(self, "Cancel Appointment", "Only scheduled appointments can be cancelled.")
            return
        self.cancel_form = CancelAppointment(self.cnic, self.name, self.on_logout, int(self.cell(row, 0)))
        self.cancel_form.show()
        self.close()

    def open_payment(self):
        row = self.selected_row("Process Payment")
        if row is None:
            return

        invoice = find_invoice(int(self.cell(row, 0)))
        if invoice is None:
            QMessageBox.information(self, "Process Payment",
                                    "There is no invoice yet.\nIt is created when the doctor completes the consultation.")
            return
        if invoice[2] != 'pending':
            QMessageBox.information(self, "Process Payment", "This invoice has already been paid.")
            return

        self.payment_form = PaymentWindow(self.cnic, self.name, self.on_logout, invoice[0])
        self.payment_form.show()
        self.close()

    def open_bill(self):
        row = self.selected_row("Patient Bill")
        if row is None:
            return

        invoice = find_invoice(int(self.cell(row, 0)))
        if invoice is None:
            QMessageBox.information(self, "Patient Bill",
                                    "There is no invoice yet.\nIt is created when the doctor completes the consultation.")
            return

        self.bill_form = bill.BillWindow(self.cnic, self.name, self.on_logout, invoice[0], connection_string)
        self.bill_form.show()
        self.close()

    def go_logout(self):
        self.on_logout()
        self.close()


# ---------------------------------------------------------------- screens opened from the dashboard
class ReceptionistScreen(QtWidgets.QMainWindow):
    """Parent of every screen below. It remembers who is logged in
    and has the go_back() that returns to the receptionist dashboard."""

    def __init__(self, cnic, name, on_logout):
        super().__init__()
        self.cnic = cnic
        self.name = name
        self.on_logout = on_logout

    def go_back(self):
        self.back_form = ReceptionistWindow(self.cnic, self.name, self.on_logout)
        self.back_form.show()
        self.close()


class BookAppointment(ReceptionistScreen):
    def __init__(self, cnic, name, on_logout):
        super().__init__(cnic, name, on_logout)

        uic.loadUi('book_appointment.ui', self)

        today = QDate.currentDate()
        self.date_edit.setMinimumDate(today)
        self.date_edit.setDate(today)
        self.date_edit.setCalendarPopup(True)

        self.slot_layout = QtWidgets.QGridLayout(self.frame_slots)

        self.p_cnic.editingFinished.connect(self.find_patient)
        self.cmb_specialization.currentIndexChanged.connect(self.load_doctors)
        self.cmb_doctor.currentIndexChanged.connect(self.load_slots)
        self.date_edit.dateChanged.connect(self.load_slots)
        self.bookbtn.clicked.connect(self.book_appointment)
        self.backbtn.clicked.connect(self.go_back)

        self.load_specializations()
        self.load_slots()

    def get_patient(self, patient_cnic):
        """Name of the registered patient with this CNIC, or None."""
        row = fetch_one("""SELECT u.full_name
                           FROM USERS u
                           JOIN PATIENT p ON p.patient_id = u.cnic
                           WHERE u.cnic = ?""", (patient_cnic,))
        return None if row is None else row[0]

    def find_patient(self):
        patient_cnic = self.p_cnic.text().strip()
        if patient_cnic == "":
            self.p_name.setText("")
            return
        patient_name = self.get_patient(patient_cnic)
        self.p_name.setText("Patient not found" if patient_name is None else patient_name)

    def load_specializations(self):
        self.cmb_specialization.blockSignals(True)
        self.cmb_specialization.clear()
        self.cmb_specialization.addItem("Select Specialization", None)
        for row in fetch_all("SELECT specialization_id, name FROM SPECIALIZATION ORDER BY name"):
            self.cmb_specialization.addItem(row[1], row[0])
        self.cmb_specialization.blockSignals(False)
        self.load_doctors()

    def load_doctors(self):
        spec_id = self.cmb_specialization.currentData()
        self.cmb_doctor.blockSignals(True)
        self.cmb_doctor.clear()
        self.cmb_doctor.addItem("Select Doctor", None)

        if spec_id is not None:
            # the active/inactive status lives in USERS (the DOCTOR table has no status column)
            try:
                rows = fetch_all("""SELECT d.doctor_id, u.full_name
                                    FROM DOCTOR d
                                    JOIN USERS u ON u.cnic = d.doctor_id
                                    WHERE d.specialization_id = ? AND u.status = 'active'
                                    ORDER BY u.full_name""", (spec_id,))
            except Exception as e:
                rows = []
                QMessageBox.critical(self, "Database error", f"The doctors could not be loaded.\n\n{e}")
            for row in rows:
                self.cmb_doctor.addItem(row[1], row[0])

        self.cmb_doctor.blockSignals(False)
        self.load_slots()

    def load_slots(self):
        while self.slot_layout.count():
            widget = self.slot_layout.takeAt(0).widget()
            widget.setParent(None)
            widget.deleteLater()

        doctor_id = self.cmb_doctor.currentData()
        if doctor_id is None:
            self.slot_layout.addWidget(QtWidgets.QLabel("Choose a doctor to see slots"), 0, 0)
            return

        try:
            rows = fetch_all("""SELECT s.slot_id, s.start_time, s.status
                                FROM APPOINTMENT_SLOT s
                                JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                                WHERE sc.doctor_id = ? AND s.slot_date = ?
                                  AND s.status IN ('available', 'booked')
                                ORDER BY s.start_time""", (doctor_id, self.date_edit.date().toPyDate()))
        except Exception as e:
            QMessageBox.critical(self, "Database error", f"The slots could not be loaded.\n\n{e}")
            return
        if not rows:
            self.slot_layout.addWidget(QtWidgets.QLabel("No slots on this date"), 0, 0)
            return

        for i, row in enumerate(rows):
            text = row[1].strftime("%I:%M %p")
            if row[2] == 'booked':
                text += " (Booked)"
            button = QtWidgets.QRadioButton(text)
            button.setProperty("slot_id", row[0])
            button.setEnabled(row[2] == 'available')
            self.slot_layout.addWidget(button, i // 3, i % 3)

    def book_appointment(self):
        patient_cnic = self.p_cnic.text().strip()
        if patient_cnic == "":
            QMessageBox.information(self, "Book Appointment", "Please enter the patient's CNIC.")
            return
        patient_name = self.get_patient(patient_cnic)
        if patient_name is None:
            QMessageBox.warning(self, "Book Appointment", "No registered patient was found with this CNIC.")
            return
        self.p_name.setText(patient_name)

        if self.cmb_doctor.currentData() is None:
            QMessageBox.information(self, "Book Appointment", "Please choose a specialization and a doctor.")
            return

        checked = [b for b in self.frame_slots.findChildren(QtWidgets.QRadioButton) if b.isChecked()]
        if not checked:
            QMessageBox.information(self, "Book Appointment", "Please pick a time slot.")
            return
        slot_id = checked[0].property("slot_id")
        slot_text = checked[0].text()

        answer = QMessageBox.question(
            self, "Confirm appointment",
            f"Book the {slot_text} slot with {self.cmb_doctor.currentText()} for {patient_name}?")
        if answer != QMessageBox.StandardButton.Yes:
            return

        slot_date = self.date_edit.date().toPyDate()
        ticket = f"T-{slot_date:%Y%m%d}-{slot_id:05d}-{datetime.now():%H%M%S}"

        # Two steps, one transaction: take the slot, then create the appointment.
        try:
            with transaction() as cursor:
                cursor.execute("UPDATE APPOINTMENT_SLOT SET status = 'booked' "
                               "WHERE slot_id = ? AND status = 'available'", (slot_id,))
                slot_taken = cursor.rowcount == 0   # someone else booked it a moment ago
                if not slot_taken:
                    cursor.execute("""INSERT INTO APPOINTMENT (ticket_number, slot_id, patient_id, status, created_at)
                                      VALUES (?, ?, ?, 'scheduled', GETDATE())""", (ticket, slot_id, patient_cnic))
        except Exception as e:
            QMessageBox.critical(self, "Database error", f"The appointment was not saved.\n\n{e}")
            return

        if slot_taken:
            QMessageBox.warning(self, "Book Appointment",
                                "Sorry, this slot was just taken. Please choose another one.")
        else:
            QMessageBox.information(self, "Booked", f"The appointment is confirmed.\nTicket number: {ticket}")
        self.load_slots()


class VitalsWindow(ReceptionistScreen):
    def __init__(self, cnic, name, on_logout, appointment_id, patient_cnic, patient_name):
        super().__init__(cnic, name, on_logout)

        uic.loadUi('Vitals.ui', self)

        self.appt_id.setText(str(appointment_id))
        self.patient_id.setText(str(patient_cnic))
        self.patient_name.setText(str(patient_name))

        self.backbtn.clicked.connect(self.go_back)
        self.savebtn.clicked.connect(self.save_vitals)
        self.clearbtn.clicked.connect(self.clear_form)

    def clear_form(self):
        for box in (self.bp_sys, self.bp_dia, self.pulse, self.temp, self.spo2,
                    self.resp, self.weight, self.height, self.notes):
            box.clear()
        self.bp_sys.setFocus()

    def save_vitals(self):
        try:
            systolic = int(self.bp_sys.text())
            diastolic = int(self.bp_dia.text())
            pulse = int(self.pulse.text())
            temperature = float(self.temp.text())
            spo2 = int(self.spo2.text())
            resp = int(self.resp.text())
            weight = float(self.weight.text())
            height = float(self.height.text())
        except ValueError:
            QMessageBox.warning(self, "Add Vitals", "Please fill in every vital with a valid number.")
            return

        try:
            with transaction() as cursor:
                cursor.execute("""INSERT INTO VITALS (appointment_id, temperature_c, systolic_bp, diastolic_bp,
                                                      heart_rate, oxygen_saturation, weight_kg, height_cm, recorded_at)
                                  VALUES (?, ?, ?, ?, ?, ?, ?, ?, GETDATE())""",
                               (int(self.appt_id.text()), temperature, systolic, diastolic,
                                pulse, spo2, weight, height))
        except Exception as e:
            QMessageBox.critical(self, "Database error", f"The vitals were not saved.\n\n{e}")
            return

        summary = (f"Patient: {self.patient_name.text()}\n"
                   f"BP: {systolic}/{diastolic} mmHg    Pulse: {pulse} bpm\n"
                   f"Temperature: {temperature} °C    SpO2: {spo2} %\n"
                   f"Resp. Rate: {resp} /min    Weight: {weight} kg    Height: {height} cm")
        self.confirm_form = VitalsConfirmWindow(self.cnic, self.name, self.on_logout, summary)
        self.confirm_form.show()
        self.close()


class VitalsConfirmWindow(ReceptionistScreen):
    def __init__(self, cnic, name, on_logout, summary):
        super().__init__(cnic, name, on_logout)

        uic.loadUi('vitals_confirm.ui', self)

        self.lbl_summary.setText(summary)
        self.okbtn.clicked.connect(self.go_back)


class AppointmentDetails(ReceptionistScreen):
    def __init__(self, cnic, name, on_logout, appointment_id):
        super().__init__(cnic, name, on_logout)

        uic.loadUi('appointment_details.ui', self)

        row = fetch_one("""SELECT a.ticket_number, a.appointment_id, a.status, a.created_at,
                                  pu.full_name, a.patient_id, du.full_name, sp.name,
                                  s.slot_date, s.start_time
                           FROM APPOINTMENT a
                           JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                           JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                           JOIN USERS pu ON pu.cnic = a.patient_id
                           JOIN USERS du ON du.cnic = sc.doctor_id
                           JOIN DOCTOR d ON d.doctor_id = sc.doctor_id
                           JOIN SPECIALIZATION sp ON sp.specialization_id = d.specialization_id
                           WHERE a.appointment_id = ?""", (appointment_id,))

        self.ticket.setText(str(row[0]))
        self.appt_id.setText(str(row[1]))
        self.status.setText(str(row[2]).capitalize())
        self.booked_on.setText(row[3].strftime("%d %b %Y, %I:%M %p"))
        self.patient_name.setText(str(row[4]))
        self.patient_id.setText(str(row[5]))
        self.doctor.setText(str(row[6]))
        self.specialization.setText(str(row[7]))
        self.slot_date.setText(row[8].strftime("%d %b %Y"))
        self.slot_time.setText(row[9].strftime("%I:%M %p"))

        self.backbtn.clicked.connect(self.go_back)


class CancelAppointment(ReceptionistScreen):
    def __init__(self, cnic, name, on_logout, appointment_id):
        super().__init__(cnic, name, on_logout)
        self.appointment_id = appointment_id

        uic.loadUi('cancel_appointment.ui', self)

        row = fetch_one("""SELECT a.ticket_number, pu.full_name, du.full_name, s.slot_date, s.start_time
                           FROM APPOINTMENT a
                           JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                           JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                           JOIN USERS pu ON pu.cnic = a.patient_id
                           JOIN USERS du ON du.cnic = sc.doctor_id
                           WHERE a.appointment_id = ?""", (appointment_id,))

        self.appt_id.setText(str(appointment_id))
        self.ticket.setText(str(row[0]))
        self.patient_name.setText(str(row[1]))
        self.doctor.setText(str(row[2]))
        self.slot_date.setText(row[3].strftime("%d %b %Y"))
        self.slot_time.setText(row[4].strftime("%I:%M %p"))

        self.confirmbtn.clicked.connect(self.cancel_appointment)
        self.keepbtn.clicked.connect(self.go_back)
        self.backbtn.clicked.connect(self.go_back)

    def cancel_appointment(self):
        # Two steps, one transaction: free the slot, then mark the appointment as cancelled.
        try:
            with transaction() as cursor:
                cursor.execute("UPDATE APPOINTMENT_SLOT SET status = 'available' "
                               "WHERE slot_id = (SELECT slot_id FROM APPOINTMENT WHERE appointment_id = ?)",
                               (self.appointment_id,))
                cursor.execute("UPDATE APPOINTMENT SET status = 'cancelled' WHERE appointment_id = ?",
                               (self.appointment_id,))
        except Exception as e:
            QMessageBox.critical(self, "Database error", f"The appointment was not cancelled.\n\n{e}")
            return

        QMessageBox.information(self, "Cancelled", "The appointment has been cancelled.")
        self.go_back()


class PaymentWindow(ReceptionistScreen):
    def __init__(self, cnic, name, on_logout, invoice_id):
        super().__init__(cnic, name, on_logout)
        self.invoice_id = invoice_id

        uic.loadUi('payment.ui', self)

        row = fetch_one("""SELECT i.invoice_id, a.ticket_number, pu.full_name, du.full_name,
                                  s.slot_date, i.payment_status, i.total_amount
                           FROM INVOICE i
                           JOIN CONSULTATION c ON c.consultation_id = i.consultation_id
                           JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                           JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                           JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                           JOIN USERS pu ON pu.cnic = a.patient_id
                           JOIN USERS du ON du.cnic = sc.doctor_id
                           WHERE i.invoice_id = ?""", (invoice_id,))

        self.invoice_no.setText(str(row[0]))
        self.ticket.setText(str(row[1]))
        self.patient_name.setText(str(row[2]))
        self.doctor.setText(str(row[3]))
        self.slot_date.setText(row[4].strftime("%d %b %Y"))
        self.status.setText(str(row[5]).capitalize())
        self.amount.setText(f"{row[6]:.2f}")

        self.paidbtn.clicked.connect(self.mark_paid)
        self.billbtn.clicked.connect(self.open_bill)
        self.closebtn.clicked.connect(self.go_back)
        self.backbtn.clicked.connect(self.go_back)

    def mark_paid(self):
        try:
            paid = pay_invoice(self.invoice_id, self.cnic)
        except Exception as e:
            QMessageBox.critical(self, "Database error", f"The payment was not saved.\n\n{e}")
            return

        if not paid:
            QMessageBox.warning(self, "Payment", "This invoice has already been paid.")
            self.go_back()
            return

        answer = QMessageBox.question(
            self, "Payment received",
            "The invoice has been marked as paid.\n\nOpen the bill to print or save it for the patient?")
        if answer == QMessageBox.StandardButton.Yes:
            self.open_bill()
        else:
            self.go_back()

    def open_bill(self):
        self.bill_form = bill.BillWindow(self.cnic, self.name, self.on_logout, self.invoice_id, connection_string)
        self.bill_form.show()
        self.close()