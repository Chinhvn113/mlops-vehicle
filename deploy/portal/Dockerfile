# Portal (delivery pipeline view). Platform image: built by Ansible (roles/images) into Harbor `platform`.
# Same base as the API image (Debian 13: no CRITICAL findings).
FROM python:3.11.18-slim-trixie@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN pip install fastapi==0.165.2 starlette==1.10.0 pydantic==2.14.4 uvicorn==0.56.0 \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin portal
COPY portal/ portal/
USER 10001
EXPOSE 8090
ENV PORTAL_SOURCE=live
CMD ["uvicorn", "portal.app:app", "--host", "0.0.0.0", "--port", "8090", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
