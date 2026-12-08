from datetime import datetime, date, time, timedelta

import pyodbc
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QHeaderView, QMessageBox, QTableWidgetItem


connection = None
cursor = None

SLOT_MINUTES = 30
DAYS_AHEAD = 28

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday",
            "Friday", "Saturday", "Sunday"]


class Admin(QtWidgets.QMainWindow):

    def __init__(self, on_logout, admin_cnic):
        super(Admin, self).__init__()

        self.on_logout = on_logout
        self.admin_cnic = admin_cnic

        uic.loadUi('admin_main.ui', self)

        self.logout.clicked.connect(self.go_back)
        self.add.clicked.connect(self.open_add_employee)
        self.set.clicked.connect(self.open_schedule)
        self.deactive.clicked.connect(self.toggle_status)
        self.revenue_btn.clicked.connect(self.open_revenue)

        self.show_inactive.stateChanged.connect(self.load_employees)
        self.search_box.textChanged.connect(self.load_employees)

        self.tableWidget.itemSelectionChanged.connect(self.update_toggle_text)

        self.load_stats()
        self.load_employees()


    def load_stats(self):

        cursor.execute("""
            SELECT COUNT(*)
            FROM DOCTOR d
            JOIN USERS u ON d.doctor_id = u.cnic
            WHERE u.status = 'active'
        """)

        doctors = cursor.fetchone()[0]
        self.stat_doctors.setText(str(doctors))


        cursor.execute("SELECT COUNT(*) FROM PATIENT")

        patients = cursor.fetchone()[0]
        self.stat_patients.setText(str(patients))


        cursor.execute("""
            SELECT COUNT(*)
            FROM APPOINTMENT a
            JOIN APPOINTMENT_SLOT s ON a.slot_id = s.slot_id
            WHERE s.slot_date = CONVERT(DATE, GETDATE())
            AND a.status != 'cancelled'
        """)

        appointments = cursor.fetchone()[0]
        self.stat_today.setText(str(appointments))


        cursor.execute("""
            SELECT SUM(total_amount)
            FROM INVOICE
            WHERE payment_status = 'paid'
        """)

        revenue = cursor.fetchone()[0]

        if revenue is None:
            revenue = 0

        self.stat_revenue.setText(f"Rs {float(revenue):,.0f}")


    def load_employees(self, *args):

        search = "%"+self.search_box.text().strip() + "%"

        if self.show_inactive.isChecked():

            cursor.execute("""
                SELECT cnic, full_name, role, specialization, phone, status
                FROM
                (
                    SELECT u.cnic, u.full_name, 'Doctor' AS role,
                           sp.name AS specialization, u.phone, u.status
                    FROM USERS u
                    JOIN DOCTOR d ON u.cnic = d.doctor_id
                    LEFT JOIN SPECIALIZATION sp
                        ON d.specialization_id = sp.specialization_id
                    WHERE u.role = 'doctor'

                    UNION ALL

                    SELECT cnic, full_name, 'Receptionist',
                           '-', phone, status
                    FROM USERS
                    WHERE role = 'receptionist'
                ) AS employees
                WHERE full_name LIKE ?
                OR cnic LIKE ?
                OR status LIKE ?
                OR specialization LIKE ?
                ORDER BY role, full_name
            """, (search, search, search, search))

        else:

            cursor.execute("""
                SELECT cnic, full_name, role, specialization, phone, status
                FROM
                (
                    SELECT u.cnic, u.full_name, 'Doctor' AS role,
                           sp.name AS specialization, u.phone, u.status
                    FROM USERS u
                    JOIN DOCTOR d ON u.cnic = d.doctor_id
                    LEFT JOIN SPECIALIZATION sp
                        ON d.specialization_id = sp.specialization_id
                    WHERE u.role = 'doctor'

                    UNION ALL

                    SELECT cnic, full_name, 'Receptionist',
                           '-', phone, status
                    FROM USERS
                    WHERE role = 'receptionist'
                ) AS employees
                WHERE (
                    full_name LIKE ?
                    OR cnic LIKE ?
                    OR status LIKE ?
                    OR specialization LIKE ?
                )
                AND status = 'active'
                ORDER BY role, full_name
            """, (search, search, search, search))


        rows = cursor.fetchall()

        self.tableWidget.setRowCount(0)

        for row_index, row in enumerate(rows):

            self.tableWidget.insertRow(row_index)

            for col_index, value in enumerate(row):

                if value is None:
                    value = ""

                if col_index == 5:
                    value = str(value).capitalize()

                self.tableWidget.setItem(
                    row_index,
                    col_index,
                    QTableWidgetItem(str(value))
                )

        self.update_toggle_text()


    def selected_employee(self):

        row = self.tableWidget.currentRow()

        if row < 0:
            QMessageBox.information(
                self,
                "Select an employee",
                "Please click an employee in the table first."
            )
            return None

        cnic = self.tableWidget.item(row, 0).text()
        name = self.tableWidget.item(row, 1).text()
        role = self.tableWidget.item(row, 2).text()
        status = self.tableWidget.item(row, 5).text().lower()

        return cnic, name, role, status


    def update_toggle_text(self):

        row = self.tableWidget.currentRow()

        if row >= 0 and self.tableWidget.item(row, 5) is not None:

            status = self.tableWidget.item(row, 5).text().lower()

            if status == "inactive":
                self.deactive.setText("Activate (selected)")
            else:
                self.deactive.setText("Deactivate / Activate (selected)")

        else:
            self.deactive.setText("Deactivate / Activate (selected)")


    def toggle_status(self):

        chosen = self.selected_employee()

        if chosen is None:
            return

        cnic, name, role, status = chosen

        if status == "active":
            new_status = "inactive"
            verb = "Deactivate"
        else:
            new_status = "active"
            verb = "Activate"

        upcoming = 0

        if new_status == "inactive" and role == "Doctor":

            cursor.execute("""
                SELECT COUNT(*)
                FROM APPOINTMENT a
                JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                WHERE sc.doctor_id = ?
                AND a.status = 'scheduled'
                AND s.slot_date >= CONVERT(DATE, GETDATE())
            """, (cnic,))

            upcoming = cursor.fetchone()[0]

        question = f"{verb} {name} ({role})?"

        if new_status == "inactive" and role == "Doctor":

            question += (
                f"\n\nAll {upcoming} upcoming appointment(s) for this doctor "
                "will be cancelled and their current schedule closed. "
                "After reactivating, a new schedule has to be set."
            )

        answer = QMessageBox.question(
            self,
            f"Confirm {verb}",
            question
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:

            if role == "Doctor" and new_status == "inactive":

                cursor.execute("""
                    UPDATE a
                    SET a.status = 'cancelled'
                    FROM APPOINTMENT a
                    JOIN APPOINTMENT_SLOT s ON s.slot_id = a.slot_id
                    JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                    WHERE sc.doctor_id = ?
                    AND a.status = 'scheduled'
                    AND s.slot_date >= CONVERT(DATE, GETDATE())
                """, (cnic,))


                cursor.execute("""
                    UPDATE s
                    SET s.status = 'cancelled'
                    FROM APPOINTMENT_SLOT s
                    JOIN DOCTOR_SCHEDULE sc ON sc.schedule_id = s.schedule_id
                    WHERE sc.doctor_id = ?
                    AND s.slot_date >= CONVERT(DATE, GETDATE())
                """, (cnic,))


                cursor.execute("""
                    UPDATE DOCTOR_SCHEDULE
                    SET is_active = 0
                    WHERE doctor_id = ?
                """, (cnic,))


            cursor.execute("""
                UPDATE USERS
                SET status = ?,
                    deactivated_at = CASE
                        WHEN ? = 'inactive' THEN GETDATE()
                        ELSE NULL
                    END
                WHERE cnic = ?
            """, (new_status, new_status, cnic))

            connection.commit()

        except pyodbc.Error as error:

            connection.rollback()

            QMessageBox.warning(
                self,
                "Error",
                f"Could not update status:\n{error}"
            )
            return

        if upcoming > 0:
            QMessageBox.information(
                self,
                "Done",
                f"{name} deactivated. {upcoming} appointment(s) cancelled."
            )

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

            QMessageBox.information(
                self,
                "Set schedule",
                "Schedules can only be set for doctors."
            )
            return

        if status != "active":

            QMessageBox.information(
                self,
                "Set schedule",
                "This doctor is deactivated. Activate them first."
            )
            return

        self.next_window = Schedule(
            self.on_logout,
            self.admin_cnic,
            cnic,
            name
        )

        self.next_window.show()
        self.close()


    def open_revenue(self):

        self.next_window = Revenue(self.on_logout, self.admin_cnic)
        self.next_window.show()
        self.close()


    def go_back(self):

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

        cursor.execute("""
            SELECT specialization_id, name
            FROM SPECIALIZATION
            ORDER BY name
        """)

        rows = cursor.fetchall()

        for row in rows:
            self.specialization.addItem(row[1], row[0])


    def update_role_fields(self):

        if self.role.currentText() == "Doctor":
            is_doctor = True
        else:
            is_doctor = False

        self.lbl_spec.setVisible(is_doctor)
        self.specialization.setVisible(is_doctor)

        self.lbl_fee.setVisible(is_doctor)
        self.fee.setVisible(is_doctor)


    def add_employee(self):

        full_name = self.Name.text().strip()
        cnic = self.cnic.text().strip()
        email = self.email.text().strip()
        phone = self.phone.text().strip()

        gender = self.gender.currentText()
        dob = self.dob.date().toString("yyyy-MM-dd")

        password = self.fpass.text()
        confirm_password = self.cpass.text()

        role = self.role.currentText()

        is_doctor = role == "Doctor"

        if not full_name or not cnic or not email or not phone:

            QMessageBox.information(
                self,
                "Warning",
                "Enter all fields"
            )
            return

        if not cnic.isdigit() or len(cnic) != 13:

            QMessageBox.information(
                self,
                "Warning",
                "CNIC must be exactly 13 digits"
            )
            return

        if "@" not in email or "." not in email:

            QMessageBox.information(
                self,
                "Warning",
                "Enter a valid email address"
            )
            return

        if not phone.isdigit() or len(phone) != 11:

            QMessageBox.information(
                self,
                "Warning",
                "Phone must be 11 digits, e.g. 03XXXXXXXXX"
            )
            return

        if password != confirm_password or len(password) < 8:

            QMessageBox.information(
                self,
                "Warning",
                "Both passwords must match and be at least 8 characters"
            )
            return

        specialization_id = None
        fee = None

        if is_doctor:

            specialization_id = self.specialization.currentData()

            if specialization_id is None:

                QMessageBox.information(
                    self,
                    "Warning",
                    "Select a specialization"
                )
                return

            try:

                fee = float(self.fee.text())

                if fee <= 0:
                    raise ValueError

            except ValueError:

                QMessageBox.information(
                    self,
                    "Warning",
                    "Consultation fee must be a positive number"
                )
                return

        try:

            cursor.execute("""
                INSERT INTO USERS
                ([cnic], [full_name], [date_of_birth], [gender],
                 [email], [phone], [password], [role],
                 [created_at], [created_by])
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                cnic,
                full_name,
                dob,
                gender,
                email,
                phone,
                password,
                role.lower(),
                datetime.now(),
                self.admin_cnic
            ))

            if is_doctor:

                cursor.execute("""
                    INSERT INTO DOCTOR
                    (doctor_id, specialization_id, consultation_fee)
                    VALUES (?, ?, ?)
                """, (cnic, specialization_id, fee))

            connection.commit()

        except pyodbc.IntegrityError:

            connection.rollback()

            QMessageBox.warning(
                self,
                "Warning",
                "This CNIC or email is already registered"
            )
            return

        except pyodbc.Error as error:

            connection.rollback()

            QMessageBox.warning(
                self,
                "Error",
                f"Could not add {role.lower()}:\n{error}"
            )
            return

        QMessageBox.information(
            self,
            "Success",
            f"{role} added successfully"
        )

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

        for combo in (self.comboBox, self.comboBox_2):

            combo.clear()

            for hour in range(6, 24):

                for minute in (0, 30):

                    appointment_time = time(hour, minute)

                    text = appointment_time.strftime("%I:%M %p")
                    value = hour * 60 + minute

                    combo.addItem(text, value)

        self.comboBox.setCurrentIndex(
            self.comboBox.findData(9 * 60)
        )

        self.comboBox_2.setCurrentIndex(
            self.comboBox_2.findData(17 * 60)
        )

        self.day_boxes = [
            self.checkBox,
            self.checkBox_2,
            self.checkBox_3,
            self.checkBox_4,
            self.checkBox_5,
            self.checkBox_6,
            self.checkBox_7
        ]

        self.load_current_schedule()

        self.pushButton.clicked.connect(self.save_schedule)
        self.back.clicked.connect(self.go_back)


    def load_current_schedule(self):

        cursor.execute("""
            SELECT day_of_week, start_time, end_time
            FROM DOCTOR_SCHEDULE
            WHERE doctor_id = ? AND is_active = 1
        """, (self.doctor_cnic,))

        rows = cursor.fetchall()

        for row in rows:

            day = row[0]

            if day in WEEKDAYS:

                index = WEEKDAYS.index(day)
                self.day_boxes[index].setChecked(True)

        if rows:

            start = rows[0][1]
            end = rows[0][2]

            start_value = start.hour * 60 + start.minute
            end_value = end.hour * 60 + end.minute

            self.comboBox.setCurrentIndex(
                max(self.comboBox.findData(start_value), 0)
            )

            self.comboBox_2.setCurrentIndex(
                max(self.comboBox_2.findData(end_value), 0)
            )


    def save_schedule(self):

        start_value = self.comboBox.currentData()
        end_value = self.comboBox_2.currentData()

        start = time(*divmod(start_value, 60))
        end = time(*divmod(end_value, 60))

        chosen_days = []

        for day, box in zip(WEEKDAYS, self.day_boxes):

            if box.isChecked():
                chosen_days.append(day)

        if start >= end:

            QMessageBox.information(
                self,
                "Warning",
                "End time must be after start time"
            )
            return

        if not chosen_days:

            QMessageBox.information(
                self,
                "Warning",
                "Select at least one working day"
            )
            return

        kept_days = []
        created = 0

        try:

            cursor.execute("""
                SELECT schedule_id, day_of_week
                FROM DOCTOR_SCHEDULE
                WHERE doctor_id = ? AND is_active = 1
            """, (self.doctor_cnic,))

            rows = cursor.fetchall()

            existing = {}

            for row in rows:
                existing[row[1]] = row[0]

            for day in existing:

                if day not in chosen_days:

                    schedule_id = existing[day]

                    cursor.execute("""
                        DELETE FROM APPOINTMENT_SLOT
                        WHERE schedule_id = ?
                        AND status = 'available'
                        AND slot_date >= CONVERT(DATE, GETDATE())
                    """, (schedule_id,))

                    cursor.execute("""
                        SELECT COUNT(*)
                        FROM APPOINTMENT_SLOT
                        WHERE schedule_id = ?
                    """, (schedule_id,))

                    remaining = cursor.fetchone()[0]

                    if remaining == 0:

                        cursor.execute("""
                            DELETE FROM DOCTOR_SCHEDULE
                            WHERE schedule_id = ?
                        """, (schedule_id,))

                    else:

                        cursor.execute("""
                            UPDATE DOCTOR_SCHEDULE
                            SET is_active = 0
                            WHERE schedule_id = ?
                        """, (schedule_id,))

                        kept_days.append(day)

            schedule_ids = {}

            for day in chosen_days:

                if day in existing:

                    schedule_id = existing[day]
                    schedule_ids[day] = schedule_id

                    cursor.execute("""
                        UPDATE DOCTOR_SCHEDULE
                        SET start_time = ?, end_time = ?
                        WHERE schedule_id = ?
                    """, (start, end, schedule_id))

                    cursor.execute("""
                        DELETE FROM APPOINTMENT_SLOT
                        WHERE schedule_id = ?
                        AND status = 'available'
                        AND slot_date >= CONVERT(DATE, GETDATE())
                    """, (schedule_id,))

                else:

                    cursor.execute("""
                        INSERT INTO DOCTOR_SCHEDULE
                        (doctor_id, day_of_week, start_time, end_time)
                        OUTPUT INSERTED.schedule_id
                        VALUES (?, ?, ?, ?)
                    """, (self.doctor_cnic, day, start, end))

                    schedule_id = cursor.fetchone()[0]

                    schedule_ids[day] = schedule_id

            today = date.today()

            for offset in range(DAYS_AHEAD + 1):

                slot_date = today + timedelta(days=offset)

                day_name = WEEKDAYS[slot_date.weekday()]

                if day_name not in schedule_ids:
                    continue

                current = datetime.combine(slot_date, start)
                finish = datetime.combine(slot_date, end)

                while current + timedelta(minutes=SLOT_MINUTES) <= finish:

                    cursor.execute("""
                        SELECT 1
                        FROM APPOINTMENT_SLOT
                        WHERE schedule_id = ?
                        AND slot_date = ?
                        AND start_time = ?
                    """, (
                        schedule_ids[day_name],
                        slot_date,
                        current.time()
                    ))

                    if cursor.fetchone() is None:

                        cursor.execute("""
                            INSERT INTO APPOINTMENT_SLOT
                            (schedule_id, slot_date, start_time, status)
                            VALUES (?, ?, ?, 'available')
                        """, (
                            schedule_ids[day_name],
                            slot_date,
                            current.time()
                        ))

                        created += 1

                    current += timedelta(minutes=SLOT_MINUTES)

            connection.commit()

        except pyodbc.Error as error:

            connection.rollback()

            QMessageBox.warning(
                self,
                "Error",
                f"Could not save schedule:\n{error}"
            )
            return

        message = (
            f"Schedule saved. {created} new slot(s) "
            f"created for the next {DAYS_AHEAD} days."
        )

        if kept_days:

            message += (
                "\n\nKept (existing appointments): "
                + ", ".join(kept_days)
            )

        QMessageBox.information(
            self,
            "Success",
            message
        )

        self.go_back()


    def go_back(self):

        self.admin_window = Admin(self.on_logout, self.admin_cnic)
        self.admin_window.show()
        self.close()



class Revenue(QtWidgets.QMainWindow):

    def __init__(self, on_logout, admin_cnic):
        super(Revenue, self).__init__()

        self.on_logout = on_logout
        self.admin_cnic = admin_cnic

        uic.loadUi('revenue.ui', self)

        today = QDate.currentDate()

        self.from_date.setDate(
            QDate(today.year(), today.month(), 1)
        )

        self.to_date.setDate(today)

        self.view_by.addItems([
            "Day",
            "Doctor",
            "Specialization"
        ])

        self.report_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.show_btn.clicked.connect(self.load_report)
        self.view_by.currentIndexChanged.connect(self.load_report)
        self.back.clicked.connect(self.go_back)

        self.load_totals()
        self.load_report()


    def load_totals(self):

        cursor.execute("""
            SELECT SUM(total_amount)
            FROM INVOICE
            WHERE payment_status = 'paid'
        """)

        total = cursor.fetchone()[0]

        if total is None:
            total = 0

        self.rev_total.setText(f"Rs {float(total):,.0f}")


        cursor.execute("""
            SELECT SUM(total_amount)
            FROM INVOICE
            WHERE payment_status = 'paid'
            AND CONVERT(DATE, paid_at) = CONVERT(DATE, GETDATE())
        """)

        today = cursor.fetchone()[0]

        if today is None:
            today = 0

        self.rev_today.setText(f"Rs {float(today):,.0f}")


        month_start = date.today().replace(day=1)

        cursor.execute("""
            SELECT SUM(total_amount)
            FROM INVOICE
            WHERE payment_status = 'paid'
            AND CONVERT(DATE, paid_at) >= ?
        """, (month_start,))

        month = cursor.fetchone()[0]

        if month is None:
            month = 0

        self.rev_month.setText(f"Rs {float(month):,.0f}")


        cursor.execute("""
            SELECT COUNT(*)
            FROM INVOICE
            WHERE payment_status = 'paid'
        """)

        count = cursor.fetchone()[0]

        self.rev_count.setText(str(count))


    def load_report(self):

        start = self.from_date.date().toPyDate()
        end = self.to_date.date().toPyDate()

        if start > end:

            QMessageBox.information(
                self,
                "Revenue",
                "The 'From' date cannot be after the 'To' date."
            )
            return

        view = self.view_by.currentText()

        if view == "Day":

            group_by = "CONVERT(VARCHAR(10), i.paid_at, 23)"
            order_by = "1 DESC"

        elif view == "Doctor":

            group_by = "du.full_name"
            order_by = "3 DESC"

        else:

            group_by = "sp.name"
            order_by = "3 DESC"

        cursor.execute(f"""
            SELECT
                {group_by},
                COUNT(*),
                SUM(i.total_amount)

            FROM INVOICE i

            JOIN CONSULTATION c
                ON c.consultation_id = i.consultation_id

            JOIN APPOINTMENT a
                ON a.appointment_id = c.appointment_id

            JOIN APPOINTMENT_SLOT s
                ON s.slot_id = a.slot_id

            JOIN DOCTOR_SCHEDULE sc
                ON sc.schedule_id = s.schedule_id

            JOIN USERS du
                ON du.cnic = sc.doctor_id

            JOIN DOCTOR d
                ON d.doctor_id = sc.doctor_id

            JOIN SPECIALIZATION sp
                ON sp.specialization_id = d.specialization_id

            WHERE i.payment_status = 'paid'
            AND CONVERT(DATE, i.paid_at) BETWEEN ? AND ?

            GROUP BY {group_by}

            ORDER BY {order_by}
        """, (start, end))

        rows = cursor.fetchall()

        self.report_table.setHorizontalHeaderLabels([
            view,
            "Paid invoices",
            "Revenue (Rs)"
        ])

        self.report_table.setRowCount(0)

        total = 0
        invoices = 0

        for row_index, row in enumerate(rows):

            name = row[0]
            count = row[1]
            amount = row[2]

            self.report_table.insertRow(row_index)

            self.report_table.setItem(
                row_index,
                0,
                QTableWidgetItem(str(name))
            )

            self.report_table.setItem(
                row_index,
                1,
                QTableWidgetItem(str(count))
            )

            self.report_table.setItem(
                row_index,
                2,
                QTableWidgetItem(f"{float(amount):,.0f}")
            )

            total += float(amount)
            invoices += count

        self.range_summary.setText(
            f"{start:%d %b %Y} to {end:%d %b %Y}: "
            f"Rs {total:,.0f} from {invoices} paid invoice(s)"
        )


    def go_back(self):

        self.admin_window = Admin(self.on_logout, self.admin_cnic)
        self.admin_window.show()
        self.close()
