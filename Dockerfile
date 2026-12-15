FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=ca,target=/run/secrets/ca \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install --no-cache-dir --require-hashes -r requirements.txt && mkdir data && chown 10001:10001 data
COPY security.py .
COPY empire/*.py empire/
COPY empire/static/*.html empire/static/*.css empire/static/*.js empire/static/
COPY fixtures/demo.json fixtures/demo.json
RUN chmod -R a+rX /app/empire /app/fixtures /app/security.py
USER 10001:10001
HEALTHCHECK --interval=30s --timeout=4s CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/health',timeout=2).close()"]
CMD ["python","-m","uvicorn","empire.web:create_app","--factory","--host","0.0.0.0","--port","3000","--no-proxy-headers","--no-access-log"]
