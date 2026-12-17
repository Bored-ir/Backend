# KarBoard Backend

این مخزن، بک‌اند API مبتنی بر Django REST برای KarBoard است و با Docker Compose اجرا می‌شود.

این پروژه محیط توسعهٔ آماده‌ای برای اجرای بک‌اند، بررسی APIها در Swagger و اشکال‌زدایی مستقیم کد Django از Visual Studio Code فراهم می‌کند.

## قابلیت‌های اصلی

- API مبتنی بر Django REST
- پایگاه دادهٔ PostgreSQL
- Redis
- worker پس‌زمینهٔ Celery
- محیط توسعهٔ Docker Compose
- رابط تعاملی Swagger برای مستندات API
- schema از OpenAPI و مستندات ReDoc
- endpointهای health check
- اشکال‌زدایی VS Code با `debugpy`

## پیش‌نیازها

ابزارهای زیر را نصب کنید:

- [Git](https://git-scm.com/)
- [Docker](https://www.docker.com/) همراه Docker Compose نسخهٔ ۲
- [Visual Studio Code](https://code.visualstudio.com/) — فقط اگر می‌خواهید بک‌اند را اشکال‌زدایی کنید

هنگام استفاده از محیط Docker ارائه‌شده، لازم نیست Python، PostgreSQL، Redis یا Celery را مستقیماً روی رایانه نصب کنید.

---

# بخش ۱: اجرای بک‌اند و مشاهدهٔ APIها در Swagger

این ساده‌ترین راه برای راه‌اندازی پروژه و بررسی endpointهای API است. برای استفاده از Swagger نیازی به پیکربندی اشکال‌زدایی VS Code ندارید.

## گام ۱: دریافت مخزن

پروژه را از GitHub دریافت کنید:

```bash
git clone <YOUR_REPOSITORY_URL>
cd KarBoard/Backend
```

`<YOUR_REPOSITORY_URL>` را با URL واقعی مخزن GitHub جایگزین کنید.

دستورهای بعدی را از پوشه‌ای اجرا کنید که فایل `docker-compose.yml` پروژه در آن قرار دارد.

## گام ۲: پیکربندی محیط

فایل محیط محلی را بسازید:

```bash
cp .env.example .env
```

فایل `.env` را باز و متغیرهای لازم محیط را تنظیم کنید.

اگر `.env.example` در مخزن موجود نیست، مقادیر لازم را از نگه‌دارندگان پروژه بگیرید.

**مهم:** از نام و مقدار متغیرهایی استفاده کنید که تنظیمات Django و Docker Compose پروژه انتظار دارند. نمونهٔ زیر صرفاً برای توضیح است و جایگزین پیکربندی واقعی پروژه نیست.

```dotenv
DEBUG=True
SECRET_KEY=replace-with-a-local-development-secret

DATABASE_URL=postgres://postgres:your-password@db:5432/karboard

REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
```

به این نکته‌ها توجه کنید:

- برای اتصال از داخل کانتینرها از نام سرویس Compose، مانند `db` و `redis` استفاده کنید.
- فایل `.env` واقعی یا کلیدهای محرمانه را در GitHub commit نکنید.
- از اعتبارنامهٔ پایگاه داده و نام متغیرهای محیطی واقعی پروژه استفاده کنید.

## گام ۳: راه‌اندازی بک‌اند

اجرا کنید:

```bash
docker compose up --build -d
```

Docker Compose imageهای لازم را build و سرویس‌های پیکربندی‌شده را در پس‌زمینه اجرا می‌کند.

وضعیت سرویس‌ها را بررسی کنید:

```bash
docker compose ps
```

اگر برنامه درست بالا نیامد، logها را ببینید:

```bash
docker compose logs -f --tail=100
```

برای دیدن فقط logهای Django:

```bash
docker compose logs -f web
```

## گام ۴: اجرای migrationهای پایگاه داده

Migrationهای پایگاه داده را اجرا کنید:

```bash
docker compose exec web python manage.py migrate
```

برای اجرای این دستور باید کانتینر `web` فعال باشد.

اگر کانتینر بالا نیامد، پیش از ادامه logهای آن را بررسی کنید.

## گام ۵: بازکردن Swagger UI

وقتی سرویس Django اجرا و پورت `8000` آزاد باشد، URL زیر را در مرورگر باز کنید:

**Swagger UI:**

http://localhost:8000/api/docs/

Swagger UI، endpointهای مستندشدهٔ پروژه را نشان می‌دهد. می‌توانید endpointها را باز کنید، پارامترها و بدنهٔ درخواست را ببینید و درخواست را مستقیماً از مرورگر اجرا کنید.

URLهای مستندات دیگر:

| منبع | URL |
|---|---|
| Swagger UI | http://localhost:8000/api/docs/ |
| schema از OpenAPI | http://localhost:8000/api/schema/ |
| ReDoc | http://localhost:8000/api/redoc/ |

ممکن است URL ریشه (`http://localhost:8000/`) صفحه‌ای نشان ندهد، چون این مخزن بک‌اند API است.

## گام ۶: آزمودن API در Swagger

1. `http://localhost:8000/api/docs/` را باز کنید.
2. endpoint موردنظر را پیدا کنید.
3. آن را باز کنید.
4. **Try it out** را بزنید.
5. در صورت نیاز پارامترها یا بدنهٔ درخواست را وارد کنید.
6. **Execute** را بزنید.
7. کد وضعیت HTTP، بدنهٔ پاسخ و headerهای پاسخ را بررسی کنید.

بعضی endpointها احراز هویت یا دادهٔ خاصی می‌خواهند. اطلاعات نمایش‌داده‌شده در Swagger را دنبال کنید.

برای نمونه، بک‌اند endpointهای سلامت زیر را دارد:

| روش | endpoint | کاربرد |
|---|---|---|
| `GET` | `/api/health/` | گزارش سلامت ترکیبی بک‌اند |
| `GET` | `/api/health/django/` | بررسی Django |
| `GET` | `/api/health/database/` | بررسی اتصال پایگاه داده |
| `GET` | `/api/health/redis/` | بررسی اتصال Redis |
| `GET` | `/api/health/celery/` | بررسی پاسخ‌گویی worker سلری |

endpoint ترکیبی سلامت را مستقیم هم می‌توانید آزمایش کنید:

```bash
curl -i http://localhost:8000/api/health/
```

اگر همهٔ بررسی‌های پیکربندی‌شده سالم باشند، endpoint ترکیبی باید `200 OK` بدهد. اگر وابستگی‌ای ناسالم باشد ممکن است `503 Service Unavailable` برگرداند.

**در این مرحله بک‌اند برای بررسی در Swagger آماده است.** اگر فقط می‌خواهید APIها را ببینید و آزمایش کنید، می‌توانید همین‌جا متوقف شوید.

---

# بخش ۲: اشکال‌زدایی APIها در Visual Studio Code

وقتی می‌خواهید breakpoint بگذارید، متغیرها را بررسی کنید، اجرای کد را دنبال کنید یا نحوهٔ رسیدگی به درخواست API را بفهمید، از این روش استفاده کنید.

مخزن پیکربندی اشکال‌زدایی VS Code را در `.vscode/launch.json` دارد. این پیکربندی برای اتصال VS Code به Django در حال اجرا داخل Docker با `debugpy` طراحی شده است.

## گام ۱: نصب افزونه‌های لازم VS Code

Visual Studio Code را باز و افزونه‌های زیر را نصب کنید:

- **Python** — `ms-python.python`
- **Python Debugger** — `ms-python.debugpy`

در پنل Extensions نام آن‌ها را جست‌وجو کنید.

لازم نیست Django را مستقیم روی رایانه اجرا کنید. Django داخل Docker می‌ماند و VS Code به پردازهٔ در حال اجرا وصل می‌شود.

## گام ۲: بازکردن پوشهٔ Backend در VS Code

در پوشهٔ بک‌اند terminal باز و اجرا کنید:

```bash
code .
```

یا VS Code را باز کنید، **File → Open Folder** را انتخاب و پوشهٔ `Backend` را باز کنید.

مطمئن شوید ریشهٔ پروژهٔ backend را باز کرده‌اید؛ همان جایی که `docker-compose.yml` و `.vscode/launch.json` هستند.

پیکربندی مشترک `launch.json` مخزن باید در `.vscode/` دیده شود. اگر نبود، بررسی کنید فایل در GitHub commit شده باشد و پوشهٔ درستی را باز کرده باشید.

## گام ۳: اجرای Django در Docker

محیط توسعه را راه‌اندازی کنید:

```bash
docker compose up --build -d
```

برای کارکرد اشکال‌زدایی، سرویس `web` باید Django را از طریق `debugpy` راه‌اندازی و پورت `5678` را روی میزبان منتشر کند.

بخش مربوطه از پیکربندی Docker Compose باید مشابه این باشد:

```yaml
services:
  web:
    ports:
      - "8000:8000"
      - "5678:5678"
    volumes:
      - .:/app
    command:
      - python
      - -m
      - debugpy
      - --listen
      - 0.0.0.0:5678
      - manage.py
      - runserver
      - 0.0.0.0:8000
```

**این قطعه فقط نمونه است و جایگزین کامل Compose فعلی شما نیست.** تنظیمات، متغیرهای محیطی، وابستگی‌ها و دستورهای دیگر پروژه را حفظ کنید. اگر سرویس `web` هم‌اکنون `debugpy` را اجرا می‌کند، پیکربندی را تکرار نکنید.

وابستگی `debugpy` باید در کانتینر نیز نصب شده باشد.

## گام ۴: گذاشتن breakpoint

یک فایل Python که درخواست API را پردازش می‌کند باز کنید؛ برای نمونه:

```text
core/views.py
```

view مربوط به endpointی را پیدا کنید که می‌خواهید بررسی کنید.

برای مثال می‌توانید داخل `health_check()` breakpoint بگذارید.

سمت چپ شمارهٔ خط در VS Code کلیک کنید؛ نشانگر breakpoint باید ظاهر شود.

وقتی درخواست آن خط را اجرا کند، debugger می‌تواند اجرا را متوقف کند تا کد را بررسی کنید.

## گام ۵: انتخاب debugger اتصال

در VS Code:

1. از نوار کناری **Run and Debug** را باز کنید.
2. فهرست کشویی پیکربندی اشکال‌زدایی را باز کنید.
3. **Django: Attach to Docker** (یا نام مشابه ثبت‌شده در `.vscode/launch.json`) را برگزینید.
4. کلید **F5** را بزنید.

VS Code تلاش می‌کند به پردازهٔ Python در حال گوش‌دادن روی پورت `5678` متصل شود.

هنگام اشکال‌زدایی Docker Compose را فعال نگه دارید.

## گام ۶: ارسال درخواست API

پس از اتصال debugger، Swagger را باز کنید:

http://localhost:8000/api/docs/

endpointی را انتخاب کنید که کد دارای breakpoint را اجرا می‌کند؛ سپس **Try it out** و **Execute** را بزنید.

همچنین می‌توانید از terminal درخواست بفرستید:

```bash
curl -i http://localhost:8000/api/health/
```

وقتی درخواست به breakpoint برسد، VS Code باید اجرا را متوقف کند.

سپس می‌توانید:

- مقدار متغیرها را بررسی کنید.
- روی فراخوانی تابع‌ها step over یا step into انجام دهید.
- اجرا را ادامه دهید.
- call stack را ببینید.
- نحوهٔ ساخت پاسخ API را بررسی کنید.

**تفاوت اصلی:** Swagger درخواست را به API می‌فرستد؛ debugger در VS Code اجازه می‌دهد کد Python پردازش‌کنندهٔ درخواست را بررسی کنید. می‌توانید هر دو را هم‌زمان به کار ببرید.

## نحوهٔ کار پیکربندی debugger

فایل مشترک `.vscode/launch.json` باید پیکربندی‌ای مشابه این داشته باشد:

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "Django: Attach to Docker",
            "type": "debugpy",
            "request": "attach",
            "connect": {
                "host": "localhost",
                "port": 5678
            },
            "pathMappings": [
                {
                    "localRoot": "${workspaceFolder}",
                    "remoteRoot": "/app"
                }
            ],
            "justMyCode": true
        }
    ]
}
```

این تنظیمات به VS Code می‌گوید:

- به debugger Python در `localhost:5678` وصل شود.
- فایل‌های منبع محلی را با مسیر `/app` داخل کانتینر تطبیق دهد.
- از کد منبع محلی برای نمایش و اشکال‌زدایی کدی که اجرا می‌شود استفاده کند.

مسیرها باید با mount واقعی volume و working directory در Docker Compose منطبق باشند.

اگر مخزن از قبل `launch.json` سالم دارد، از پیکربندی commitشده استفاده کنید و آن را با این نمونه جایگزین نکنید.

---

# عیب‌یابی

## Swagger باز نمی‌شود

بررسی کنید سرویس Django اجراست:

```bash
docker compose ps
docker compose logs --tail=100 web
```

مطمئن شوید پورت `8000` منتشر شده و Django بدون خطا شروع شده است.

## API در Swagger دیده نمی‌شود

بررسی کنید endpoint در `urls.py` برنامه ثبت شده، URLهای برنامه در پیکربندی URL اصلی پروژه وارد شده‌اند و تنظیم schema درست است.

Swagger فقط endpointهای حاضر در schema تولیدشدهٔ OpenAPI را نشان می‌دهد.

## VS Code متصل نمی‌شود

موارد زیر را بررسی کنید:

- افزونه‌های Python و Python Debugger نصب باشند.
- کانتینر `web` اجرا باشد.
- `debugpy` داخل کانتینر نصب شده باشد.
- پورت `5678` منتشر شده باشد.
- Django با پیکربندی debugger اجرا شده باشد.
- پیکربندی انتخابی VS Code میزبان، پورت و path mapping درست داشته باشد.

در صورت نیاز logها را ببینید:

```bash
docker compose logs --tail=100 web
```

## breakpoint فعال نمی‌شود

مطمئن شوید درخواست واقعاً خطی را اجرا می‌کند که breakpoint در آن است.

همچنین بررسی کنید:

- پیش از ارسال درخواست، debugger وصل شده باشد.
- فایل محلی همان کدی باشد که داخل Docker mount شده است.
- مقدارهای `localRoot` و `remoteRoot` با مسیرهای پروژه منطبق باشند.
- endpoint به view مورد انتظار Django برسد.

پیکربندی ارائه‌شده Django را هدف می‌گیرد. اشکال‌زدایی taskهای Celery ممکن است پیکربندی جداگانه بخواهد.

---

# دستورهای مفید Docker

بررسی وضعیت سرویس‌ها:

```bash
docker compose ps
```

دنبال‌کردن logهای Django:

```bash
docker compose logs -f web
```

دنبال‌کردن logهای Celery:

```bash
docker compose logs -f celery
```

اجرای بررسی‌های سیستمی Django:

```bash
docker compose exec web python manage.py check
```

ساخت superuser جنگو:

```bash
docker compose exec web python manage.py createsuperuser
```

راه‌اندازی دوبارهٔ Django:

```bash
docker compose restart web
```

متوقف‌کردن محیط توسعه:

```bash
docker compose down
```

---

# شروع سریع

## مشاهده و آزمایش APIها

```bash
git clone <YOUR_REPOSITORY_URL>
cd KarBoard/Backend
cp .env.example .env
```

`.env` را تنظیم کنید و سپس اجرا کنید:

```bash
docker compose up --build -d
docker compose exec web python manage.py migrate
```

Swagger را باز کنید:

**http://localhost:8000/api/docs/**

## اشکال‌زدایی APIها در VS Code

1. افزونه‌های **Python** و **Python Debugger** را نصب کنید.
2. پوشهٔ `Backend` را در VS Code باز کنید.
3. Docker Compose را اجرا و مطمئن شوید سرویس `web` برای `debugpy` تنظیم شده است.
4. در view مربوطهٔ Python breakpoint بگذارید.
5. **Run and Debug** را باز کنید.
6. **Django: Attach to Docker** را انتخاب کنید.
7. **F5** را بزنید.
8. از Swagger درخواست بفرستید و هنگام رسیدن به breakpoint اجرا را بررسی کنید.

برای بررسی عادی API فقط Docker Compose و URL Swagger لازم‌اند. VS Code و debugger اختیاری هستند و هنگام بررسی یا عیب‌یابی کد backend به کار می‌آیند.

## فعالیت برد

فعالیت برد، تاریخچه‌ای جداگانه است که مالک و اعضا از طریق `GET /api/boards/{board_id}/activities/` در دسترس دارند، حتی اگر برد عمومی باشد. توضیح فعالیت از کد action و snapshot رویداد ساخته می‌شود. مقدارهای تأییدشده مانند نام‌ها، عنوان کارت، متن آیتم checklist و بعضی مقدارهای قدیم/جدید در تاریخچه نگه‌داری و در API و خروجی activity کارت برگردانده می‌شوند. متن comment و توضیحات برد/کارت در snapshotهای تازهٔ activity ذخیره نمی‌شوند. مقدارهای قدیمی باقی‌مانده در پایگاه داده در این خروجی‌ها پنهان می‌شوند. پاسخ وقتی target شناخته باشد `target_type` و `target_id` دارد؛ رکورد قدیمی ممکن است این فیلدها را نداشته باشد. export برد عمومی، activity کارت را برای غیرعضو حذف می‌کند. activity کارت تازه، عنوان کارت را در زمان رویداد نگه می‌دارد. activity قدیمی بدون snapshot توضیح عمومی دارد؛ نام نمایشی عضو ممکن است تغییرهای بعدی را نشان دهد. activity پس از حذف برد/کارت باقی می‌ماند اما برد حذف‌شده endpoint activity ندارد. پیش از استقرار این تغییر، migrationهای Django را اجرا کنید.

## ثبت لاگ برنامه

logهای برنامه به شکل JSON line روی stdout هستند. `DJANGO_LOG_LEVEL` (پیش‌فرض `INFO`) سطح جزئیات را کنترل می‌کند. هر رکورد در صورت دسترس، زمان UTC، سطح، logger، شناسهٔ درخواست، شناسهٔ کاربر و شناسهٔ task سلری را دارد. رکورد پایان HTTP شامل template مسیر، status و مدت است. سرور request ID را می‌سازد و در `X-Request-ID` برمی‌گرداند؛ به شناسهٔ ارسال‌شده از کلاینت اعتماد نمی‌شود. taskهایی که هنگام درخواست منتشر می‌شوند شناسهٔ همان درخواست را می‌گیرند، اما task زمان‌بندی‌شده request ID ندارد.

بدنهٔ درخواست، اعتبارنامه، OTP، token، شمارهٔ تلفن یا محتوای خصوصی کارت را log نکنید. نام فیلدهای ساخت‌یافتهٔ حساس و الگوهای رایج secret به‌عنوان محافظ پاک‌سازی می‌شوند؛ ایمن‌بودن متن آزاد دلخواه تضمین‌پذیر نیست. log exception نوع خطا و محل‌های stack را دارد، اما پیام exception و خطوط منبع را حذف می‌کند. flagهای سطح log Celery در Compose تغییر نکرده‌اند؛ log برنامه از `DJANGO_LOG_LEVEL` استفاده می‌کند.
