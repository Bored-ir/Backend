# نمای مؤلفه‌های Django (سطح ۳ C4)

بک‌اند یک پروژهٔ Django با برنامه‌های دامنه‌ای است. همهٔ viewها منطق کسب‌وکار را به یک شکل به لایهٔ سرویس واگذار نمی‌کنند: عملیات برد لایهٔ سرویس گسترده‌ای دارد، در حالی که بعضی handlerهای حساب، دعوت، بازنگری و burndown مستقیماً با ORM کار می‌کنند.

```mermaid
flowchart TB
    http[مسیریابی و viewهای DRF]
    accounts[accounts<br/>کاربر سفارشی، OTP، پروفایل، JWT]
    boards[boards<br/>فضای کاری، برد، کارت، دعوت]
    retro[retrospectives<br/>فهرست، ورودی، واکنش]
    burn[burndown<br/>ورودی روزانه و دسترسی sprint]
    core[core<br/>لاگ JWT، middleware درخواست، کش JSON]
    services[سرویس‌های دامنه<br/>قواعد کسب‌وکار و ساخت پرس‌وجو]
    orm[لایهٔ مدل/ORM جنگو]
    pg[(PostgreSQL)]
    redis[(Redis کش / broker سلری)]
    celery[Celery tasks]
    ext[SMS.IR و API بردارسازی]

    http --> accounts
    http --> boards
    http --> retro
    http --> burn
    http --> core
    accounts --> services
    boards --> services
    retro --> services
    burn --> services
    http --> orm
    services --> orm
    orm --> pg
    core --> redis
    services --> celery
    celery --> orm
    accounts --> ext
    celery --> ext
    boards --> ext
```

## مسئولیت برنامه‌ها و مسیرهای نمونه

| برنامه | مسئولیت‌ها | پیاده‌سازی نمونه |
|---|---|---|
| `accounts` | `accounts.User`، پروفایل و OTP، جریان ثبت‌نام/ورود/گذرواژه، endpointهای آواتار/رزومه/پروفایل | `accounts/urls.py`، `accounts/views/`، `accounts/services/otp_service.py`، `accounts/serializers/` |
| `boards` | فضاهای کاری، برد، اعضا، دعوت، اعلان، کارت، برچسب، دیدگاه، فایل، فعالیت، یادآور و جست‌وجوی معنایی | `boards/urls.py`، `boards/views/`، `boards/services/`، `boards/tasks.py` |
| `retrospectives` | بازنگری sprint برد، فهرست‌ها، ورودی اعضا، بازبینی، واکنش و کش خواندن | `retrospectives/urls.py`، `retrospectives/views/`، `retrospectives/services/` |
| `burndown` | وضعیت دسترسی sprint، ورودی روزانهٔ اعضا، خلاصهٔ محاسباتی برد و خروجی CSV | `burndown/urls.py`، `burndown/views/burndown_views.py`، `burndown/services/` |
| `core` | زمینه/قالب لاگ JSON، middleware شناسهٔ درخواست، serializer و helper کش، مسیرهای سلامت | `core/logging.py`، `core/middleware.py`، `core/cache_helper.py`، `core/urls.py` |

## نمونهٔ مسیر درخواست

**خواندن برد:** `config/urls.py`، `boards.urls` را زیر `/api/boards/` قرار می‌دهد؛ `retrieve_board` و `BoardService.get_accessible_board` دسترسی برد را بررسی می‌کنند؛ serializerها دادهٔ پاسخ را می‌سازند و ORM از PostgreSQL می‌خواند. برخی handlerهای نزدیک مستقیماً مدل‌ها را می‌خوانند؛ بنابراین استفاده از service یک الگو است، نه مرزی اجباری در همه‌جا.

