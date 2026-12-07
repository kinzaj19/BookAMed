# Importing essential modules
from PyQt6 import QtWidgets, uic
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QMainWindow, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,QMessageBox
import sys
import pyodbc
from datetime import datetime
from patient import PatientWindow
import receptionist
from receptionist import ReceptionistWindow
import doctor
from doctor import Doctor
import admin
from admin import Admin
import app_theme

server = 'DESKTOP-FOGDF63\SQLEXPRESS'
database = 'Clinic_DB'  # Name of your Northwind database
use_windows_authentication = True  # Set to True to use Windows Authentication
username = 'sa'  # Specify a username if not using Windows Authentication
password = 'Fall2022.dbms'  # Specify a password if not using Windows Authentication
if use_windows_authentication:
    connection_string = f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={database};Trusted_Connection=yes;'
else:
    connection_string = f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={database};UID={username};PWD={password}'
connection = pyodbc.connect(connection_string)
cursor = connection.cursor()
# receptionist.py opens its own connections; make it use the same server settings as above
receptionist.connection_string = connection_string
# doctor.py uses the same connection and cursor as this file
doctor.connection = connection
doctor.cursor = cursor
# admin.py uses the same connection and cursor as this file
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
        Full_Name = self.Name.text()
        CNIC = self.cnic.text()
        Email = self.email.text()
        Phone = self.phone.text()
        DOB = self.dob.date().toString("yyyy-MM-dd")
        Password = self.fpass.text()
        CPassword = self.cpass.text()
        Gender = self.gender.currentText()
        Role="patient"

        if Password!=CPassword or len(Password)<8:
            QMessageBox.information(self,"Warning","Both Passwords must be same and Password must be atleast 8 characters")
        elif Full_Name=="" or CNIC =="" or Email=="" or Phone=="" or Gender=="":
            QMessageBox.information(self,"Warning","Enter all fields")
        else:
            sql_query = """
                    INSERT INTO Users
                            ([cnic], [full_name], [date_of_birth], [gender], [email], [phone],
                            [password], [role], [created_at])
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                   
                    """
            try:
                cursor.execute(sql_query, (CNIC, Full_Name,DOB, Gender, Email, Phone, Password, Role, datetime.now() ))
                cursor.execute("INSERT INTO PATIENT (patient_id) VALUES (?)", (CNIC,))
                connection.commit()
            except pyodbc.IntegrityError:
                connection.rollback()
                QMessageBox.warning(self,"Warning","This CNIC or email is already registered")
                return
            QMessageBox.information(self,"Success","Sign Up is successful! Please log in")
            self.open_login()

    def open_login(self):
                self.log_form = Login()
                self.log_form.show()
                self.close()
    def go_back(self):
                    self.go_back = UI()
                    self.go_back.show()
                    self.close()

class Login(QtWidgets.QMainWindow):
    def __init__(self):
        # Call the inherited classes __init__ method
        super(Login, self).__init__()

        # Load the .ui file
        uic.loadUi('general_login.ui', self)
        self.login.clicked.connect(self.press_login)
        self.back.clicked.connect(self.go_back)
        

    def press_login(self):
        CNIC = self.cnic.text()
        Password = self.password.text()
        if CNIC=="" or Password=="":
            QMessageBox.information(self,"Warning","Please enter all fields")
        else:
            sql_query = """
                    SELECT full_name, role
                    FROM Users
                    WHERE cnic = ? AND password = ? and status = 'active'
                """
            cursor.execute(sql_query, (CNIC, Password))
            user = cursor.fetchone()
            if user is None:
                QMessageBox.warning(self, "Error", "Invalid credentials")
            else:
                name=user[0]
                role=user[1]
                QMessageBox.information(self, "Success", "Login Successful")
                if role=="doctor":
                    self.open_doctor(CNIC,name)
                elif role=="admin":
                    self.open_admin(CNIC)
                elif role=="patient":
                    self.open_patient(CNIC,name)
                elif role=="receptionist":
                    self.open_receptionist(CNIC,name)
                else:
                    QMessageBox.information(self, "Notice", "This role is not available yet")
                      

    def open_doctor(self,CNIC,name):
        global doctor_window
        doctor_window = Doctor(CNIC,name,show_start_screen)
        doctor_window.show()
        self.close()
    def open_admin(self,CNIC):
        global admin_window
        admin_window = Admin(show_start_screen,CNIC)
        admin_window.show()
        self.close()

    def open_patient(self,CNIC,name):
        global patient_window
        patient_window = PatientWindow(CNIC,name,connection,show_start_screen)
        patient_window.show()
        self.close()
                
    def open_receptionist(self,CNIC,name):
        global receptionist_window
        receptionist_window = ReceptionistWindow(CNIC,name,show_start_screen)
        receptionist_window.show()
        self.close()

    def go_back(self):
                        self.go_back = UI()
                        self.go_back.show()
                        self.close()

def show_start_screen():
    # used in patient window's Logout button
    global start_window
    start_window = UI()
    start_window.show()
        

def main():
    app = QApplication(sys.argv)
    app_theme.install(app)  # full-screen windows + table styling for every screen
    window = UI()
    window.show()
    sys.exit(app.exec())
    connection.close()


if __name__ == "__main__":
    main()
