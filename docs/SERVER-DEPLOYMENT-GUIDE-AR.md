# دليل تشغيل المشروع على سيرفر DigitalOcean + تقرير الفحص الشامل

> **المرحلة:** النسخة الأولى (الباكند على السيرفر) — قبل لوحة الإدارة (React) وقبل عملاء Windows و Android.
> **النظام المستهدف:** Droplet جديد من DigitalOcean بنظام Ubuntu 24.04 LTS.

---

## الفهرس

1. [الخلاصة السريعة](#1-الخلاصة-السريعة)
2. [سبب مشكلة "الاتصال ناجح لكن لا يوجد إنترنت"](#2-سبب-مشكلة-الاتصال-ناجح-لكن-لا-يوجد-إنترنت)
3. [التعديلات التي تمت على المشروع](#3-التعديلات-التي-تمت-على-المشروع)
4. [كيف يعمل النظام (الصورة الكاملة)](#4-كيف-يعمل-النظام-الصورة-الكاملة)
5. [التشغيل على السيرفر خطوة بخطوة](#5-التشغيل-على-السيرفر-خطوة-بخطوة)
6. [التشخيص عند حدوث مشكلة](#6-التشخيص-عند-حدوث-مشكلة)
7. [تقييم المشروع من عدة نواحٍ](#7-تقييم-المشروع-من-عدة-نواح)
8. [هل المشروع مكتمل؟ وما المطلوب قبل لوحة الإدارة والعملاء](#8-هل-المشروع-مكتمل-وما-المطلوب-قبل-لوحة-الإدارة-والعملاء)
9. [خارطة الطريق المقترحة](#9-خارطة-الطريق-المقترحة)

---

## 1. الخلاصة السريعة

| السؤال | الجواب |
|---|---|
| هل الكود صالح للتشغيل على السيرفر؟ | **نعم.** تسجيل الدخول والخروج وإنشاء المستخدم وإضافة الـ peer وقاعدة البيانات والترحيلات كلها تعمل، والاختبارات (16) ناجحة. |
| لماذا اتصل الهاتف ولم يعمل الإنترنت؟ | ناتج `wg show wg0` على سيرفرك أظهر الـ peer **بلا handshake وبلا endpoint**. أي أن حزم الهاتف لم تصل إلى UDP 51820 أصلاً أو رُفضت لعدم تطابق المفاتيح. الأسباب المرجحة: ملف إعداد قديم على الهاتف، أو DigitalOcean Cloud Firewall، أو PublicKey/Endpoint خاطئ. **وهناك خلل ثانٍ** في `wg0.conf` القديم (حذف الردود بسبب Docker) سيظهر مباشرة بعد حل الأول. القسم 2 يفصل الحالتين ويحدد الاختبار الحاسم بينهما. |
| هل يوجد خطأ آخر يمنع التشغيل؟ | نعم، خطأ تشغيلي واحد: الـ peers تُضاف إلى الذاكرة فقط، فتضيع عند إعادة تشغيل السيرفر بينما قاعدة البيانات تقول إن المستخدم متصل. **تم إصلاحه:** الـ API يعيد إضافتها عند الإقلاع. |
| هل المشروع مكتمل؟ | **مكتمل كنواة (MVP) للتشغيل على سيرفر واحد**، لكنه **غير جاهز بعد** للوحة إدارة ولتطبيقات عملاء حقيقية. تنقصه نقاط أساسية في القسم 8 (حساب مدير، إدارة المستخدمين، HTTPS، توليد المفاتيح على جهاز العميل، refresh token، تحديد عدد المحاولات). |

---

## 2. تشخيص مشكلة "الهاتف متصل لكن لا يوجد إنترنت"

تطبيق WireGuard على الهاتف يعرض "متصل" بمجرد تفعيل النفق، **حتى لو لم يصل أي شيء إلى السيرفر**. لذلك عبارة "تم الاتصال" وحدها لا تحدد المشكلة. الذي يحددها هو ناتج `sudo wg show wg0` على السيرفر، وهناك حالتان مختلفتان تماماً:

| | الحالة (أ): لا يوجد handshake | الحالة (ب): handshake موجود ولا يوجد إنترنت |
|---|---|---|
| `sudo wg show wg0` | الـ peer مضاف (`allowed ips`) لكن **بلا** `endpoint` و `latest handshake` و `transfer` | `endpoint` و `latest handshake` حديث (ثوانٍ) موجودان |
| ماذا يعني | حزم الهاتف **لم تصل** إلى UDP 51820، أو وصلت ورُفضت لأن المفاتيح لا تتطابق | النفق سليم؛ المشكلة في **التوجيه بعد النفق** (FORWARD / NAT / Docker) |
| على الهاتف | Sent يزيد ببطء (محاولات handshake)، Received = 0 | Sent يزيد، Received شبه صفر |
| على السيرفر (`transfer`) | لا يظهر | `received` يزيد، و `sent` لا يكاد يزيد |
| هل يصلحها `wg0.conf` الجديد؟ | **لا** | **نعم** |

### ما ظهر فعلياً على سيرفرك: الحالة (أ)

آخر ناتج من سيرفرك:

```
peer: <public key>
  allowed ips: 10.10.0.4/32
```

بدون `endpoint` وبدون `latest handshake` وبدون `transfer`، مع أن `ufw` كان يسمح بـ `51820/udp` ويوجد `ALLOW FWD` بين `wg0` و `eth0`.

**المعنى:** السيرفر لم يستلم أي حزمة handshake صالحة من الهاتف إطلاقاً. قواعد `FORWARD` و NAT لا علاقة لها بهذه المرحلة، لأنها تعمل فقط **بعد** نجاح الـ handshake. أي أن تشخيصي الأول (قاعدة FORWARD للردود) لم يكن سبب ما ظهر على سيرفرك. هو خلل حقيقي سيظهر مباشرة بعد حل الحالة (أ)، لذلك يبقى إصلاحه ضرورياً.

### الحالة (أ): الأسباب مرتبة حسب الاحتمال

| # | السبب | كيف تتحقق | الحل |
|---|---|---|---|
| 1 | **ملف الإعداد على الهاتف قديم ولا يطابق هذا الـ peer.** `10.10.0.4` يعني أن هذا المستخدم رقمه 3، أي أنه أُنشئ مستخدمون قبله. إن كان الهاتف يستخدم ملفاً من إنشاء سابق، فمفتاحه الخاص لا يطابق المفتاح العام المضاف على `wg0`، فيرفض السيرفر الـ handshake بصمت. | على الهاتف افتح النفق ← **Address** يجب أن يكون `10.10.0.4/32` بالضبط. | احذف النفق من الهاتف واستورد الملف الذي أُنشئ مع هذا المستخدم. أو أنشئ مستخدماً جديداً واستدعِ `/users/connect` له. |
| 2 | **DigitalOcean Cloud Firewall** يمنع UDP 51820 قبل وصوله للسيرفر. `ufw` لا يرى هذا الجدار، فقواعده لا تثبت شيئاً هنا. | لوحة DigitalOcean ← Networking ← Firewalls: هل يوجد Firewall مربوط بالـ Droplet؟ هل فيه قاعدة Inbound **UDP** 51820؟ (خطأ شائع: اختيار TCP بدل UDP) | أضف Inbound: Custom ← **UDP** ← 51820 ← All IPv4. |
| 3 | **`PublicKey` في قسم `[Peer]` على الهاتف** لا يطابق مفتاح السيرفر الحقيقي، لأن المسجّل في `/servers` خاطئ (مثلاً المفتاح الخاص، أو مفتاح من توليد سابق). | `sudo wg show wg0 public-key` وقارنه بـ PublicKey على الهاتف حرفاً حرفاً. | `PUT /servers/1` بالمفتاح الصحيح، ثم أعد إنشاء ملف المستخدم. |
| 4 | **`Endpoint` على الهاتف خاطئ** (IP خاص بدل العام، أو منفذ مختلف). | `Endpoint` على الهاتف = `<IP العام للـ Droplet>:51820`. قارنه بـ `curl -s https://api.ipify.org` على السيرفر. | `PUT /servers/1` بالـ endpoint الصحيح. |
| 5 | **مزوّد الإنترنت أو الشبكة يحجب WireGuard أو المنفذ 51820** (موجود في بعض الدول وبعض شبكات Wi-Fi). | جرّب من بيانات الجوال ومن Wi-Fi مختلفة. | تغيير `ListenPort` إلى منفذ آخر (مثلاً `443` UDP) وتحديث السيرفر في الـ API والـ Firewall. |

**الاختبار الحاسم** يفصل بين "الحزم لا تصل" (2، 4، 5) و"تصل وتُرفض" (1، 3). على السيرفر:

```bash
sudo tcpdump -ni eth0 udp port 51820
```

ثم أطفئ النفق على الهاتف وشغّله:

- **لا يظهر أي سطر** ← الحزم لا تصل: Cloud Firewall أو Endpoint أو حجب من المزوّد.
- **تظهر أسطر من IP الهاتف، ومع ذلك لا يوجد `latest handshake` في `wg show`** ← الحزم تصل لكن المفاتيح لا تتطابق: السبب 1 أو 3.

### الحالة (ب): ما يصلحه `wg0.conf` الجديد

بعد حل الحالة (أ) سيظهر الـ handshake. ومع الإعداد القديم كنت ستصل مباشرة إلى الحالة (ب):

```
الهاتف ──► eth0 ──► wg0 ──► [FORWARD -i wg0: مسموح] ──► [NAT] ──► الإنترنت
الإنترنت ──► eth0 ──► [FORWARD -o wg0: لا توجد قاعدة ← السياسة DROP] ✗
```

تثبيت Docker يضبط `iptables -P FORWARD DROP`. القاعدة القديمة `-A FORWARD -i wg0 -j ACCEPT` تسمح باتجاه الذهاب فقط. أما الردود المتجهة **إلى** `wg0` فتسقط في `DROP`.

> **ملاحظة عن `ufw`:** قاعدة `ufw route allow in on wg0 out on eth0` الموجودة عندك تغطي الذهاب فقط. الردود تمر عادةً عبر قاعدة ufw للاتصالات القائمة (`ESTABLISHED`)، **لكن** ترتيب سلاسل Docker و ufw في `FORWARD` قد يحذفها قبل ذلك. لا تعتمد على ذلك.

الإصلاح في [`deploy/wg0.conf.example`](../deploy/wg0.conf.example): السماح بالاتجاهين، والإدراج في أول السلسلة (`-I`) بدل آخرها (`-A`)، وحصر الـ NAT على شبكة الـ VPN:

```ini
PostUp = iptables -I FORWARD 1 -i %i -j ACCEPT
PostUp = iptables -I FORWARD 1 -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
PostUp = iptables -t nat -A POSTROUTING -s 10.10.0.0/24 -o eth0 -j MASQUERADE
PostUp = iptables -t mangle -A FORWARD -o %i -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
```

- **السطر الثاني:** يسمح بالردود العائدة إلى النفق فقط، وليس باتصالات جديدة من الإنترنت إلى الهاتف.
- **السطر الرابع (MSS clamping):** يمنع توقف صفحات HTTPS في منتصف التحميل على شبكات الجوال.

### أسباب أخرى للحالة (ب)

| السبب | كيف تكتشفه | الحل |
|---|---|---|
| `net.ipv4.ip_forward = 0` | `sysctl net.ipv4.ip_forward` | الخطوة 5.5 |
| اسم واجهة الإنترنت خاطئ في الـ NAT | `ip route show default` | في DigitalOcean غالباً `eth0` |
| UFW مفعّل وسياسة التوجيه deny | `sudo ufw status verbose` | `sudo ufw route allow in on wg0 out on eth0` |
| DNS لا يعمل (الاتجاهان يزيدان لكن المواقع لا تفتح) | `ping 1.1.1.1` من الهاتف ينجح والمواقع لا تفتح | `DNS = 1.1.1.1` في ملف العميل |

### حالات لا يظهر فيها الـ peer أصلاً

| السبب | كيف تكتشفه | الحل |
|---|---|---|
| لم يتم استدعاء `POST /users/connect` | `sudo wg show wg0` بلا peers | الـ peer يُضاف **فقط** عند `/users/connect` (أو من لوحة الإدارة). |
| إعادة تشغيل السيرفر مسحت الـ peers | `wg show wg0 peers` فارغ بعد reboot | تم الإصلاح: الـ API يعيدها عند الإقلاع (القسم 3). |

سكربت [`deploy/diagnose.sh`](../deploy/diagnose.sh) يفحص هذه النقاط آلياً، ويميّز بين الحالتين في الفحص رقم 6 (القسم 6).

---

## 3. التعديلات التي تمت على المشروع

| الملف | التعديل | السبب / الأهمية |
|---|---|---|
| `deploy/wg0.conf.example` **(جديد)** | إعداد `wg0` صحيح ومشروح | يمنع الحالة (ب): انعدام الإنترنت **بعد** نجاح الـ handshake (القسم 2). لا يحل الحالة (أ). |
| `docs/wireguard-server-setup.md` | تصحيح قواعد iptables + UFW + DigitalOcean Firewall + خطوة التحقق | الدليل القديم كان مصدر الخطأ. |
| `deploy/diagnose.sh` **(جديد)** | سكربت فحص للقراءة فقط يفحص 8 حلقات في السلسلة | يحدد مكان العطل خلال ثوانٍ بدل التخمين. |
| `app/services/user_service.py` | دالة `restore_active_peers()` | الـ peers المضافة عبر `wg set` تعيش في ذاكرة النواة فقط. بعد إعادة تشغيل السيرفر تختفي، فيبقى المستخدم "متصلاً" في قاعدة البيانات دون نفق فعلي. |
| `app/main.py` | `lifespan` يستدعي `restore_active_peers()` عند الإقلاع + تفعيل logging | يعيد مزامنة `wg0` مع قاعدة البيانات تلقائياً. الفشل يُسجّل ولا يمنع تشغيل الـ API. |
| `app/services/wireguard_service.py` | دالة `interface_is_up()` | فحص قدرة الـ API على قراءة `wg0`. |
| `app/api/routes_health.py` + `app/schemas/common.py` | `/health` يعيد `"wireguard": "ok" \| "unavailable"` | يكشف فوراً إن كانت الحاوية لا ترى `wg0` (خطأ `network_mode` أو الصلاحيات). |
| `app/services/server_service.py` | منع حذف سيرفر عليه مستخدمون (409) | كان يسبب خطأ 500 (IntegrityError) في PostgreSQL. |
| `Dockerfile` | تثبيت `requirements.txt` فقط، عدم نسخ `tests`، `PYTHONUNBUFFERED` | صورة إنتاج أصغر بلا أدوات اختبار، وسجلات تظهر فوراً في `docker compose logs`. |
| `docker-compose.yml` | إزالة `/dev/net/tun` + إضافة `--proxy-headers` | `wg` يتحكم بواجهة النواة عبر netlink ولا يحتاج tun. الـ proxy headers تجهيز لـ Caddy/HTTPS. |
| `.gitattributes` **(جديد)** | فرض نهايات أسطر LF لملفات `.sh` و `deploy/` و YAML | أنت تطوّر على Windows؛ نهايات CRLF تكسر سكربتات bash على Linux. |
| `app/db/models.py` + `alembic/versions/0002_user_peer_enabled.py` **(جديد)** | عمود `users.peer_enabled` منفصل عن `is_active` | `is_active` كان يحمل معنيين. إذا كان الهاتف نائماً أكثر من دقيقتين ثم استُدعي `/users/getstatus`، يصبح `is_active = False` ولا يُستعاد الـ peer بعد إعادة التشغيل، فينقطع نفق مستخدم لم يقطع اتصاله أصلاً. انظر الجدول التالي. |
| `app/services/user_service.py` | `Getstatus` يحدّث `is_active` فقط، و `restore_active_peers` يعتمد على `peer_enabled`، وحساب المدة يقبل التاريخ بلا منطقة زمنية | يفصل "هل يجب أن يبقى الـ peer على wg0" عن "هل الجهاز متصل الآن". |
| `app/services/wireguard_service.py` | `list_peers()` تقرأ كل الـ peers بقراءة واحدة، وحد الاتصال `ONLINE_HANDSHAKE_SECONDS = 180` | WireGuard يجدد الـ handshake كل 120 ثانية تقريباً، فالحد السابق (120) كان يجعل الحالة تتذبذب. |
| `tests/test_api_smoke.py` | 4 اختبارات جديدة | تغطي الـ health، استعادة الـ peers، ومنع حذف السيرفر، و**أن قراءة الحالة مع handshake قديم لا تمنع الاستعادة**. |

**حالتا المستخدم بعد التعديل:**

| العمود | يضبطه | يمسحه | يُستخدم في |
|---|---|---|---|
| `peer_enabled` | `connect` | `disconnect` فقط | استعادة الـ peers عند إقلاع الـ API |
| `is_active` | قراءة الحالة (handshake خلال 180 ثانية) | قراءة الحالة (handshake أقدم) و `disconnect` | عرض "متصل الآن" وعدّ المتصلين |

الترحيل `0002` يضبط `peer_enabled = TRUE` للمستخدمين الحاليين الذين لديهم `connection_at` (أي اتصلوا ولم يقطعوا الاتصال)، ويُنفّذ تلقائياً عند `docker compose up -d --build`.

**نتيجة الاختبارات:** `Ran 17 tests ... OK`.

---

## 4. كيف يعمل النظام (الصورة الكاملة)

```
┌──────────────── Droplet (Ubuntu 24.04) ─────────────────┐
│                                                         │
│  wg0 (نواة Linux, 10.10.0.1/24, UDP 51820)  ◄── الهواتف │
│     ▲  wg set / wg show (netlink)                       │
│     │                                                   │
│  [api] حاوية FastAPI, network_mode: host                │
│     │   127.0.0.1:8001  (غير مكشوف للإنترنت)            │
│     ▼                                                   │
│  [db] حاوية PostgreSQL 16  127.0.0.1:5433 + volume      │
└─────────────────────────────────────────────────────────┘
```

- **`wg0` يعمل على نظام المضيف** عبر `wg-quick@wg0` (systemd)، وليس داخل دوكر. هذا أفضل خيار: يبقى النفق يعمل حتى لو توقف الـ API.
- **حاوية `api` تستخدم `network_mode: host`** حتى ترى `wg0` الخاص بالمضيف. وتملك صلاحية `NET_ADMIN` فقط (وليس `--privileged`)، والبرنامج يعمل كمستخدم غير root.
- **قاعدة البيانات** مكشوفة على `127.0.0.1:5433` فقط، لذلك لا يمكن الوصول إليها من الإنترنت.

### دورة حياة المستخدم

| الخطوة | الطلب | ماذا يحدث |
|---|---|---|
| 1 | `POST /servers/` (مفتاح `X-Admin-Key`) | تسجيل بيانات السيرفر (IP، المنفذ، المفتاح العام). مرة واحدة. |
| 2 | `POST /users/gitconfig` (مفتاح `X-Provisioning-Key`) | إنشاء المستخدم + زوج مفاتيح + IP، وإرجاع ملف `.conf` **مرة واحدة فقط** (المفتاح الخاص لا يُحفظ). |
| 3 | `POST /auth/login` | إصدار JWT صالح 30 دقيقة. |
| 4 | `POST /users/connect` | **إضافة الـ peer إلى `wg0`** — بدونه لا يعمل النفق حتى لو كان الملف صحيحاً. |
| 5 | تفعيل النفق في تطبيق WireGuard | handshake ثم مرور الإنترنت. |
| 6 | `POST /users/getstatus` | قراءة آخر handshake والبيانات المرسلة والمستلمة. |
| 7 | `POST /users/disconnect` ثم `/auth/logout` | إزالة الـ peer من `wg0` وإبطال التوكن. |

> **مهم:** إذا فقدت ملف `.conf` لا يمكن استرجاعه (المفتاح الخاص غير محفوظ عمداً). حالياً الحل الوحيد إنشاء مستخدم جديد — انظر الاقتراح 8.2.

---

## 5. التشغيل على السيرفر خطوة بخطوة

> نفّذ الأوامر بالترتيب. كل خطوة تبدأ بـ **الغرض** حتى تعرف لماذا تنفّذها.
> استبدل كل ما بين `< >` بقيمك.

### 5.0 تجهيز الـ Droplet من لوحة DigitalOcean

**الغرض:** سيرفر نظيف، دخول بمفتاح SSH بدل كلمة المرور، وجدار حماية على مستوى الشبكة.

1. أنشئ Droplet: **Ubuntu 24.04 LTS**، حجم 1 GB RAM يكفي للبداية، أقرب منطقة لمستخدميك.
2. طريقة الدخول: **SSH Key** (لا تستخدم كلمة مرور).
3. **Networking ← Firewalls ← Create Firewall** وأضف قواعد Inbound:
   - `SSH` TCP 22 (يفضل حصره بـ IP جهازك)
   - `Custom` **UDP 51820** من All IPv4/IPv6
   - (لاحقاً عند تفعيل HTTPS) TCP 80 و 443
4. اربط الـ Firewall بالـ Droplet.

> **لماذا؟** إذا نسيت فتح UDP 51820 هنا، لن يصل حتى الـ handshake مهما كانت إعدادات السيرفر صحيحة.

### 5.1 الدخول وتحديث النظام

**الغرض:** سد الثغرات الأمنية المعروفة قبل تشغيل أي خدمة.

```bash
ssh root@<DROPLET_IP>
apt update && apt -y full-upgrade
timedatectl set-timezone UTC
reboot        # إذا تم تحديث النواة
```

### 5.2 (موصى به) مستخدم إداري بدل root

**الغرض:** تقليل الضرر لو تسرّب مفتاح أو أُخطئ في أمر.

```bash
adduser deploy
usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
```

افتح نافذة جديدة وتأكد أن `ssh deploy@<DROPLET_IP>` يعمل، **ثم** عطّل دخول root بكلمة مرور:

```bash
sudo sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin prohibit-password/; s/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
sudo systemctl restart ssh
```

### 5.3 تثبيت WireGuard وأدوات الشبكة

**الغرض:** `wg0` هو قلب الخدمة؛ يعمل في نواة Linux مباشرة (Ubuntu 24.04 يدعمه مدمجاً).

```bash
sudo apt install -y wireguard iptables curl git
```

### 5.4 تثبيت Docker (من المستودع الرسمي)

**الغرض:** تشغيل الـ API وقاعدة البيانات معزولين وقابلين للتحديث بأمر واحد. نسخة Ubuntu الافتراضية من Docker قديمة ولا تحتوي `docker compose` v2.

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER     # ثم اخرج وادخل من جديد
docker compose version
```

> **ملاحظة:** تثبيت Docker هو ما يجعل `FORWARD` = `DROP` (سبب مشكلتك). لهذا نضبط `wg0.conf` بالطريقة الصحيحة في 5.7.

### 5.5 تفعيل توجيه الحزم (IP Forwarding)

**الغرض:** بدونه يرفض السيرفر تمرير حزم الهاتف إلى الإنترنت؛ يكون مجرد نقطة نهاية وليس موجّهاً.

```bash
echo "net.ipv4.ip_forward=1" | sudo tee /etc/sysctl.d/99-wireguard.conf
sudo sysctl --system
sysctl net.ipv4.ip_forward      # يجب أن يطبع 1
```

### 5.6 توليد مفاتيح السيرفر

**الغرض:** المفتاح الخاص يبقى على السيرفر فقط؛ العام يُعطى للعملاء (عبر تسجيل السيرفر في الـ API).

```bash
sudo mkdir -p /etc/wireguard && sudo chmod 700 /etc/wireguard
wg genkey | sudo tee /etc/wireguard/server_private.key | wg pubkey | sudo tee /etc/wireguard/server_public.key
sudo chmod 600 /etc/wireguard/server_private.key
```

احفظ ناتج `server_public.key`؛ ستحتاجه في 5.11.

### 5.7 إنشاء `wg0.conf` (الخطوة التي تصلح مشكلة الإنترنت)

**الغرض:** تعريف عنوان السيرفر داخل النفق، ومنفذ الاستماع، وقواعد التوجيه والـ NAT.

أولاً تأكد من اسم واجهة الإنترنت:

```bash
ip route show default        # مثال: default via 164.x.x.1 dev eth0 ...  ← الاسم eth0
```

بعد نسخ المشروع (5.9) يمكنك النسخ من القالب مباشرة. أو أنشئه الآن:

```bash
PRIV=$(sudo cat /etc/wireguard/server_private.key)
WAN=$(ip route show default | awk '/default/ {print $5; exit}')
sudo tee /etc/wireguard/wg0.conf > /dev/null <<EOF
[Interface]
Address = 10.10.0.1/24
ListenPort = 51820
PrivateKey = ${PRIV}
MTU = 1420
PostUp = iptables -I FORWARD 1 -i %i -j ACCEPT
PostUp = iptables -I FORWARD 1 -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
PostUp = iptables -t nat -A POSTROUTING -s 10.10.0.0/24 -o ${WAN} -j MASQUERADE
PostUp = iptables -t mangle -A FORWARD -o %i -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
PostDown = iptables -D FORWARD -i %i -j ACCEPT
PostDown = iptables -D FORWARD -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
PostDown = iptables -t nat -D POSTROUTING -s 10.10.0.0/24 -o ${WAN} -j MASQUERADE
PostDown = iptables -t mangle -D FORWARD -o %i -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
EOF
sudo chmod 600 /etc/wireguard/wg0.conf
sudo systemctl enable --now wg-quick@wg0
sudo wg show wg0
```

> - **لا تضع `[Peer]` في هذا الملف** ولا `SaveConfig = true`؛ الـ API هو من يدير الـ peers.
> - `WG_SUBNET` في `.env` يجب أن يطابق `10.10.0.0/24` هنا.
> - إن كان `wg0` يعمل مسبقاً بالإعداد القديم: `sudo systemctl restart wg-quick@wg0` بعد التعديل (ثم أعد تشغيل حاوية api لتعيد الـ peers: `docker compose restart api`).

### 5.8 (اختياري) UFW على السيرفر

**الغرض:** طبقة حماية ثانية داخل السيرفر. إن اعتمدت على DigitalOcean Firewall فقط يمكنك تخطي هذه الخطوة.

```bash
sudo ufw allow OpenSSH
sudo ufw allow 51820/udp
sudo ufw route allow in on wg0 out on eth0     # بدونها UFW يمنع توجيه حزم VPN
sudo ufw enable
```

> **تحذير:** نفّذ `allow OpenSSH` **قبل** `enable` وإلا ستُقفل خارج السيرفر.
> **تنبيه دوكر:** المنافذ التي ينشرها Docker تتجاوز UFW. مشروعنا آمن لأن قاعدة البيانات منشورة على `127.0.0.1` فقط والـ API على `127.0.0.1`.

### 5.9 نقل المشروع إلى السيرفر

**الغرض:** وضع الكود في مسار ثابت يسهل تحديثه.

من GitHub (الأفضل، يسهّل التحديث بـ `git pull`):

```bash
sudo mkdir -p /opt/vpn-platform && sudo chown $USER: /opt/vpn-platform
git clone <REPO_URL> /opt/vpn-platform
cd /opt/vpn-platform
```

أو من جهازك Windows مباشرة (PowerShell):

```powershell
cd S:\me\current-projects\vpn-platform
scp -r app alembic deploy docs Dockerfile docker-compose.yml alembic.ini requirements.txt .env.example .dockerignore deploy@<DROPLET_IP>:/opt/vpn-platform/
```

> لا ترسل مجلد `venv` ولا ملفات `*.db` ولا `.env` من جهازك.

### 5.10 إعداد ملف `.env`

**الغرض:** كل الأسرار خارج الكود وخارج صورة Docker.

```bash
cp .env.example .env
chmod 600 .env
for k in SECRET_KEY_AUTH PROVISIONING_API_KEY ADMIN_API_KEY POSTGRES_PASSWORD; do
  sed -i "s|^$k=.*|$k=$(openssl rand -hex 32)|" .env
done
nano .env
```

تأكد من:

| المتغير | القيمة | ملاحظة |
|---|---|---|
| `SECRET_KEY_AUTH` / `PROVISIONING_API_KEY` / `ADMIN_API_KEY` | 64 حرف hex، **مختلفة** | الأمر أعلاه يولّدها |
| `POSTGRES_PASSWORD` | 64 حرف hex | استخدم hex وليس رموز مثل `@ / :` لأنها تكسر رابط `DATABASE_URL` |
| `WG_INTERFACE` | `wg0` | |
| `WG_SUBNET` | `10.10.0.0/24` | نفس `Address` في `wg0.conf` |
| `API_PORT` | `8001` | |
| `DATABASE_URL` | اتركه | داخل Docker يُبنى تلقائياً من متغيرات Postgres |

احفظ `ADMIN_API_KEY` و `PROVISIONING_API_KEY` في مدير كلمات مرور.

### 5.11 تشغيل الخدمة

**الغرض:** بناء الصورة، تشغيل قاعدة البيانات، تنفيذ الترحيلات (`alembic upgrade head`) تلقائياً، ثم تشغيل الـ API.

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f api        # Ctrl+C للخروج
curl -s http://127.0.0.1:8001/health
```

الناتج المتوقع:

```json
{"success":true,"data":{"status":"ok","database":"ok","wireguard":"ok"},"error":null}
```

- `database: unavailable` ← تحقق من `POSTGRES_PASSWORD` ومن `docker compose logs db`.
- `wireguard: unavailable` ← `wg0` غير مُشغّل (5.7)، أو الحاوية لا ترى المضيف.

**`restart: unless-stopped`** يعيد تشغيل الحاويات تلقائياً بعد إعادة تشغيل السيرفر، و `wg-quick@wg0` مفعّل مع الإقلاع، والـ API يعيد الـ peers النشطة. أي أن السيرفر يرجع للعمل وحده.

### 5.12 تسجيل السيرفر في الـ API

**الغرض:** الـ API يحتاج IP السيرفر ومفتاحه العام ليكتبها في ملفات العملاء.

```bash
set -a; . ./.env; set +a
PUB=$(sudo cat /etc/wireguard/server_public.key)
IP=$(curl -s https://api.ipify.org)

curl -s -X POST http://127.0.0.1:8001/servers/ \
  -H "Content-Type: application/json" -H "X-Admin-Key: $ADMIN_API_KEY" \
  -d "{\"name\":\"do-node-1\",\"country\":\"DE\",\"city\":\"Frankfurt\",\"endpoint\":\"$IP\",\"port\":51820,\"public_key\":\"$PUB\",\"dns\":\"1.1.1.1, 1.0.0.1\",\"max_users\":100}"
```

> `endpoint` يجب أن يكون IP العام للـ Droplet (أو دومين يشير إليه)، و `public_key` هو **مفتاح السيرفر العام** وليس الخاص.

### 5.13 إنشاء مستخدم والحصول على ملف الإعداد

**الغرض:** إنشاء حساب + مفاتيح + IP للمستخدم وإصدار ملف `.conf` مرة واحدة.

```bash
curl -s -X POST http://127.0.0.1:8001/users/gitconfig \
  -H "Content-Type: application/json" -H "X-Provisioning-Key: $PROVISIONING_API_KEY" \
  -d '{"serverid":1,"username":"alice","password":"<كلمة مرور 12 حرف على الأقل>"}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["data"]["config"])' > alice.conf
cat alice.conf
```

لنقله إلى الهاتف بسهولة (QR):

```bash
sudo apt install -y qrencode
qrencode -t ansiutf8 < alice.conf
shred -u alice.conf        # احذفه بعد المسح: يحتوي المفتاح الخاص
```

في تطبيق WireGuard على الهاتف: **+ ← Scan from QR code**.

### 5.14 تسجيل الدخول وتفعيل الـ peer (لا تتخطاها)

**الغرض:** الـ peer **لا يُضاف إلى `wg0` إلا هنا**. هذه أكثر خطوة تُنسى.

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8001/auth/login -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"<كلمة المرور>"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

curl -s -X POST http://127.0.0.1:8001/users/connect -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" -d '{"serverid":1}'

sudo wg show wg0       # يجب أن يظهر peer واحد allowed ips: 10.10.0.2/32
```

### 5.15 الاختبار من الهاتف

1. فعّل النفق في تطبيق WireGuard، **واستخدم بيانات الجوال (وليس Wi-Fi نفس الشبكة)** في أول اختبار.
2. افتح موقعاً مثل `ifconfig.me` — يجب أن يظهر **IP السيرفر**.
3. على السيرفر:

```bash
sudo wg show wg0       # latest handshake: ثوانٍ، transfer: received و sent كلاهما يزيد
curl -s -X POST http://127.0.0.1:8001/users/getstatus -H "Authorization: Bearer $TOKEN"
```

### 5.16 اختبار الصمود (Reboot test)

**الغرض:** التأكد أن الخدمة تعود وحدها دون تدخل.

```bash
sudo reboot
# بعد دقيقة:
ssh deploy@<DROPLET_IP>
cd /opt/vpn-platform && docker compose ps && sudo wg show wg0 && curl -s http://127.0.0.1:8001/health
```

يجب أن يعود الـ peer وأن يعمل الإنترنت على الهاتف دون أي أمر إضافي.

### 5.17 الوصول إلى الـ API من جهازك (للتطوير)

**الغرض:** الـ API غير مكشوف للإنترنت عمداً. للوصول إليه من Windows (Postman أو Swagger) استخدم نفق SSH:

```powershell
ssh -L 8001:127.0.0.1:8001 deploy@<DROPLET_IP>
```

ثم افتح `http://127.0.0.1:8001/docs` على جهازك.

> لا تغيّر `--host 127.0.0.1` إلى `0.0.0.0` لتسهيل الوصول: ستكشف الـ API بلا HTTPS. عند الانتقال للوحة الإدارة والعملاء سنضع Caddy مع HTTPS (القسم 8).

### 5.18 النسخ الاحتياطي

**الغرض:** قاعدة البيانات تحتوي المستخدمين والمفاتيح العامة وتوزيع الـ IPs؛ فقدانها يعني إعادة إعداد كل العملاء.

```bash
docker compose exec -T db pg_dump -U vpn_app vpn_platform | gzip > ~/backup-$(date +%F).sql.gz
sudo cp /etc/wireguard/server_private.key ~/backup-server_private.key   # انقله لمكان آمن خارج السيرفر
```

واحفظ أيضاً `.env`. فعّل كذلك **Backups** من لوحة DigitalOcean للـ Droplet.

### 5.19 تحديث المشروع لاحقاً

```bash
cd /opt/vpn-platform
git pull
docker compose up -d --build     # الترحيلات تُنفّذ تلقائياً
```

---

## 6. التشخيص عند حدوث مشكلة

```bash
cd /opt/vpn-platform
sudo bash deploy/diagnose.sh
```

السكربت للقراءة فقط (لا يغيّر شيئاً) ويفحص بالترتيب:

1. واجهة `wg0` ومنفذ UDP وتفعيلها مع الإقلاع
2. `ip_forward`
3. سلسلة `FORWARD` في الاتجاهين — **ويخبرك صراحة إن كانت ردود الإنترنت تُحذف** (مشكلتك)
4. قاعدة `MASQUERADE`
5. UFW وسياسة التوجيه
6. الـ peers، آخر handshake، والبيانات المرسلة والمستلمة لكل peer
7. اتصال السيرفر نفسه بالإنترنت
8. `/health` للـ API وقدرته على التحكم بـ `wg0`

### قراءة `wg show` بسرعة

| ما تراه | المعنى |
|---|---|
| لا يوجد peer | لم يُستدعَ `/users/connect`، أو الـ API فشل (انظر `docker compose logs api`) |
| peer موجود بلا `endpoint` ولا `latest handshake` | **الحالة (أ):** الحزم لا تصل أو المفاتيح لا تتطابق. استخدم `tcpdump` (القسم 2) للفصل بينهما |
| handshake حديث، `received` يزيد و `sent` لا يكاد يزيد (من منظور السيرفر) | **الحالة (ب):** مشكلة FORWARD/NAT/Docker (القسم 2) |
| handshake حديث والاتجاهان يزيدان لكن المواقع لا تفتح | DNS: جرّب `ping 1.1.1.1` من الهاتف؛ أو MTU: جرّب `MTU = 1280` في ملف العميل |

أوامر مفيدة:

```bash
docker compose logs --tail=100 api
sudo iptables -S FORWARD
sudo iptables -t nat -S POSTROUTING
sudo tcpdump -ni eth0 udp port 51820     # هل تصل حزم الهاتف أصلاً؟
sudo tcpdump -ni wg0                      # هل تخرج الحزم من النفق؟
```

---

## 7. تقييم المشروع من عدة نواحٍ

### 7.1 المعمارية — جيدة كبداية

**نقاط القوة**
- فصل واضح: `routes` ← `services` ← `db`، والتعامل مع `wg` محصور في ملف واحد.
- `wg0` على المضيف والـ API يتحكم به فقط: الأفضل من ناحية الاستقرار (النفق لا يتوقف إذا توقف الـ API).
- صيغة رد موحدة `{success, data, error}` تسهّل بناء لوحة React والعملاء.

**نقاط الضعف**
- **جدول `servers` يوحي بدعم عدة سيرفرات، لكن الـ API يتحكم بـ `wg0` المحلي فقط.** لو سجلت سيرفراً ثانياً في دولة أخرى، `/users/connect` سيضيف الـ peer على السيرفر الحالي لا على السيرفر المختار. لدعم عدة سيرفرات تحتاج "وكيل" (agent) صغير على كل سيرفر (القسم 9).
- توزيع الـ IP مبني على `user.id` (`10.10.0.1 + id`): المستخدم رقم 254 لن يجد IP حتى لو حذفت كل من قبله، والـ IPs عامة وليست لكل سيرفر. الأفضل اختيار أول IP شاغر داخل شبكة السيرفر.

### 7.2 الأمان — فوق المتوسط لمشروع في مرحلته

**نقاط القوة**
- كلمات المرور: PBKDF2-SHA256 بـ 600,000 دورة.
- التوكن يُخزن كـ hash فقط، مع إمكانية إبطاله عند الخروج.
- مقارنة المفاتيح بـ `secrets.compare_digest` (ضد timing attacks).
- `wg` يُستدعى بقائمة وسائط بدون `shell=True` ومع timeout ← لا يوجد command injection.
- المفتاح الخاص للمستخدم لا يُخزن ولا يُسجّل.
- الحاوية بلا root وبلا `--privileged`، وقاعدة البيانات والـ API على `127.0.0.1` فقط.
- مفاتيح منفصلة للإدارة والتزويد (least privilege).

**نقاط تحتاج تحسين**
| الأولوية | النقطة | التوصية |
|---|---|---|
| عالية | لا يوجد HTTPS | Caddy أمام الـ API مع دومين وشهادة Let's Encrypt تلقائية، قبل أي عميل خارجي. |
| عالية | لا يوجد تحديد لمحاولات الدخول | `slowapi` أو rate limit في Caddy على `/auth/login`. |
| عالية | المفتاح الخاص للعميل يُولَّد على السيرفر ويُرسل عبر الشبكة | في تطبيقات Windows/Android: **العميل يولّد مفاتيحه ويرسل العام فقط**. هذا المعيار في تطبيقات VPN التجارية. |
| متوسطة | `X-Admin-Key` ثابت ومشترك | لوحة الإدارة تحتاج حساب مدير بكلمة مرور + JWT + دور (role)، وليس مفتاحاً ثابتاً داخل كود React (أي شيء في المتصفح مكشوف). |
| متوسطة | `python-jose` و `passlib` مكتبات شبه متوقفة عن التطوير | الانتقال إلى `PyJWT` و `pwdlib`/`argon2-cffi` عند أول فرصة. |
| منخفضة | توكن واحد لكل مستخدم: الدخول من جهاز ثانٍ يُخرج الأول | مقبول الآن؛ مع تعدد الأجهزة يُفضل جدول `sessions`. |
| منخفضة | لا يوجد IPv6 في النفق | العميل قد يسرّب حركة IPv6 خارج النفق. أضف `::/0` إلى `AllowedIPs` بعد إضافة IPv6 للسيرفر، أو احجب IPv6 في العميل. |

### 7.3 قاعدة البيانات — سليمة

- PostgreSQL 16 مع volume دائم و healthcheck، والترحيلات بـ Alembic تُنفّذ تلقائياً.
- فرق بسيط بين النموذج والترحيل: النموذج يطلب index فريد على `username`، والترحيل ينشئ قيد unique + index عادي. لا يؤثر على العمل؛ يُضبط في ترحيل قادم.
- لا يوجد `created_at` للمستخدمين، ولا جدول سجلات (audit log) لعمليات الإدارة — ستحتاجها لوحة الإدارة.

### 7.4 WireGuard و Docker — صحيحة بعد الإصلاح

- `network_mode: host` + `NET_ADMIN` + `setcap` على `wg` هو الخيار الصحيح لهذا التصميم.
- **كان ينقص:** قواعد FORWARD الصحيحة (تم)، إعادة الـ peers بعد إعادة التشغيل (تم)، فحص `wg0` في `/health` (تم).
- **ملاحظة تصميم:** الـ peer يُضاف عند `connect` ويُحذف عند `disconnect`. إذا أغلق المستخدم تطبيق WireGuard دون `disconnect` يبقى الـ peer مضافاً (لا ضرر أمني لأنه يحتاج المفتاح الخاص). مستقبلاً: مهمة دورية تزيل الـ peers التي لم تقم بـ handshake منذ مدة.

### 7.5 الكود والـ API

- أسماء غير متسقة: `CreateUser` و `Getstatus` (PascalCase) بجانب `connect_user`، والمسار `/users/gitconfig` (يقصد `getconfig`). يُفضل توحيدها **قبل** بناء العملاء، لأن تغيير المسارات بعد نشر التطبيقات مكلف.
- `/users/getstatus` بطريقة `POST` بينما هو قراءة فقط؛ الأنسب `GET`.
- ملفات معلّقة بالكامل: `routes_admin.py` و `init_service.py` — إما تُكمل (القسم 8) أو تُحذف.
- `UserCreate` و `UserResponse` في `user_schema.py` تشير إلى حقل `role` غير موجود في قاعدة البيانات.
- `/users/getstatus` يكتب في قاعدة البيانات في كل استدعاء؛ مع عميل يسأل كل ثانيتين ومئات المستخدمين سيصبح ضغطاً غير ضروري.

### 7.6 الاختبارات

- 16 اختباراً تغطي المصادقة، الإبطال، التزويد، السعة، الأخطاء، والإصلاحات الجديدة.
- تعمل على SQLite؛ الأفضل إضافة تشغيل على PostgreSQL حقيقي (GitHub Actions + service postgres) لأن بعض الأخطاء (مثل FK عند الحذف) لا تظهر في SQLite.

---

## 8. هل المشروع مكتمل؟ وما المطلوب قبل لوحة الإدارة والعملاء

**الحكم:** النواة مكتملة وتعمل لسيرفر واحد ولعدد محدود من المستخدمين تديرهم أنت عبر `curl`. لكن الانتقال إلى لوحة React وتطبيقات العملاء يحتاج إكمال الباكند أولاً، وإلا ستبني الواجهات على مسارات ستتغير.

### 8.1 مطلوب للوحة الإدارة (React)

| الميزة | المسارات المقترحة |
|---|---|
| حساب مدير ودور `role` (admin/user) + إنشاء أول مدير من متغيرات البيئة | `POST /admin/auth/login` |
| إدارة المستخدمين | `GET /admin/users` (بحث + ترقيم صفحات)، `POST /admin/users`، `PATCH /admin/users/{id}` (تعطيل/تفعيل، تغيير كلمة المرور، نقل لسيرفر)، `DELETE /admin/users/{id}` |
| التحكم بالاتصالات | `GET /admin/peers` (حالة حية من `wg show dump`)، `POST /admin/users/{id}/disconnect` |
| إحصائيات | `GET /admin/stats` (المتصلون الآن، الاستهلاك، حالة السيرفرات) |
| سجل العمليات | جدول `audit_log` + `GET /admin/audit` |
| HTTPS + CORS | Caddy على `admin.<domain>` و `api.<domain>`، و `CORS_ALLOWED_ORIGINS` = دومين اللوحة فقط |

### 8.2 مطلوب لتطبيقات Windows و Android

| الميزة | السبب |
|---|---|
| **تسجيل جهاز بمفتاح يولّده العميل:** `POST /devices` يرسل `public_key` فقط، والسيرفر يرد بالـ IP وبيانات السيرفر | المفتاح الخاص لا يغادر الجهاز أبداً، ويحل مشكلة "فقدت ملف الإعداد". |
| `GET /servers/public` (قائمة السيرفرات المتاحة بدون مفتاح الإدارة) | العميل يعرض قائمة الدول/السيرفرات للمستخدم. حالياً `/servers` كله محمي بمفتاح الإدارة. |
| Refresh token | JWT 30 دقيقة؛ التطبيق يجب ألا يطلب كلمة المرور كل نصف ساعة. |
| `GET /users/me` | عرض بيانات الحساب والسيرفر المعيّن. |
| HTTPS إجباري | التطبيقات يجب أن ترفض HTTP. |
| Rate limiting | حماية `/auth/login` من التخمين. |

### 8.3 ترتيب التنفيذ المقترح للباكند

1. HTTPS عبر Caddy + rate limit.
2. `role` + حساب المدير + مسارات `/admin/*` (ترحيل Alembic جديد).
3. توزيع IP من أول عنوان شاغر.
4. `devices` بمفتاح من العميل + `GET /servers/public` + refresh token.
5. توحيد أسماء المسارات (`/users/config`, `GET /users/status`).
6. مهمة تنظيف الـ peers الخاملة.

---

## 9. خارطة الطريق المقترحة

### المرحلة 1 — الباكند (الآن)
- ✅ التشغيل على السيرفر (هذا الدليل) والتحقق بالهاتف + اختبار إعادة التشغيل.
- إكمال القسم 8.3.

### المرحلة 2 — لوحة الإدارة (React) ✅ نسخة أولى جاهزة

> **تم بناؤها:** راوتر `/admin/*` وواجهة React في `frontend/` وتشغيلها بـ HTTPS عبر Caddy. التفاصيل والتشغيل والاختبار في [admin-dashboard.md](admin-dashboard.md). ما يلي يبقى خطة التطوير اللاحق.

- **Vite + React + TypeScript**، مكتبة واجهات مثل **shadcn/ui** أو **Mantine**، و **TanStack Query** لجلب البيانات، و **Recharts** للإحصائيات.
- صفحات: تسجيل دخول المدير، لوحة رئيسية (متصلون الآن، الاستهلاك)، المستخدمون، السيرفرات، الاتصالات الحية، السجل.
- تُبنى كملفات ثابتة ويخدمها Caddy نفسه — لا تحتاج حاوية Node على السيرفر.
- **لا تضع أي مفتاح سري في كود React** — كل شيء عبر JWT للمدير.

### المرحلة 3 — العملاء
- **Android:** Kotlin + مكتبة WireGuard الرسمية `com.wireguard.android:tunnel` (GoBackend)، توليد المفاتيح على الجهاز، وتخزين المفتاح الخاص في Android Keystore / EncryptedSharedPreferences.
- **Windows:** خياران:
  - تطبيق (.NET/WPF أو Tauri) يستخدم **wireguard-nt / embeddable-dll-service** الرسمي لإنشاء النفق كخدمة Windows — الأفضل.
  - أو تشغيل `wireguard.exe /installtunnelservice` من التطبيق — أبسط لكن يتطلب تثبيت WireGuard مسبقاً.
- الاثنان يتحدثان مع نفس مسارات القسم 8.2.

### المرحلة 4 — التوسع لعدة سيرفرات
- الـ API المركزي يبقى على سيرفر واحد، وعلى كل سيرفر VPN **وكيل (agent)** صغير يستقبل أوامر `add/remove peer` موقّعة (mTLS أو توقيع HMAC)، أو يسحب قائمة الـ peers دورياً من الـ API.
- عندها يصبح جدول `servers` و `serverid` في `/users/connect` ذا معنى حقيقي.

---

### ملحق: مرجع سريع للملفات

| الملف | الوظيفة |
|---|---|
| [`deploy/wg0.conf.example`](../deploy/wg0.conf.example) | إعداد `wg0` الصحيح |
| [`deploy/diagnose.sh`](../deploy/diagnose.sh) | فحص السلسلة كاملة |
| [`docker-compose.yml`](../docker-compose.yml) | حاويتا api و db |
| [`.env.example`](../.env.example) | قالب الأسرار والإعدادات |
| [`docs/wireguard-server-setup.md`](wireguard-server-setup.md) | دليل WireGuard (إنجليزي، مُصحّح) |
| [`docs/deployment-docker.md`](deployment-docker.md) | أوامر curl للتجربة (إنجليزي) |
