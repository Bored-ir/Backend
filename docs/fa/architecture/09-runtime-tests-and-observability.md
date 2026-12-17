# پیکربندی اجرا، آزمون و پایش

## پیکربندی زمان اجرا

`config/settings.py` با `django-environ` فایل `.env` ریشهٔ پروژه را بارگیری می‌کند. ورودی‌های اصلی و مصرف واقعی آن‌ها:

| تنظیم | کاربرد |
|---|---|
| `SECRET_KEY` | لازم است؛ امضای Django و توکن‌های HS256 در SimpleJWT. |
| `DEBUG` | اگر تعیین نشود false است؛ ویژگی `Secure` کوکی refresh را کنترل می‌کند (`not DEBUG`). |
| `DATABASE_URL` یا `POSTGRES_*` | اتصال PostgreSQL. `DATABASE_URL` اولویت دارد؛ متغیرهای جدا URL جایگزین را می‌سازند. |
| `SMS_IR_API_KEY` | هنگام شروع اختیاری، اما برای ارسال OTP لازم است؛ نبودنش ارسال SMS را شکست می‌دهد. |
| `FRONTEND_URL` | اختیاری؛ پیش‌فرض `http://localhost:3000` و برای URL پیوند دعوت استفاده می‌شود. |
| `CELERY_BROKER_URL` | broker سلری و جداگانه، ذخیرهٔ sorted set در `RecentService`. |
| `CELERY_RESULT_BACKEND` | backend نتیجهٔ Celery. |
| `BURNDOWN_CACHE_*` | فعال‌سازی/پیکربندی کش Redis محدودشده و حداکثر اندازهٔ entry JSON؛ wrapperهای برد و بازنگری هم از همین alias استفاده می‌کنند. |
| `AI_API_KEY`، `AI_API_BASE_URL`، `AI_EMBEDDING_MODEL` | تا زمان درخواست embedding/جست‌وجو اختیاری‌اند؛ پیش‌فرض endpoint سازگار با OpenAI و `text-embedding-3-small`. |
| `DJANGO_LOG_LEVEL` | سطح log برنامه؛ پیش‌فرض `INFO`. |

در settings مقدار `ALLOWED_HOSTS` برابر `['*']` است؛ مقدار هم‌نام در `.env.example` طبق پیکربندی فعلی به این setting خوانده نمی‌شود. `CSRF_TRUSTED_ORIGINS` فهرست ثابتی از مبدأهای HTTPS فرانت‌اند و API KarBoard است. این‌ها وضعیت مخزن را نشان می‌دهند، نه overrideها یا کنترل ingress در استقرار.

`.env.example` تنظیمات پایگاه داده، SMS، URL فرانت‌اند، Celery و cache را دارد. تنظیمات AI پیش‌فرض کد دارند اما در آن نمونه نیامده‌اند. ایمیل از backend کنسولی Django استفاده می‌کند. Compose reverse proxy یا TLS termination ندارد. `compose.yaml` سرور توسعهٔ Django را زیر `debugpy` اجرا می‌کند؛ این پیکربندی runtime مخزن است و topology مربوط به WSGI/ASGI تولید را ثابت نمی‌کند. هر دو entrypoint WSGI و ASGI وجود دارند، اما container سرور برنامهٔ جدا تعریف نشده است.

## شواهد آزمون و CI

آزمون‌ها در هر برنامهٔ Django و زیر `accounts/tests`، `boards/tests`، `burndown/tests` و `retrospectives/tests` سازمان‌دهی شده‌اند و `pytest.ini` تنظیمات pytest را دارد. `config/test_settings.py` تنظیمات عادی را import می‌کند، نام پایگاه دادهٔ آزمون را `test_karboard` می‌گذارد و میزبان پایگاه دادهٔ Compose را انتظار دارد. suite از pytest-django، factoryها و coverage استفاده می‌کند. `compose.yaml` سرویس یک‌بارهٔ `test` دارد؛ `scripts/test.sh` پایگاه داده را بالا می‌آورد و آن سرویس را اجرا می‌کند. تنظیمات پیش‌فرض DRF کلاس‌های auth و permission دارد اما throttle ندارد؛ rate limit سطح استقرار در settings این مخزن نیست.