**خواندن burndown:** درخواست `burndown_board` با `LoggingJWTAuthentication` سراسری احراز می‌شود؛ `BurndownService` عضویت و دسترسی sprint را مشخص می‌کند؛ view ردیف‌های `Card` را تجمیع می‌کند و ورودی‌های روزانه را از `BurndownCache` می‌گیرد؛ خروجی serializer با `CacheHelper` در alias اختصاصی Redis کش می‌شود. در صورت خطای کش، loader پایگاه داده اجرا می‌شود.

**ثبت‌نام با OTP:** `SendOTPView` ورودی را اعتبارسنجی و CAPTCHA را مصرف می‌کند، سپس `OTPService` را فراخوانی می‌کند و پیام را به SMS.IR می‌فرستد. درخواست بعدی ثبت‌نام، OTP را در `RegisterSerializer` اعتبارسنجی و `User` را ایجاد می‌کند؛ signal پس از ذخیرهٔ حساب، `Profile` را می‌سازد.

موضوعات مشترک دیگر با middleware، احراز هویت، signal مدل یا task زمان‌بندی‌شده پیاده‌سازی شده‌اند؛ آن‌ها سرویس‌های قابل استقرار جداگانه نیستند.

## مؤلفه‌های مشترک و رفتار درخواست

- **احراز هویت:** `LoggingJWTAuthentication` از احراز هویت JWT در SimpleJWT ارث می‌برد و شناسهٔ کاربر را در زمینهٔ لاگ می‌گذارد. این کلاس سیاست مجوز جداگانه‌ای اضافه نمی‌کند.
- **ثبت درخواست:** نخستین middleware پیکربندی‌شده شناسهٔ UUID درخواست می‌سازد، روش/مسیر/وضعیت/مدت را ثبت می‌کند، `X-Request-ID` را برمی‌گرداند و متغیرهای زمینه را پاک می‌کند. برای درخواست DRF، احراز JWT شناسهٔ کاربر را اضافه می‌کند؛ بدنهٔ درخواست لاگ نمی‌شود.
- **Signalها:** `accounts.signals` هنگام ایجاد `User`، `Profile` را می‌سازد. `boards.signals` فعالیت کارت و پیامدهای اعلان را ثبت می‌کند، وضعیت یادآورها را همگام می‌کند، حذف فایل ذخیره‌شده را پس از commit انجام می‌دهد و پس از تغییر عنوان/توضیحات کارت، کار embedding را بعد از commit به صف می‌فرستد.
- **اعتبارسنجی:** بیشتر اعتبارسنجی ورودی بر عهدهٔ DRF serializerها است. بعضی سرویس‌ها `full_clean()` را فراخوانی می‌کنند (مانند سرویس فهرست برد)؛ `.save()` معمولی مدل، `clean()` را خودکار اجرا نمی‌کند. اعتبارسنجی را باید برای هر endpoint و سرویس جداگانه بررسی کرد.
- **ذخیرهٔ موردهای اخیر:** `RecentService` مستقیماً از `CELERY_BROKER_URL` استفاده می‌کند و حداکثر ۲۰ شناسهٔ اخیر هر کاربر/نوع را در مجموعهٔ مرتب‌شدهٔ Redis ذخیره می‌کند. با اینکه از پایگاه دادهٔ Redis مربوط به broker استفاده می‌کند، این داده وضعیت برنامه است، نه پیام/نتیجهٔ Celery.
- **فضاهای نام کش:** کش پاسخ برد (`boards:api`)، فهرست بردهای متعلق به کاربر (`boards:owned-list`)، کش API بازنگری (`retrospectives:api`) و کش ورودی burndown (`burndown:entries`) از `CacheHelper` مشترک استفاده می‌کنند، اما گروه و پارامتر جدا دارند.

برای فهرست مسیرها و پارامترهای مهم درخواست، [فهرست API](08-api-surface.md) و برای جزئیات دامنه، [گردش‌کار برد، کارت و بازنگری](../workflows/03-board-card-retrospective-flows.md) را ببینید.
