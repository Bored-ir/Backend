# فهرست سطح API

این فهرست از `config/urls.py` و ماژول‌های URL برنامه‌ها استخراج شده است. مگر آن‌هایی که در ادامه عمومی معرفی شده‌اند، مسیرها به‌طور پیش‌فرض `IsAuthenticated` و `LoggingJWTAuthentication` را از `REST_FRAMEWORK` می‌گیرند. مسیر عمومی یعنی view صریحاً `AllowAny` دارد یا برای خواندن cookie توکن، احراز هویت را غیرفعال کرده است. احراز هویت به‌تنهایی مجوز دسترسی به یک برد خاص را نمی‌دهد؛ هر قابلیت دسترسی منبع خود را بررسی می‌کند.

## حساب‌ها (`/api/accounts/`)

| روش | مسیر | کاربرد/رفتار مهم |
|---|---|---|
| POST | `register/` | عمومی. OTP ثبت‌نام و گذرواژه‌ها را بررسی و حساب را ایجاد می‌کند. |
| POST | `send-otp/` | عمومی. CAPTCHA را اعتبارسنجی و OTP ثبت‌نام را پیامک می‌کند. |
| POST | `login/` | عمومی. ورود با تلفن/گذرواژه؛ access JWT در JSON و refresh cookie. |
| POST | `logout/` | عمومی؛ تلاش برای blacklist کردن refresh cookie، سپس حذف cookie. |
| POST | `refresh/` | عمومی؛ refresh cookie را می‌خواند و در صورت اعتبار token را می‌چرخاند. |
| GET | `profile/` | پروفایل کاربر فعلی. |
| PATCH | `profile/update/` | تغییر جزئیات کاربر/پروفایل که serializer اجازه می‌دهد. |
| PATCH | `profile/template/` | تغییر تنظیمات پوسته. |
| GET | `profile/members/{user_id}/` | پروفایل عضو طبق بررسی رابطهٔ برد در view. |
| GET | `profile/members/{user_id}/avatar/` | دریافت آواتار عضو دیگر از مسیر پروفایل عضو. |
| GET | `profile/members/{user_id}/resume/` | دریافت رزومهٔ عضو دیگر از مسیر پروفایل عضو. |
| PUT, DELETE | `profile/avatar/` | بارگذاری/حذف آواتار کاربر فعلی. |
| GET | `profile/avatar/file/` | دریافت فایل آواتار کاربر فعلی. |
| PUT, DELETE | `profile/resume/` | بارگذاری/حذف رزومهٔ کاربر فعلی. |
| GET | `profile/resume/file/` | دریافت فایل رزومهٔ کاربر فعلی. |
| POST | `password/forgot/` | عمومی. درخواست OTP فراموشی گذرواژه برای شمارهٔ موجود. |
| POST | `password/verify-otp/` | عمومی. تأیید OTP فراموشی گذرواژه. |
| POST | `password/reset/` | عمومی. تعیین گذرواژه با OTP که اخیراً تأیید شده است. |
| POST | `change-password/request-otp/` | احراز‌شده؛ ناسازگاری احتمالی `phone`/`phone_number` در [گردش‌کار احراز هویت](../workflows/01-authentication-flow.md) توضیح داده شده است. |
| GET | `captcha/` | endpoint تولید CAPTCHA. |

`/api/token/verify/` مسیر عمومی POST جداگانه است. `/captcha/` مسیرهای پکیج `django-simple-captcha` را هم دارد. پروژه همچنین `/api/schema/`، `/api/docs/`، `/api/redoc/` و `/api/health/` را منتشر می‌کند.

## برد، workspace و کارت (`/api/boards/`)

