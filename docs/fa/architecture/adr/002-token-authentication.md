# ADR ۰۰۲: JWT دسترسی کوتاه‌عمر و JWT تمدید در cookie

- **وضعیت:** در کد فعلی مشاهده شده است
- **شواهد:** `config/settings.py`، `accounts/views/login.py`، `accounts/views/token.py`، `accounts/views/logout.py`

## تصمیم مشاهده‌شده

ورود، JWT دسترسی ۱۵ دقیقه‌ای را در JSON برمی‌گرداند و JWT تمدید هفت‌روزه را در cookie با نام `refresh` و ویژگی `HttpOnly` قرار می‌دهد. cookie به مسیر `/api/accounts/` محدود است، `SameSite=Lax` دارد و بیرون از DEBUG ویژگی Secure می‌گیرد. چرخش refresh و blacklist کردن توکن قبلی پس از چرخش فعال‌اند. خروج تلاش می‌کند توکن cookie را blacklist و سپس پاک کند.

## پیامدها و مرزها

JavaScript نمی‌تواند refresh cookie را بخواند، در حالی که درخواست‌های API باید JWT دسترسی را در header از نوع Bearer بفرستند. فرانت‌اند باید cookie را همراه درخواست refresh ارسال کند، اما بدون کد فرانت‌اند این رفتار قابل تأیید نیست. viewهای refresh و logout درخواست ناشناس را می‌پذیرند و اعتبار را از cookie می‌خوانند. این viewها exchange جداگانهٔ CSRF token ندارند؛ سیاست استقرار باید همراه تنظیمات cookie و origin بررسی شود.
