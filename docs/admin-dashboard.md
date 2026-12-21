# لوحة إدارة VPN (React) + Admin API — التوثيق والتشغيل والاختبار

> هذا الملف للمراجع والمشغّل: ما الذي أُضيف، كيف تتواصل الأجزاء، وكيف تشغّلها وتتحقق منها محلياً وعلى السيرفر.
> دليل تجهيز السيرفر نفسه (WireGuard و Docker و الجدار الناري) موجود في [SERVER-DEPLOYMENT-GUIDE-AR.md](SERVER-DEPLOYMENT-GUIDE-AR.md).

## الفهرس

1. [المخطط العام](#1-المخطط-العام)
2. [نموذج الأمان](#2-نموذج-الأمان)
3. [نقاط الـ Admin API](#3-نقاط-الـ-admin-api)
4. [واجهة React: الصفحات والمكوّنات](#4-واجهة-react-الصفحات-والمكوّنات)
5. [قائمة الملفات المضافة والمعدّلة](#5-قائمة-الملفات-المضافة-والمعدّلة)
6. [التشغيل والاختبار محلياً](#6-التشغيل-والاختبار-محلياً)
7. [التشغيل على السيرفر (HTTPS)](#7-التشغيل-على-السيرفر-https)
8. [قائمة فحص للمراجع](#8-قائمة-فحص-للمراجع)
9. [حدود معروفة وخطوات لاحقة](#9-حدود-معروفة-وخطوات-لاحقة)

---

## 1. المخطط العام

```
                المتصفح (لوحة الإدارة)                      الهاتف / الحاسوب (WireGuard)
                        │ HTTPS 443                                    │ UDP 51820
┌───────────────────────┼──────── Droplet ────────────────────────────┼──────────────┐
│                       ▼                                              ▼              │
│   [web] Caddy  (network_mode: host)                          wg0 (نواة Linux)      │
│     ├─ /        → ملفات React المبنية (frontend/dist)          10.10.0.1/24         │
│     └─ /api/*   → 127.0.0.1:8001  (بعد حذف البادئة /api)          ▲                │
│                       │                                           │ wg set / wg show│
│                       ▼                                           │ (netlink)       │
│   [api] FastAPI (network_mode: host, مستخدم غير root + NET_ADMIN) ─┘                │
│     /health  /auth/*  /users/*  /servers/*  /admin/*                                │
│                       │                                                             │
│                       ▼                                                             │
│   [db] PostgreSQL 16  127.0.0.1:5433  (volume دائم)                                 │
└─────────────────────────────────────────────────────────────────────────────────────┘
```

**كيف تتواصل الأجزاء:**

| من | إلى | كيف | المصادقة |
|---|---|---|---|
| المتصفح | Caddy | HTTPS على دومين اللوحة (`PANEL_DOMAIN`) | — |
| React | الـ API | `fetch` إلى `/api/...` على **نفس الأصل** (لا يحتاج CORS) | `X-Admin-Key` لـ `/admin/*` و `/servers/*`، و `X-Provisioning-Key` لـ `/users/gitconfig` |
| Caddy | الـ API | `reverse_proxy 127.0.0.1:8001` | يمرّر الترويسات كما هي |
| الـ API | `wg0` | أوامر `wg` (بدون shell، مع timeout) | صلاحية `CAP_NET_ADMIN` على ملف `wg` فقط |
| الـ API | PostgreSQL | SQLAlchemy على `127.0.0.1:5433` | `POSTGRES_PASSWORD` |

**القراءة الحية:** كل طلب `GET /admin/overview` و `GET /admin/users` يقرأ `wg show wg0 dump` **مرة واحدة** ويدمجه مع قاعدة البيانات. لذلك تعرض اللوحة ما **يجب** أن يكون على `wg0` (`peer_enabled`) وما هو عليه **فعلاً** (`peer_on_interface`)، فيظهر أي عدم تطابق مباشرة.

---

## 2. نموذج الأمان

| الموضوع | القرار | السبب |
|---|---|---|
| مكان المفاتيح | تُدخل عند الدخول، وتُحفظ في الذاكرة + `sessionStorage` (اختياري) وتُمسح بإغلاق التبويب أو زر "خروج" | لا يوجد أي سر داخل كود React. كل ما يبدأ بـ `VITE_` يُضمَّن في JavaScript العام. |
| التحقق عند الدخول | تجربة `GET /admin/overview` بالمفتاح قبل حفظه | لا يُحفظ مفتاح خاطئ. |
| الأصل الواحد | اللوحة والـ API على نفس الدومين عبر Caddy | لا حاجة لـ CORS ولا لكشف الـ API على منفذ منفصل. |
| ترويسات الأمان | CSP صارم (`default-src 'self'`، `frame-ancestors 'none'`)، HSTS، `nosniff`، `no-referrer` | يحدّ من أثر أي XSS؛ لا سكربتات من مصادر خارجية. |
| ما يُعاد للمتصفح | نماذج Pydantic صريحة في `app/schemas/admin_schema.py` | `password_hash` و `token_hash` والمفتاح الخاص للسيرفر (السطر الأول من `wg dump`) لا تخرج أبداً. هذا مُختبر في الوحدات وفي E2E. |
| إعداد العميل | يُعرض مرة واحدة (QR + تحميل) ولا يُحفظ في أي مكان | يحتوي المفتاح الخاص للعميل؛ السيرفر لم يحفظه أصلاً. |
| حذف المستخدم | يُزال الـ peer من `wg0` **قبل** حذف السجل؛ إن فشلت الإزالة و `wg0` يعمل يُرفض الحذف (502) | لا يبقى مفتاح يفتح النفق بعد أن "تنساه" قاعدة البيانات. |

> **توصية للإنتاج:** `X-Admin-Key` مفتاح واحد مشترك. حتى يُضاف حساب مدير بكلمة مرور (القسم 9)، قيّد اللوحة بـ IP جهازك في Caddy (القسم 7.5).

---

## 3. نقاط الـ Admin API

كل المسارات في [app/api/routes_admin.py](../app/api/routes_admin.py) تتطلب `X-Admin-Key`. بدونه، أو بمفتاح التزويد بدلاً منه، الرد `401`. كل الردود بالشكل الموحّد:

```json
{ "success": true, "data": { ... }, "error": null }
```

والأخطاء:

```json
{ "success": false, "data": null, "error": "User not found" }
```

| الطريقة والمسار | الوظيفة | ردود الخطأ |
|---|---|---|
| `GET /admin/overview` | صحة الـ API وقاعدة البيانات، حالة `wg0` (المفتاح العام، المنفذ، عدد الـ peers)، عدد السيرفرات (الكل/النشط)، المستخدمون (الكل/المفعّل/المتصل الآن)، إجمالي `rx`/`tx` | لا يفشل إن كان `wg0` متوقفاً: `wireguard.status = "unavailable"`. إن كانت قاعدة البيانات متوقفة: `success=false` و `database="unavailable"`. |
| `GET /admin/users` | كل المستخدمين مع: `server_name`، `ip_address`، `public_key`، `peer_enabled`، `peer_on_interface`، `online`، `endpoint`، `last_handshake_at`، `handshake_age_seconds`، `rx_bytes`، `tx_bytes`، `connection_at` | إن تعذّرت قراءة `wg0`: `wireguard_available=false` و `peer_on_interface=null`. |
| `POST /admin/users/{id}/connect` | إضافة الـ peer إلى `wg0` و `peer_enabled=true` | `404` مستخدم غير موجود · `409` بلا سيرفر أو بلا مفتاح/IP · `404` السيرفر غير نشط · `502` فشل `wg` |
| `POST /admin/users/{id}/disconnect` | إزالة الـ peer من `wg0` و `peer_enabled=false` | `404` · `502` |
| `DELETE /admin/users/{id}` | إزالة الـ peer، ثم حذف المستخدم، ثم `current_users - 1` (ذرّياً في SQL ولا ينزل تحت 0)، كلها في transaction واحدة | `404` · `502` إذا تعذّرت إزالة الـ peer و `wg0` يعمل (لا يُحذف شيء) · `500` خطأ قاعدة بيانات (rollback) |

**تعريف "متصل الآن" (`online`):** آخر handshake خلال `ONLINE_HANDSHAKE_SECONDS = 180` ثانية. WireGuard يجدد الـ handshake كل نحو 120 ثانية، فحد 120 بالضبط كان سيجعل الحالة تتذبذب.

**الـ rx/tx من منظور السيرفر:** `rx` = ما رفعه العميل (Upload)، و `tx` = ما نزّله العميل (Download). هكذا تعرضها اللوحة.

**نقاط موجودة تستخدمها اللوحة كما هي:** `GET /health`، و `GET|POST|PUT|DELETE /servers/...` (تعيد كائن السيرفر مباشرة وليس الغلاف الموحّد، وأبقيتها كذلك حتى لا ينكسر أي استخدام سابق)، و `POST /users/gitconfig`.

مثال سريع:

```bash
curl -s http://127.0.0.1:8001/admin/overview -H "X-Admin-Key: $ADMIN_API_KEY"
curl -s -X POST http://127.0.0.1:8001/admin/users/3/connect -H "X-Admin-Key: $ADMIN_API_KEY"
```

---

## 4. واجهة React: الصفحات والمكوّنات

**التقنيات:** Vite 8 + React 19 + TypeScript 7، ومكتبة واحدة إضافية فقط: `qrcode.react` لرسم QR كـ SVG داخل الصفحة. الواجهة عربية RTL، وتدعم الوضع الداكن تلقائياً حسب النظام، ومتجاوبة مع الشاشات الصغيرة. التنقل بالـ hash (`#dashboard`، `#servers`، `#users`) دون مكتبة توجيه.

### الصفحات

| الصفحة | الملف | المحتوى |
|---|---|---|
| الدخول | [components/SignIn.tsx](../frontend/src/components/SignIn.tsx) | إدخال `X-Admin-Key` (إلزامي) و `X-Provisioning-Key` (لإنشاء العملاء)، مع التحقق قبل الدخول. |
| النظرة العامة | [pages/Dashboard.tsx](../frontend/src/pages/Dashboard.tsx) | مؤشرات حالة الـ API و PostgreSQL و `wg0` (مع المنفذ)؛ بطاقات: السيرفرات، المستخدمون، المتصلون الآن، البيانات (رفع/تنزيل)؛ المفتاح العام للسيرفر للمقارنة بملفات العملاء؛ زر **فحص فوري** (`/health` + `/admin/overview`)، وتحديث تلقائي كل 15 ثانية. تحذير مع أمر التشخيص إن كانت `wg0` غير متاحة. |
| السيرفرات | [pages/Servers.tsx](../frontend/src/pages/Servers.tsx) | جدول بالاسم والموقع و Endpoint والحالة والسعة (شريط `current/max`) و DNS. إضافة وتعديل كل الحقول (Endpoint، Port، Public Key بالتحقق من صيغة مفتاح WireGuard، DNS، Max Users، Active). حذف مع رسالة واضحة عند `409`. تنبيه عند تعديل Endpoint/Port/Key بأن ملفات العملاء الموجودة لن تتغير. |
| العملاء والاتصالات | [pages/Users.tsx](../frontend/src/pages/Users.tsx) | جدول: الاسم، السيرفر، IP، الحالة، آخر Handshake، رفع، تنزيل، مع بحث وتحديث تلقائي كل 10 ثوانٍ. أزرار **اتصال / فصل / حذف** لكل عميل مع تأكيد. نموذج **عميل جديد** (اختيار السيرفر النشط ذي السعة المتاحة، واسم المستخدم، وكلمة مرور مولّدة عشوائياً). |

### حالات العميل في الجدول

| الحالة | الشرط | ماذا تفعل |
|---|---|---|
| 🟢 متصل الآن | handshake خلال 180 ث | — |
| 🟡 مفعّل · خامل | على `wg0` والجهاز نائم أو النفق مطفأ | طبيعي؛ يبقى بعد إعادة التشغيل |
| 🟡 مفعّل · لم يحدث handshake | على `wg0` ولم تصل حزمة صالحة أبداً | **الحالة (أ)** في دليل السيرفر: Cloud Firewall، Endpoint، PublicKey على الجهاز |
| 🔴 مفعّل لكنه غير موجود على wg0 | قاعدة البيانات تقول مفعّل و `wg0` لا يحتويه | اضغط **اتصال** لإعادة إضافته |
| ⚪ مفصول | `peer_enabled=false` | **اتصال** لتفعيله |

### المكوّنات المشتركة

| الملف | الوظيفة |
|---|---|
| [src/api.ts](../frontend/src/api.ts) | عميل API بأنواع TypeScript مطابقة لـ `app/schemas`، وإدارة المفاتيح، وتحويل أخطاء FastAPI (بما فيها أخطاء التحقق 422) إلى رسائل مقروءة. |
| [components/ConfigResult.tsx](../frontend/src/components/ConfigResult.tsx) | بعد إنشاء العميل: **QR جاهز للمسح** + **تحميل ملف `.conf`** (اسم مقصوص إلى 15 حرفاً كما يشترط WireGuard) + نسخ + **تنبيه أن الإعداد يظهر مرة واحدة** + زر **اتصال الآن**، لأن الـ peer لا يُضاف إلى `wg0` إلا عند الاتصال (السبب الأشهر لعدم عمل النفق). إغلاق النافذة يطلب تأكيداً. |
| [components/ui.tsx](../frontend/src/components/ui.tsx) | إشعارات، `useLoader` (تحميل مع تحديث دوري يتوقف حين يكون التبويب مخفياً)، شارات الحالة، البطاقات، النافذة المنبثقة. |
| [src/format.ts](../frontend/src/format.ts) | تنسيق البايتات والأعمار، اسم ملف النفق، ومولّد كلمات مرور بـ `crypto.getRandomValues`. |
| [src/styles.css](../frontend/src/styles.css) | التصميم كاملاً (فاتح/داكن)، بدون أي إطار CSS خارجي. |

---

## 5. قائمة الملفات المضافة والمعدّلة

### الباكند

| الملف | الحالة | التغيير |
|---|---|---|
| `app/api/routes_admin.py` | **أُعيد كتابته** (كان معلّقاً بالكامل) | راوتر `/admin` محمي بـ `require_admin_key` |
| `app/services/admin_service.py` | جديد | النظرة العامة، دمج المستخدمين مع `wg dump`، connect/disconnect/delete |
| `app/schemas/admin_schema.py` | جديد | نماذج الردود (قائمة صريحة بالحقول المسموح بإرجاعها) |
| `app/services/wireguard_service.py` | معدّل | `read_dump()` (قراءة واحدة، تتجاهل المفتاح الخاص)، `list_peers()`، `ONLINE_HANDSHAKE_SECONDS` |
| `app/services/user_service.py` | معدّل | فصل `peer_enabled` عن `is_active`، `_seconds_since()` |
| `app/db/models.py` + `alembic/versions/0002_user_peer_enabled.py` | معدّل / جديد | عمود `users.peer_enabled` |
| `app/schemas/user_schema.py` | معدّل | `peer_enabled` في رد `/users/getstatus` |
| `app/main.py` | معدّل | تسجيل راوتر الإدارة |

### الواجهة والنشر

| الملف | الحالة | التغيير |
|---|---|---|
| `frontend/` | جديد | تطبيق React كامل (`package.json`، `vite.config.ts`، `tsconfig.json`، `index.html`، `src/**`، `.env.example`) |
| `frontend/Dockerfile` | جديد | بناء بمرحلتين: Node لبناء الواجهة، ثم Caddy مع الملفات الثابتة فقط |
| `deploy/Caddyfile` | جديد | HTTPS تلقائي، `/api/*` إلى الـ API، ترويسات الأمان، SPA fallback |
| `docker-compose.yml` | معدّل | خدمة `web` اختيارية (profile `web`)، وحجما `caddy_data` و `caddy_config` |
| `.env.example` | معدّل | `PANEL_DOMAIN`، وتوضيح أن `CORS_ALLOWED_ORIGINS` غير لازم في الإعداد الافتراضي |
| `.dockerignore` | معدّل | استبعاد `frontend/node_modules` و `dist` و `.env` |

### الاختبارات والتوثيق

| الملف | الحالة | التغيير |
|---|---|---|
| `tests/test_admin_api.py` | جديد | 12 اختباراً: الصلاحيات على كل مسار (بلا مفتاح، بمفتاح التزويد، بمفتاح خاطئ)، النظرة العامة، دمج البيانات الحية وعدم كشف الأسرار، الاتصال/الفصل، فشل `wg` → 502، 404، الحذف وتحرير السعة، رفض الحذف عند فشل إزالة الـ peer، عدم نزول السعة تحت الصفر |
| `tests/test_api_smoke.py` | معدّل | اختبار "handshake قديم لا يمنع الاستعادة" وتحديث اختبار الاستعادة |
| `tests/e2e/` | جديد | اختبار شامل على Docker: PostgreSQL حقيقي + `wg0` حقيقي + Caddy + الواجهة المبنية + عميل WireGuard يقوم بـ handshake فعلي (25 فحصاً) |
| `docs/admin-dashboard.md` | جديد | هذا الملف |
| `docs/SERVER-DEPLOYMENT-GUIDE-AR.md` | معدّل | فصل الحالة (أ) عن (ب)، وتوثيق `peer_enabled` |
| `deploy/diagnose.sh` | معدّل | يميّز الحالة (أ) (لا handshake) عن الحالة (ب) |

---

## 6. التشغيل والاختبار محلياً

### 6.1 اختبارات الباكند (Windows أو Linux)

```bash
python -m venv venv
venv\Scripts\python -m pip install -r requirements-dev.txt      # Linux: venv/bin/python
venv\Scripts\python -m unittest discover -s tests -v
```

النتيجة المتوقعة: `Ran 29 tests ... OK`. الاختبارات تستخدم SQLite مؤقتة، وتستبدل أوامر `wg` ببدائل وهمية (mock)، فلا تحتاج WireGuard.

### 6.2 بناء الواجهة والتحقق من الأنواع

```bash
cd frontend
npm ci
npm run build          # tsc --noEmit ثم vite build → frontend/dist
```

### 6.3 تشغيل الواجهة على جهازك مع API السيرفر الحقيقي (الطريقة الموصى بها للتطوير)

الـ API على السيرفر غير مكشوف للإنترنت، لذلك نصل إليه عبر نفق SSH:

```powershell
# نافذة 1: نفق إلى الـ API على السيرفر
ssh -L 8001:127.0.0.1:8001 deploy@<DROPLET_IP>

# نافذة 2: الواجهة
cd frontend
copy .env.example .env        # القيم الافتراضية مناسبة: /api ← 127.0.0.1:8001
npm run dev
```

افتح `http://localhost:5173`، وأدخل `ADMIN_API_KEY` و `PROVISIONING_API_KEY` من ملف `.env` على السيرفر.
خادم Vite يمرّر `/api/*` إلى النفق، فلا حاجة لتعديل `CORS_ALLOWED_ORIGINS`.

### 6.4 تشغيل الباكند محلياً بلا سيرفر (للعمل على الواجهة فقط)

```powershell
$env:SECRET_KEY_AUTH = "dev-secret-key-auth-0123456789abcdef0123"
$env:PROVISIONING_API_KEY = "dev-provisioning-key-0123456789abcdef0123"
$env:ADMIN_API_KEY = "dev-admin-key-0123456789abcdef0123456789"
$env:DATABASE_URL = "sqlite:///./dev.db"
venv\Scripts\alembic upgrade head
venv\Scripts\uvicorn app.main:app --port 8001
```

ثم `npm run dev` كما في 6.3. ستظهر `wg0` "غير متاحة"، وهذا متوقع. **إنشاء العملاء يحتاج `wg.exe`** لتوليد المفاتيح: ثبّت WireGuard for Windows وأضف `C:\Program Files\WireGuard` إلى `PATH`. الاتصال والفصل سيفشلان بـ 502 لأن Windows لا يملك `wg0`، وهذا متوقع أيضاً.

### 6.5 الاختبار الشامل E2E (الأقرب للسيرفر الحقيقي)

```bash
bash tests/e2e/run.sh            # يحتاج Docker (Docker Desktop مع WSL2 يكفي)
KEEP=1 bash tests/e2e/run.sh     # يُبقي البيئة تعمل: افتح http://127.0.0.1:18080
```

ماذا يفعل: يبني صورتي `api` و `web` من الكود الحالي، ويشغّل PostgreSQL حقيقياً و `wg0` حقيقياً، والـ API بمستخدم غير root، و Caddy مع الواجهة، وحاوية "هاتف" بـ WireGuard. ثم يمر بكل المسار **عبر Caddy كما تفعل اللوحة**:

1. الواجهة تُخدم + ترويسات الأمان + `/health` (db و wireguard).
2. رفض `/admin/*` بلا مفتاح وبمفتاح التزويد.
3. تسجيل سيرفر ← إنشاء عميل ← الإعداد يحتوي المفتاح العام و Endpoint الصحيحين.
4. رفض حذف سيرفر عليه مستخدمون (409).
5. اتصال من الإدارة ← **handshake حقيقي و ping عبر النفق** ← اللوحة تعرض "متصل" والبيانات.
6. التأكد أن المفتاح الخاص للسيرفر لا يظهر في أي رد.
7. **محاكاة إعادة التشغيل:** `wg0` يُعاد إنشاؤه فارغاً ← الـ API يستعيد الـ peer ← النفق يعود وحده (خلال نحو 17 ثانية في التجربة).
8. فصل ← الـ peer يختفي من `wg0` والنفق يتوقف ← حذف ← تحرير السعة ← حذف السيرفر.
9. قاعدة البيانات على ترحيل `0002`.

نتيجة آخر تشغيل: `RESULT: 25 passed, 0 failed`.

في وضع `KEEP=1` استخدم المفاتيح التجريبية الموجودة في [tests/e2e/compose.yml](../tests/e2e/compose.yml) للدخول. للإيقاف: `docker compose -p vpn-e2e -f tests/e2e/compose.yml down -v`.

---

## 7. التشغيل على السيرفر (HTTPS)

> المتطلب: السيرفر يعمل حسب [SERVER-DEPLOYMENT-GUIDE-AR.md](SERVER-DEPLOYMENT-GUIDE-AR.md)، و `curl -s http://127.0.0.1:8001/health` يرجع `"wireguard":"ok"`.

### 7.1 دومين للوحة

**الغرض:** HTTPS يحتاج دوميناً؛ Caddy يحصل على شهادة Let's Encrypt ويجددها تلقائياً.

أنشئ سجل DNS من نوع **A**: `panel.example.com` ← IP الـ Droplet. تحقق:

```bash
dig +short panel.example.com      # يجب أن يطبع IP الـ Droplet
```

### 7.2 فتح المنفذين 80 و 443

- **DigitalOcean Cloud Firewall:** Inbound TCP 80 و TCP 443 (المنفذ 80 لازم لإصدار الشهادة والتحويل إلى HTTPS).
- إن كان UFW مفعّلاً: `sudo ufw allow 80/tcp && sudo ufw allow 443/tcp`

### 7.3 الإعداد والتشغيل

```bash
cd /opt/vpn-platform
git pull
nano .env           # أضف: PANEL_DOMAIN=panel.example.com
docker compose --profile web up -d --build
docker compose --profile web ps
docker compose logs -f web        # انتظر "certificate obtained successfully"
```

- لا يلزم تثبيت Node على السيرفر: الواجهة تُبنى داخل صورة Docker.
- **لا تغيّر** `CORS_ALLOWED_ORIGINS`: اللوحة والـ API على نفس الدومين.
- `--build` يطبق ترحيل `0002` تلقائياً عند إقلاع الـ API.

### 7.4 التحقق

```bash
curl -sI https://panel.example.com | head -5                 # 200 + strict-transport-security
curl -s https://panel.example.com/api/health                  # database ok + wireguard ok
curl -s -o /dev/null -w "%{http_code}\n" https://panel.example.com/api/admin/overview   # 401 بلا مفتاح
```

ثم افتح `https://panel.example.com` وادخل بـ `ADMIN_API_KEY` و `PROVISIONING_API_KEY`.

### 7.5 (موصى به) قصر اللوحة على IP جهازك

حتى يُضاف حساب مدير بكلمة مرور، عدّل [deploy/Caddyfile](../deploy/Caddyfile) على هذا الشكل. الجديد هو سطرا الـ matchers وسطرا `respond`:

```caddy
{$PANEL_DOMAIN} {
	encode zstd gzip

	@outsiders_web not remote_ip <IP_جهازك>/32
	@outsiders_api {
		not remote_ip <IP_جهازك>/32
		not path /auth/* /users/*
	}

	handle_path /api/* {
		respond @outsiders_api 403
		reverse_proxy 127.0.0.1:{$API_PORT:8001}
	}

	handle {
		respond @outsiders_web 403
		root * /srv/vpn-admin
		try_files {path} /index.html
		file_server
	}

	# ... كتلتا header و log كما هما
}
```

- `respond` **يجب أن يكون داخل كل `handle`**. لو وُضع في مستوى الموقع فلن يعمل، لأن Caddy ينفّذ `handle` و `handle_path` قبله.
- داخل `handle_path` تكون البادئة `/api` قد حُذفت، لذلك المسارات في `@outsiders_api` هي `/auth/*` و `/users/*`.
- النتيجة (مُختبرة على Caddy فعلياً): من خارج عنوانك تعيد اللوحة و `/api/admin/*` و `/api/servers/*` الرمز `403`، وتبقى `/api/auth/*` و `/api/users/*` مفتوحة لتطبيقات العملاء. ومن عنوانك يعمل كل شيء.

ثم:

```bash
docker compose --profile web up -d --build web
```

### 7.6 التحديث

```bash
git pull && docker compose --profile web up -d --build
```

---

## 8. قائمة فحص للمراجع

**آلياً:**

- [ ] `python -m unittest discover -s tests -v` ← 29 OK
- [ ] `cd frontend && npm run build` ← بلا أخطاء أنواع
- [ ] `bash tests/e2e/run.sh` ← 25 passed

**يدوياً في المتصفح** (`KEEP=1 bash tests/e2e/run.sh` ثم `http://127.0.0.1:18080`، أو على السيرفر):

- [ ] الدخول بمفتاح خاطئ ← "مفتاح الإدارة غير صحيح"؛ وبالصحيح ← النظرة العامة.
- [ ] النظرة العامة: الحالات الثلاث خضراء، و"فحص فوري" يحدّث الوقت.
- [ ] السيرفرات: إضافة سيرفر بمفتاح عام غير صالح ← المتصفح يرفض الحقل؛ بمفتاح صالح ← يظهر في الجدول.
- [ ] العملاء: "عميل جديد" ← QR يظهر ← **مسحه بتطبيق WireGuard على الهاتف يستورد النفق** ← "تحميل" ينزّل `<name>.conf` ← "اتصال الآن" ← الشارة "مضاف إلى wg0".
- [ ] تفعيل النفق على الهاتف ← خلال 10 ثوانٍ تصبح الحالة "متصل الآن" وتظهر البيانات.
- [ ] فصل ← "مفصول" ويتوقف الإنترنت على الهاتف؛ اتصال ← يعود.
- [ ] حذف السيرفر الذي عليه العميل ← رسالة 409 واضحة؛ حذف العميل ← السعة تنقص.
- [ ] "خروج ومسح المفاتيح" ← العودة لشاشة الدخول، و `sessionStorage` فارغ (أدوات المطوّر ← Application).
- [ ] أدوات المطوّر ← Network: لا يظهر `password_hash` ولا مفتاح خاص في أي رد.

---

## 9. حدود معروفة وخطوات لاحقة

| الحد | الأثر | الخطوة المقترحة |
|---|---|---|
| مصادقة الإدارة بمفتاح ثابت مشترك | لا يوجد تسجيل لمن قام بماذا، والإبطال يتطلب تغيير المفتاح وإعادة التشغيل | حساب مدير (`role`) بكلمة مرور + JWT + جدول `audit_log` |
| لا يوجد تحديد لعدد المحاولات | تخمين `/auth/login` ممكن (مفاتيح الإدارة 64 hex لا يمكن تخمينها عملياً) | `rate_limit` في Caddy أو `slowapi` |
| `/servers/*` لا يستخدم الغلاف الموحّد | الواجهة تتعامل مع الشكلين | توحيده مع إصدار v2 للمسارات قبل بناء العملاء |
| سيرفر VPN واحد فعلياً | الـ API يتحكم بـ `wg0` المحلي فقط | وكيل (agent) على كل سيرفر (انظر دليل السيرفر، القسم 9) |
| لا توجد إعادة إصدار لإعداد عميل | فقدان الملف = حذف وإنشاء من جديد | توليد المفاتيح على جهاز العميل في تطبيقات Windows/Android |
| لم تُختبر الواجهة باختبارات واجهة آلية | الاختبارات تغطي الـ API والبناء ومسار E2E عبر Caddy | Playwright لاحقاً للسيناريوهات في القسم 8 |
