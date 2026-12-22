<div dir="rtl">

<div align="center">

# سرپتکت (SerpTect)

**ابزار منبع‌باز پایتونی، سرور MCP و پنل وب فارسی/انگلیسی برای ممیزی سئو تکنیکال، مقایسه رندر جاوااسکریپت، معماری ۲۱ ستونی سایت و آمادگی هوش مصنوعی (GEO) — با اجرای کاملاً محلی روی سیستم خودتان.**

[**English**](../README.md) · **فارسی (Persian)**

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-234E5E.svg)](../LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](../pyproject.toml)
[![CI](https://github.com/erfanhita/serptect/actions/workflows/ci.yml/badge.svg)](https://github.com/erfanhita/serptect/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/Release-v1.1.0-1E5631.svg)](../CHANGELOG.md)
[![Web UI: FastAPI EN/FA](https://img.shields.io/badge/Web_UI-FastAPI_%28EN%2FFA%29-009688.svg)](#شروع-سریع-در-۳-قدم)

جایگزین فایل‌های اکسل پراکنده و کرالرهای ابری پرهزینه. در چند ثانیه با یک دستور یک‌خطی سایتتان را بررسی کنید، گزارش HTML مستقل بگیرید، با **Docker** پنل وب فارسی را بالا بیاورید یا سرپتکت را از طریق **MCP** مستقیم به Claude Desktop و Cursor وصل کنید.

اگر سرپتکت در کار شما مفید بوده است، با ثبت یک **Star** به دیده‌شدن پروژه کمک کنید.

[شروع سریع در ۳ قدم](#شروع-سریع-در-۳-قدم) · [اجرای با Docker](#اجرای-سریع-با-docker) · [اتصال MCP](#اتصال-به-هوش-مصنوعی-با-mcp) · [تصاویر پنل وب](#تصاویر-پنل-وب-دوزبانه) · [صفحه محصول در سایت](https://erfanhita.com/fa/projects/serptect/)

</div>

---

## تصاویر پنل وب دوزبانه

| نمای داشبورد فارسی (RTL) | نقشه ۲۱ ستونی معماری صفحات و کلمات کلیدی (فارسی) |
| :---: | :---: |
| ![نمای داشبورد فارسی سرپتکت](./screenshots/serptect-fa-overview.webp) | ![ماتریس ۲۱ ستونی معماری صفحات فارسی سرپتکت](./screenshots/serptect-fa-architecture.webp) |

---

## سرپتکت چه کارهایی را خودکار می‌کند؟

1. **ممیزی یک‌خطی و گزارش HTML مستقل (`serptect audit`)**  
   بدون ساخت هیچ فایل کانفیگی، هر URL را برای وضعیت HTTP، ریدایرکت‌ها، عرض پیکسلی تایتل (`<= 580px`) و متادیسکریپشن (`<= 920px`)، کنونیکال، H1، لینک‌های داخلی/خارجی و تصاویر بدون alt بررسی می‌کند.
2. **کشف خطاهای پنهان رندر (`View Source` در برابر `Playwright`)**  
   صفحاتی را که در مرورگر سالم دیده می‌شوند اما در HTML اولیه کنونیکال، H1 یا لینک‌های داخلی ندارند، سریع شناسایی می‌کند.
3. **نقشه ۲۱ ستونی معماری سایت بدون کنیبالیزیشن**  
   به‌جای لیست تخت کلمات کلیدی، برای هر صفحه والد، فرزند، شواهد SERP و وضعیت حفظ/ادغام/۳۰۱ را ثبت می‌کند تا دو صفحه هم‌موضوع با هم رقابت نکنند.
4. **سنجش آمادگی هوش مصنوعی (`GEO` و `llms.txt`)**  
   ساختار JSON-LD، اعتبار فایل `llms.txt` و دسترسی ۲۷ ربات هوش مصنوعی در `robots.txt` را امتیازدهی می‌کند.
5. **پنل وب فارسی و انگلیسی با ایزولاسیون کامل پروژه‌ها**  
   هر وب‌سایت دیتابیس `SQLite WAL` مجزای خودش را دارد و خروجی اکسل، بریف راست‌به‌چپ `.docx` و قوانین ریدایرکت Nginx/`.htaccess` مستقیم آماده می‌شود.

---

## شروع سریع در ۳ قدم

<div dir="ltr">

```bash
# 1. Clone and install lightweight core (no Chromium or WeasyPrint needed to start)
git clone https://github.com/erfanhita/serptect.git
cd serptect
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

# 2. One-line live audit with standalone HTML & JSON reports
serptect audit https://erfanhita.com/ --geo --html report.html --json report.json

# 3. Run the isolated demo project and launch the Persian Web UI (bound to 127.0.0.1)
serptect demo
serptect web --lang fa --host 127.0.0.1 --port 8000
```

</div>

پس از باز کردن `http://127.0.0.1:8000`، پروژه نمونه **`DemoTech Store (seo_demo_001)`** بلافاصله در داشبورد نمایش داده می‌شود.

*(برای مقایسه رندر جاوااسکریپت با Playwright، اکستنشن‌های اختیاری را نصب کنید: `pip install -e ".[crawler,browser,analytics]"` و سپس `playwright install chromium`.)*

---

## اجرای سریع با Docker

<div dir="ltr">

```bash
SERPTECT_DEFAULT_LANG=fa docker compose up --build
```

</div>

پنل وب فارسی با پروژه نمونه آماده روی `http://127.0.0.1:8000` بالا می‌آید.

---

## وارد کردن آمار Google Search Console (بدون نیاز به OAuth)

از **سرچ کنسول ← Performance ← Export ← Download CSV** خروجی `.zip` یا فایل `.csv` تکی (Queries، Pages، Dates، Countries، Devices) را دانلود کنید و مستقیم وارد پنل وب (**سرچ کنسول ← وارد کردن CSV / ZIP**) یا CLI کنید:

<div dir="ltr">

```bash
serptect gsc import seo_demo_001 ~/Downloads/example.com-Performance.zip
serptect gsc stats seo_demo_001
```

</div>

---

## اتصال به هوش مصنوعی (Claude Code · Antigravity · Cursor) و اسکیل‌های شخصی

با یک دستور کانفیگ آماده را برای کلاینت هوش مصنوعی خود بسازید (و در صورت تمایل مسیر پوشه `SKILL.md`های شخصی خودتان را متصل کنید):

<div dir="ltr">

```bash
# Claude Code
serptect mcp-config --client claude-code --skills-dir /path/to/your/skills

# Google Antigravity / Claude Desktop / Cursor
serptect mcp-config --client antigravity
serptect mcp-config --client cursor

# List or scaffold custom skills
serptect skills list
serptect skills init my-audit-checklist
```

</div>

راهنمای کامل و پرامپت‌های آماده: **[docs/AI_AGENTS.md](./AI_AGENTS.md)**.

---

## اجرای تست‌ها

<div dir="ltr">

```bash
pip install -e ".[dev]"
pytest -q
```

</div>

هسته موتور شامل **`228` فایل پایتون** (**`164` ماژول داخل `core/`** و **`61` فایل تست**) و **`91` مسیر FastAPI** است که روی دیتابیس‌های نمونه ایزوله اجرا می‌شوند. در مخزن عمومی هیچ داده خصوصی از سایت مشتریان یا اسکیل‌های شخصی منتشر نشده است.

---

## مشارکت، لایسنس و لینک‌ها

- **راهنمای مشارکت:** [CONTRIBUTING.md](../CONTRIBUTING.md) · [تاریخچه تغییرات (CHANGELOG)](../CHANGELOG.md)
- **لایسنس:** [Apache License 2.0](../LICENSE)
- **توسعه‌دهنده:** [عرفان هیتا](https://erfanhita.com/fa/) · [صفحه محصول سرپتکت در سایت](https://erfanhita.com/fa/projects/serptect/) · [پروفایل گیت‌هاب](https://github.com/erfanhita)

---

<details>
<summary><strong>حمایت اختیاری از توسعه مستقل (USDT · شبکه BEP20)</strong></summary>

<br>

سرپتکت به‌صورت رایگان، منبع‌باز و بدون تبلیغات توسعه و نگهداری می‌شود. اگر این ابزار در کار شما مفید بوده است، می‌توانید به‌دلخواه با ارسال USDT از ادامه توسعه آن حمایت کنید.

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
