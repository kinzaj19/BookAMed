# doctor.py - everything the doctor can do lives here.
# main.py only imports Doctor from this file and opens it after a doctor logs in.
from PyQt6 import QtWidgets, uic
from PyQt6 import QtWidgets, QtCore, uic
from PyQt6.QtWidgets import QTableWidgetItem, QMessageBox

# main.py hands over its database connection right after connecting:
#     doctor.connection = connection
#     doctor.cursor = cursor
connection = None
cursor = None


class Doctor(QtWidgets.QMainWindow):
    def __init__(self,CNIC,name,on_logout):
        # Call the inherited classes __init__ method
        super(Doctor, self).__init__()
        self.CNIC = CNIC
        self.name = name
        self.on_logout = on_logout  # returns to the start screen
        # Load the .ui file
        uic.loadUi('doctor_main.ui', self)
        self.set_name()
        self.set_appointment_count()
        self.upcoming()
        self.complete()
        self.setschedule()
        self.populate_app()
        self.logout.clicked.connect(self.go_back)
        self.follo.clicked.connect(self.open_follow)
        self.pres.clicked.connect(self.open_pres)
        self.pastc.clicked.connect(self.open_past)
        self.consult.clicked.connect(self.open_cons)
        self.phist.clicked.connect(self.open_Hist)

    def set_name(self):
        self.welcome.setText("Good Morning "+self.name)
    
    def set_appointment_count(self):
        sql_query = """select count(*)
                        from DOCTOR_SCHEDULE d, APPOINTMENT_SLOT s
                        where d.schedule_id=s.schedule_id and doctor_id=? and slot_date=CONVERT(DATE, GETDATE()) and status='booked'"""
        cursor.execute(sql_query, (self.CNIC,))
        result=cursor.fetchone()
        self.app.setText(str(result[0]))
    def upcoming(self):
        sql_query = """select count(*)
                        from DOCTOR_SCHEDULE d, APPOINTMENT_SLOT s, APPOINTMENT a
                        where d.schedule_id=s.schedule_id and s.slot_id =a.slot_id and doctor_id=? and slot_date=CONVERT(DATE, GETDATE()) and a.status='scheduled'"""
        cursor.execute(sql_query, (self.CNIC,))
        result=cursor.fetchone()
        self.upcome.setText(str(result[0]))
    def complete(self):
            sql_query = """select count(*)
                            from DOCTOR_SCHEDULE d, APPOINTMENT_SLOT s, APPOINTMENT a
                            where d.schedule_id=s.schedule_id and s.slot_id =a.slot_id and doctor_id=? and slot_date=CONVERT(DATE, GETDATE()) and a.status='completed'"""
            cursor.execute(sql_query, (self.CNIC,))
            result=cursor.fetchone()
            self.comp.setText(str(result[0]))
    def setschedule(self):
        sql_query = """select day_of_week, start_time, end_time
                        from DOCTOR_SCHEDULE 
                        where doctor_id = ?"""
        cursor.execute(sql_query, (self.CNIC,))
        result=cursor.fetchall()
        for i in result:
            self.sched.append(i[0]+": "+str(i[1])+" - "+str(i[2]))
    def populate_app(self):
        sql_query = """select a.appointment_id,a.patient_id,u.full_name, s.slot_date, s.start_time, a.status
                        from DOCTOR_SCHEDULE d, APPOINTMENT_SLOT s, APPOINTMENT a, USERS u
                        where d.schedule_id=s.schedule_id and s.slot_id=a.slot_id and a.patient_id = u.cnic and doctor_id=? and slot_date=CONVERT(DATE, GETDATE()) and a.status != 'cancelled' """
        cursor.execute(sql_query, (self.CNIC,))
        result=cursor.fetchall()
        for row_index, row_data in enumerate(result):
            self.app_table.insertRow(row_index)
            for col_index, cell_data in enumerate(row_data):
                item = QTableWidgetItem(str(cell_data))
                self.app_table.setItem(row_index, col_index, item)
    def get_selected_appointment(self):

        row = self.app_table.currentRow()
        if row == -1:
            QMessageBox.warning(
                self,
                "No Appointment Selected",
                "Please select an appointment first."
            )
            return None
        appointment_id = self.app_table.item(row, 0).text()
        patient_id = self.app_table.item(row, 1).text()
        status = self.app_table.item(row, 5).text().lower()
        return appointment_id, patient_id, status
    def open_follow(self):

        selected = self.get_selected_appointment()

        if selected is None:
            return

        appointment_id, patient_id, status = selected

        if status == "cancelled":
            QMessageBox.warning(
                self, "Warning",
                "Cannot schedule a follow-up for a cancelled appointment."
            )
            return

        if status != "completed":
            QMessageBox.warning(
                self, "Warning",
                "A follow-up can only be scheduled after a consultation."
            )
            return

        # Get consultation ID using appointment ID

        cursor.execute("""
            SELECT consultation_id
            FROM CONSULTATION
            WHERE appointment_id = ?
        """, (appointment_id,))

        consultation = cursor.fetchone()

        if consultation is None:
            QMessageBox.warning(
                self, "Warning",
                "No consultation exists for this appointment."
            )
            return

        consultation_id = consultation[0]

        self.follow1 = Follow(
            self.CNIC,
            self.name,
            consultation_id,
            self.on_logout
        )

        self.follow1.show()
        self.close()
    def open_cons(self):
        selected = self.get_selected_appointment()

        if selected is None:
            return

        appointment_id, patient_id, status = selected

        if status != "scheduled":
            QMessageBox.warning(
                self,
                "Warning",
                "A consultation can only be started for a scheduled appointment."
            )
            return

        self.cons_window = Add_Cons(
            self.CNIC,
            self.name,
            appointment_id,
            self.on_logout
        )

        self.cons_window.show()
        self.close()
    def open_pres(self):
        selected = self.get_selected_appointment()

        if selected is None:
            return

        appointment_id, patient_id, status = selected

        if status != 'completed':
            QMessageBox.warning(self, "Error", "Prescription can only be added after consultation.")
            return

        cursor.execute("""
            SELECT consultation_id
            FROM CONSULTATION
            WHERE appointment_id = ?
        """, (appointment_id,))

        result = cursor.fetchone()

        if result is None:
            QMessageBox.warning(self, "Error", "No consultation found for this appointment.")
            return

        consultation_id = result[0]

        self.prescription_window = Prescription(
            self.CNIC, self.name, consultation_id, self.on_logout
        )
        self.prescription_window.show()
        self.close()
    def open_Hist(self):

        selected = self.get_selected_appointment()

        if selected is None:
            return

        appointment_id, patient_id, status = selected

        self.hist = History(
            self.CNIC,
            self.name,
            patient_id,
            self.on_logout
        )

        self.hist.show()
        self.close()
    def open_past(self):
        self.past= Past_Con(self.CNIC,self.name,self.on_logout)
        self.past.show()
        self.close()
    def go_back(self):
        # Logout button: back to the start screen
        self.on_logout()
        self.close()


