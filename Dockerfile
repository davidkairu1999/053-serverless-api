FROM public.ecr.aws/lambda/python:3.12@sha256:f7d432007df1f8c1091c66b21e8ce3983820b1b753ab725b625b292ddfbd1965
LABEL org.opencontainers.image.title="Project 053 Serverless API" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.source="https://github.com/davidkairu1999/053-serverless-api"
RUN dnf --releasever=2023.12.20261112 install -y \
    rpm-4.16.1.3-29.amzn2023.0.10 \
    rpm-libs-4.16.1.3-29.amzn2023.0.10 \
    sqlite-libs-3.40.0-1.amzn2023.0.9 \
    && dnf clean all \
    && /var/lang/bin/python3.12 -m pip uninstall -y pip
COPY app/handler.py ${LAMBDA_TASK_ROOT}/handler.py
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=12 CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1',8080),2).close()"]
CMD ["handler.lambda_handler"]
