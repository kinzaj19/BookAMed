# admin.py - everything the admin can do lives here.
# main.py only imports Admin from this file and opens it after an admin logs in.
from datetime import datetime, date, time, timedelta

import pyodbc
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QMessageBox, QTableWidgetItem

# main.py hands over its database connection right after connecting:
#     admin.connection = connection
#     admin.cursor = cursor
connection = None
cursor = None

SLOT_MINUTES = 30      # length of one bookable appointment slot
DAYS_AHEAD = 28        # how many days of slots are created when a schedule is saved
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]



class Admin(QtWidgets.QMainWindow):
    def __init__(self, on_logout, admin_cnic):
        super(Admin, self).__init__()
        self.on_logout = on_logout  # returns to the start screen
        self.admin_cnic = admin_cnic

        uic.loadUi('admin_main.ui', self)
        self.logout.clicked.connect(self.go_back)
        self.add.clicked.connect(self.open_add_employee)
        self.set.clicked.connect(self.open_schedule)
        self.deactive.clicked.connect(self.toggle_status)
        self.pp.clicked.connect(self.open_pending)
        self.show_inactive.stateChanged.connect(self.load_employees)
        self.tableWidget.itemSelectionChanged.connect(self.update_toggle_text)

        self.load_stats()
        self.load_employees()


    def scalar(self, query):
        cursor.execute(query)
        value = cursor.fetchone()[0]
        return value if value is not None else 0

    def load_stats(self):
        self.stat_doctors.setText(str(self.scalar(
            "SELECT COUNT(*) FROM DOCTOR WHERE status = 'active'")))
        self.stat_patients.setText(str(self.scalar("SELECT COUNT(*) FROM PATIENT")))
        self.stat_today.setText(str(self.scalar(
            """SELECT COUNT(*)
               FROM APPOINTMENT a
               JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
               WHERE s.slot_date = CONVERT(DATE, GETDATE()) AND a.status != 'cancelled'""")))
        self.stat_pending.setText(str(self.scalar(
            "SELECT COUNT(*) FROM INVOICE WHERE payment_status = 'pending'")))
        revenue = self.scalar(
            "SELECT SUM(total_amount) FROM INVOICE WHERE payment_status = 'paid'")
        self.stat_revenue.setText(f"Rs {float(revenue):,.0f}")

    
    def load_employees(self):
        only_active = "" if self.show_inactive.isChecked() else "AND u.status = 'active'"
        cursor.execute(f"""
            SELECT u.cnic, u.full_name, 'Doctor' AS role, sp.name AS specialization, u.phone, u.status
            FROM DOCTOR d
            JOIN USERS u ON u.cnic = d.doctor_id
            LEFT JOIN SPECIALIZATION sp
                ON sp.specialization_id = d.specialization_id
            WHERE 1 = 1 {only_active}

            UNION ALL

            SELECT u.cnic, u.full_name, 'Receptionist', '-', u.phone, u.status
            FROM USERS u
            WHERE u.role = 'receptionist' {only_active}

            ORDER BY role, full_name;
        """)
        rows = cursor.fetchall()

        self.tableWidget.setRowCount(0)
        for row_index, row_data in enumerate(rows):
            self.tableWidget.insertRow(row_index)
            for col_index, cell in enumerate(row_data):
                text = "" if cell is None else str(cell)
                if col_index == 5:
                    text = text.capitalize()
                self.tableWidget.setItem(row_index, col_index, QTableWidgetItem(text))
        self.update_toggle_text()

    def selected_employee(self):
        """(cnic, name, role, status) of the highlighted row, or None."""
        row = self.tableWidget.currentRow()
        if row < 0 or self.tableWidget.item(row, 0) is None:
            QMessageBox.information(self, "Select an employee",
                                    "Please click an employee in the table first.")
            return None
        cell = lambda c: self.tableWidget.item(row, c).text()
        return cell(0), cell(1), cell(2), cell(5).lower()

    def update_toggle_text(self):
        row = self.tableWidget.currentRow()
        if row >= 0 and self.tableWidget.item(row, 5) is not None \
                and self.tableWidget.item(row, 5).text().lower() == "inactive":
            self.deactive.setText("Activate (selected)")
        else:
            self.deactive.setText("Deactivate / Activate (selected)")

   
    def toggle_status(self):
        chosen = self.selected_employee()
        if chosen is None:
            return
        cnic, name, role, status = chosen
        new_status = "inactive" if status == "active" else "active"

        upcoming = 0
        if new_status == "inactive" and role == "Doctor":
            cursor.execute("""SELECT COUNT(*)
                              FROM APPOINTMENT a
                              JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                              JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                              WHERE sc.doctor_id = ? AND a.status = 'scheduled'
                                AND s.slot_date >= CONVERT(DATE, GETDATE())""", (cnic,))
            upcoming = cursor.fetchone()[0]

        verb = "Deactivate" if new_status == "inactive" else "Activate"
        question = f"{verb} {name} ({role})?"
        if new_status == "inactive" and role == "Doctor":
            question += (f"\n\nAll {upcoming} upcoming appointment(s) for this doctor will be "
                         "cancelled and their current schedule closed. After reactivating, "
                         "a new schedule has to be set.")
        answer = QMessageBox.question(self, f"Confirm {verb.lower()}ion", question)
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            if role == "Doctor" and new_status == "inactive":
                cursor.execute("""UPDATE a SET a.status = 'cancelled'
                                  FROM APPOINTMENT a
                                  JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                                  JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                                  WHERE sc.doctor_id = ? AND a.status = 'scheduled'
                                    AND s.slot_date >= CONVERT(DATE, GETDATE())""", (cnic,))
                cursor.execute("""UPDATE s SET s.status = 'cancelled'
                                  FROM APPOINTMENT_SLOT s
                                  JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                                  WHERE sc.doctor_id = ? AND s.slot_date >= CONVERT(DATE, GETDATE())""",
                               (cnic,))
                cursor.execute("UPDATE DOCTOR_SCHEDULE SET is_active = 0 WHERE doctor_id = ?", (cnic,))
            cursor.execute("UPDATE USERS SET status = ? WHERE cnic = ?", (new_status, cnic))
            if role == "Doctor":  # booking screens look at DOCTOR.status
                cursor.execute("UPDATE DOCTOR SET status = ? WHERE doctor_id = ?",
                               (new_status, cnic))
            connection.commit()
        except pyodbc.Error as error:
            connection.rollback()
            QMessageBox.warning(self, "Error", f"Could not update status:\n{error}")
            return

        if upcoming:
            QMessageBox.information(self, "Done", f"{name} deactivated. {upcoming} appointment(s) cancelled.")

        self.load_stats()
        self.load_employees()

    
    def open_add_employee(self):
        self.next_window = AddEmployee(self.on_logout, self.admin_cnic)
        self.next_window.show()
        self.close()

    def open_schedule(self):
        chosen = self.selected_employee()
        if chosen is None:
            return
        cnic, name, role, status = chosen
        if role != "Doctor":
            QMessageBox.information(self, "Set schedule", "Schedules can only be set for doctors.")
            return
        if status != "active":
            QMessageBox.information(self, "Set schedule",
                                    "This doctor is deactivated. Activate them first.")
            return
        self.next_window = Schedule(self.on_logout, self.admin_cnic, cnic, name)
        self.next_window.show()
        self.close()

    def open_pending(self):
        self.next_window = Pending(self.on_logout, self.admin_cnic)
        self.next_window.show()
        self.close()

    def go_back(self):
        # Logout button: back to the start screen
        self.on_logout()
        self.close()



