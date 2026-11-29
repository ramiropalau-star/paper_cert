#!/usr/bin/env bash
# Compose smoke test: upload fixtures, run the pipeline via n8n, approve,
# and produce a downloadable Excel report.
#
# Prerequisites: `docker compose up -d` completed, Ollama model pulled,
# n8n workflows imported and activated (docs/n8n.md), .env filled in.
set -euo pipefail

# shellcheck disable=SC1091
set -a; . ./.env; set +a
APP_URL="${APP_URL:-http://localhost:${APP_PORT:-8080}}"
FIXTURES_DIR="$(cd "$(dirname "$0")/../tests/fixtures/files" && pwd)"
JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT

echo "== health =="
for i in $(seq 1 60); do
  curl -fsS "$APP_URL/healthz" >/dev/null && break
  sleep 2
done
curl -fsS "$APP_URL/healthz"

echo "== login =="
curl -fsS -c "$JAR" "$APP_URL/accounts/login/" -o /dev/null
CSRF=$(grep csrftoken "$JAR" | awk '{print $7}')
curl -fsS -b "$JAR" -c "$JAR" -X POST "$APP_URL/accounts/login/" \
  --data-urlencode "csrfmiddlewaretoken=$CSRF" \
  --data-urlencode "username=${DJANGO_SUPERUSER_USERNAME}" \
  --data-urlencode "password=${DJANGO_SUPERUSER_PASSWORD}" \
  -o /dev/null
# Django rotates the CSRF token on login; re-read the fresh cookie value.
CSRF=$(grep csrftoken "$JAR" | awk '{print $7}')

echo "== recording initial state =="
START_ID=$(docker compose exec -T app python manage.py shell -c \
  "from documents.models import Document; print(Document.objects.order_by('-id').values_list('id', flat=True).first() or 0)" | tail -1 | tr -dc '0-9')
START_ID="${START_ID:-0}"

echo "== upload fixtures =="
for f in text-certificate.pdf scanned-certificate.pdf certificate.png; do
  curl -fsS -b "$JAR" -X POST "$APP_URL/documents/upload/" \
    -F "csrfmiddlewaretoken=$CSRF" \
    -F "document=@$FIXTURES_DIR/$f" -o /dev/null
  echo "uploaded $f"
done

echo "== waiting for pipeline (n8n) =="
for i in $(seq 1 120); do
  READY=$(docker compose exec -T app python manage.py shell -c \
    "from documents.models import Document; print(Document.objects.filter(id__gt=$START_ID, original_filename__in=['text-certificate.pdf', 'scanned-certificate.pdf', 'certificate.png'], processing_state='pending_review').count())" | tail -1 | tr -dc '0-9')
  READY="${READY:-0}"
  [ "$READY" -ge 3 ] && break
  sleep 5
done
echo "pending_review smoke documents: $READY"

echo "== approve uploaded smoke documents (with skip_learning=True) =="
docker compose exec -T app python manage.py shell <<PY
from documents.models import Document
from documents.services.review import approve_certificate
docs = Document.objects.filter(
    id__gt=$START_ID,
    original_filename__in=["text-certificate.pdf", "scanned-certificate.pdf", "certificate.png"],
    processing_state="pending_review",
)
for doc in docs:
    cert = getattr(doc, "certificate", None)
    if cert is not None:
        approve_certificate(cert, actor=None, skip_learning=True)
        print("approved smoke doc", doc.pk)
PY

echo "== generate report =="
REPORT_JOB_ID=$(docker compose exec -T app python manage.py shell <<'PY' | tail -1 | tr -dc '0-9'
from django.contrib.auth import get_user_model
from reports.services import create_report_job, run_report_job
user = get_user_model().objects.filter(is_superuser=True).first()
job = create_report_job({}, user)
run_report_job(job.pk)
print(job.pk)
PY
)
echo "report_job ID: $REPORT_JOB_ID"

echo "== download report =="
docker compose exec -T app python manage.py shell -c \
  "from reports.models import ReportJob; j=ReportJob.objects.get(id=$REPORT_JOB_ID); print(j.artifact_path)" \
  | tail -1 | xargs -I{} docker compose exec -T app cat {} > report-smoke.xlsx
ls -la report-smoke.xlsx

echo "== cleanup smoke documents and report =="
docker compose exec -T app python manage.py shell <<PY
from documents.models import Document
from reports.models import ReportJob
docs = Document.objects.filter(
    id__gt=$START_ID,
    original_filename__in=["text-certificate.pdf", "scanned-certificate.pdf", "certificate.png"]
)
count = docs.count()
docs.delete()
print(f"cleaned up {count} smoke documents")
if "$REPORT_JOB_ID":
    ReportJob.objects.filter(id=int("$REPORT_JOB_ID")).delete()
    print("cleaned up report job $REPORT_JOB_ID")
PY
echo "SMOKE OK"
