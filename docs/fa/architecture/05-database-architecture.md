# معماری پایگاه داده

Django از `accounts.User` به‌عنوان `AUTH_USER_MODEL` و PostgreSQL به‌عنوان پایگاه دادهٔ پیش‌فرض استفاده می‌کند. تعریف مدل‌ها در فایل‌های `models.py` برنامه‌ها و تاریخچهٔ schema در `migrations/` هر برنامه قرار دارد. نمودار ER زیر روابط اصلی دامنه را نشان می‌دهد و بعضی فیلدهای audit/metadata و جدول‌های auth خود Django را کنار می‌گذارد.

```mermaid
erDiagram
    USER ||--|| PROFILE : دارای
    USER ||--o{ OTP : مقصد_بر_اساس_تلفن
    USER ||--o{ WORKSPACE : مالک
    WORKSPACE ||--o{ BOARD : شامل
    USER ||--o{ BOARD : مالک
    BOARD ||--o{ BOARD_MEMBER : دارای
    USER ||--o{ BOARD_MEMBER : عضو_می‌شود
    BOARD ||--o{ BOARD_INVITATION : دریافت_می‌کند
    USER ||--o{ BOARD_INVITATION : دعوت_می‌کند
    BOARD ||--o{ BOARD_LIST : شامل
    BOARD_LIST ||--o{ CARD : شامل
    BOARD ||--o{ CARD : محدوده
    CARD ||--o{ COMMENT : دارای
    CARD ||--o{ CARD_ATTACHMENT : دارای
    CARD ||--o{ CARD_CHECKLIST : دارای
    CARD_CHECKLIST ||--o{ CHECKLIST_ITEM : شامل
    CARD ||--o| CARD_EMBEDDING : نمایه_شده_با
    BOARD ||--o{ NOTIFICATION : ارجاع_می‌دهد
    USER ||--o{ NOTIFICATION : دریافت_می‌کند
    BOARD ||--o{ RETROSPECTIVE : بازبینی
    RETROSPECTIVE ||--o{ RETROSPECTIVE_LIST : گروه‌بندی
    RETROSPECTIVE_LIST ||--o{ RETROSPECTIVE_ENTRY : شامل
    RETROSPECTIVE_ENTRY ||--o{ RETROSPECTIVE_REACTION : دریافت_می‌کند
    BOARD ||--o{ BURNDOWN_DAILY_ENTRY : ردیابی
    USER ||--o{ BURNDOWN_DAILY_ENTRY : گزارش_می‌دهد
    BOARD ||--o{ BURNDOWN_SPRINT_ACCESS : پیکربندی
```

## موجودیت‌های اصلی

- **User/Profile/OTP:** مدل `User` فیلد `username` را حذف می‌کند، شمارهٔ تلفن یکتا و ایمیل اختیاریِ یکتا دارد و پرچم‌های auth جنگو را به ارث می‌برد. `Profile` رابطهٔ یک‌به‌یک دارد و bio، مهارت‌ها، پوسته، آواتار و رزومه را نگه می‌دارد. signal از نوع `post_save` پروفایل را می‌سازد. `OTP` مقصد، کد، کاربرد، انقضا، وضعیت استفاده/تأیید و شمارندهٔ تلاش را ذخیره می‌کند و کلید خارجی به کاربر ندارد.
- **Workspace/Board/BoardMember:** فضا یک مالک دارد؛ برد به یک فضا تعلق دارد و مالک برد نیز جداگانه ثبت می‌شود. عضویت در محدودهٔ برد است و روی `(board, user)` یکتایی دارد. مالک برد رابطه‌ای جدا از `BoardMember` است و لزوماً ردیف عضویت ندارد. برد فیلدهای sprint، عمومی/بایگانی، نمایشی و بارگذاری را دارد.
- **BoardInvitation/Notification:** دعوت به برد و دعوت‌کننده وصل است و می‌تواند کاربر دعوت‌شده، شماره/ایمیل یا hash یکتای توکن SHA-256 داشته باشد. اعلان به گیرنده تعلق دارد و در صورت نیاز به برد، دعوت، کارت و عامل اشاره می‌کند.
- **کارت‌ها:** هر کارت هم به `BoardList` و هم مستقیماً به `Board` وصل است؛ اعتبارسنجی مدل بررسی می‌کند فهرست متعلق به همان برد باشد. `(board, card_number)` یکتا است. assigneeها و labelها رابطهٔ چندبه‌چند دارند؛ label تکمیل، sprint، امتیاز، موعد و موجودیت‌های وابستهٔ comment، attachment، checklist، reminder، activity و embedding یک‌به‌یک JSON نیز وجود دارند.
- **فعالیت‌ها:** `CardActivity` و `BoardActivity` از کلید خارجی nullable به شیء و snapshot شناسهٔ پایدار استفاده می‌کنند. با `SET_NULL`، ردیف تاریخچه می‌تواند پس از حذف کارت یا برد باقی بماند.
- **بازنگری:** روی `(board, sprint_number)` یکتا است. فهرست و مدیران فهرست دارد. ورودی‌ها نویسنده/منتشرکننده، دیدپذیری، ناشناس‌بودن، وضعیت بازبینی، انتساب و وضعیت تکمیل دارند. واکنش روی `(entry, user)` یکتا است.
- **Burndown:** دسترسی sprint برای `(board, sprint_number)` یکتا است. API فعال از `BurndownDailyEntry` می‌خواند/می‌نویسد که برای `(board, sprint_number, member, report_date)` یکتاست. مدل‌های قدیمی‌تر `BurndownChart` و `BurndownDayReport` و قواعد یکتایی آن‌ها در کد/تاریخچهٔ migration باقی هستند، اما handler فعلی API از آن‌ها استفاده نمی‌کند.

