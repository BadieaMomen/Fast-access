# =============================================================================
# Dockerfile — VPN Platform Control-Plane API
# =============================================================================
# الهدف العام (Purpose):
#   بناء صورة حاوية خفيفة وآمنة لخدمة FastAPI التي تدير واجهة WireGuard
#   ومصادقة المستخدمين وإدارة السيرفرات على الخادم (Server).
#
# مهمته بالنسبة للسيرفر (Server Role):
#   1. تثبيت Python 3.12 وحزم التطبيق مع أداة `wireguard-tools` (`wg` CLI).
#   2. منح صلاحيات الشبكة (CAP_NET_ADMIN, CAP_NET_RAW) لملف `wg` فقط
#      بدلاً من تشغيل الحاوية بصلاحيات root الكاملة (Least Privilege).
#   3. تشغيل ترحيلات قاعدة البيانات (`alembic upgrade head`) تلقائياً عند الإقلاع
#      ثم تشغيل خادم Uvicorn على المنفذ 8000.
# =============================================================================

FROM python:3.12-slim AS base

RUN apt-get update \
    && apt-get install -y --no-install-recommends wireguard-tools libcap2-bin \
    && rm -rf /var/lib/apt/lists/*

# Grant the `wg` binary file capabilities so the non-root `app` user can
# execute `wg set` / `wg show` without running the API process as root.
RUN setcap cap_net_admin,cap_net_raw+ep "$(command -v wg)"

RUN addgroup --system app && adduser --system --ingroup app app

WORKDIR /srv/app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Production image: runtime dependencies only. Tests run on the dev machine
# (see README) and are not shipped to the server.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .

RUN chown -R app:app /srv/app
USER app

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
