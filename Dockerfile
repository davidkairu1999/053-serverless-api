FROM public.ecr.aws/lambda/python:3.12@sha256:f7d432007df1f8c1091c66b21e8ce3983820b1b753ab725b625b292ddfbd1965
LABEL org.opencontainers.image.title="Project 053 Serverless API" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.source="https://github.com/davidkairu1999/053-serverless-api"
COPY app/handler.py ${LAMBDA_TASK_ROOT}/handler.py
ENV PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
CMD ["handler.lambda_handler"]
