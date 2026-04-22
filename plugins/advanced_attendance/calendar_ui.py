
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTableWidget,QTableWidgetItem,QLabel,QPushButton
from PySide6.QtCore import Qt
import calendar,datetime

class MonthlyAttendance(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("تقويم الحضور الشهرى")
        layout=QVBoxLayout(self)

        self.info=QLabel("تقويم حضور شهر كامل للموظفين")
        layout.addWidget(self.info)

        self.table=QTableWidget()
        self.table.setColumnCount(32)
        headers=["الموظف"]+[str(i) for i in range(1,32)]
        self.table.setHorizontalHeaderLabels(headers)
        layout.addWidget(self.table)

        self.btn_fill=QPushButton("تسجيل حضور كل الموظفين")
        self.btn_fill.clicked.connect(self.fill_present)
        layout.addWidget(self.btn_fill)

    def fill_present(self):
        for r in range(self.table.rowCount()):
            for c in range(1,self.table.columnCount()):
                self.table.setItem(r,c,QTableWidgetItem("✔"))
