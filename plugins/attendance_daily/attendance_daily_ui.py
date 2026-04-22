
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,QPushButton,QComboBox,QLabel,QLineEdit
from PySide6.QtCore import Qt
import sqlite3
import datetime

DB="hr_system.db"

class AttendanceDaily(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("تسجيل الحضور اليومى")
        self.build_ui()
        self.load_branches()

    def build_ui(self):

        layout=QVBoxLayout()

        top=QHBoxLayout()

        self.branch=QComboBox()
        self.month=QComboBox()
        self.year=QComboBox()

        for m in range(1,13):
            self.month.addItem(str(m))

        for y in range(2023,2035):
            self.year.addItem(str(y))

        top.addWidget(QLabel("الفرع"))
        top.addWidget(self.branch)
        top.addWidget(QLabel("الشهر"))
        top.addWidget(self.month)
        top.addWidget(QLabel("السنة"))
        top.addWidget(self.year)

        layout.addLayout(top)

        self.table=QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["الكود","الاسم","الحالة","نوع اليوم","ملاحظات","التاريخ"])

        layout.addWidget(self.table)

        btns=QHBoxLayout()

        self.save_btn=QPushButton("حفظ")
        self.delete_btn=QPushButton("حذف")
        self.export_btn=QPushButton("تصدير Excel")

        btns.addWidget(self.save_btn)
        btns.addWidget(self.delete_btn)
        btns.addWidget(self.export_btn)

        layout.addLayout(btns)

        self.setLayout(layout)

    def db(self):
        return sqlite3.connect(DB)

    def load_branches(self):
        try:
            con=self.db()
            cur=con.cursor()
            cur.execute("SELECT DISTINCT branch FROM employees")
            for r in cur.fetchall():
                self.branch.addItem(r[0])
            con.close()
        except:
            pass