class AddEmployee(QtWidgets.QMainWindow):
    def __init__(self, on_logout, admin_cnic):
        super(AddEmployee, self).__init__()
        self.on_logout = on_logout
        self.admin_cnic = admin_cnic

        uic.loadUi('add_employee.ui', self)
        self.gender.addItems(["Male", "Female"])
        self.role.addItems(["Doctor", "Receptionist"])
        self.load_specializations()
        self.role.currentIndexChanged.connect(self.update_role_fields)
        self.update_role_fields()

        self.sign.clicked.connect(self.add_employee)
        self.back.clicked.connect(self.go_back)

    def load_specializations(self):
        self.specialization.clear()
        self.specialization.addItem("Select Specialization", None)
        cursor.execute("SELECT specialization_id, name FROM SPECIALIZATION ORDER BY name")
        for row in cursor.fetchall():
            self.specialization.addItem(row[1], row[0])

    def update_role_fields(self):
        # specialization + fee only apply to doctors
        is_doctor = self.role.currentText() == "Doctor"
        for widget in (self.lbl_spec, self.specialization, self.lbl_fee, self.fee):
            widget.setVisible(is_doctor)

    def add_employee(self):
        full_name = self.Name.text().strip()
        cnic = self.cnic.text().strip()
        email = self.email.text().strip()
        phone = self.phone.text().strip()
        gender = self.gender.currentText()
        dob = self.dob.date().toString("yyyy-MM-dd")
        password = self.fpass.text()
        role = self.role.currentText()
        is_doctor = role == "Doctor"

        if not (full_name and cnic and email and phone):
            QMessageBox.information(self, "Warning", "Enter all fields")
            return
        if not (cnic.isdigit() and len(cnic) == 13):
            QMessageBox.information(self, "Warning", "CNIC must be exactly 13 digits")
            return
        if "@" not in email or "." not in email:
            QMessageBox.information(self, "Warning", "Enter a valid email address")
            return
        if not (phone.isdigit() and len(phone) == 11):
            QMessageBox.information(self, "Warning", "Phone must be 11 digits, e.g. 03XXXXXXXXX")
            return
        if password != self.cpass.text() or len(password) < 8:
            QMessageBox.information(self, "Warning",
                                    "Both passwords must match and be at least 8 characters")
            return

        specialization_id = None
        fee = None
        if is_doctor:
            specialization_id = self.specialization.currentData()
            if specialization_id is None:
                QMessageBox.information(self, "Warning", "Select a specialization")
                return
            try:
                fee = float(self.fee.text())
                if fee <= 0:
                    raise ValueError
            except ValueError:
                QMessageBox.information(self, "Warning", "Consultation fee must be a positive number")
                return

        try:
            cursor.execute("""INSERT INTO USERS
                              ([cnic], [full_name], [date_of_birth], [gender], [email], [phone],
                               [password], [role], [created_at], [created_by])
                              VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                           (cnic, full_name, dob, gender, email, phone, password,
                            role.lower(), datetime.now(), self.admin_cnic))
            if is_doctor:
                cursor.execute("""INSERT INTO DOCTOR (doctor_id, specialization_id, consultation_fee, status)
                                  VALUES (?, ?, ?, 'active')""", (cnic, specialization_id, fee))
            connection.commit()
        except pyodbc.IntegrityError:
            connection.rollback()
            QMessageBox.warning(self, "Warning", "This CNIC or email is already registered")
            return
        except pyodbc.Error as error:
            connection.rollback()
            QMessageBox.warning(self, "Error", f"Could not add {role.lower()}:\n{error}")
            return

        QMessageBox.information(self, "Success", f"{role} added successfully")
        self.go_back()

    def go_back(self):
        self.admin_window = Admin(self.on_logout, self.admin_cnic)
        self.admin_window.show()
        self.close()



class Schedule(QtWidgets.QMainWindow):
    def __init__(self, on_logout, admin_cnic, doctor_cnic, doctor_name):
        super(Schedule, self).__init__()
        self.on_logout = on_logout
        self.admin_cnic = admin_cnic
        self.doctor_cnic = doctor_cnic

        uic.loadUi('schedule_doctor.ui', self)
        self.lineEdit.setText(doctor_name)
        self.lineEdit_2.setText(doctor_cnic)
        self.lineEdit.setReadOnly(True)
        self.lineEdit_2.setReadOnly(True)

        # start / end time combo boxes (every 30 minutes, 06:00 - 23:30)
        for combo in (self.comboBox, self.comboBox_2):
            combo.clear()
            for hour in range(6, 24):
                for minute in (0, 30):
                    combo.addItem(time(hour, minute).strftime("%I:%M %p"), hour * 60 + minute)
        self.comboBox.setCurrentIndex(self.comboBox.findData(9 * 60))
        self.comboBox_2.setCurrentIndex(self.comboBox_2.findData(17 * 60))

        self.day_boxes = [self.checkBox, self.checkBox_2, self.checkBox_3, self.checkBox_4,
                          self.checkBox_5, self.checkBox_6, self.checkBox_7]  # Mon..Sun
        self.load_current_schedule()

        self.pushButton.clicked.connect(self.save_schedule)
        self.back.clicked.connect(self.go_back)

    def load_current_schedule(self):
        cursor.execute("""SELECT day_of_week, start_time, end_time
                          FROM DOCTOR_SCHEDULE WHERE doctor_id = ? AND is_active = 1""", (self.doctor_cnic,))
        rows = cursor.fetchall()
        for day, start, end in rows:
            if day in WEEKDAYS:
                self.day_boxes[WEEKDAYS.index(day)].setChecked(True)
        if rows:
            start, end = rows[0][1], rows[0][2]
            self.comboBox.setCurrentIndex(max(self.comboBox.findData(start.hour * 60 + start.minute), 0))
            self.comboBox_2.setCurrentIndex(max(self.comboBox_2.findData(end.hour * 60 + end.minute), 0))

    def save_schedule(self):
        start = time(*divmod(self.comboBox.currentData(), 60))
        end = time(*divmod(self.comboBox_2.currentData(), 60))
        chosen_days = [d for d, box in zip(WEEKDAYS, self.day_boxes) if box.isChecked()]

        if start >= end:
            QMessageBox.information(self, "Warning", "End time must be after start time")
            return
        if not chosen_days:
            QMessageBox.information(self, "Warning", "Select at least one working day")
            return

        kept_days = []
        try:
            cursor.execute("""SELECT schedule_id, day_of_week FROM DOCTOR_SCHEDULE
                              WHERE doctor_id = ? AND is_active = 1""", (self.doctor_cnic,))
            existing = {day: sid for sid, day in cursor.fetchall()}

            # 1) days that are no longer worked: drop free slots, drop the day if nothing references it
            for day, schedule_id in existing.items():
                if day in chosen_days:
                    continue
                cursor.execute("""DELETE FROM APPOINTMENT_SLOT
                                  WHERE schedule_id = ? AND status = 'available'
                                    AND slot_date >= CONVERT(DATE, GETDATE())""", (schedule_id,))
                cursor.execute("SELECT COUNT(*) FROM APPOINTMENT_SLOT WHERE schedule_id = ?", (schedule_id,))
                if cursor.fetchone()[0] == 0:
                    cursor.execute("DELETE FROM DOCTOR_SCHEDULE WHERE schedule_id = ?", (schedule_id,))
                else:
                    kept_days.append(day)  # has past/booked slots, so the row has to stay

            # 2) worked days: insert or update the schedule row
            schedule_ids = {}
            for day in chosen_days:
                if day in existing:
                    schedule_ids[day] = existing[day]
                    cursor.execute("""UPDATE DOCTOR_SCHEDULE SET start_time = ?, end_time = ?
                                      WHERE schedule_id = ?""", (start, end, existing[day]))
                    # free future slots may have the old hours: rebuild them
                    cursor.execute("""DELETE FROM APPOINTMENT_SLOT
                                      WHERE schedule_id = ? AND status = 'available'
                                        AND slot_date >= CONVERT(DATE, GETDATE())""", (existing[day],))
                else:
                    cursor.execute("""INSERT INTO DOCTOR_SCHEDULE (doctor_id, day_of_week, start_time, end_time)
                                      OUTPUT INSERTED.schedule_id
                                      VALUES (?, ?, ?, ?)""", (self.doctor_cnic, day, start, end))
                    schedule_ids[day] = cursor.fetchone()[0]

            # 3) create bookable slots for the coming weeks
            created = 0
            today = date.today()
            for offset in range(DAYS_AHEAD + 1):
                slot_date = today + timedelta(days=offset)
                day_name = WEEKDAYS[slot_date.weekday()]
                if day_name not in schedule_ids:
                    continue
                current = datetime.combine(slot_date, start)
                finish = datetime.combine(slot_date, end)
                while current + timedelta(minutes=SLOT_MINUTES) <= finish:
                    cursor.execute("""SELECT 1 FROM APPOINTMENT_SLOT
                                      WHERE schedule_id = ? AND slot_date = ? AND start_time = ?""",
                                   (schedule_ids[day_name], slot_date, current.time()))
                    if cursor.fetchone() is None:
                        cursor.execute("""INSERT INTO APPOINTMENT_SLOT (schedule_id, slot_date, start_time, status)
                                          VALUES (?, ?, ?, 'available')""",
                                       (schedule_ids[day_name], slot_date, current.time()))
                        created += 1
                    current += timedelta(minutes=SLOT_MINUTES)

            connection.commit()
        except pyodbc.Error as error:
            connection.rollback()
            QMessageBox.warning(self, "Error", f"Could not save schedule:\n{error}")
            return

        message = f"Schedule saved. {created} new slot(s) created for the next {DAYS_AHEAD} days."
        if kept_days:
            message += ("\n\nKept (existing appointments): " + ", ".join(kept_days))
        QMessageBox.information(self, "Success", message)
        self.go_back()

    def go_back(self):
        self.admin_window = Admin(self.on_logout, self.admin_cnic)
        self.admin_window.show()
        self.close()



class Pending(QtWidgets.QMainWindow):
    def __init__(self, on_logout, admin_cnic):
        super(Pending, self).__init__()
        self.on_logout = on_logout
        self.admin_cnic = admin_cnic

        uic.loadUi('pending.ui', self)
        self.back.clicked.connect(self.go_back)

    def go_back(self):
        self.admin_window = Admin(self.on_logout, self.admin_cnic)
        self.admin_window.show()
        self.close()