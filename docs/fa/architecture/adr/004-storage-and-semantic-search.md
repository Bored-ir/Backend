# ADR ۰۰۴: رسانهٔ محلی و embedding معنایی مبتنی بر JSON

- **وضعیت:** در کد فعلی مشاهده شده است
- **شواهد:** `compose.yaml`، `config/settings.py`، `boards/models.py`، `boards/services/embedding_service.py`، `boards/services/semantic_search_service.py`

## تصمیم مشاهده‌شده

فایل‌های پروفایل، پیوست کارت و پس‌زمینهٔ برد با ذخیره‌سازی رسانهٔ Django استفاده می‌شوند که در Compose ارائه‌شده روی volume Docker mount شده است. embedding کارت‌ها به شکل آرایهٔ JSON نگه‌داری می‌شود. بک‌اند API بیرونی embedding سازگار با OpenAI را فراخوانی می‌کند و شباهت کسینوسی را در Python روی embeddingهای یک برد محاسبه می‌کند.

## پیامدها

volume رسانه باید مستقل از پایگاه داده نگه‌داری و پشتیبان‌گیری شود. embedding و جست‌وجو به API بیرونی پیکربندی‌شده نیاز دارند. جست‌وجو می‌تواند همهٔ embeddingهای مطابق یک برد را در حافظه و batchهای CPU برنامه پردازش کند. فهرست وابستگی، `pgvector` را دارد اما پیاده‌سازی از عملیات برداری PostgreSQL استفاده نمی‌کند.
