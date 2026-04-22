Startup Audit + Targeted Heavy Tab Profiling

What was added:
- startup_profile.log is created next to the program files.
- It logs:
  - app:init_db
  - app:login_dialog_created
  - app:mainwindow_created
  - app:mainwindow_shown
  - MainWindow.__init__ total
  - selected MainWindow stages
  - lazy_tab:<tab name> when a lazy tab is opened for the first time

How to use:
1) Run the program normally.
2) Enter from Welcome into the main program.
3) Open a few heavy tabs once.
4) Close the program.
5) Open startup_profile.log and sort by largest ms values.

This phase only adds measurement. It does not change business logic.
