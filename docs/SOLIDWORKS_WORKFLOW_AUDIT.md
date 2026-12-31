# ممیزی گردش‌کار و الگوی تعامل SOLIDWORKS برای EBRA CAD

> این سند مرجع طراحی است، نه توصیف وضعیت فعلی برنامه. هدف، بازآفرینی منطق گردش‌کار CAD حرفه‌ای است؛ نه کپی آیکون‌ها یا هویت اختصاصی SOLIDWORKS.

## 1. چیدمان و معماری رابط

- نوار عنوان: نام سند، وضعیت ذخیره و هویت EBRA CAD.
- منوی اصلی: File، Edit، View، Insert، Tools، Window، Help.
- CommandManager بالای صفحه: تب‌های وابسته به نوع سند و حالت جاری.
- پنل مدیریتی سمت چپ: FeatureManager و PropertyManager به‌صورت تب/حالت.
- Viewport سه‌بعدی مرکزی: انتخاب، ترسیم، مدل‌سازی و پیش‌نمایش.
- Heads-up View toolbar در مجاورت Viewport.
- نوار وضعیت پایین: پیام، واحد، مختصات، وضعیت Sketch و rebuild.

**تصمیم مهم:** FeatureManager و PropertyManager در الگوی SOLIDWORKS در ناحیه مدیریتی سمت چپ قرار دارند. پنل ثابت جداگانه سمت راست که اکنون در برنامه وجود دارد، الگوی نهایی نیست. PropertyManager باید هنگام اجرای فرمان در همان ناحیه مدیریتی نمایش داده شود.

## 2. CommandManager

تب‌های Part:
- Features: ساخت و ویرایش حجم.
- Sketch: ترسیم، قیدگذاری و اندازه‌گذاری.
- Evaluate: اندازه‌گیری و اعتبارسنجی.
- View: جهت و سبک نمایش.

Assembly و Drawing باید تب‌ها و فرمان‌های مخصوص خود را داشته باشند. Sheet Metal و Weldments فقط پس از پیاده‌سازی واقعی فعال شوند.

قواعد:
- فرمان‌ها در گروه‌های معنایی قرار بگیرند؛ نه یک ردیف طولانی دکمه‌های هم‌سطح.
- فرمان‌های اصلی آیکون واضح، عنوان کوتاه، tooltip فارسی و میانبر داشته باشند.
- ابزارهای هم‌خانواده در flyout قرار گیرند.
- فرمان نامرتبط با نوع سند/حالت جاری غیرفعال باشد.
- اجرای فرمان، PropertyManager متناظر و حالت کاری مناسب را فعال کند.

## 3. FeatureManager Design Tree

درخت فعلیِ تخت که تنها «قطعه اصلی» و فهرست Featureها را دارد، کافی نیست.

ساختار هدف Part:
- نام قطعه
  - History
  - Front Plane
  - Top Plane
  - Right Plane
  - Origin
  - Sketches
  - Features به ترتیب تاریخچه بازسازی
  - Folders
  - Solid Bodies / Surface Bodies

رفتارهای اجباری:
- انتخاب گره و انتخاب مدل در Viewport دوطرفه و همگام باشد.
- دوبارکلیک روی Plane: شروع Sketch روی همان صفحه و دوربین Normal To.
- دوبارکلیک روی Sketch: Edit Sketch.
- دوبارکلیک روی Feature: Edit Feature و تنظیمات همان فرمان.
- راست‌کلیک متناسب با نوع گره: Edit، Rename، Hide/Show، Delete، Suppress/Unsuppress، Normal To و Zoom در صورت پشتیبانی.
- آیکون متمایز برای Plane، Axis، Sketch، Feature، Body و Component.
- نمایش خطا، هشدار و وضعیت rebuild کنار گره.
- expand/collapse، چندانتخابی و انتخاب محدوده‌ای.
- حذف یا جابه‌جایی Feature باید وابستگی‌های downstream را با پیام روشن مدیریت کند.

## 4. Sketch؛ گردش‌کار طراح

### ورود
طراح می‌تواند Plane/Face را انتخاب و سپس Sketch را شروع کند؛ یا ابتدا Sketch/ابزار را فعال و بعد مرجع را انتخاب کند. پس از تعیین مرجع:
1. دوربین Normal To شود.
2. CommandManager به Sketch تغییر کند.
3. شبکه، مبدأ، محور و snapها نمایش داده شوند.
4. ابزارهای ترسیم، Smart Dimension و Relations در دسترس قرار گیرند.

