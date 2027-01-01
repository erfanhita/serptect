<div dir="rtl">

<div align="center">

# سرپتکت (SerpTect)

**جایگزین رایگان و متن‌باز Screaming Frog، سرور MCP با ۹۵ ابزار سئو و پنل وب فارسی/انگلیسی. اجرای کامل ممیزی ۵ لایه کل سایت، بررسی لینک‌های شکسته خارجی، مقایسه رندر جاوااسکریپت (DOM Diff)، تست محلی Core Web Vitals، معماری سایت و آمادگی هوش مصنوعی (GEO) روی سیستم خودتان.**

[**English**](../README.md) · **فارسی (Persian)**

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-234E5E.svg)](../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](../pyproject.toml)
[![CI](https://github.com/erfanhita/serptect/actions/workflows/ci.yml/badge.svg)](https://github.com/erfanhita/serptect/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/Release-v1.3.0-1E5631.svg)](../CHANGELOG.md)
[![MCP: 95 Tools](https://img.shields.io/badge/MCP-95_Tools-2563EB.svg)](#اتصال-و-اجرای-کامل-با-هوش-مصنوعی-در-۱-پرامپت)
[![حمایت مالی: USDT BEP20](https://img.shields.io/badge/%D8%AD%D9%85%D8%A7%DB%8C%D8%AA_%D9%85%D8%A7%D9%84%DB%8C-USDT_BEP20-26A17B.svg)](./SUPPORT.md)

به‌جای پرداخت اشتراک سالانه کرالرها و جابه‌جایی بین چند فایل اکسل، فقط یک پرامپت به هوش مصنوعی کدنویسی خود بدهید، در پنل وب روی دکمه **Full 5-Layer Audit** کلیک کنید یا دستور `serptect full-audit` را اجرا کنید تا یک فایل اکسل ۷ شیتی، گزارش Markdown و فایل JSON ساختارمند بگیرید.

اگر این ابزار سئو زمان ممیزی شما را کم کرد یا خطای پنهانی پیدا کرد، با زدن **Star** به دیده‌شدن پروژه کمک کنید.

[فراتر از یک کرالر](#فراتر-از-یک-کرالر--فضای-کاری-کامل-سئو) · [ممیزی ۵ لایه کل سایت](#ممیزی-۵-لایه-کل-سایت-در-نسخه-v130) · [شروع با ۱ پرامپت هوش مصنوعی](#اتصال-و-اجرای-کامل-با-هوش-مصنوعی-در-۱-پرامپت) · [تصاویر فارسی پنل](#تصاویر-فارسی-پنل-وب) · [شروع سریع دستی](#شروع-سریع-دستی-در-۳۰-ثانیه) · [صفحه محصول در سایت](https://erfanhita.com/fa/projects/serptect/) · [حمایت مالی (USDT)](./SUPPORT.md)

</div>

---

<div align="center">
  <img src="./screenshots/serptect-demo-fa.gif" alt="نمای متحرک پنل وب فارسی سرپتکت شامل داشبورد، وارد کردن CSV کلمات و معماری صفحات، تحلیل سرچ کنسول، ابزار سرعت، رد لینک اسپم و پایش و مدیریت پروژه‌ها" width="900" />
</div>

---

## فراتر از یک کرالر — فضای کاری کامل سئو

کرال و ممیزی فنی تنها بخشی از سرپتکت است. این ابزار کارهای روزمره یک پروژه سئو را در یک فضای کاری مجزا و رایگان روی سیستم خودتان جمع می‌کند:

| بخش | چه کاری انجام می‌دهد؟ |
| :--- | :--- |
| **معماری سایت و کلمات کلیدی** | ورود فایل CSV از Semrush، Ahrefs، Keyword Planner، KWFinder و Ubersuggest، تشخیص نیت جستجو و چیدمان والد و فرزند صفحات برای جلوگیری از رقابت داخلی |
| **تحلیل سرچ کنسول بدون OAuth** | آپلود مستقیم فایل خروجی سرچ کنسول و جداسازی آمار واقعی کلیک، ایمپرشن، CTR و جایگاه از تخمین‌ها |
| **ریدایرکت و انتقال سایت** | مدیریت قوانین ۳۰۱ و ۴۱۰ با امکان ویرایش مستقیم و خروجی آماده برای Nginx، `.htaccess` و Next.js به‌همراه گزارش اکسل و Word |
| **بررسی و هرس مقالات قدیمی** | تفکیک صفحات واقعی وبلاگ از صفحات تجاری یا خطادار برای تصمیم حفظ، ادغام (۳۰۱) یا حذف (۴۱۰) |
| **تحلیل رقبا و بریف محتوا** | بررسی شکاف محتوایی رقبا، نمایش مستقیم بریف داخل پنل و ساخت فایل Word راست‌به‌چپ آماده ارسال به نویسنده |
| **کرال ۵ لایه، سرعت و لینک‌های شکسته** | خزیدن کل سایت، مقایسه نسخه خام و مرورگر موبایل، بررسی لینک‌های شکسته خارجی همراه با صفحات مبدا (`Inlinks`) و سنجش محلی سرعت |
| **رد لینک اسپم، پایش و GEO** | ساخت ایمن فایل `disavow.txt`، هشدار افت صفحات کلیدی و بررسی اسکیما، `llms.txt` و دسترسی ۲۷ ربات هوش مصنوعی |
| **اتصال به هوش مصنوعی (MCP)** | کار مستقیم با Claude Code، Cursor، Antigravity و Claude Desktop همراه با استفاده فقط‌خواندنی از چک‌لیست‌های شخصی (`SKILL.md`) |

---

## ممیزی ۵ لایه کل سایت در نسخه v1.3.0

در نسخه **v1.3.0**، خط لوله `FullSiteAuditPipeline` پنج لایه بررسی فنی را در یک دستور (`serptect full-audit`)، یک دکمه در پنل Crawl Studio (**Full 5-Layer Audit**) و یک ابزار MCP (`run_full_site_audit`) ترکیب می‌کند:

| لایه | موتور | چه مواردی بررسی می‌شود؟ | وضعیت وابستگی |
| :--- | :--- | :--- | :--- |
| **۱. کرال پایه** | `ScrapySeoEngine` | کد وضعیت HTTP، ریدایرکت و Meta Refresh، کنونیکال، `hreflang`، عرض پیکسلی تایتل و متا، Mixed Content، بهداشت URL، صفحات تکراری SimHash، PageRank داخلی و صفحات یتیم | داخلی (`[crawler]`) |
| **۲. رندر جاوااسکریپت و موبایل** | `PlaywrightRendererPool` | مقایسه کامل HTML خام با DOM رندرشده (بدون برش ۲۵۰ کیلوبایت)، شبیه‌سازی موبایل، خطاهای کنسول جاوااسکریپت و فایل‌های CSS/JS مسدودشده در `robots.txt` برای Googlebot | داخلی (`[browser]`) |
| **۳. فایل‌های ثابت و زیرساخت** | `SiteOne Crawler` | خطای ۴۰۴ تصاویر و اسکریپت‌ها، تصاویر سنگین بالای `100 KB`، باندل‌های JS/CSS بالای `250 KB`، فشرده‌سازی Brotli/gzip، هدرهای کش و SSL | باینری اختیاری |
| **۴. لینک‌های شکسته خارجی** | `lychee` (Rust) یا `httpx` | بررسی هم‌زمان لینک‌های خروجی همراه با لیست صفحات مبدا (`Inlinks`) و تفکیک لینک خراب واقعی (`404`/`5xx`) از محدودیت WAF ربات‌ها (`403`/`429`/`999`) | داخلی `httpx` (`lychee` اختیاری) |
| **۵. GEO و Core Web Vitals** | `SchemaGeoAnalyzer` + `Lighthouse` | اعتبار اسکیما `JSON-LD`، فایل `llms.txt`، وضعیت ۲۷ ربات هوش مصنوعی و سنجش محلی `LCP`، `CLS`، `TBT`، `FCP` و `TTFB` بدون نیاز به کلید API و سهمیه | GEO داخلی (`lighthouse` اختیاری) |

در پایان هر اجرا سه خروجی محلی ساخته می‌شود:
- **`audit_report.xlsx`** — اکسل ۷ شیتی (`Executive Summary`، `Issues Summary`، `All Pages`، `All Findings`، `Outbound Links`، `Assets & Images` و `CWV & Templates`).
- **`audit_report.md`** — خلاصه اولویت‌بندی‌شده برای ارسال مستقیم به تیم فنی.
- **`audit_report.json`** — خروجی ساختارمند (`schema_version: "1.0"`، `deck_ready: true` و `slide_cards`) برای اتوماسیون و گزارش‌سازی.

---

## اتصال و اجرای کامل با هوش مصنوعی در ۱ پرامپت

سرپتکت روی سرور MCP (Model Context Protocol) خود **۹۵ ابزار** به‌همراه راهنمای داخلی (`SERPTECT_MCP_INSTRUCTIONS`) و ابزار `get_ai_quickstart_guide` دارد. به همین دلیل وقتی **Claude Code**، **Google Antigravity**، **Cursor** یا **Claude Desktop** را به سرپتکت وصل می‌کنید، هوش مصنوعی بدون نیاز به توضیح اضافه می‌داند هر ابزار چه کاری انجام می‌دهد و قوانین اصالت داده (Data Provenance) را رعایت می‌کند.

کافی است این یک پرامپت را داخل هوش مصنوعی خود بفرستید:

<div dir="ltr">

```text
مخزن https://github.com/erfanhita/serptect.git را در مسیر ./serptect کلون کن،
یک محیط مجازی پایتون بساز و با `pip install -e .` نصبش کن.
بعد با دستور `serptect mcp-config` این سرور MCP را به کلاینت فعلی من وصل کن.
اگر پوشه اسکیل‌های شخصی (SKILL.md) دارم، آن را از طریق `SERPTECT_GLOBAL_SKILLS_DIR` فقط‌به‌صورت خواندنی متصل کن.
در ادامه ابزارهای `list_tenants`، `list_installed_skills` و `get_ai_quickstart_guide` را اجرا کن.
در پایان یک پروژه برای https://YOUR-DOMAIN.com بساز و بررسی سئو تکنیکال، بررسی اسکیما سایت،
وضعیت ۲۷ ربات هوش مصنوعی و سرعت صفحه را با برچسب اصالت داده گزارش بده.
```

</div>

بعد از اجرای این پرامپت، هوش مصنوعی این مراحل را انجام می‌دهد:
1. نسخه سبک هسته سرپتکت را بدون نیاز به دانلود سنگین Chromium نصب می‌کند.
2. اتصال MCP را با مسیرهای دقیق سیستم شما تنظیم می‌کند و دیتابیس هر سایت را جدا در `tenants/<slug>/data/tenant_seo.db` نگه می‌دارد.
3. اسکیل‌های شخصی شما (`SKILL.md`) را فقط‌به‌صورت خواندنی می‌خواند و خطاهای سئو سایت را بر اساس داده واقعی (`FIRST_PARTY_MEASURED`، `FIELD_OBSERVED`، `USER_IMPORTED`، `THIRD_PARTY_ESTIMATE` یا `MODEL_HYPOTHESIS`) دسته‌بندی می‌کند.

### ساخت دستی فایل تنظیمات MCP و اتصال اسکیل شخصی

<div dir="ltr">

```bash
# Claude Code (prints the ready-to-run `claude mcp add` command)
serptect mcp-config --client claude-code --skills-dir /path/to/your/skills

# Google Antigravity, Cursor, or Claude Desktop (prints exact JSON)
serptect mcp-config --client antigravity
serptect mcp-config --client cursor
serptect mcp-config --client claude-desktop

# List connected skills or scaffold a new SKILL.md template
serptect skills list
serptect skills init my-technical-audit
```

</div>

راهنمای کامل و نمونه‌پرامپت‌های آماده در **[docs/AI_AGENTS.md](./AI_AGENTS.md)** قرار دارد.

---

## تصاویر فارسی پنل وب

تمام تصاویر این بخش از رابط فارسی و راست‌به‌چپ (RTL) سرپتکت روی پروژه نمونه ایزوله (`DemoTech Store` با شناسه `seo_demo_001`) گرفته شده‌اند.

| نمای کلی پروژه و شروع اولین کرال | تحقیق کلمات کلیدی (CSV) و معماری صفحات سایت |
| :---: | :---: |
| ![نمای کلی داشبورد فارسی سرپتکت](./screenshots/serptect-fa-overview.webp) | ![جدول کلمات کلیدی و معماری صفحات سایت به زبان فارسی در سرپتکت](./screenshots/serptect-fa-architecture.webp) |
| **تحلیل سرچ کنسول بدون نیاز به OAuth** | **سرعت · رد لینک اسپم (Disavow) · پایش تغییرات** |
| ![تحلیل آمار سرچ کنسول فارسی در سرپتکت](./screenshots/serptect-fa-gsc.webp) | ![بخش سرعت، رد کردن بک‌لینک‌های اسپم (disavow.txt) و پایش تغییرات فارسی در سرپتکت](./screenshots/serptect-fa-toolkit.webp) |

*(برای دیدن نسخه انگلیسی و تصاویر چپ‌به‌راست به [README.md](../README.md) بروید.)*

---

## سرپتکت به چه کارهایی در سئو سایت می‌آید؟

1. **ممیزی سئو تکنیکال و بررسی سئو سایت در چند ثانیه (`serptect audit`)**  
   بدون ساخت فایل تنظیمات، وضعیت HTTP، زنجیره‌های ریدایرکت ۳۰۱/۳۰۲، عرض پیکسلی تایتل (سقف `580px`)، متادیسکریپشن (سقف `920px`)، کنونیکال، هدینگ `H1`، لینک‌های داخلی و خارجی و تصاویر بدون `alt` را بررسی می‌کند و خروجی HTML مستقل می‌سازد.
2. **کشف خطاهای پنهان رندر جاوااسکریپت (Raw HTML در برابر Playwright)**  
   کد خام سرور را با خروجی رندرشده مرورگر مقایسه می‌کند تا صفحاتی که در مرورگر سالم دیده می‌شوند اما در HTML اولیه کنونیکال، `H1` یا لینک داخلی ندارند، مشخص شوند.
3. **معماری سایت و تخصیص کلمات کلیدی بدون کنیبالیزیشن**  
   به‌جای فایل‌های اکسل پراکنده، برای هر صفحه مشخص می‌کند چه کلمه کلیدی اصلی را هدف بگیرد، زیرمجموعه کدام صفحه باشد، چه شواهدی در نتایج گوگل (SERP) دارد و باید بماند، بهینه شود، ادغام شود یا ریدایرکت ۳۰۱ بگیرد تا دو صفحه روی یک کلمه رقابت نکنند.
4. **بررسی اسکیما سایت و آمادگی هوش مصنوعی سئو (GEO)**  
   ساختار `JSON-LD`، تگ‌های `OpenGraph`، اعتبار فایل `llms.txt` و دسترسی ۲۷ ربات هوش مصنوعی (`GPTBot`، `ClaudeBot`، `PerplexityBot` و بقیه) را در فایل `robots.txt` ارزیابی می‌کند.
5. **تحلیل سرچ کنسول و وارد کردن CSV کلمات کلیدی**  
   خروجی `.zip` یا `.csv` سرچ کنسول را بدون نیاز به تنظیم Google Cloud OAuth و فایل کلید API می‌خواند. خروجی‌های `Semrush`، `Ahrefs`، `Google Keyword Planner`، `KWFinder` و `Ubersuggest` را نیز با تشخیص خودکار نیت جستجو (Search Intent) وارد می‌کند.
6. **سرعت صفحه، ممیزی بک‌لینک اسپم (`disavow.txt`) و پایش تغییرات**  
   زمان پاسخ اولیه سرور (`TTFB`)، حجم HTML، فشرده‌سازی و ریسک `CLS` را اندازه می‌گیرد. برای ساخت فایل `disavow.txt`، دامنه‌های معتبر مانند `.edu`، `.gov` و `github.com` را محافظت می‌کند و قوانین قبلی را نگه می‌دارد. همچنین آدرس‌های کلیدی را برای افت وضعیت HTTP به `404`، حذف کنونیکال یا اضافه‌شدن `noindex` پایش می‌کند.

---

## شروع سریع دستی در ۳۰ ثانیه

<div dir="ltr">

```bash
# 1. Clone and install lightweight core
git clone https://github.com/erfanhita/serptect.git
cd serptect
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. Full 5-layer site audit -> 7-tab Excel, Markdown & JSON report
serptect full-audit https://example.org/ --out ./audit-out --max-urls 500

# 3. One-line technical SEO, Schema & GEO audit -> offline HTML + JSON report
serptect audit https://example.org/ --geo --html report.html --json report.json

# 4. Speed check, GSC CSV/ZIP import, Keywords CSV import, Disavow & Monitor
serptect speed https://example.org/
serptect gsc import seo_demo_001 ~/Downloads/Performance.zip
serptect keywords import seo_demo_001 ~/Downloads/keywords.csv
serptect disavow ~/Downloads/backlinks.csv --out disavow.txt
serptect monitor add seo_demo_001 https://your-site.com/ --cadence weekly

# 5. Run demo project & launch Persian RTL Web UI (localhost only)
serptect demo
serptect web --lang fa --host 127.0.0.1 --port 8000
```

</div>

پس از باز کردن `http://127.0.0.1:8000`، پروژه نمونه **`DemoTech Store (seo_demo_001)`** آماده نمایش است. هر زمان خواستید فقط روی سایت‌های خودتان کار کنید، از مسیر **تنظیمات و مدیریت ← پروژه‌ها** دکمه **حذف دمو** را بزنید یا دستور `serptect delete seo_demo_001 --yes` را اجرا کنید.

برای اجرای سریع با Docker نیز این دستور کافی است:

<div dir="ltr">

```bash
SERPTECT_DEFAULT_LANG=fa docker compose up --build
```

</div>

---

## مقایسه صادقانه با ابزارهای پولی و حدود کاربرد

سرپتکت جایگزین دیتابیس ابری بک‌لینک یا بانک حجم جستجوی ابزارهایی مثل `Ahrefs`، `Semrush` یا سرویس‌های ایرانی نیست. اما در بخش کرال محلی، مقایسه رندرینگ، معماری سایت و جلوگیری از کنیبالیزیشن، تحلیل سرچ کنسول، آمادگی هوش مصنوعی (GEO) و اتصال مستقیم به MCP، تمام کارهای یک **ابزار بررسی سئو سایت** و **ابزار آنالیز سئو سایت** را به‌صورت رایگان و تحت مجوز **Apache 2.0** انجام می‌دهد.

---

## معماری، تست‌های خودکار و مشارکت

- **کد و تست‌ها:** هسته شامل **`173` ماژول داخل `core/`** (**`243` فایل پایتون** شامل `63` فایل تست)، **`108` مسیر FastAPI** و **`95` ابزار MCP** است.
- **اجرای تست‌ها:** تمام **`344` تست `pytest`** (به‌همراه `10` تست شرطی با باینری‌های اختیاری در `SERPTECT_TOOLS_DIR`) روی دیتابیس‌های نمونه ایزوله اجرا می‌شوند و در نبود ابزارهای اختیاری هم بدون خطا عقب‌نشینی (Fallback) می‌کنند. GitHub Actions CI روی Python `3.11` و `3.12` فعال است.
- **امنیت و حریم خصوصی:** فایل‌های مشتریان، کلیدهای API، دیتابیس‌های محلی و اسکیل‌های شخصی در مخزن عمومی منتشر نشده‌اند. تمام درخواست‌های شبکه از محافظ `SSRFGuard` عبور می‌کنند و اجرای پیش‌فرض پنل وب محدود به `127.0.0.1` است.

برای مشارکت به [CONTRIBUTING.md](../CONTRIBUTING.md)، برای قوانین رفتار به [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md) و برای تاریخچه تغییرات به [CHANGELOG.md](../CHANGELOG.md) مراجعه کنید.

---

## لینک‌ها و لایسنس

- **لایسنس:** [Apache License 2.0](../LICENSE)
- **توسعه‌دهنده:** [عرفان هیتا](https://erfanhita.com/fa/) · [صفحه محصول سرپتکت در سایت](https://erfanhita.com/fa/projects/serptect/) · [انتشار نسخه v1.3.0](https://github.com/erfanhita/serptect/releases/tag/v1.3.0)

---

<details>
<summary><strong>حمایت اختیاری از توسعه مستقل (USDT · شبکه BEP20)</strong></summary>

<br>

سرپتکت یک **ابزار سئو سایت رایگان** و منبع‌باز است و تبلیغات یا پلن پولی ندارد. اگر این ابزار در پروژه‌های شما مفید بوده است، می‌توانید به‌دلخواه با ارسال USDT از ادامه توسعه آن حمایت کنید.

| مشخصات | مقدار |
| :--- | :--- |
| **ارز دیجیتال** | USDT (Tether) |
| **شبکه انتقال** | BNB Smart Chain |
| **استاندارد شبکه** | `BEP20` |

**آدرس کیف پول:**

<div dir="ltr">

```text
0x8035a4dEbC778803934A343FF27a2C702eb70BcA
```

</div>

<img src="./assets/usdt-bep20-qr.jpg" alt="کد QR آدرس کیف پول USDT روی شبکه BNB Smart Chain (BEP20): 0x8035a4dEbC778803934A343FF27a2C702eb70BcA" width="210" height="210" />

> **هشدار شبکه انتقال:** فقط USDT را از طریق شبکه BNB Smart Chain (استاندارد BEP20) ارسال کنید. ارسال دارایی از طریق هر شبکه دیگری ممکن است باعث از دست رفتن دائمی وجوه شود.

</details>

</div>
