# ── Stage 1: Builder ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app

# WeasyPrint 빌드 의존성
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libffi-dev \
        libcairo2 \
        libgdk-pixbuf2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install --prefix=/install --no-cache-dir -r requirements.txt


# ── Stage 2: Runtime ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

LABEL maintainer="brand-monitor"
LABEL description="Innisfree SNS Brand Sentiment Monitor"

# WeasyPrint 런타임 의존성 (pango, cairo, gdk-pixbuf)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libcairo2 \
        libgdk-pixbuf2.0-0 \
        fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# builder 단계에서 설치한 패키지만 복사
COPY --from=builder /install /usr/local

WORKDIR /app

# 소스 복사
COPY . .

# 로그·보고서 디렉토리 생성 (볼륨 마운트 포인트)
RUN mkdir -p logs reports_output

# 환경변수 기본값
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LOG_LEVEL=INFO \
    COLLECTION_DELAY_SECONDS=1.5 \
    TZ=UTC

# 비루트 사용자로 실행
RUN groupadd -r monitor && useradd -r -g monitor monitor \
    && chown -R monitor:monitor /app
USER monitor

ENTRYPOINT ["python", "main.py"]
# 기본값: 스케줄러 데몬 실행
# 단건 실행: docker run ... --run collect|analyze|report
