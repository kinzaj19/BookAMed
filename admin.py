# admin.py - everything the admin can do lives here.
# main.py only imports Admin from this file and opens it after an admin logs in.
from PyQt6 import QtWidgets, uic

# main.py hands over its database connection right after connecting:
#     admin.connection = connection
#     admin.cursor = cursor
connection = None
cursor = None


class Admin(QtWidgets.QMainWindow):
    def __init__(self, on_logout):
        super(Admin, self).__init__()
        self.on_logout = on_logout  # returns to the start screen

        # Load the .ui file
        uic.loadUi('admin_main.ui', self)
        self.logout.clicked.connect(self.go_back)
        self.add.clicked.connect(self.open_add_doctor)
        self.deactive.clicked.connect(self.open_deactivate)
        self.set.clicked.connect(self.open_schedule)
        self.detd.clicked.connect(self.open_details)
        self.pp.clicked.connect(self.open_pending)

    def open_add_doctor(self):
        self.next_window = AddDoctor(self.on_logout)
        self.next_window.show()
        self.close()

    def open_details(self):
        self.next_window = DetailsDoctor(self.on_logout)
        self.next_window.show()
        self.close()

    def open_deactivate(self):
        self.next_window = DDoctor(self.on_logout)
        self.next_window.show()
        self.close()

    def open_schedule(self):
        self.next_window = Schedule(self.on_logout)
        self.next_window.show()
        self.close()

    def open_pending(self):
        self.next_window = Pending(self.on_logout)
        self.next_window.show()
        self.close()

    def go_back(self):
        # Logout button: back to the start screen
        self.on_logout()
        self.close()


class AddDoctor(QtWidgets.QMainWindow):
    def __init__(self, on_logout):
        super(AddDoctor, self).__init__()
        self.on_logout = on_logout

        # Load the .ui file
        uic.loadUi('add_doctor.ui', self)
        self.back.clicked.connect(self.go_back)

    def go_back(self):
        self.admin_window = Admin(self.on_logout)
        self.admin_window.show()
        self.close()

class DDoctor(QtWidgets.QMainWindow):
    def __init__(self, on_logout):
        super(DDoctor, self).__init__()
        self.on_logout = on_logout

        # Load the .ui file
        uic.loadUi('dectivate_doctor.ui', self)
        self.back.clicked.connect(self.go_back)

    def go_back(self):
        self.admin_window = Admin(self.on_logout)
        self.admin_window.show()
        self.close()

class Schedule(QtWidgets.QMainWindow):
    def __init__(self, on_logout):
        super(Schedule, self).__init__()
        self.on_logout = on_logout

        # Load the .ui file
        uic.loadUi('schedule_doctor.ui', self)
        self.back.clicked.connect(self.go_back)

    def go_back(self):
        self.admin_window = Admin(self.on_logout)
        self.admin_window.show()
        self.close()

class DetailsDoctor(QtWidgets.QMainWindow):
    def __init__(self, on_logout):
        super(DetailsDoctor, self).__init__()
        self.on_logout = on_logout

        # Load the .ui file
        uic.loadUi('d_details.ui', self)
        self.back.clicked.connect(self.go_back)

    def go_back(self):
        self.admin_window = Admin(self.on_logout)
        self.admin_window.show()
        self.close()

class Pending(QtWidgets.QMainWindow):
    def __init__(self, on_logout):
        super(Pending, self).__init__()
        self.on_logout = on_logout

        # Load the .ui file
        uic.loadUi('pending.ui', self)
        self.back.clicked.connect(self.go_back)

    def go_back(self):
        self.admin_window = Admin(self.on_logout)
        self.admin_window.show()
        self.close()
