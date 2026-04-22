
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTableWidget,QTableWidgetItem,QLabel

class BranchAttendanceReport(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("تقرير الحضور للفروع")

        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("تقرير الحضور الشهرى لكل فرع"))

        self.table=QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["الفرع","الموظف","حضور","غياب","مرضي"])
        layout.addWidget(self.table)
