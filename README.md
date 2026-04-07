# 🌿 이니스프리 브랜드 감성 모니터링 시스템

이니스프리(Innisfree) 브랜드에 대한 SNS 언급을 자동 수집하고, AI 감성 분석을 수행한 뒤 주간 보고서를 자동 생성·발송하는 파이프라인입니다.

---

## 개발 배경

브랜드 마케터는 매일 수백 건의 SNS 언급을 수동으로 모니터링해야 합니다. 이 작업은 반복적이고 시간 소모적이며, 사람이 직접 읽을 경우 감성 판단에 일관성이 없어집니다.

이 시스템은 다음 문제를 해결합니다.

- **수동 수집의 비효율** — 인스타그램, X(트위터), 네이버 블로그를 자동으로 순회
- **주관적 감성 판단** — Claude AI가 -1.0 ~ 1.0 스코어로 일관된 분석 제공
- **보고서 작성 부담** — 매주 월요일 아침 슬랙으로 주간 리포트를 자동 발송

---

## 기술 스택

| 영역 | 기술 |
|------|------|
| Language | Python 3.11+ |
| 데이터 수집 | Bright Data Datasets API, Firecrawl |
| 데이터베이스 | Supabase (PostgreSQL) |
| 감성 분석 | Claude API (`claude-sonnet-4-20250514`) |
| 스케줄링 | APScheduler |
| 보고서 | Jinja2 + WeasyPrint (PDF), Slack Webhook |
| 환경변수 | python-dotenv |
| 컨테이너 | Docker (multi-stage build) |

---

## 디렉토리 구조

```
innisfree-monitor/
├── .env.example                    # API 키 템플릿
├── requirements.txt
├── config.py                       # 환경변수 → dataclass 설정 싱글톤
├── main.py                         # APScheduler 데몬 + CLI 진입점
│
├── collectors/
│   ├── brightdata.py               # Bright Data 스냅샷 트리거·폴링·다운로드
│   ├── instagram.py                # 공식 계정 댓글 + 해시태그 포스트 수집
│   ├── twitter.py                  # 키워드별 트윗 수집
│   └── naver.py                    # Firecrawl로 네이버 블로그 스크래핑
│
├── db/
│   ├── models.py                   # Mention, SentimentResult 데이터 모델
│   ├── supabase_client.py          # DB CRUD + 중복 체크
│   └── migrations/
│       └── 001_init.sql            # 테이블 스키마 + RPC 함수
│
├── analysis/
│   └── sentiment.py                # Claude API 배치 감성 분석
│
└── reports/
    ├── generator.py                # HTML → PDF 렌더링 + Slack 발송
    └── templates/
        └── weekly_report.html      # Jinja2 보고서 템플릿
```

---

## DB 스키마

### `mentions` 테이블
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | BIGSERIAL | PK |
| platform | TEXT | `instagram` / `twitter` / `naver` |
| content | TEXT | 본문 |
| author | TEXT | 작성자 |
| url | TEXT | 원문 URL |
| likes | INTEGER | 좋아요 수 |
| comments | INTEGER | 댓글 수 |
| collected_at | TIMESTAMPTZ | 수집 시각 |
| raw_json | JSONB | 원시 API 응답 |

### `sentiment_results` 테이블
| 컬럼 | 타입 | 설명 |
|------|------|------|
| id | BIGSERIAL | PK |
| mention_id | BIGINT | mentions FK |
| score | NUMERIC(4,3) | -1.0 (매우 부정) ~ 1.0 (매우 긍정) |
| label | TEXT | `positive` / `negative` / `neutral` |
| keywords | TEXT[] | 핵심 키워드 목록 |
| summary | TEXT | 50자 이내 한국어 요약 |
| analyzed_at | TIMESTAMPTZ | 분석 시각 |

---

## 설정 및 실행 방법

### 1. 환경 변수 설정

```bash
cd innisfree-monitor
cp .env.example .env
```

`.env` 파일에 아래 값을 채웁니다.

```env
BRIGHTDATA_API_KEY=...
BRIGHTDATA_DATASET_TWITTER_POSTS=...   # Bright Data 대시보드에서 확인
FIRECRAWL_API_KEY=...
SUPABASE_URL=...
SUPABASE_SERVICE_KEY=...
ANTHROPIC_API_KEY=...
SLACK_WEBHOOK_URL=...
```

### 2. 패키지 설치

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Supabase DB 초기화

Supabase 대시보드 → SQL Editor에서 아래 파일 내용을 실행합니다.

```
db/migrations/001_init.sql
```

### 4. 단건 실행 (기능 테스트)

