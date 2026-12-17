# گردش‌کارهای احراز هویت

## OTP ثبت‌نام و ایجاد حساب

ثبت‌نام با شمارهٔ تلفن انجام می‌شود، اما احراز هویت نهایی با گذرواژه است. ارسال OTP به CAPTCHA ثبت‌نام نیاز دارد؛ سپس کد از طریق SMS.IR فرستاده می‌شود. ثبت‌نام در درخواست جداگانه‌ای کد را بررسی و حساب را ایجاد می‌کند. `accounts.signals.create_user_profile` پس از درج کاربر، پروفایل یک‌به‌یک را می‌سازد. پاسخ ثبت‌نام JWT صادر نمی‌کند؛ حساب تازه باید جداگانه وارد شود.

اعتبارسنج شمارهٔ مشترک فقط بررسی می‌کند مقدار با `09` شروع شود و ۱۱ نویسه داشته باشد؛ بررسی نمی‌کند هر ۱۱ نویسه رقم باشند یا قالب‌های دیگر را عادی‌سازی کند. serializerهای ثبت‌نام، ارسال OTP، فراموشی و بازنشانی گذرواژه از همین validator استفاده می‌کنند. پایگاه داده یکتایی رشتهٔ ذخیره‌شدهٔ شماره را اعمال می‌کند.

```mermaid
sequenceDiagram
    actor Client as کلاینت
    participant API as Django API
    participant Captcha as ذخیرهٔ CAPTCHA
    participant DB as PostgreSQL
    participant SMS as SMS.IR

    Client->>API: GET /api/accounts/captcha/ یا مسیر پکیج CAPTCHA
    API-->>Client: کلید/تصویر چالش
    Client->>API: POST /api/accounts/send-otp/ {phone,captcha_key,captcha_value}
    API->>Captcha: اعتبارسنجی و مصرف چالش
    alt چالش نامعتبر/منقضی
        API-->>Client: خطای اعتبارسنجی 400
    else چالش معتبر
        API->>DB: بی‌اعتبارکردن OTP استفاده‌نشدهٔ قبلی؛ درج OTP ثبت‌نام
        API->>SMS: ارسال کد تأیید
        alt خطای provider
            API-->>Client: شکست SMS با 502
        else ارسال موفق
            API-->>Client: OTP ارسال شد، 200
        end
    end
    Client->>API: POST /api/accounts/register/ {phone,otp,password,confirm_password}
    API->>DB: قفل/خواندن جدیدترین OTP؛ بررسی انقضا، تلاش، کد
    alt OTP/گذرواژه نامعتبر
        API-->>Client: خطای اعتبارسنجی 400
    else معتبر
        API->>DB: ساخت User (تلفن تأییدشده)
        API->>DB: post_save پروفایل می‌سازد
        API-->>Client: شناسهٔ کاربر، phone_number، display_name با 201
    end
```

`OTPService` با ماژول `secrets` کد شش‌رقمی می‌سازد و آن را با انقضای تنظیم‌شدهٔ پنج‌دقیقه‌ای در پایگاه داده نگه می‌دارد. کد تازه، کدهای قبلی استفاده‌نشده را برای همان مقصد/کاربرد used می‌کند. تأیید، جدیدترین ردیف منطبق را قفل می‌کند و پس از کد نادرست `attempt_count` را زیاد می‌کند؛ حد تنظیم‌شده پنج تلاش است. پیش از مقایسهٔ کد، used/expired/محدودیت تلاش بررسی می‌شود. کد صحیح ثبت‌نام در همان مرحلهٔ اعتبارسنجی serializer فوراً مصرف می‌شود، پیش از بررسی تطبیق گذرواژه و ساخت حساب. مقدار OTP در این پیاده‌سازی به‌صورت متن ساده در فیلد `code` ذخیره می‌شود. مدل کاربردهای login، تأیید ایمیل/تلفن و `password_reset` را نیز تعریف می‌کند، اما مسیرهای HTTP بررسی‌شده از `registration` و `forgot_password` استفاده می‌کنند.

سرویس CAPTCHA هنگام بررسی، چالش را قفل و حذف می‌کند؛ حتی اگر پاسخ غلط یا چالش منقضی باشد. هر challenge فقط یک بار قابل‌آزمون است. endpoint، OTP را پیش از فراخوانی SMS.IR می‌سازد. اگر تحویل شکست بخورد پاسخ 502 برمی‌گردد اما ردیف OTP تا انقضا یا ارسال بعدی باقی می‌ماند. ارسال بعدی فقط OTPهای استفاده‌نشدهٔ همان مقصد و کاربرد را invalidate می‌کند. تنظیم DRF کلاس throttling ندارد؛ بنابراین اینجا rate limit سطح برنامه برای ارسال OTP یا بررسی گذرواژه تعریف نشده است.

ثبت‌نام در اعتبارسنجی serializer OTP را بررسی می‌کند و پیش از تطبیق گذرواژه و ایجاد ردیف کاربر، آن را مصرف‌شده علامت می‌زند. بنابراین عدم تطبیق گذرواژه یا شکست بعدی ایجاد حساب، OTP معتبر را هم مصرف می‌کند. گذرواژهٔ ثبت‌نام حداقل هشت نویسه و شامل حروف کوچک، بزرگ، عدد و نویسهٔ ویژه است. serializer بازنشانی، تطبیق مقدارها و حداقل طول هشت را بررسی می‌کند اما همان شرط دسته‌بندی حروف را اعمال نمی‌کند و `validate_password()` جنگو را فرا نمی‌خواند.

