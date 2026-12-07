from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QDate, Qt, QTimer
from datetime import datetime
from html import escape
from PyQt6.QtWidgets import QMessageBox, QHeaderView
import appointment_receipt

class PatientWindow(QtWidgets.QMainWindow):
    def __init__(self, cnic, name, connection, on_logout):
        super(PatientWindow, self).__init__()

        self.cnic = cnic
        self.name = name
        self.connection = connection
        self.on_logout = on_logout #returns to start screen

        uic.loadUi('Patient.ui', self)
        self.welcome.setText("Good Morning " + self.name)

        today = QDate.currentDate()
        self.date_edit.setMinimumDate(today) 
        self.date_edit.setMaximumDate(today.addDays(30))
        self.date_h.setDisplayFormat("dd MMM yyyy")
        self.date_edit.setDisplayFormat("dd MMM yyyy")
        self.date_edit.setDate(today)
        self.date_edit.setCalendarPopup(True)

        # connect widgets to functions
        self.btn_logout.clicked.connect(self.logout)
        self.btn_book.clicked.connect(self.book_appointment)
        self.cmb_specialization.currentIndexChanged.connect(self.load_doctors)
        self.cmb_doctor.currentIndexChanged.connect(self.load_slots)
        self.date_edit.dateChanged.connect(self.load_slots)

        # sidebar buttons
        self.btn_dashboard.clicked.connect(self.show_dashboard)
        self.btn_book_nav.clicked.connect(self.show_book)
        self.btn_appointments_nav.clicked.connect(self.show_appointments)
        self.btn_records_nav.clicked.connect(self.show_records)
        self.btn_billing_nav.clicked.connect(self.show_billing)
        self.btn_profile_nav.clicked.connect(self.show_profile)

        # dashboard card buttons (reusing existing functions)
        self.btn_book_quick.clicked.connect(self.show_book)
        self.btn_view_details.clicked.connect(self.show_appointments)
        self.btn_view_billing.clicked.connect(self.show_billing)
        self.btn_view_all.clicked.connect(self.show_records)
        self.btn_followup_records.clicked.connect(self.show_records)

        # medical history form                                         
        self.date_h.setMaximumDate(QDate.currentDate())
        self.date_h.setDate(QDate.currentDate())
        self.chk_h_date.toggled.connect(self.date_h.setEnabled)
        self.btn_add_history.clicked.connect(self.add_history)

        self.btn_cancel_appt.clicked.connect(self.cancel_appointment)

        # View Receipt button 
        self.btn_receipt = QtWidgets.QPushButton("View Receipt")
        self.btn_receipt.setMinimumSize(200, 40)
        button_row = self.find_row(self.page_appointments.layout(), self.btn_cancel_appt)
        button_row.insertWidget(button_row.indexOf(self.btn_cancel_appt), self.btn_receipt)
        self.btn_receipt.clicked.connect(self.view_receipt)

        self.tbl_visits.cellClicked.connect(self.show_visit_detail)   

        # Follow-ups in Medical Records Tab
        self.tab_followups = QtWidgets.QWidget()
        followup_layout = QtWidgets.QVBoxLayout(self.tab_followups)
        self.lbl_followup_count = QtWidgets.QLabel()
        self.lbl_followup_count.setWordWrap(True)
        self.tbl_followups = QtWidgets.QTableWidget(0, 4)
        self.tbl_followups.setHorizontalHeaderLabels(["Follow-up Date", "Doctor", "Status", "Reason"])
        self.tbl_followups.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tbl_followups.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.tbl_followups.setAlternatingRowColors(True)
        self.tbl_followups.setShowGrid(False)
        self.tbl_followups.verticalHeader().setVisible(False)
        self.tbl_followups.verticalHeader().setDefaultSectionSize(38)
        followup_layout.addWidget(self.lbl_followup_count)
        followup_layout.addWidget(self.tbl_followups)
        self.tabs_records.insertTab(0, self.tab_followups, "Follow-ups")

        self.btn_save_profile.clicked.connect(self.save_profile)

        # column fitting
        QTimer.singleShot(0, self.fit_columns)

        # starting data
        self.load_specializations()
        self.load_slots()
        self.load_next_appointment()
        self.load_dashboard_cards()
        QTimer.singleShot(0, self.notify_deactivated_doctors)   

    def find_row(self, layout, widget):
        # lookup through layouts to find which holds the given widget
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item.widget() is widget:
                return layout
            inner = item.layout()
            if inner is None and item.widget() is not None:
                inner = item.widget().layout()     
            if inner is not None:
                found = self.find_row(inner, widget)
                if found is not None:
                    return found
        return None

    def fit_columns(self):
        # every column fits text
        tables = [(self.tbl_appointments, 3), (self.tbl_history, 2),
                  (self.tbl_visits, 2), (self.tbl_invoices, 2),
                  (self.tbl_followups, 3)]
        for table, wide_column in tables:
            header = table.horizontalHeader()
            for col in range(table.columnCount()):
                header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(wide_column, QHeaderView.ResizeMode.Stretch)

    def load_profile(self):
        cursor = self.connection.cursor()
        cursor.execute("""SELECT u.full_name, u.cnic, u.date_of_birth, u.gender, u.email, u.phone,
                                 p.blood_group, p.emergency_contact_name, p.emergency_contact_phone
                          FROM USERS u
                          LEFT JOIN PATIENT p ON p.patient_id = u.cnic
                          WHERE u.cnic = ?""", (self.cnic,))
        row = cursor.fetchone()
        if row is None:
            QMessageBox.warning(self, "Profile", "Your profile could not be found.")
            return

        self.edt_name.setText(row[0])
        self.edt_cnic.setText(row[1])
        self.edt_dob.setText(row[2].strftime("%d %b %Y") if row[2] else "")
        self.edt_gender.setText(row[3] or "")  
        self.edt_email.setText(row[4] or "")
        self.edt_phone.setText(row[5] or "")

        index = self.cmb_blood_group.findText(row[6] or "Not set")
        self.cmb_blood_group.setCurrentIndex(max(index, 0))
        self.cmb_blood_group.setEnabled(row[6] is None)
        self.edt_ec_name.setText(row[7] or "")
        self.edt_ec_phone.setText(row[8] or "")

    def load_specializations(self):
        #blockSignals: filling the box must not trigger load_doctors
        self.cmb_specialization.blockSignals(True)
        self.cmb_specialization.clear()
        self.cmb_specialization.addItem("Select Specialization", None)
        cursor = self.connection.cursor()
        cursor.execute("SELECT specialization_id, name FROM SPECIALIZATION ORDER BY name")
        for row in cursor.fetchall():
            self.cmb_specialization.addItem(row[1], row[0]) #name, specialization_id
        self.cmb_specialization.blockSignals(False)


    def load_doctors(self):
        spec_id = self.cmb_specialization.currentData() #id of chosen specialization
        self.cmb_doctor.blockSignals(True)
        self.cmb_doctor.clear()
        self.cmb_doctor.addItem("Select Doctor", None)
        if spec_id is not None:
            cursor = self.connection.cursor()
            cursor.execute("""SELECT d1.doctor_id, u1.full_name
                              FROM DOCTOR d1
                              JOIN USERS u1 ON u1.cnic = d1.doctor_id
                              WHERE d1.specialization_id = ? AND u1.status = 'active'
                              ORDER BY u1.full_name""", (spec_id,))
            for row in cursor.fetchall():
                self.cmb_doctor.addItem(row[1], row[0]) # name, doctor_id
        self.cmb_doctor.blockSignals(False)
        self.load_slots() #doctor list changed, update slots shown

    def load_slots(self):
        if self.frame_slots.layout() is None:
            for child in self.frame_slots.findChildren(QtWidgets.QRadioButton):
                child.hide()
                child.deleteLater()
            QtWidgets.QGridLayout(self.frame_slots)
        layout = self.frame_slots.layout()

        while layout.count():
            widget = layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()

        doctor_id = self.cmb_doctor.currentData()
        if doctor_id is None:
            layout.addWidget(QtWidgets.QLabel("Choose a doctor to see slots"), 0, 0)
            return

        slot_date = self.date_edit.date().toPyDate()
        cursor = self.connection.cursor()
        cursor.execute("""SELECT s.slot_id, s.start_time, s.status
                          FROM APPOINTMENT_SLOT s
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                          JOIN USERS ud ON ud.cnic = sc.doctor_id
                          WHERE sc.doctor_id = ? AND s.slot_date = ?
                            AND ud.status = 'active' AND sc.is_active = 1
                            AND s.status IN ('available', 'booked')
                          ORDER BY s.start_time""", (doctor_id, slot_date))
        rows = cursor.fetchall()
        # for today hide the time slots that have already passed
        if slot_date == datetime.now().date():
            now = datetime.now().time()
            rows = [row for row in rows if row[1] > now]
        if not rows:
            layout.addWidget(QtWidgets.QLabel("No slots on this date"), 0, 0)

        for i, row in enumerate(rows):
            text = row[1].strftime("%I:%M %p") #12 hour clock along with AM, PM
            if row[2] == 'booked':
                text += " (Booked)"
            button = QtWidgets.QRadioButton(text)
            button.setProperty("slot_id", row[0])
            button.setEnabled(row[2] == 'available')
            layout.addWidget(button, i // 2, i % 2) # two slots per row


    def book_appointment(self):
        # check doctor must be chosen
        if self.cmb_doctor.currentData() is None:
            QMessageBox.information(self, "Book Appointment", "Please choose a specialization and a doctor.")
            return

        # identify slot selected
        slot_id = None
        for button in self.frame_slots.findChildren(QtWidgets.QRadioButton):
            if button.isChecked():
                slot_id = button.property("slot_id")
                slot_text = button.text()
        if slot_id is None:
            QMessageBox.information(self, "Book Appointment", "Please pick a time slot.")
            return

        #patient cannot hold two appointments at the same date and time with different doctors
        cursor = self.connection.cursor()
        cursor.execute("""SELECT u.full_name
                          FROM APPOINTMENT a
                          JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                          JOIN APPOINTMENT_SLOT n ON n.slot_id = ?
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                          JOIN USERS u ON u.cnic = sc.doctor_id
                          WHERE a.patient_id = ? AND a.status = 'scheduled'
                            AND s.slot_date = n.slot_date AND s.start_time = n.start_time""",
                       (slot_id, self.cnic))
        clash = cursor.fetchone()
        if clash is not None:
            QMessageBox.warning(self, "Book Appointment",
                                f"You already have an appointment with {clash[0]} at this date and time.\n"
                                "Please choose a different time.")
            return

        # ask patient's confirmation
        answer = QMessageBox.question(
            self, "Confirm appointment",
            f"Book the {slot_text} slot with {self.cmb_doctor.currentText()}?")
        if answer != QMessageBox.StandardButton.Yes:
            return

        # save booking 
        slot_date = self.date_edit.date().toPyDate()
        ticket = f"T-{slot_date:%Y%m%d}-{slot_id:05d}-{datetime.now():%H%M%S}"
        cursor = self.connection.cursor()
        try:
            cursor.execute("""UPDATE APPOINTMENT_SLOT SET status = 'booked'
                              WHERE slot_id = ? AND status = 'available'
                                AND schedule_id IN (SELECT sc.schedule_id
                                                    FROM DOCTOR_SCHEDULE sc
                                                    JOIN USERS ud ON ud.cnic = sc.doctor_id
                                                    WHERE ud.status = 'active' AND sc.is_active = 1)""", (slot_id,))
            if cursor.rowcount == 0:
                self.connection.rollback()
                QMessageBox.warning(self, "Book Appointment",
                                    "Sorry, this slot is no longer available. Please choose another one.")
                self.load_slots()
                return
            cursor.execute("""INSERT INTO APPOINTMENT (ticket_number, slot_id, patient_id, status, created_at)
                              VALUES (?, ?, ?, 'scheduled', GETDATE())""", (ticket, slot_id, self.cnic))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            QMessageBox.critical(self, "Database error", f"The appointment was not saved.\n\n{e}")
            return

        # refresh the slots + inform patient + offer the receipt
        self.load_slots()
        self.load_next_appointment()
        answer = QMessageBox.question(
            self, "Booked",
            f"Your appointment is confirmed.\nTicket number: {ticket}\n\nDo you want to view your receipt?")
        if answer == QMessageBox.StandardButton.Yes:
            self.open_receipt(ticket)

    def open_receipt(self, ticket):
        # shows the appointment receipt
        self.receipt_form = appointment_receipt.ReceiptWindow(self.connection, ticket, self.cnic)
        self.receipt_form.show()

    def view_receipt(self):
        # receipt of the appointment selected in My Appointments
        row = self.tbl_appointments.currentRow()
        if row < 0:
            QMessageBox.information(self, "Receipt", "Please select an appointment first.")
            return
        self.open_receipt(self.tbl_appointments.item(row, 0).text())

    def notify_deactivated_doctors(self):
        # announce upcoming appointments that were cancelled because the doctor was deactivated
        cursor = self.connection.cursor()
        cursor.execute("""SELECT u.full_name, sl.slot_date, sl.start_time
                          FROM APPOINTMENT a
                          JOIN APPOINTMENT_SLOT sl ON sl.slot_id = a.slot_id
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = sl.schedule_id
                          JOIN USERS u ON u.cnic = sc.doctor_id
                          WHERE a.patient_id = ? AND a.status = 'cancelled'
                            AND sl.slot_date >= CAST(GETDATE() AS DATE)
                            AND u.status = 'inactive'
                          ORDER BY sl.slot_date, sl.start_time""", (self.cnic,))
        rows = cursor.fetchall()
        if not rows:
            return

        lines = "\n".join(f"{row[0]} on {row[1].strftime('%d %b %Y')} at {row[2].strftime('%I:%M %p')}"
                          for row in rows)
        QMessageBox.warning(self, "Appointment cancelled",
                            "The following appointment(s) were cancelled because the doctor is no longer available:\n\n"
                            f"{lines}\n\nPlease book a new appointment with another doctor.")

    def load_next_appointment(self):
        # show earliest scheduled appointment from today onward
        today = QDate.currentDate().toPyDate()
        cursor = self.connection.cursor()
        cursor.execute("""SELECT TOP 1 u.full_name, sp.name, sl.slot_date, sl.start_time
                          FROM APPOINTMENT a
                          JOIN APPOINTMENT_SLOT sl ON sl.slot_id = a.slot_id
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = sl.schedule_id
                          JOIN DOCTOR d ON d.doctor_id = sc.doctor_id
                          JOIN USERS u ON u.cnic = d.doctor_id
                          JOIN SPECIALIZATION sp ON sp.specialization_id = d.specialization_id
                          WHERE a.patient_id = ? AND a.status = 'scheduled'
                            AND sl.slot_date >= ?
                          ORDER BY sl.slot_date, sl.start_time""", (self.cnic, today))
        row = cursor.fetchone()

        if row is None:
            self.lbl_next_appt.setText("<b>Next Appointment</b><br><br>No upcoming appointments")
            return

        date_text = row[2].strftime("%d %b %Y")
        time_text = row[3].strftime("%I:%M %p")
        self.lbl_next_appt.setText(
            f"<b>Next Appointment</b><br><br>{row[0]}<br>{row[1]}<br><br>{date_text}<br>{time_text}") #doctor name, specialization, formatted date, formatted time

    def load_my_appointments(self):
        # all appointments of this patient newest first
        cursor = self.connection.cursor()
        cursor.execute("""SELECT a.ticket_number, sl.slot_date, sl.start_time,
                                 u.full_name, sp.name, a.status
                          FROM APPOINTMENT a
                          JOIN APPOINTMENT_SLOT sl ON sl.slot_id = a.slot_id
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = sl.schedule_id
                          JOIN DOCTOR d ON d.doctor_id = sc.doctor_id
                          JOIN USERS u ON u.cnic = d.doctor_id
                          JOIN SPECIALIZATION sp ON sp.specialization_id = d.specialization_id
                          WHERE a.patient_id = ?
                          ORDER BY sl.slot_date DESC, sl.start_time DESC""", (self.cnic,))
        rows = cursor.fetchall()

        self.tbl_appointments.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.tbl_appointments.setItem(r, 0, QtWidgets.QTableWidgetItem(row[0]))
            self.tbl_appointments.setItem(r, 1, QtWidgets.QTableWidgetItem(row[1].strftime("%d %b %Y")))
            self.tbl_appointments.setItem(r, 2, QtWidgets.QTableWidgetItem(row[2].strftime("%I:%M %p")))
            self.tbl_appointments.setItem(r, 3, QtWidgets.QTableWidgetItem(row[3]))
            self.tbl_appointments.setItem(r, 4, QtWidgets.QTableWidgetItem(row[4]))
            self.tbl_appointments.setItem(r, 5, QtWidgets.QTableWidgetItem(row[5]))

    def load_dashboard_cards(self):
        # fills Due Payment, Past Visits and Upcoming Follow-up cards
        cursor = self.connection.cursor()

        # unpaid invoices 
        cursor.execute("""SELECT ISNULL(SUM(i.total_amount), 0), COUNT(*)
                          FROM INVOICE i
                          JOIN CONSULTATION c ON c.consultation_id = i.consultation_id
                          JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                          WHERE a.patient_id = ? AND i.payment_status = 'pending'""", (self.cnic,))
        total, count = cursor.fetchone()
        if count == 0:
            due_text = "Nothing due<br><span style='font-size:9pt;'>You are all paid up</span>"
        else:
            due_text = f"Rs. {total:,.0f}<br><span style='font-size:9pt;'>Pay at the reception desk</span>"
        self.lbl_due.setText(f"<b>Due Payment</b><br><br>{due_text}")

        # number of completed visits
        cursor.execute("SELECT COUNT(*) FROM APPOINTMENT WHERE patient_id = ? AND status = 'completed'",
                       (self.cnic,))
        visits = cursor.fetchone()[0]
        self.lbl_past.setText(f"<p><b>Past Visits</b></p><p style='font-size:24pt;'><b>{visits}</b></p>")

        # nearest pending follow-up
        today = QDate.currentDate().toPyDate()
        cursor.execute("""SELECT TOP 1 f.tentative_date, f.remarks
                          FROM FOLLOW_UP f
                          JOIN CONSULTATION c ON c.consultation_id = f.consultation_id
                          JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                          WHERE a.patient_id = ? AND f.status = 'pending'
                            AND (f.tentative_date IS NULL OR f.tentative_date >= ?)
                          ORDER BY CASE WHEN f.tentative_date IS NULL THEN 1 ELSE 0 END, f.tentative_date""",
                       (self.cnic, today))
        row = cursor.fetchone()
        if row is None:
            follow_text = "No upcoming follow-up"
        else:
            date_text = row[0].strftime("%d %b %Y") if row[0] else "Date to be confirmed"
            remarks = escape(row[1]) if row[1] else ""
            follow_text = f"{date_text}<br><span style='font-size:9pt;'>{remarks}</span>"
        self.lbl_followup.setText(f"<b>Upcoming Follow-up</b><br><br>{follow_text}") 

    def save_profile(self):
        # only emergency contact can be updated
        new_blood = self.cmb_blood_group.currentText()
        if new_blood == "Not set":
            new_blood = None
        ec_name = self.edt_ec_name.text().strip() or None
        ec_phone = self.edt_ec_phone.text().strip() or None

        # valid emergency phone
        if ec_phone is not None:
            digits = ec_phone.replace("-", "").replace(" ", "").replace("+", "")
            if not digits.isdigit() or not 10 <= len(digits) <= 13:
                QMessageBox.warning(self, "Profile", "Please enter a valid emergency phone number.")
                return

        # confirmation only when the blood group box is enabled, meaning it is being set for the first time
        if self.cmb_blood_group.isEnabled() and new_blood is not None:
            answer = QMessageBox.question(
                self, "Confirm blood group",
                f"Are you sure your blood group is {new_blood}?\n"
                "Once saved, it cannot be changed from here.")
            if answer != QMessageBox.StandardButton.Yes:
                return

        cursor = self.connection.cursor()
        try:
            cursor.execute("""UPDATE PATIENT
                              SET blood_group = ISNULL(blood_group, ?),
                                  emergency_contact_name = ?, emergency_contact_phone = ?
                              WHERE patient_id = ?""", (new_blood, ec_name, ec_phone, self.cnic))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            QMessageBox.critical(self, "Database error", f"Your profile was not saved.\n\n{e}")
            return

        QMessageBox.information(self, "Profile", "Your profile has been saved.")
        self.load_profile()

    def cancel_appointment(self):
        # select a row first
        row = self.tbl_appointments.currentRow()
        if row < 0:
            QMessageBox.information(self, "Cancel Appointment", "Please select an appointment first.")
            return
        ticket = self.tbl_appointments.item(row, 0).text()
        status = self.tbl_appointments.item(row, 5).text()
        if status != "scheduled":
            QMessageBox.information(self, "Cancel Appointment", "Only scheduled appointments can be cancelled.")
            return

        # patient confirmation
        answer = QMessageBox.question(self, "Cancel appointment", f"Cancel appointment {ticket}?")
        if answer != QMessageBox.StandardButton.Yes:
            return

        # transaction: appointment -> cancelled + slot -> available again
        cursor = self.connection.cursor()
        try:
            cursor.execute("UPDATE APPOINTMENT SET status = 'cancelled' "
                           "WHERE ticket_number = ? AND patient_id = ? AND status = 'scheduled'",
                           (ticket, self.cnic))
            if cursor.rowcount == 0:       # already cancelled or changed by someone else
                self.connection.rollback()
                QMessageBox.warning(self, "Cancel Appointment", "This appointment can no longer be cancelled.")
                self.load_my_appointments()
                return
            cursor.execute("""UPDATE APPOINTMENT_SLOT SET status = 'available'
                              WHERE slot_id = (SELECT slot_id FROM APPOINTMENT WHERE ticket_number = ?)""",
                           (ticket,))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            QMessageBox.critical(self, "Database error", f"The appointment was not cancelled.\n\n{e}")
            return

        # inform patient + refresh to updated appointments
        QMessageBox.information(self, "Cancelled", f"Appointment {ticket} has been cancelled.")
        self.load_my_appointments()
        self.load_next_appointment()
        self.load_slots()

    def load_billing(self):
        # all invoices 
        cursor = self.connection.cursor()
        cursor.execute("""SELECT i.invoice_id, sl.slot_date, u.full_name, i.total_amount,
                                 i.payment_status, i.paid_at
                          FROM INVOICE i
                          JOIN CONSULTATION c ON c.consultation_id = i.consultation_id
                          JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                          JOIN APPOINTMENT_SLOT sl ON sl.slot_id = a.slot_id
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = sl.schedule_id
                          JOIN USERS u ON u.cnic = sc.doctor_id
                          WHERE a.patient_id = ?
                          ORDER BY sl.slot_date DESC, i.invoice_id DESC""", (self.cnic,))
        rows = cursor.fetchall()

        self.tbl_invoices.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.tbl_invoices.setItem(r, 0, QtWidgets.QTableWidgetItem(f"INV-{row[0]:04d}"))
            self.tbl_invoices.setItem(r, 1, QtWidgets.QTableWidgetItem(row[1].strftime("%d %b %Y")))
            self.tbl_invoices.setItem(r, 2, QtWidgets.QTableWidgetItem(row[2]))
            self.tbl_invoices.setItem(r, 3, QtWidgets.QTableWidgetItem(f"{row[3]:,.0f}"))
            self.tbl_invoices.setItem(r, 4, QtWidgets.QTableWidgetItem(row[4].capitalize()))
            self.tbl_invoices.setItem(r, 5, QtWidgets.QTableWidgetItem(row[5].strftime("%d %b %Y") if row[5] else "-"))

    def load_visits(self):
        # completed visits of this patient, newest first
        cursor = self.connection.cursor()
        cursor.execute("""SELECT a.appointment_id, sl.slot_date, u.full_name, c.diagnosis
                          FROM APPOINTMENT a
                          JOIN APPOINTMENT_SLOT sl ON sl.slot_id = a.slot_id
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = sl.schedule_id
                          JOIN USERS u ON u.cnic = sc.doctor_id
                          LEFT JOIN CONSULTATION c ON c.appointment_id = a.appointment_id
                          WHERE a.patient_id = ? AND a.status = 'completed'
                          ORDER BY sl.slot_date DESC, a.appointment_id DESC""", (self.cnic,))
        rows = cursor.fetchall()

        self.txt_visit_detail.clear()
        self.tbl_visits.clearSelection()
        self.tbl_visits.setRowCount(len(rows))
        for r, row in enumerate(rows):
            date_item = QtWidgets.QTableWidgetItem(row[1].strftime("%d %b %Y"))
            date_item.setData(Qt.ItemDataRole.UserRole, row[0])   # remember the appointment id
            self.tbl_visits.setItem(r, 0, date_item)
            self.tbl_visits.setItem(r, 1, QtWidgets.QTableWidgetItem(row[2]))
            self.tbl_visits.setItem(r, 2, QtWidgets.QTableWidgetItem(row[3] or "-"))

    def show_visit_detail(self):
        # fills the box under the table for the selected visit
        row = self.tbl_visits.currentRow()
        if row < 0 or self.tbl_visits.item(row, 0) is None:
            return
        appointment_id = self.tbl_visits.item(row, 0).data(Qt.ItemDataRole.UserRole)
        cursor = self.connection.cursor()
        text = ""

        # vitals
        cursor.execute("""SELECT temperature_c, systolic_bp, diastolic_bp, heart_rate,
                                 oxygen_saturation, weight_kg, height_cm
                          FROM VITALS WHERE appointment_id = ?""", (appointment_id,))
        vitals = cursor.fetchone()
        text += "<h3>Vitals</h3>"
        if vitals is None:
            text += "<p>No vitals recorded.</p>"
        else:
            pressure = f"{vitals[1]}/{vitals[2]} mmHg" if vitals[1] and vitals[2] else "-"
            text += (f"<p>Temperature: {vitals[0] if vitals[0] is not None else '-'} &deg;C<br>"
                     f"Blood pressure: {pressure}<br>"
                     f"Heart rate: {vitals[3] if vitals[3] is not None else '-'} bpm<br>"
                     f"Oxygen saturation: {vitals[4] if vitals[4] is not None else '-'} %<br>"
                     f"Weight: {vitals[5] if vitals[5] is not None else '-'} kg<br>"
                     f"Height: {vitals[6] if vitals[6] is not None else '-'} cm</p>")

        # consultation: id first, long text columns last
        cursor.execute("""SELECT consultation_id, diagnosis, notes
                          FROM CONSULTATION WHERE appointment_id = ?""", (appointment_id,))
        consult = cursor.fetchone()
        if consult is None:
            text += "<h3>Diagnosis</h3><p>No consultation recorded.</p>"
            self.txt_visit_detail.setHtml(text)
            return
        text += f"<h3>Diagnosis</h3><p>{escape(consult[1] or '-')}</p>"
        if consult[2]:
            text += f"<h3>Doctor's notes</h3><p>{escape(consult[2])}</p>"

        # prescription
        cursor.execute("""SELECT item_name, dosage, frequency, duration, instructions
                          FROM PRESCRIPTION_ITEM WHERE consultation_id = ?
                          ORDER BY prescription_id""", (consult[0],))
        text += "<h3>Prescription</h3>"
        medicines = cursor.fetchall()
        if not medicines:
            text += "<p>No medicines prescribed.</p>"
        for med in medicines:
            med_line = f"<b>{escape(med[0])}</b>"
            details = [x for x in (med[1], med[2], med[3]) if x]
            if details:
                med_line += " - " + ", ".join(escape(x) for x in details)
            if med[4]:
                med_line += f"<br><i>{escape(med[4])}</i>"
            text += f"<p>{med_line}</p>"

        # follow-up
        cursor.execute("""SELECT tentative_date, status, remarks
                          FROM FOLLOW_UP WHERE consultation_id = ?""", (consult[0],))
        text += "<h3>Follow-up</h3>"
        followups = cursor.fetchall()
        if not followups:
            text += "<p>No follow-up needed.</p>"
        for fup in followups:
            fu_date = fup[0].strftime("%d %b %Y") if fup[0] else "Date to be confirmed"
            text += f"<p>{fu_date} ({escape(fup[1])})<br>{escape(fup[2] or '')}</p>"
        self.txt_visit_detail.setHtml(text)

    def load_followups(self):
        # completed (doctor closed it), booked (upcoming appointment with the same doctor),
        # overdue (date passed) or pending
        cursor = self.connection.cursor()
        cursor.execute("""SELECT f.tentative_date, u.full_name,
                                 CASE WHEN f.status <> 'pending' THEN f.status
                                      WHEN EXISTS (SELECT 1
                                                   FROM APPOINTMENT a2
                                                   JOIN APPOINTMENT_SLOT s2 ON s2.slot_id = a2.slot_id
                                                   JOIN DOCTOR_SCHEDULE d2 ON d2.schedule_id = s2.schedule_id
                                                   WHERE a2.patient_id = a.patient_id
                                                     AND d2.doctor_id = sc.doctor_id
                                                     AND a2.status = 'scheduled'
                                                     AND s2.slot_date >= CAST(GETDATE() AS DATE)) THEN 'booked'
                                      WHEN f.tentative_date < CAST(GETDATE() AS DATE) THEN 'overdue'
                                      ELSE 'pending' END,
                                 (SELECT MIN(s3.slot_date)
                                  FROM APPOINTMENT a3
                                  JOIN APPOINTMENT_SLOT s3 ON s3.slot_id = a3.slot_id
                                  JOIN DOCTOR_SCHEDULE d3 ON d3.schedule_id = s3.schedule_id
                                  WHERE a3.patient_id = a.patient_id
                                    AND d3.doctor_id = sc.doctor_id
                                    AND a3.status = 'scheduled'
                                    AND s3.slot_date >= CAST(GETDATE() AS DATE)),
                                 c.diagnosis
                          FROM FOLLOW_UP f
                          JOIN CONSULTATION c ON c.consultation_id = f.consultation_id
                          JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                          JOIN APPOINTMENT_SLOT sl ON sl.slot_id = a.slot_id
                          JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = sl.schedule_id
                          JOIN USERS u ON u.cnic = sc.doctor_id
                          WHERE a.patient_id = ?
                          ORDER BY f.tentative_date DESC""", (self.cnic,))
        rows = cursor.fetchall()

        # overdue first, then pending, then booked, then the finished ones
        order = {'overdue': 0, 'pending': 1, 'booked': 2}
        rows.sort(key=lambda row: order.get(row[2], 3))

        open_count = sum(1 for row in rows if row[2] in ('overdue', 'pending', 'booked'))
        overdue_count = sum(1 for row in rows if row[2] == 'overdue')
        self.lbl_followup_count.setText(
            f"You have {open_count} open follow-up(s), {overdue_count} overdue. "
            "A follow-up is a suggestion from your doctor, so please book a normal appointment to go back.")
        self.tbl_followups.setRowCount(len(rows))
        for r, row in enumerate(rows):
            date_text = row[0].strftime("%d %b %Y") if row[0] else "To be confirmed"
            status_text = row[2].capitalize()
            if row[2] == 'booked' and row[3]:
                status_text += " (" + row[3].strftime("%d %b") + ")"    
            self.tbl_followups.setItem(r, 0, QtWidgets.QTableWidgetItem(date_text))
            self.tbl_followups.setItem(r, 1, QtWidgets.QTableWidgetItem(row[1]))
            self.tbl_followups.setItem(r, 2, QtWidgets.QTableWidgetItem(status_text))
            self.tbl_followups.setItem(r, 3, QtWidgets.QTableWidgetItem(row[4] or ""))

    def load_history(self):
        cursor = self.connection.cursor()
        cursor.execute("""SELECT record_type, title, diagnosed_date, created_at, description
                          FROM MEDICAL_HISTORY
                          WHERE patient_id = ?
                          ORDER BY created_at DESC, history_id DESC""", (self.cnic,))
        rows = cursor.fetchall()

        self.tbl_history.setRowCount(len(rows))
        for r, row in enumerate(rows):
            self.tbl_history.setItem(r, 0, QtWidgets.QTableWidgetItem(row[0].capitalize()))
            self.tbl_history.setItem(r, 1, QtWidgets.QTableWidgetItem(row[1]))
            self.tbl_history.setItem(r, 2, QtWidgets.QTableWidgetItem(row[4] or ""))
            self.tbl_history.setItem(r, 3, QtWidgets.QTableWidgetItem(row[2].strftime("%d %b %Y") if row[2] else ""))
            self.tbl_history.setItem(r, 4, QtWidgets.QTableWidgetItem(row[3].strftime("%d %b %Y")))
            
    def add_history(self):
        record_type = self.cmb_h_type.currentText().lower()  
        title = self.edt_h_title.text().strip()
        description = self.edt_h_desc.text().strip() or None   
        if title == "":
            QMessageBox.warning(self, "Medical History", "Please enter a title.")
            return

        diagnosed = None
        if self.chk_h_date.isChecked():
            diagnosed = self.date_h.date().toPyDate()

        cursor = self.connection.cursor()
        try:
            cursor.execute("""INSERT INTO MEDICAL_HISTORY (patient_id, record_type, title, description, diagnosed_date, created_at)
                              VALUES (?, ?, ?, ?, ?, GETDATE())""",
                           (self.cnic, record_type, title, description, diagnosed))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            QMessageBox.critical(self, "Database error", f"The record was not saved.\n\n{e}")
            return

        # clear form, show new record
        self.edt_h_title.clear()
        self.edt_h_desc.clear()
        self.chk_h_date.setChecked(False)
        self.load_history()
        QMessageBox.information(self, "Medical History", "Your record has been added.")

    def show_dashboard(self):
        self.load_next_appointment()
        self.load_dashboard_cards()
        self.pages.setCurrentWidget(self.page_dashboard)

    def show_book(self):
        self.load_slots()
        self.pages.setCurrentWidget(self.page_book)

    def show_appointments(self):
        self.load_my_appointments()
        self.pages.setCurrentWidget(self.page_appointments)

    def show_records(self):
        self.load_history()
        self.load_visits()
        self.load_followups()
        self.tabs_records.setCurrentIndex(0)   
        self.pages.setCurrentWidget(self.page_records)

    def show_billing(self):
        self.load_billing()
        self.pages.setCurrentWidget(self.page_billing)

    def show_profile(self):
        self.load_profile()
        self.pages.setCurrentWidget(self.page_profile)

    def logout(self):
        self.on_logout()
        self.close()