### ترسیم
- Line، Corner/Center Rectangle، Circle، Arc، Slot، Polygon، Spline و ابزارهای پشتیبانی‌شده.
- ترسیم مستقیم با ماوس و پیش‌نمایش زنده؛ نه فرم‌های جداگانه مختصات.
- نمایش پویا طول، زاویه، شعاع و مختصات.
- ورود عدد حین ترسیم.
- تشخیص روابط خودکار مانند افقی، عمودی، هم‌نقطه و مماس با نشانگر قابل مشاهده.
- پایان ابزار با کلیک/Enter؛ Esc مرحله جاری را لغو کند و با تکرار به حالت انتخاب/خروج برگردد.

### اندازه‌گذاری و قیود
- Smart Dimension: انتخاب هندسه، تعیین جای اندازه، ورود مقدار و حل مجدد.
- طول، فاصله، قطر، شعاع، زاویه و فاصله نقطه تا مرجع.
- Add Relations: نمایش فقط روابط معتبر برای موجودیت انتخاب‌شده.
- Coincident، Horizontal، Vertical، Parallel، Perpendicular، Tangent، Concentric، Equal، Symmetric، Midpoint و Fixed، به تناسب هندسه.
- ابعاد و روابط پارامتریک و قابل ویرایش باشند.

### وضعیت حل‌گر
نمایش Under Defined، Fully Defined، Over Defined، No Solution و Invalid. رنگ هندسه و پیام‌ها با وضعیت هماهنگ باشند. روابط زائد/متناقض باید قابل شناسایی و اصلاح باشند، نه اینکه صرفاً خطای عمومی نمایش داده شود.

### پایان
Exit Sketch به محیط Part بازگردد. Sketch زیر مرجع/Feature مربوط در درخت ثبت و قابل ویرایش بماند. اگر فرمان Extruded Boss/Base از ابتدا شروع شده، پس از خروج از Sketch تنظیمات آن باز شود.

## 5. Featureهای اصلی

چرخه مشترک هر Feature:
انتخاب پروفایل/مرجع → اجرای فرمان → PropertyManager اختصاصی → پیش‌نمایش زنده → تأیید/لغو → rebuild → ثبت در درخت → امکان ویرایش و Undo/Redo.

- **Pad / Extruded Boss-Base:** انتخاب Sketch بسته؛ تنظیم جهت، End Condition، Depth، شروع از Plane/Face/Offset و Thin Feature در صورت پشتیبانی؛ پیش‌نمایش و Commit.
- **Pocket / Extruded Cut:** انتخاب پروفایل؛ تنظیم جهت، عمق، Through All یا Up to Face؛ پیش‌نمایش حذف ماده.
- **Revolve:** انتخاب پروفایل و محور؛ تعیین زاویه و جهت؛ پیش‌نمایش و اعتبارسنجی.
- **Hole:** انتخاب سطح و موقعیت؛ نوع، قطر، عمق، انتها و رزوه/استاندارد در صورت پشتیبانی.
- **Fillet / Chamfer:** انتخاب Edge/Face؛ تنظیم شعاع/فاصله/زاویه؛ پیش‌نمایش و گزارش خطای هندسی.
- **Loft / Sweep / Pattern / Mirror:** انتخاب مرجع‌ها با ترتیب صحیح، PropertyManager مختص فرمان و پیش‌نمایش؛ نه فرم عمومی.

## 6. Viewport و انتخاب

- انتخاب Face، Edge، Vertex، Body و Sketch Entity با preselection و highlight.
- فیلترهای انتخاب در نوار ابزار/منوی انتخاب.
- Ctrl برای انتخاب افزایشی؛ Esc برای لغو قابل پیش‌بینی.
- Rotate، Pan، Zoom، Fit و نماهای Front/Back/Left/Right/Top/Bottom/Isometric.
- Normal To برای Plane/Face.
- جلوگیری از انتخاب اشتباه لبه‌های پشت سطوح پنهان.
- نمایش/مخفی‌سازی Plane، Axis و Origin.
- Preview واقعی فرمان در Viewport.

## 7. PropertyManager و چرخه فرمان