## قیدها و سازگاری داده

کد برای عضویت برد، شمارهٔ کارت در برد، label هر برد، label تکمیل هر برد، hash توکن دعوت، بازنگری در هر برد/sprint، نام فهرست بازنگری، واکنش هر کاربر/ورودی و ردیف burndown قید یکتایی پایگاه داده تعریف می‌کند. بعضی ناورداهای بین مدل‌ها، مانند یکسان بودن برد کارت و فهرست یا سازگاری label تکمیل، در `Card.clean()` هستند و قید `CHECK` پایگاه داده نیستند. `save()` به‌تنهایی `full_clean()` را اجرا نمی‌کند؛ بنابراین فراخواننده باید از serializerها و سرویس‌هایی استفاده کند که این موارد را اعتبارسنجی می‌کنند.

سیاست حذف بخشی از مدل دامنه است. حذف workspace، بردهایش را cascade می‌کند؛ حذف برد نیز فهرست‌ها، کارت‌ها، عضویت‌ها، دعوت‌ها، بازنگری‌ها و دادهٔ burndown را حذف می‌کند. مالک برد و workspace با `PROTECT` نگه داشته می‌شود تا تا وقتی رکوردی به حسابشان وابسته است حذف نشوند. برخی ارتباط‌های نویسندگی نیز `PROTECT` هستند؛ عامل‌های nullable و برخی انتساب‌ها `SET_NULL` دارند. پیوندهای فعالیت کارت/برد nullable و `SET_NULL` هستند تا snapshot فعالیت باقی بماند. بایت فایل جدا از پایگاه داده و در storage جنگو نگه‌داری می‌شود؛ حذف ردیف پایگاه داده به‌تنهایی رفتار پاک‌سازی همهٔ backendهای ذخیره‌سازی را مشخص نمی‌کند.

فیلدهای بایگانی و وضعیت فعال، flag هستند و خودکار به فیلتر پایگاه داده تبدیل نمی‌شوند. فراخواننده باید سیاست query/service مناسب را اعمال کند؛ برای نمونه sidebar عمداً بردهای بایگانی‌شده را به مالک workspace نشان می‌دهد، در حالی که فهرست بردها قواعد دسترسی و فیلتر خودش را دارد.

برای ثبت‌نام و وضعیت OTP، بازنشانی گذرواژه، ساخت/به‌روزرسانی/حذف برد، دعوت و عضویت، حذف/ترک عضو، ساخت فهرست بازنگری و برخی تغییرات گروهی از transaction استفاده می‌شود. بعضی عملیات بعد از commit کش را بی‌اعتبار یا task embedding را صف می‌کنند. وضعیت پذیرش دعوت بعد از پایان transaction عضویت به‌روزرسانی می‌شود؛ [گردش‌کار دعوت](../workflows/02-invitation-acceptance-flow.md) را ببینید.

فیلدهای فایل، مسیر را در PostgreSQL و بایت را در storage پیکربندی‌شدهٔ Django نگه می‌دارند؛ در Compose ارائه‌شده storage محلی رسانه است. `CardEmbedding.embedding` آرایهٔ JSON است، نه ستون برداری PostgreSQL. بستهٔ `pgvector` نصب شده اما جست‌وجوی معنایی از آن استفاده نمی‌کند و شباهت کسینوسی را در Python محاسبه می‌کند.

## تاریخچهٔ migration

برای تغییرات تاریخی، `accounts/migrations/`، `boards/migrations/`، `retrospectives/migrations/` و `burndown/migrations/` را ببینید. برنامهٔ برد تغییراتی برای API و شماره‌گذاری کارت، تنظیمات sprint/capacity، label، embedding، پیوست، تعداد checklist، نگه‌داری activity، reminder، favorite و قابلیت‌های workspace داشته است. همچنین migrationهای board با شمارهٔ موازی و migrationهای merge وجود دارد؛ برای ترتیب واقعی از گراف migration جنگو استفاده کنید، نه ترتیب سادهٔ نام فایل‌ها. Compose پیش از بالا آمدن API/worker، migrationها را اجرا می‌کند.