## ورود، تمدید و خروج

```mermaid
sequenceDiagram
    actor Client as کلاینت
    participant API as Django API
    participant DB as PostgreSQL / blacklist در SimpleJWT

    Client->>API: POST /api/accounts/login/ {phone,password}
    API->>DB: احراز هویت و بارگیری کاربر فعال
    alt اعتبارنامه نامعتبر یا حساب غیرفعال
        API-->>Client: خطای serializer با 400
    else معتبر
        API->>DB: ساخت refresh token
        API-->>Client: {message,access} با 200 + refresh cookie HttpOnly
    end
    Client->>API: درخواست محافظت‌شده با Authorization: Bearer access
    API->>DB: resolve کاربر JWT
    API-->>Client: پاسخ محافظت‌شده یا 401
    Client->>API: POST /api/accounts/refresh/ همراه refresh cookie
    alt cookie نیست یا token نامعتبر/منقضی است
        API-->>Client: 401؛ پاسخ token نامعتبر cookie را پاک می‌کند
    else معتبر
        API->>DB: چرخاندن refresh و blacklist توکن قبلی
        API-->>Client: {access} با 200 + cookie جایگزین
    end
    Client->>API: POST /api/accounts/logout/ همراه cookie در صورت وجود
    API->>DB: blacklist کردن refresh token قابل‌خواندن
    API-->>Client: 200 و حذف refresh cookie
```

عمر پیش‌فرض access پانزده دقیقه و refresh هفت روز است. SimpleJWT از HS256 و secret key جنگو استفاده می‌کند. refresh/logout به access token نیاز ندارند. خروج حتی اگر cookie موجود یا معتبر نباشد موفق برمی‌گردد. retry درخواست اولیه توسط فرانت‌اند پس از refresh تأییدنشده است.

## بازیابی گذرواژه و OTP تغییر گذرواژه

`POST /api/accounts/password/forgot/` شمارهٔ معتبر متعلق به حساب موجود می‌گیرد و OTP با کاربرد `forgot_password` می‌فرستد؛ بر خلاف OTP ثبت‌نام CAPTCHA نمی‌خواهد. serializer در صورت ناشناخته‌بودن شماره خطا می‌دهد، پس endpoint وجود حساب را افشا می‌کند. `POST /api/accounts/password/verify-otp/` کد را بررسی و `is_verified`/`verified_at` را بدون مصرف آن ثبت می‌کند؛ تلاش دوباره برای OTP تأییدشده رد می‌شود. `POST /api/accounts/password/reset/` جدیدترین OTP تأییدشده و استفاده‌نشده و کاربر را قفل می‌کند، زمان تأیید را در بازهٔ پنج‌دقیقه‌ای می‌سنجد، گذرواژه را عوض و OTP را مصرف می‌کند. چون بررسی reset از `verified_at` استفاده می‌کند، نه بررسی دوبارهٔ `expires_at` اصلی، کدی که نزدیک انقضای اولیه تأیید شده باشد می‌تواند تا پنج دقیقه پس از تأیید قابل‌استفاده بماند.

handler بازنشانی، refresh tokenهای موجود را صریحاً blacklist نمی‌کند و access tokenهای صادرشده را revoke نمی‌کند. پس از reset، اعتبار توکن از قواعد عادی انقضا/blacklist پیروی می‌کند؛ این مسیر hook ابطال توکن در تغییر گذرواژه ندارد.

`POST /api/accounts/change-password/request-otp/` JWT لازم دارد اما `request.user.phone` را می‌خواند. مدل سفارشی `User` فیلد `phone_number` دارد، نه `phone`؛ بنابراین handler بررسی‌شده ظاهراً برای کاربر معمولی پیام «شمارهٔ تلفنی ثبت نشده» می‌دهد. این مسیر از کاربرد `forgot_password` استفاده می‌کند و endpoint تکمیل تغییر گذرواژهٔ احراز‌شدهٔ جداگانه‌ای تعریف نشده است. تا زمان تأیید زمان اجرا، این مورد را نقص احتمالی پیاده‌سازی بدانید.

## رفتار خطا و امنیت

- OTP ثبت‌نام مفقود/نامعتبر/منقضی، عدم تطبیق یا تمام شدن تلاش‌ها به خطای اعتبارسنجی منجر می‌شود؛ شکست provider پیامک HTTP 502 است.
- اعتبارنامهٔ ورود نادرست و حساب غیرفعال خطای اعتبارسنجی serializer (HTTP 400) است، نه 401 جداگانه.
- refresh بدون cookie، 401 می‌دهد؛ token نامعتبر/منقضی cookie را پاک می‌کند. بررسی اعتبار token در `/api/token/verify/` نیز وجود دارد.
- refresh cookie، `HttpOnly` و `SameSite=Lax` است و فقط وقتی `DEBUG` خاموش است `Secure` دارد. endpointهای cookie سفارشی بررسی مستقل CSRF token اضافه نمی‌کنند. رفتار واقعی host/origin استقرار را جداگانه بررسی کنید.
- access token اعتبارنامهٔ Bearer است و باید در Authorization header فرستاده شود. روش ذخیرهٔ فرانت‌اند نامشخص است چون کد آن موجود نیست.