```bash
python main.py --run collect   # 수집만 즉시 실행
python main.py --run analyze   # 감성 분석만 즉시 실행
python main.py --run report    # 주간 보고서 생성 + Slack 발송
```

### 5. 스케줄러 데몬 실행

```bash
python main.py
```

백그라운드 실행 예시:

```bash
nohup python main.py > logs/daemon.log 2>&1 &
```

---

## 스케줄

| 시각 (UTC) | 작업 |
|-----------|------|
| 매일 02:00 | SNS 언급 수집 (Instagram, Twitter, Naver) |
| 매일 03:00 | 미분석 언급 감성 분석 (Claude API) |
| 매주 월 08:00 | 주간 보고서 생성 및 Slack 발송 |

---

## 수집 대상

| 플랫폼 | 대상 |
|--------|------|
| Instagram | `@innisfree_official` 댓글, `#이니스프리` `#innisfree` 해시태그 |
| X (Twitter) | `이니스프리`, `innisfree`, `#이니스프리` 키워드 |
| Naver Blog | `이니스프리`, `innisfree 리뷰` 검색 결과 (최근 1일) |

---

## 핵심 설계 포인트

### 장애 격리
각 플랫폼 수집기를 독립적인 `try/except`로 분리합니다. 네이버 블로그 수집이 실패해도 인스타그램·트위터 수집은 계속됩니다.

```python
# main.py — 플랫폼별 독립 실행
try:
    count = instagram_collector.collect_all()
except Exception as exc:
    logger.error(f"Instagram collector error: {exc}")
    # 다음 플랫폼으로 계속 진행
```

### 중복 방지
`url + DATE(collected_at)` 조합으로 같은 날 동일 URL의 중복 수집을 DB 레벨에서 차단합니다.

### Rate Limit 방지
요청 간 `COLLECTION_DELAY_SECONDS` (기본 1.5초) sleep을 적용합니다. `.env`에서 조절 가능합니다.

### Bright Data 스냅샷 방식
데이터 수집은 트리거 → 폴링 → 다운로드 3단계로 처리됩니다.

```
trigger snapshot → poll status (10초 간격, 최대 30회) → download JSON
```

### Claude 감성 분석
한국어 프롬프트로 뷰티 브랜드 맥락을 명시하여 정확도를 높입니다. `tenacity`로 API 오류 시 3회 재시도합니다.

```json
{
  "score": 0.75,
  "label": "positive",
  "keywords": ["수분", "자연성분", "촉촉함"],
  "summary": "수분크림 성분과 효능에 대한 긍정적 후기"
}
```

### 보고서 파이프라인
Jinja2로 HTML 렌더링 → WeasyPrint로 PDF 변환 → Slack Block Kit으로 요약 발송. WeasyPrint 미설치 시 HTML만 저장하고 Slack 발송은 계속 동작합니다.

---

## 로그

실행 로그는 `logs/monitor.log`에 기록됩니다 (1주 rotation, 4주 보관).

```bash
tail -f logs/monitor.log
```

---

## Docker 실행

### 이미지 빌드

```bash
docker build -t innisfree-monitor .
```

빌드는 **multi-stage**로 구성됩니다.

| 단계 | 역할 |
| --- | --- |
| `builder` | 의존성 컴파일 (gcc, libffi 등) |
| `runtime` | 실행 전용 슬림 이미지 (비루트 사용자) |

### 스케줄러 데몬 실행

```bash
docker run -d \
  --name innisfree-monitor \
  --env-file .env \
  -v $(pwd)/logs:/app/logs \
  -v $(pwd)/reports_output:/app/reports_output \
  innisfree-monitor
```

- `logs/`, `reports_output/` 는 볼륨 마운트로 호스트에 영구 저장됩니다.
- `.env` 파일은 이미지에 포함되지 않으며 런타임에만 주입됩니다.

### 단건 실행 (테스트)

```bash
# 수집만
docker run --rm --env-file .env innisfree-monitor --run collect

# 감성 분석만
docker run --rm --env-file .env innisfree-monitor --run analyze

# 보고서 생성 + Slack 발송
docker run --rm --env-file .env \
  -v $(pwd)/reports_output:/app/reports_output \
  innisfree-monitor --run report
```

### 로그 확인

```bash
docker logs -f innisfree-monitor
```

### 컨테이너 중지

```bash
docker stop innisfree-monitor && docker rm innisfree-monitor
```

---

## Bright Data Dataset IDs

| 데이터셋 | ID |
|----------|-----|
| Instagram Comments | `gd_ltppn085pokosxh13` |
| Instagram Posts | `gd_lk5ns7kz21pck8jpis` |
| Twitter Posts | Bright Data 대시보드에서 확인 후 `.env`에 설정 |
