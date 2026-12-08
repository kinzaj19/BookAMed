# Importing essential modules
import sys
from datetime import datetime

import pyodbc
from PyQt6 import QtWidgets, uic
from PyQt6.QtWidgets import QApplication, QMessageBox

import admin
import app_theme
import doctor
import receptionist
from admin import Admin
from doctor import Doctor
from patient import PatientWindow
from receptionist import ReceptionistWindow

server = r'DESKTOP-FOGDF63\SQLEXPRESS'
database = 'Clinic_DB'
use_windows_authentication = True  # Set to False to use username/password below
username = 'sa'
password = 'Fall2022.dbms'

if use_windows_authentication:
    connection_string = (
        f'DRIVER={{ODBC Driver 17 for SQL Server}};'
        f'SERVER={server};DATABASE={database};Trusted_Connection=yes;'
    )
else:
    connection_string = (
        f'DRIVER={{ODBC Driver 17 for SQL Server}};'
        f'SERVER={server};DATABASE={database};UID={username};PWD={password}'
    )

connection = pyodbc.connect(connection_string)
cursor = connection.cursor()

# receptionist.py opens its own connections; make it use the same server settings
receptionist.connection_string = connection_string

# doctor.py and admin.py use the same connection and cursor as this file
doctor.connection = connection
doctor.cursor = cursor
admin.connection = connection
admin.cursor = cursor


# Main Window Class
class UI(QtWidgets.QMainWindow):

    def __init__(self):
        super(UI, self).__init__()

        uic.loadUi('main.ui', self)

        self.signButton.clicked.connect(self.open_sign_up)
        self.logButton.clicked.connect(self.open_login)

    def open_sign_up(self):

        self.sign_form = SignUp()
        self.sign_form.show()
        self.close()

    def open_login(self):

        self.log_form = Login()
        self.log_form.show()
        self.close()


class SignUp(QtWidgets.QMainWindow):

    def __init__(self):
        super(SignUp, self).__init__()

        uic.loadUi('general_signup.ui', self)

        self.gender.addItems(["Male", "Female"])

        self.sign.clicked.connect(self.add_patient)
        self.back.clicked.connect(self.go_back)

    def add_patient(self):

        full_name = self.Name.text().strip()
        cnic = self.cnic.text().strip()
        email = self.email.text().strip()
        phone = self.phone.text().strip()

        gender = self.gender.currentText()
        dob = self.dob.date().toString("yyyy-MM-dd")

        password = self.fpass.text()
        confirm_password = self.cpass.text()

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

        try:

            cursor.execute("""
                INSERT INTO USERS
                ([cnic], [full_name], [date_of_birth], [gender],
                 [email], [phone], [password], [role],
                 [created_at])
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                cnic,
                full_name,
                dob,
                gender,
                email,
                phone,
                password,
                "patient",
                datetime.now()
            ))

            cursor.execute(
                "INSERT INTO PATIENT (patient_id) VALUES (?)",
                (cnic,)
            )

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
                f"Could not sign up:\n{error}"
            )
            return

        QMessageBox.information(
            self,
            "Success",
            "Sign Up is successful! Please log in"
        )

        self.open_login()

    def open_login(self):

        self.log_form = Login()
        self.log_form.show()
        self.close()

    def go_back(self):

        self.start_form = UI()
        self.start_form.show()
        self.close()


class Login(QtWidgets.QMainWindow):

    def __init__(self):
        super(Login, self).__init__()

        uic.loadUi('general_login.ui', self)

        self.login.clicked.connect(self.press_login)
        self.back.clicked.connect(self.go_back)

    def press_login(self):

        cnic = self.cnic.text().strip()
        password = self.password.text()

        if cnic == "" or password == "":

            QMessageBox.information(
                self,
                "Warning",
                "Please enter all fields"
            )
            return

        cursor.execute("""
            SELECT full_name, role
            FROM USERS
            WHERE cnic = ? AND password = ? AND status = 'active'
        """, (cnic, password))

        user = cursor.fetchone()

        if user is None:

            QMessageBox.warning(self, "Error", "Invalid credentials")
            return

        name = user[0]
        role = user[1]

        QMessageBox.information(self, "Success", "Login Successful")

        if role == "doctor":
            self.open_doctor(cnic, name)

        elif role == "admin":
            self.open_admin(cnic)

        elif role == "patient":
            self.open_patient(cnic, name)

        elif role == "receptionist":
            self.open_receptionist(cnic, name)

        else:
            QMessageBox.information(
                self,
                "Notice",
                "This role is not available yet"
            )

    def open_doctor(self, cnic, name):

        global doctor_window
        doctor_window = Doctor(cnic, name, show_start_screen)
        doctor_window.show()
        self.close()

    def open_admin(self, cnic):

        global admin_window
        admin_window = Admin(show_start_screen, cnic)
        admin_window.show()
        self.close()

    def open_patient(self, cnic, name):

        global patient_window
        patient_window = PatientWindow(
            cnic, name, connection, show_start_screen
        )
        patient_window.show()
        self.close()

    def open_receptionist(self, cnic, name):

        global receptionist_window
        receptionist_window = ReceptionistWindow(
            cnic, name, show_start_screen
        )
        receptionist_window.show()
        self.close()

    def go_back(self):

        self.start_form = UI()
        self.start_form.show()
        self.close()


def show_start_screen():
    # used by the Logout buttons in the doctor/admin/patient/receptionist windows
    global start_window
    start_window = UI()
    start_window.show()


def main():

    app = QApplication(sys.argv)
    app_theme.install(app)  # full-screen windows + table styling for every screen

    window = UI()
    window.show()

    exit_code = app.exec()
    connection.close()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()