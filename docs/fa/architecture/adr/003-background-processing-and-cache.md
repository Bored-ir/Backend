# ADR ۰۰۳: جداسازی پردازش ناهمگام از کش burndown

- **وضعیت:** در کد و پیکربندی Compose مشاهده شده است
- **شواهد:** `compose.yaml`، `config/settings.py`، `config/celery.py`، `core/cache_helper.py`

## تصمیم مشاهده‌شده

Celery از یک سرویس Redis برای broker و backend نتیجه استفاده می‌کند. کش ردیف‌های نمایشی burndown از Redis جداگانه با حافظهٔ محدود، eviction از نوع LRU و بدون persistence استفاده می‌کند. مقدارهای کش JSON هستند؛ miss یا خطای Redis به بارگیری از پایگاه داده برمی‌گردد.

## پیامدها

eviction کش نمی‌تواند پیام task را از سرویس broker حذف کند. کش صریحاً منبع حقیقت نیست. taskهای Celery یادآورها، نگه‌داری اعلان، جلو بردن sprint و embedding کارت را مدیریت می‌کنند؛ Beat سه مورد اول را زمان‌بندی می‌کند. در حال حاضر کش برای خواندن ردیف‌های burndown استفاده می‌شود و کش retrospective پیاده‌سازی سطح برنامهٔ خودش را دارد.