class Follow(QtWidgets.QMainWindow):

    def __init__(self, CNIC, name, consultation_id, on_logout):

        super(Follow, self).__init__()

        self.CNIC = CNIC
        self.name = name
        self.consultation_id = consultation_id
        self.on_logout = on_logout

        uic.loadUi('set_followup.ui', self)
        now = QtCore.QDateTime.currentDateTime()
        self.dateTimeEdit.setCalendarPopup(True)
        self.dateTimeEdit.setMinimumDateTime(now)
        self.dateTimeEdit.setDateTime(now.addDays(7))

        self.back.clicked.connect(self.go_back)
        self.pushButton.clicked.connect(self.set_followup)

    def set_followup(self):
        follow_date = self.dateTimeEdit.dateTime()
        remarks = self.plainTextEdit.toPlainText().strip()

        if follow_date <= QtCore.QDateTime.currentDateTime():
            QMessageBox.warning(self, "Invalid Date",
                                "The follow-up date must be in the future.")
            return

        try:
            cursor.execute("""
                INSERT INTO FOLLOW_UP (consultation_id, tentative_date, remarks)
                VALUES (?, ?, ?)
            """, (self.consultation_id, follow_date.toPyDateTime(), remarks or None))
            connection.commit()

        except Exception as e:
            connection.rollback()
            QMessageBox.critical(self, "Database Error", str(e))
            return

        QMessageBox.information(
            self, "Follow-up Set",
            "Follow-up scheduled for " + follow_date.toString("dd MMM yyyy, hh:mm AP") + "."
        )
        self.go_back()

    def go_back(self):

        self.go_back = Doctor(self.CNIC, self.name, self.on_logout)
        self.go_back.show()
        self.close()

