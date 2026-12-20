# نمودار کانتینرها (سطح ۲ C4)

این نمودار از پیکربندی Compose مخزن استخراج شده است. API جنگو، worker سلری و Beat سلری پردازه‌های جداگانه‌ای هستند که از یک image برنامه ساخته می‌شوند. PostgreSQL و دو سرویس Redis نیز کانتینرهای جدا دارند. در این پیکربندی، کانتینر reverse proxy یا فرانت‌اند تعریف نشده است.

```mermaid
flowchart LR
    client[مرورگر یا کلاینت HTTP دیگر]
    api[API جنگو REST<br/>Python 3.12 / Django / DRF]
    worker[Celery worker<br/>boards.tasks]
    beat[Celery Beat<br/>زمان‌بندی دوره‌ای]
    db[(PostgreSQL 16<br/>با volume پایدار)]
    broker[(Redis 7<br/>broker/result سلری + مجموعه‌های مرتب‌شدهٔ اخیرها)]
    cache[(Redis 7<br/>کش burndown با LRU محدود)]
    media[(Docker media volume<br/>آواتار، رزومه، پیوست و پس‌زمینه)]
    sms[SMS.IR]
    ai[API بردارسازی سازگار با OpenAI]

    client -->|HTTP JSON / multipart؛ JWT دسترسی Bearer| api
    api -->|ORM و migrationها| db
    api -->|قرار دادن task در صف| broker
    api -->|مجموعهٔ مرتب‌شدهٔ بردها/فضاهای کاری اخیر| broker
    worker -->|دریافت task / انتشار نتیجه| broker
    beat -->|انتشار taskهای زمان‌بندی‌شده| broker
    worker -->|ORM| db
    api -->|خواندن/نوشتن JSON cache| cache
    api -->|ذخیره‌سازی Django FileField| media
    api -->|OTP پیامکی| sms
    api -->|embedding پرس‌وجوی معنایی| ai
    worker -->|درخواست embedding کارت| ai
```

## واحدهای زمان اجرا

| واحد | شواهد و کاربرد |
|---|---|
| Django API | سرویس `web` در `compose.yaml` است؛ در Compose توسعه با `manage.py runserver` و `debugpy` اجرا می‌شود. ریشهٔ URLها در `config/urls.py` ثبت شده است. |
| کار مهاجرت پایگاه داده | سرویس Compose با نام `migrate`، دستور `manage.py migrate --noinput` را پیش از `web`، worker و Beat اجرا می‌کند. |
| Celery worker | سرویس `celery` در Compose با `celery -A config worker` اجرا می‌شود؛ کشف task از `config/celery.py` و فایل‌های `tasks.py` برنامه‌ها انجام می‌شود. |
| Celery Beat | سرویس `celery-beat` در Compose با فایل زمان‌بندی در `/tmp` اجرا می‌شود. ورودی‌های دوره‌ای در `config/settings.py` تعریف شده‌اند. |
| PostgreSQL | سرویس `db` در Compose از `postgres:16-alpine` و volume پایدار `postgres_data` استفاده می‌کند. Django متغیر `DATABASE_URL` یا متغیرهای `POSTGRES_*` را می‌خواند. |
| Redis سلری | سرویس `redis` در Compose؛ broker پیش‌فرض روی پایگاه دادهٔ ۰ و backend نتیجه روی پایگاه دادهٔ ۱ تنظیم شده‌اند. برای آن volume پایدار تعریف نشده است. |
| Redis کش burndown | سرویس `redis-cache` در Compose با حداکثر ۶۴ مگابایت حافظه، سیاست `allkeys-lru`، بدون persistence و با محدودیت حافظهٔ کانتینر اجرا می‌شود. alias کش `burndown` جنگو به آن متصل است. |
| volume رسانه | `media_data` در کانتینرهای برنامه روی `/app/media` mount می‌شود. این ذخیره‌سازی volume محلی Docker است، نه سرویس مدیریت‌شدهٔ جداگانهٔ object storage. |

نمونهٔ محیط، کلیدهای SMS و AI، `FRONTEND_URL`، URLهای Celery و تنظیمات کش را دارد. رفتار اجرا به مقادیر استقرار وابسته است؛ این نمودار ادعایی دربارهٔ توپولوژی production نمی‌کند. `Dockerfile` وابستگی‌ها را از `wheelhouse/` محلی نصب می‌کند؛ CI برای دریافت/ساخت وابستگی‌ها از `Dockerfile.ci` استفاده می‌کند. گردش‌کار CI، `compose.yaml` را با `compose.ci.yaml` ترکیب و pytest را اجرا می‌کند.
