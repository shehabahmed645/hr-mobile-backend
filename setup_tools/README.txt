HR System - Package (Installer + Backup) بدون تعديل على كود البرنامج

دي الحزمة بتعمل:
1) بناء EXE (باستخدام Build_EXE_Optimized.bat الموجود بالمشروع)
2) تجهيز Installer كامل (Desktop + Start Menu)
3) إضافة نسخ احتياطي:
   - زر نسخ احتياطي يدوي داخل Start Menu
   - مهمة يومية الساعة 9 مساءً (Scheduled Task) تعمل Backup لملف hr.db

الخطوات:
1) فك ضغط الحزمة داخل فولدر مشروعك (بجانب main.py و Build_EXE_Optimized.bat)
2) شغّل: Build_EXE_and_Installer.bat
3) لو Inno Setup مش مثبت: ثبّته من jrsoftware ثم افتح installer\HR_System_InnoSetup.iss واضغط Compile

مكان الداتا:
%LOCALAPPDATA%\HRApp\hr.db

مكان النسخ الاحتياطية:
%USERPROFILE%\Documents\HR System Backups

مهم:
الحزمة لا تغيّر أي ملفات منطقية داخل البرنامج — فقط تضيف أدوات بناء وتثبيت ونسخ احتياطي.