class Prescription(QtWidgets.QMainWindow):
    def __init__(self, CNIC, name, consultation_id, on_logout):
        super(Prescription, self).__init__()

        self.CNIC = CNIC
        self.name = name
        self.consultation_id = consultation_id
        self.on_logout = on_logout
        self.items = []   # medicines staged in the table, not yet saved to the database

        uic.loadUi('add_prescription.ui', self)

        self.back.clicked.connect(self.go_back)
        self.add_row.clicked.connect(self.add_to_list)        # add a row to the table
        self.del_row.clicked.connect(self.remove_selected)    # delete the selected row
        self.add_p.clicked.connect(self.add_prescription)     # commit everything
        self.refresh_table()

    def refresh_table(self):
        self.tbl_items.setRowCount(len(self.items))
        for r, item in enumerate(self.items):
            for c, value in enumerate(item):
                self.tbl_items.setItem(r, c, QTableWidgetItem(value))
        n = len(self.items)
        self.lbl_count.setText(f"{n} medicine{'' if n == 1 else 's'} in the list")
        self.add_p.setEnabled(n > 0)
        self.del_row.setEnabled(n > 0)

    def add_to_list(self):
        med_name = self.med_t.text().strip()
        dosage = self.dos.text().strip()
        frequency = self.freq.text().strip()
        duration = self.dur.text().strip()
        instructions = self.inst.text().strip()

        if not med_name or not dosage or not frequency or not duration:
            QMessageBox.warning(
                self, "Missing Information",
                "Please enter medicine name, dosage, frequency and duration."
            )
            return

        self.items.append((med_name, dosage, frequency, duration, instructions))
        self.refresh_table()

        self.med_t.clear()
        self.dos.clear()
        self.freq.clear()
        self.dur.clear()
        self.inst.clear()
        self.med_t.setFocus()

    def remove_selected(self):
        row = self.tbl_items.currentRow()
        if row < 0 or row >= len(self.items):
            QMessageBox.information(self, "Remove", "Select a row to remove first.")
            return
        del self.items[row]
        self.refresh_table()

    def add_prescription(self):
        if not self.items:
            QMessageBox.warning(self, "Prescription", "Add at least one medicine to the list first.")
            return

        try:
            for med_name, dosage, frequency, duration, instructions in self.items:
                cursor.execute("""
                    INSERT INTO PRESCRIPTION_ITEM
                    (consultation_id, item_name, dosage, frequency, duration, instructions)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (self.consultation_id, med_name, dosage, frequency, duration, instructions))

            connection.commit()   # one commit: all medicines are saved together or not at all

        except Exception as e:
            connection.rollback()
            QMessageBox.critical(self, "Database Error", str(e))
            return

        count = len(self.items)
        self.items = []
        self.refresh_table()
        QMessageBox.information(
            self, "Success",
            f"Prescription added with {count} medicine{'' if count == 1 else 's'}."
        )

    def go_back(self):
        if self.items:
            answer = QMessageBox.question(
                self, "Unsaved medicines",
                "You have medicines in the list that were not added. Leave and discard them?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.doctor_window = Doctor(self.CNIC, self.name, self.on_logout)
        self.doctor_window.show()
        self.close()


class PrescriptionList(QtWidgets.QDialog):
    def __init__(self, consultation_id, patient_name, rows, parent=None):
        super(PrescriptionList, self).__init__(parent)
        self.setWindowTitle(f"Prescriptions - Consultation {consultation_id}")
        self.resize(820, 420)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QtWidgets.QLabel(f"Consultation {consultation_id} - {patient_name}")
        title.setStyleSheet("font-size: 13pt; font-weight: bold;")
        layout.addWidget(title)

        headers = ["Medicine", "Dosage", "Frequency", "Duration", "Instructions"]
        table = QtWidgets.QTableWidget(len(rows), len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(38)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                table.setItem(r, c, QTableWidgetItem("" if value is None else str(value)))
        header = table.horizontalHeader()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        layout.addWidget(table)

        close_btn = QtWidgets.QPushButton("Close")
        close_btn.setMinimumHeight(40)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, alignment=QtCore.Qt.AlignmentFlag.AlignRight)


class Past_Con(QtWidgets.QMainWindow):
    def __init__(self, CNIC, name, on_logout):
        super(Past_Con, self).__init__()
        self.CNIC = CNIC
        self.name = name
        self.on_logout = on_logout
        uic.loadUi('past_con.ui', self)
        self.back.clicked.connect(self.go_back)
        self.view_pres.clicked.connect(self.view_prescriptions)
        self.populate_consultations()

    def populate_consultations(self):
        sql_query = """select c.consultation_id, a.patient_id, u.full_name, c.diagnosis, c.notes
                        from CONSULTATION c, APPOINTMENT a, APPOINTMENT_SLOT s, DOCTOR_SCHEDULE d, USERS u
                        where c.appointment_id = a.appointment_id
                          and a.slot_id = s.slot_id
                          and s.schedule_id = d.schedule_id
                          and a.patient_id = u.cnic
                          and d.doctor_id = ?
                        order by c.consultation_id desc"""
        cursor.execute(sql_query, (self.CNIC,))
        result = cursor.fetchall()
        self.app_table.setRowCount(0)
        for row_index, row_data in enumerate(result):
            self.app_table.insertRow(row_index)
            for col_index, cell_data in enumerate(row_data):
                text = "" if cell_data is None else str(cell_data)
                item = QTableWidgetItem(text)
                item.setToolTip(text)   # hover to read long diagnosis / notes
                self.app_table.setItem(row_index, col_index, item)
        self.app_table.resizeColumnsToContents()

    def view_prescriptions(self):
        row = self.app_table.currentRow()
        if row == -1:
            QMessageBox.warning(self, "No Consultation Selected",
                                "Please select a consultation first.")
            return

        consultation_id = self.app_table.item(row, 0).text()
        patient_name = self.app_table.item(row, 2).text()

        cursor.execute("""
            SELECT item_name, dosage, frequency, duration, instructions
            FROM PRESCRIPTION_ITEM
            WHERE consultation_id = ?
        """, (consultation_id,))
        rows = cursor.fetchall()

        if not rows:
            QMessageBox.information(self, "No Prescriptions",
                                    "No prescription has been added for this consultation yet.")
            return

        dialog = PrescriptionList(consultation_id, patient_name, rows, self)
        dialog.exec()

    def go_back(self):
        self.go_back = Doctor(self.CNIC, self.name, self.on_logout)
        self.go_back.show()
        self.close()

class Add_Cons(QtWidgets.QMainWindow):
    def __init__(self, CNIC, name, appointment_id, on_logout):
        # Call the inherited classes __init__ method
        super(Add_Cons, self).__init__()

        # Load the .ui file
        self.CNIC=CNIC
        self.name=name
        self.app1=appointment_id
        self.on_logout=on_logout
        uic.loadUi('consultation.ui', self)
        self.back.clicked.connect(self.go_back)
        self.sett.clicked.connect(self.complete_consultation)

    def complete_consultation(self):

        dia_text = self.dia_t.toPlainText()
        rem_text = self.rem_t.toPlainText()

        if dia_text.strip() == "" or rem_text.strip() == "":
            QMessageBox.information(
                self,
                "Warning",
                "Please enter all fields."
            )
            return

        try:


            cursor.execute("""
                SELECT a.status
                FROM APPOINTMENT a
                JOIN APPOINTMENT_SLOT s
                    ON a.slot_id = s.slot_id
                JOIN DOCTOR_SCHEDULE d
                    ON s.schedule_id = d.schedule_id
                WHERE a.appointment_id = ?
                AND d.doctor_id = ?
            """, (self.app1, self.CNIC))

            appointment = cursor.fetchone()

            if appointment is None:
                raise Exception("Appointment not found or does not belong to this doctor.")

            if appointment[0].lower() != 'scheduled':
                raise Exception("This appointment has already been completed or is not available.")

            # Insert consultation

            cursor.execute("""
                INSERT INTO CONSULTATION
                    (appointment_id, notes, diagnosis)
                OUTPUT INSERTED.consultation_id
                VALUES (?, ?, ?)
            """, (
                self.app1,
                rem_text,
                dia_text
            ))

            consultation_id = cursor.fetchone()[0]

            # Get doctor's consultation fee

            cursor.execute("""
                SELECT consultation_fee
                FROM DOCTOR
                WHERE doctor_id = ?
            """, (self.CNIC,))

            doctor = cursor.fetchone()

            if doctor is None:
                raise Exception("Doctor not found.")

            amount = doctor[0]

            # Generate invoice

            cursor.execute("""
                INSERT INTO INVOICE
                    (consultation_id, total_amount, payment_status)
                VALUES (?, ?, ?)
            """, (
                consultation_id,
                amount,
                'pending'
            ))

            # Update appointment status

            cursor.execute("""
                UPDATE APPOINTMENT
                SET status = 'completed'
                WHERE appointment_id = ?
                AND status = 'scheduled'
            """, (self.app1,))

            if cursor.rowcount != 1:
                raise Exception("Appointment status could not be updated.")

            # close this patient's earlier pending follow-ups with this doctor
            cursor.execute("""
                UPDATE f
                SET f.status = 'completed'
                FROM FOLLOW_UP f
                JOIN CONSULTATION c ON c.consultation_id = f.consultation_id
                JOIN APPOINTMENT a ON a.appointment_id = c.appointment_id
                JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                JOIN DOCTOR_SCHEDULE d ON d.schedule_id = s.schedule_id
                WHERE f.status = 'pending'
                  AND d.doctor_id = ?
                  AND c.consultation_id <> ?
                  AND a.patient_id = (SELECT patient_id FROM APPOINTMENT WHERE appointment_id = ?)
            """, (self.CNIC, consultation_id, self.app1))

            connection.commit()

            QMessageBox.information(
                self,
                "Success",
                "Consultation completed successfully!"
            )

        except Exception as e:

            connection.rollback()

            QMessageBox.critical(
                self,
                "Transaction Failed",
                str(e)
            )
        
    def go_back(self):
        self.go_back = Doctor(self.CNIC,self.name,self.on_logout)
        self.go_back.show()
        self.close()


class History(QtWidgets.QMainWindow):
    def __init__(self,dCNIC,name,pCNIC,on_logout):
        # Call the inherited classes __init__ method
        super(History, self).__init__()
        self.d=dCNIC
        self.p=pCNIC
        self.n=name
        self.on_logout=on_logout
        # Load the .ui file
        uic.loadUi('history.ui', self)
        self.back.clicked.connect(self.go_back)
        self.populate_hist()
        self.populate_vit()
    def populate_hist(self):
            sql_query = """select record_type,title,description,diagnosed_date
                            from MEDICAL_HISTORY
                            where patient_id = ? """
            cursor.execute(sql_query, (self.p,))
            result=cursor.fetchall()
            for row_index, row_data in enumerate(result):
                self.hist.insertRow(row_index)
                for col_index, cell_data in enumerate(row_data):
                    item = QTableWidgetItem(str(cell_data))
                    self.hist.setItem(row_index, col_index, item)
    def populate_vit(self):
                sql_query = """select temperature_c,systolic_bp,diastolic_bp,heart_rate,oxygen_saturation,weight_kg,height_cm, recorded_at
                                from VITALS v,APPOINTMENT a
                                where a.appointment_id=v.appointment_id and patient_id=?
                                order by recorded_at desc"""
                cursor.execute(sql_query, (self.p,))
                result=cursor.fetchall()
                for row_index, row_data in enumerate(result):
                    self.vit.insertRow(row_index)
                    for col_index, cell_data in enumerate(row_data):
                        item = QTableWidgetItem(str(cell_data))
                        self.vit.setItem(row_index, col_index, item)
    def go_back(self):
        self.go_back = Doctor(self.d,self.n,self.on_logout)
        self.go_back.show()
        self.close()
