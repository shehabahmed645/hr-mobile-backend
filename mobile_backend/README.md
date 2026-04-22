# HR Mobile Private Backend

هذا السيرفر هو النواة الفعلية للربط بين **برنامج الديسكتوب** و**تطبيق الموبايل** بدون خدمات مدفوعة.

## التشغيل السريع

من داخل مجلد المشروع:

```bash
python -m uvicorn mobile_backend.main:app --host 0.0.0.0 --port 8000
```

أو استخدم الملفات الجاهزة:
- `RUN_MOBILE_BACKEND.bat`
- `RUN_MOBILE_BACKEND.ps1`

## الإعدادات

يمكن تغيير توكن الإدارة عبر متغير البيئة:

```bash
set HR_MOBILE_ADMIN_TOKEN=your-strong-token
```

## Endpoints الأساسية

### عام
- `GET /health`

### إدارة
- `GET /admin/mobile/devices`
- `GET /admin/mobile/pending-requests`
- `POST /admin/mobile/requests/{id}/approve`
- `POST /admin/mobile/requests/{id}/reject`
- `GET /admin/mobile/sync`
- `POST /admin/mobile/sync/process`
- `GET /admin/mobile/statement/preview`
- `POST /admin/mobile/broadcast`

### موبايل
- `POST /mobile/auth/login`
- `GET /mobile/me`
- `GET /mobile/notifications`
- `GET /mobile/requests`
- `GET /mobile/statement`
- `POST /mobile/attendance/log`
- `POST /mobile/requests`

## ملاحظات مهمة
- السيرفر يقرأ نفس قاعدة البيانات الرسمية عبر `resolve_db_path("hr.db")`.
- لا يتم كشف قاعدة البيانات مباشرة للموبايل.
- التوكنات تحفظ محليًا في جدول `mobile_api_sessions`.
- هذا الإصدار مناسب كبداية **LAN / Self-hosted** ويمكن تأمينه لاحقًا بـ HTTPS وReverse Proxy.
