FROM python:3.13-alpine
# Release 1.1.0 of the model ships bad weights; 1.1.0 of the gateway truncates its input.
ARG WEIGHTS=1.0.0
ARG MAX_CHARS=500
ENV MAX_CHARS=$MAX_CHARS PYTHONUNBUFFERED=1
COPY weights-$WEIGHTS.json /models/sentiment.json
COPY app.py /app.py
USER 65534
ENTRYPOINT ["python", "/app.py"]