PropertyManager فرم عمومی ابعاد نیست؛ تنظیمات همان فرمان است:
- عنوان و آیکون فرمان.
- Selection Boxes برای مرجع‌ها.
- پارامترها با واحد و اعتبارسنجی.
- گزینه‌های پیشرفته گروه‌بندی‌شده.
- Preview.
- تأیید، لغو و Reset.
- خطای مشخص با اشاره به فیلد/مرجع مشکل‌دار.

ماشین حالت فرمان باید روشن باشد: Idle → Await Selection → Edit Parameters → Preview → Commit/Cancel. Cancel نباید تغییر نیمه‌کاره در سند باقی بگذارد.

## 8. Evaluate، View، Assembly و Drawing

Evaluate شامل Measure، Mass Properties، Check/Validate و Interference است و باید از انتخاب مدل/بدنه و گزارش قابل فهم استفاده کند.
View شامل جهت‌های استاندارد، Normal To، Zoom to Fit، Pan/Rotate، سبک نمایش و کنترل Plane/Axis/Origin است.
Assembly و Drawing محیط‌های سندی مستقل با CommandManager و درخت مخصوص‌اند؛ با افزودن چند دکمه به Part شبیه‌سازی نمی‌شوند.

## 9. کارت ممیزی اجباری برای تک‌تک ابزارها

پیش از پیاده‌سازی هر ابزار، موارد زیر ثبت شود:
1. هدف مهندسی و مسئله طراح.
2. مسیر شروع فرمان.
3. نوع/تعداد انتخاب لازم.
4. مراحل ماوس و صفحه‌کلید.
5. پارامترها و واحدها.
6. قواعد هندسی و اعتبارسنجی.
7. Preview و دستگیره‌های گرافیکی.
8. نتیجه مدل و گره درخت.
9. Edit/Delete/Suppress/Undo/Redo/Save/Reopen.
10. خطاهای ممکن و روش اصلاح.
11. تست مستقل و تست جریان کامل.

وجود تابع یا دکمه به معنی کامل‌بودن ابزار نیست.

## 10. ترتیب بازطراحی

A. ممیزی کد پنجره، پنل‌ها، فرمان‌ها، درخت، انتخاب و Viewport؛ جداسازی قابلیت موتور از قابلیت در دسترس طراح.
B. اصلاح معماری پنجره، CommandManager، پنل مدیریتی چپ، FeatureManager، چرخه فرمان و Selection Manager.
C. Sketch تعاملی: انتخاب Plane/Face، Normal To، ترسیم ماوسی، Dynamic Input، Smart Dimension، Relations و وضعیت حل‌گر.
D. تکمیل جریان پذیرش:
New Part → Select Plane → Sketch → Draw Rectangle by Mouse → Smart Dimension → Add Relations → Fully Defined → Exit Sketch → Pad → Edit Pad → Edit Sketch → Save → Reopen → STEP Export/Import.

پس از پایداری این جریان، ابزارهای دیگر بر همین الگو توسعه می‌یابند؛ نه با افزودن تعداد زیادی فرمان ناقص.

## منابع رسمی SOLIDWORKS
- Screen Layout: https://help.solidworks.com/2025/English/SolidWorks/acadhelp/c_Screen_Layout.htm
- Manager Pane: https://help.solidworks.com/2026/english/SolidWorks/Sldworks/c_management_panel.htm
- FeatureManager Tree: https://help.solidworks.com/2024/english/SolidWorks/sldworks/c_featuremanager_design_tree_overview.htm
- Sketch Concepts: https://help.solidworks.com/2025/English/SolidWorks/acadhelp/t_Sketching_Concepts_Overview.htm
- Sketching with Planes: https://help.solidworks.com/2025/English/SolidWorks/sldworks/t_Sketching_with_Planes.htm
- Sketch Status: https://help.solidworks.com/2026/English/SolidWorks/Sldworks/c_Sketch_Status_Conventions.htm
- Sketching Boss/Base: https://help.solidworks.com/2025/english/SolidWorks/sldworks/t_sketching_bosses_bases.htm
- Extrude PropertyManager: https://help.solidworks.com/2026/english/solidworks/sldworks/r_extrude_propertymanager.htm
- Creating Extrude: https://help.solidworks.com/2024/english/SolidWorks/sldworks/t_creating_an_extruded_feature.htm

**اصل پذیرش:** طراح باید بتواند با گردش‌کار طبیعی و پیوسته CAD کار کند. وجود دکمه، تابع یا تست واحد به‌تنهایی نشانه تجربه کاربری کامل نیست.