| روش | مسیر | کاربرد/دسترسی |
|---|---|---|
| GET | `` (مجموعه) | فقط بردهای متعلق به کاربر فعلی را فهرست می‌کند، نه همهٔ بردهای قابل‌دسترسی. |
| POST | `create/` | ساخت برد در workspace متعلق به کاربر. |
| GET | `{board_id}/` | خواندن برد مالک/عضو/عمومی؛ تاریخچهٔ board اخیر را به‌روز می‌کند. |
| PATCH | `{board_id}/update/` | تنظیمات برد؛ مالک/مدیر با محدودیت فیلدهای مخصوص مالک. |
| PATCH | `{board_id}/visibility/` | تغییر عمومی/خصوصی بودن؛ فقط مالک در منطق سرویس/view. |
| DELETE | `{board_id}/delete/` | حذف برد؛ عملیات فقط برای مالک. |
| GET, PUT, DELETE | `{board_id}/background/` | خواندن/بارگذاری/حذف پس‌زمینه؛ نوع و اندازه از serializer. |
| GET | `avatar-colors/` | خواندن پالت رنگ آواتار برد. |
| GET | `{board_id}/members/` | مالک و اعضا همراه نقش/پروفایل/رنگ آواتار. |
| GET | `{board_id}/cards/` | خواندن کارت‌ها از جمله بایگانی‌شده؛ `list_id` و `assigned_to_me=true` اختیاری و محدود به برد. |
| POST | `{board_id}/cards/` | ساخت کارت؛ شمارهٔ بعدی برد، جایگاه و sprint جاری پیش‌فرض را می‌گیرد. |
| GET, PATCH, PUT, DELETE | `cards/{card_id}/` | خواندن/تغییر/حذف کارت؛ تغییر برای غیرعضو در برد عمومی رد می‌شود. |
| GET, POST | `{board_id}/lists/` | خواندن فهرست فعال/کارت با جست‌وجوی متنی یا معنایی و فیلترها، یا ساخت فهرست. |
| PUT, PATCH, DELETE | `{board_id}/lists/{list_id}/` | تغییر یا حذف فهرست؛ تغییر فقط نام/موقعیت را می‌پذیرد و سرویس مالک/مدیر را لازم دارد. |
| GET | `{board_id}/filters/` | اولویت‌ها، labelها و امتیازهای کارت فعال موجود. |
| GET | `{board_id}/status/` | پیشرفت برد و sprint انتخابی، زمان/ظرفیت sprint و کارت‌های آن. |
| GET | `dashboard/` | بردهای مالکیت‌شده/عضوشده به تفکیک workspace؛ `search` و `access=all|manageable`. |
| GET | `recent/` | بردها/workspaceهای اخیر از Redis، با بررسی دوبارهٔ دسترسی پایگاه داده. |
| GET, POST | `workspaces/` | فهرست/جست‌وجو/مرتب‌سازی workspaceهای قابل‌دیدن یا ساخت workspace. |
| GET, PATCH, DELETE | `workspaces/{workspace_id}/` | خواندن در صورت دسترسی؛ update/delete برای مالک؛ حذف فقط وقتی خالی باشد (وگرنه 409). |
| GET | `workspaces/{workspace_id}/sidebar/` | مالک workspace همهٔ بردها را می‌بیند؛ دیگران فقط بردهای متعلق/عضوشده. |
| GET | `{board_id}/activities/` | فعالیت صفحه‌بندی‌شده؛ فقط مالک/عضو، حتی برای برد عمومی. |
| GET | `{board_id}/export/json/` | snapshot JSON نسخه‌دار؛ باید هر دو انتهای بازهٔ sprint یا هیچ‌کدام ارسال شود. خروجی غیرعضو عمومی activity کارت ندارد. |
| GET, POST | `cards/{card_id}/comments/` | خواندن/افزودن متن Markdown خام برای کارت قابل‌دسترسی. |
| PATCH, DELETE | `comments/{comment_id}/` | نویسنده نظر را تغییر/حذف می‌کند؛ مدیر می‌تواند نظر کاربر دیگر را مدیریت/حذف کند. |
| GET, POST | `cards/{card_id}/attachments/` | فهرست/بارگذاری چندگانهٔ `files` به شکل multipart؛ ۱–۱۰ فایل، هر کدام حداکثر ۱۰ MB و کل درخواست ۵۰ MB. |
| GET | `attachments/{attachment_id}/download/` | دانلود احراز‌شده برای کارت قابل‌دسترسی. |
| DELETE | `attachments/{attachment_id}/` | حذف بارگذار خود فایل یا مدیری که مجوز دارد. |
| GET, POST | `{board_id}/card-labels/` | خواندن/ساخت label؛ ساخت فقط برای مالک/مدیر. |
| PATCH, DELETE | `{board_id}/card-labels/{label_id}/` | تغییر/حذف label؛ فقط مالک/مدیر. |
| GET, POST | `cards/{card_id}/checklists/` | خواندن/ساخت checklist؛ ساخت نیازمند کاربر دارای دسترسی ویرایش برد است. |
| PATCH, DELETE | `checklists/{checklist_id}/` | تغییر نام/حذف checklist؛ نیازمند دسترسی ویرایش. |
| GET, POST | `checklists/{checklist_id}/items/` | خواندن/افزودن آیتم؛ افزودن نیازمند دسترسی ویرایش است. |
| GET, PATCH, DELETE | `checklist-items/{item_id}/` | خواندن/تغییر/حذف؛ تکمیل مسیر مجازتری برای عضو دارد و سایر تغییرها محدودترند. |
| GET, PUT | `notification-preferences/` | خواندن/تغییر روزهای پیش‌فرض یادآور و کلید فعال‌سازی؛ PUT یادآورها روی کارت‌های فعلی را نیز همگام می‌کند. |
| GET, PUT, DELETE | `cards/{card_id}/reminder/` | کاربر منتسب، یادآور کارت را پیکربندی می‌کند. کارت باید فعال و موعد آینده داشته باشد. |

