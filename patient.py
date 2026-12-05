from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QMessageBox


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
        self.date_edit.setMinimumDate(today) #earlier dates cannot chosen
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

        # starting data
        self.load_specializations()
        self.load_slots()
        self.load_next_appointment()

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
        self.edt_gender.setText(row[3] or "")  # or: shows blank when the value is empty
        self.edt_email.setText(row[4] or "")
        self.edt_phone.setText(row[5] or "")

        index = self.cmb_blood_group.findText(row[6] or "Not set")
        self.cmb_blood_group.setCurrentIndex(max(index, 0))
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
                              WHERE d1.specialization_id = ? AND d1.status = 'active'
                              ORDER BY u1.full_name""", (spec_id,))
            for row in cursor.fetchall():
                self.cmb_doctor.addItem(row[1], row[0]) # name, doctor_id
        self.cmb_doctor.blockSignals(False)
        self.load_slots() #doctor list changed, update slots shown


    def load_slots(self):
        if self.frame_slots.layout() is None:
            for child in self.frame_slots.findChildren(QtWidgets.QRadioButton):
                child.setParent(None)
                child.deleteLater()
            QtWidgets.QGridLayout(self.frame_slots)
        layout = self.frame_slots.layout()

        while layout.count():
            widget = layout.takeAt(0).widget()
            widget.setParent(None)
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
                          WHERE sc.doctor_id = ? AND s.slot_date = ?
                            AND s.status IN ('available', 'booked')
                          ORDER BY s.start_time""", (doctor_id, slot_date))
        rows = cursor.fetchall()
        if not rows:
            layout.addWidget(QtWidgets.QLabel("No slots on this date"), 0, 0)
            return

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

        # ask patient's confirmation
        answer = QMessageBox.question(
            self, "Confirm appointment",
            f"Book the {slot_text} slot with {self.cmb_doctor.currentText()}?")
        if answer != QMessageBox.StandardButton.Yes:
            return

        # save booking 
        slot_date = self.date_edit.date().toPyDate()
        ticket = f"T-{slot_date:%Y%m%d}-{slot_id:05d}"
        cursor = self.connection.cursor()
        try:
            cursor.execute("UPDATE APPOINTMENT_SLOT SET status = 'booked' "
                           "WHERE slot_id = ? AND status = 'available'", (slot_id,))
            if cursor.rowcount == 0:
                self.connection.rollback()
                QMessageBox.warning(self, "Book Appointment",
                                    "Sorry, this slot was just taken. Please choose another one.")
                self.load_slots()
                return
            cursor.execute("""INSERT INTO APPOINTMENT (ticket_number, slot_id, patient_id, status, created_at)
                              VALUES (?, ?, ?, 'scheduled', GETDATE())""", (ticket, slot_id, self.cnic))
            self.connection.commit()
        except Exception as e:
            self.connection.rollback()
            QMessageBox.critical(self, "Database error", f"The appointment was not saved.\n\n{e}")
            return

        # inform patient + refresh the slots
        QMessageBox.information(self, "Booked", f"Your appointment is confirmed.\nTicket number: {ticket}")
        self.load_slots()
        self.load_next_appointment()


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
        self.tbl_appointments.setColumnWidth(0, 150)   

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
        self.tbl_history.setColumnWidth(1, 160)   # title
        self.tbl_history.setColumnWidth(2, 260)   # description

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
        self.pages.setCurrentWidget(self.page_dashboard)

    def show_book(self):
        self.pages.setCurrentWidget(self.page_book)

    def show_appointments(self):
        self.load_my_appointments()
        self.pages.setCurrentWidget(self.page_appointments)

    def show_records(self):
        self.load_history()
        self.pages.setCurrentWidget(self.page_records)

    def show_billing(self):
        self.pages.setCurrentWidget(self.page_billing)

    def show_profile(self):
        self.load_profile()
        self.pages.setCurrentWidget(self.page_profile)

    def logout(self):
        self.on_logout()
        self.close()