GitHub Actions (`.github/workflows/tests.yml`) روی pull request و push به `develop` اجرا می‌شود. فایل CI `.env` می‌سازد، پیکربندی Compose را اعتبارسنجی می‌کند، image CI را build، اسکریپت آزمون را اجرا و سپس volumeهای Compose را حذف می‌کند. `compose.ci.yaml` و `Dockerfile.ci` نسخهٔ CI را تعریف می‌کنند.

نام آزمون‌های موجود، پوشش OTP/CAPTCHA و لاگ، CRUD/dashboard/معنای فهرست و دسترسی برد، پاک‌سازی activity/خروجی، دعوت/عضو، moderation و واکنش retrospective، دسترسی/فیلتر burndown، reminder و رفتار جست‌وجو/embedding در سطح service را نشان می‌دهند. این یعنی برای این حوزه‌ها آزمون‌هایی وجود دارد، نه اینکه همهٔ شاخه‌ها یا integrationها پوشش داده شده باشند. در این دور مستند‌سازی فایل آزمون‌ها بررسی شد ولی آزمون اجرا نشد.

## لاگ و ردیابی درخواست

`core.logging.JSONFormatter` رکوردهای JSON-line را از طریق handler کنسول روی stdout می‌فرستد. middleware درخواست UUID تولیدشده در سرور تخصیص می‌دهد، template مسیر، روش، status و مدت را لاگ می‌کند و `X-Request-ID` برمی‌گرداند. `LoggingJWTAuthentication` شناسهٔ کاربر را به زمینهٔ لاگ اضافه می‌کند. `core.celery_logging` زمینهٔ درخواست را هنگام صف‌کردن task از درخواست به log task منتقل می‌کند؛ کارهای زمان‌بندی‌شده request ID ندارند.

formatter نام فیلدهای ساختاری حساس شناخته‌شده و الگوهای رایج token/secret را پاک‌سازی می‌کند. طراحی‌شده است که بدنهٔ درخواست، OTP، token، شمارهٔ تلفن یا محتوای خصوصی کارت لاگ نشود. README هشدار می‌دهد که ایمنی متن آزاد دلخواه تضمین‌شدنی نیست؛ خروجی exception پیام و خطوط منبع را حذف می‌کند، اما نوع exception و مکان‌های stack را نگه می‌دارد. suite بررسی‌های متمرکز برای redaction، request ID، جداسازی async، زمینهٔ JWT و انتقال context به Celery دارد.

## Migration و ترتیب راه‌اندازی

سرویس `migrate` در Compose پس از health check موفق PostgreSQL، `python manage.py migrate --noinput` را اجرا می‌کند. API و worker به تکمیل migration وابسته‌اند. سرویس آزمون از `config.test_settings` استفاده می‌کند. نام migrationهای board شاخه‌های موازی با شماره‌های مشترک و migrationهای merge صریح دارد؛ ترتیب معتبر از گراف migration می‌آید، نه ترتیب لغوی نام فایل.

## مرزهای عملیاتی مهم

- PostgreSQL در Compose محلی volume نام‌دار دارد؛ بایت رسانه volume نام‌دار جداگانه‌ای دارد. پشتیبان‌گیری از یکی، دیگری را پوشش نمی‌دهد.
- broker/result سلری و دادهٔ Redis مربوط به موردهای اخیر یک سرویس را به اشتراک می‌گذارند؛ در Compose volume پایدار ندارد. کش burndown/API در Redis جداگانه‌ای است.
- در پروژه provider ایمیل، reverse proxy عمومی برای media، object store، metrics exporter یا health-check dependency جز endpoint HTTP سلامت و بررسی Compose برای پایگاه داده/Redis پیکربندی نشده است.
- `core/ERD/er.html` و assetهای JSON، خروجی/مرجع ایستا هستند. کد مدل Django و migrationها منبع schema استقرار‌یافته‌اند.