## دعوت، عضویت و اعلان (`/api/boards/`)

| روش | مسیر | کاربرد |
|---|---|---|
| POST | `{board_id}/invitations/` | دعوت حساب موجود با شماره؛ مالک/مدیر؛ اعلان می‌سازد. |
| POST | `{board_id}/invite-link/` | ساخت پیوند دعوت حامل توکن هفت‌روزه؛ مالک/مدیر. |
| POST | `invitations/{invitation_id}/accept/` | پذیرش دعوت تلفنی خطاب‌شده به کاربر. |
| POST | `invitations/{invitation_id}/reject/` | رد دعوت تلفنی خطاب‌شده به کاربر. |
| POST | `invite-links/{token}/accept/` | پذیرش پیوند حامل توکن توسط کاربر واردشده. |
| PATCH | `{board_id}/members/{member_id}/role/` | تغییر نقش؛ مالک/مدیر مدیریت می‌کنند، فقط مالک نقش admin را تغییر می‌دهد؛ تغییر واقعی اعلان دارد. |
| DELETE | `{board_id}/members/{member_id}/` | حذف عضو توسط مالک/مدیر؛ مالک حذف نمی‌شود؛ انتساب کارت‌های او پاک می‌شود. |
| DELETE | `{board_id}/members/leave/` | عضو فعلی برد را ترک و انتساب کارت‌هایش را پاک می‌کند؛ مالک نمی‌تواند. |
| GET | `notifications/` | خواندن اعلان‌های خود کاربر؛ فیلتر اختیاری `type`. |
| POST | `notifications/{notification_id}/read/` | علامت‌گذاری اعلان خود کاربر به‌عنوان خوانده‌شده. |

در جدول URL فعلی، مسیر لغو دعوت یا جزئیات دعوت وجود ندارد.

### رفتار dashboard، workspace و موارد اخیر

Dashboard بردهای تحت مالکیت کاربر و بردهایی که عضو آن‌هاست را شامل می‌شود. `access=all` پیش‌فرض، هر دو را برمی‌گرداند؛ `access=manageable` به بردهای تحت مالکیت و بردهایی که کاربر در آن‌ها مدیر است محدود می‌شود. جست‌وجو تطبیق زیررشته‌ای بدون حساسیت به بزرگی/کوچکی روی نام/توضیح برد و نام workspace است. نتیجه‌ها بر اساس نام workspace و سپس زمان به‌روزرسانی برد مرتب و بر اساس workspace گروه‌بندی می‌شوند. تعداد افراد، مالک را فقط وقتی به تعداد عضویت‌ها اضافه می‌کند که مالک ردیف عضویت نداشته باشد.

endpoint مجموعهٔ برد از dashboard محدودتر است و فقط بردهای متعلق به درخواست‌کننده را می‌دهد. کاربر workspaceهای خودش یا workspaceهایی را می‌بیند که بردی در آن متعلق به او یا محل عضویت اوست. جست‌وجوی workspace روی نام و توضیح است؛ مرتب‌سازی workspace جدیدتر (`recent`، پیش‌فرض) یا workspace با بردهای قابل‌دسترسی بیشتر (`most_board`) را پشتیبانی می‌کند. sidebar قاعدهٔ جدا دارد: مالک workspace همهٔ بردها را می‌بیند؛ دیگران فقط بردهای خود یا محل عضویت را. اگر غیرمالک هیچ برد قابل‌دسترسی نداشته باشد، endpoint 404 می‌دهد.

بازکردن برد و خواندن جزئیات workspace تاریخچهٔ اخیر کاربر را به‌روز می‌کند. Redis حداکثر ۲۰ شناسه برای هر کاربر/نوع در sorted set با timestamp یونیکس ذخیره می‌کند. endpoint اخیرها پیش از برگرداندن هر مورد، دسترسی فعلی برد/workspace را بررسی می‌کند؛ شناسهٔ منقضی‌شده دسترسی نمی‌دهد. این مجموعه‌ها از `CELERY_BROKER_URL` استفاده می‌کنند؛ پیامد عملیاتی در [پردازش پس‌زمینه و کش](06-background-processing-and-caching.md) آمده است.

## بازنگری‌ها (`/api/retrospectives/`)

| روش | مسیر | کاربرد |
|---|---|---|
| GET, POST | `boards/{board_id}/` | فهرست بازنگری‌های قابل‌دیدن یا ساخت (فقط مدیر). |
| GET, PATCH, DELETE | `{retrospective_id}/` | خواندن بازنگری قابل‌دیدن؛ مدیر فرادادهٔ sprint، عنوان/خلاصه، دیدپذیری/ویرایش‌پذیری و مدیران فهرست را تغییر یا حذف می‌کند. |
| POST | `{retrospective_id}/lists/` | مدیر/مدیر فهرست تعیین‌شده فهرست می‌سازد. |
| PATCH, DELETE | `{retrospective_id}/lists/{list_id}/` | تغییر نام/حذف فهرست؛ مدیر یا مدیر فهرست، با رعایت ویرایش‌پذیری. |
| POST | `lists/{list_id}/entries/` | عضو برد در بازنگری قابل‌دیدن/ویرایش ورودی می‌افزاید؛ ورودی عضو pending و ورودی مدیر پذیرفته است. |
| POST | `lists/{list_id}/entries/reorder/` | مدیر یا مدیر فهرست، ورودی‌هایی را که در نقش خود می‌بیند مرتب می‌کند. |
| POST | `entries/{entry_id}/review/` | مدیر ورودی را می‌پذیرد/رد می‌کند یا دیدپذیری ورودی پذیرفته‌شده را تغییر می‌دهد. |
| DELETE | `entries/{entry_id}/` | نویسنده ورودی خودش را حتی اگر ناشناس باشد حذف می‌کند؛ مسیر ویرایش وجود ندارد. |
| POST, DELETE | `entries/{entry_id}/reaction/` | عضو روی ورودی پذیرفته‌شده و قابل‌دیدن like/dislike می‌زند؛ POST واکنش قبلی را جایگزین می‌کند. |

## Burndown (`/api/burndown/`)

| روش | مسیر | کاربرد |
|---|---|---|
| GET, POST | `boards/{board_id}/` | خواندن خلاصه و ورودی‌های sprint انتخابی/جاری؛ POST ورودی روزانهٔ کاربر فعلی را می‌سازد/به‌روز می‌کند. |
| PATCH | `boards/{board_id}/access/` | مالک/مدیر وضعیت sprint را `disabled`، `view_only` یا `editable` می‌کند. |
| GET | `boards/{board_id}/export.csv` | خروجی CSV ورودی‌های روزانهٔ فیلترشده؛ عضویت لازم است؛ برای کاهش اجرای فرمول صفحه‌گسترده، متن شبیه فرمول پیشوند می‌گیرد. |

فیلترهای query شامل `sprint_number`، `member_id`، `date_from` و `date_to` هستند؛ اعتبارسنجی به endpoint بستگی دارد. پیش از استفاده به‌عنوان مشخصات API، view و serializer را برای فیلدهای دقیق پاسخ و وضعیت‌های HTTP ببینید. schema تولیدشده در `/api/schema/` موجود است.

مسیرهای burndown به مالک یا عضویت برد نیاز دارند؛ عمومی‌بودن برد به‌تنهایی کافی نیست. دسترسی هر sprint جدا ذخیره می‌شود و پیش‌فرض آن `editable` است. `disabled` خواندن/نوشتن غیرمدیر را می‌بندد؛ `view_only` خواندن عضو را مجاز و نوشتن را مسدود می‌کند؛ مالک/مدیر در هر دو وضعیت همچنان می‌تواند بخواند/بنویسد. POST یک گزارش برای هر تاریخ و sprint انتخاب‌شده می‌سازد یا به‌روز می‌کند؛ `report_date` باید در روزهای تقویمی محلی همان sprint باشد. GET خلاصهٔ sprint/کارت، اعضای برد و ردیف‌های روزانهٔ فیلترشده را می‌دهد؛ `member_id` باید عضو برد باشد. خروجی CSV همان دسترسی/فیلترها را اعمال می‌کند و متن member/description آغازشونده با نویسهٔ فرمول را با apostrophe پیشوند می‌دهد. دادهٔ فعلی API در `BurndownDailyEntry` است؛ viewها جدول‌های قدیمی chart/day-report را نمی‌خوانند.
