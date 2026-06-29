# Architecture Documentation

## High-Level Overview

Bank Statement Analyzer is a **local-first** financial analysis application. Users upload bank statement PDFs, which are parsed into structured transactions, auto-categorized, and analyzed through both deterministic rules and AI-powered insights.

```mermaid
graph TB
    subgraph Frontend["Frontend (React + Vite)"]
        Upload[Upload Tab]
        Review[Review Tab]
        Dash[Dashboard Tab]
        AI[AI Assistant Tab]
    end

    subgraph Backend["Backend (FastAPI + SQLAlchemy)"]
        Routes[API Routes]
        Services[Services Layer]
        Models[ORM Models]
    end

    subgraph Storage["Storage"]
        DB[(SQLite DB)]
        PDFs[PDF Files<br/>./uploads/]
    end

    subgraph AIProviders["AI Providers"]
        OpenAI[OpenAI API]
        Gemini[Google Gemini]
        Ollama[Ollama Local]
    end

    Frontend -->|HTTP REST| Routes
    Routes --> Services
    Services --> Models
    Models --> DB
    Routes -->|Read/Write| PDFs
    Services -->|generate_json| AIProviders
```

The application runs entirely on the user's machine. No data leaves the system unless AI features are explicitly enabled with a cloud provider. Ollama provides a fully-offline AI option.

---

## Folder & Module Responsibilities

```
bank/
├── apps/
│   ├── backend/                    # Python FastAPI application
│   │   ├── src/bank_analyzer_backend/
│   │   │   ├── main.py            # App factory, router registration, CORS
│   │   │   ├── config.py          # Pydantic Settings (env vars)
│   │   │   ├── database.py        # SQLAlchemy engine + session factory
│   │   │   ├── models.py          # All ORM models (14 tables)
│   │   │   ├── errors.py          # Global error handlers
│   │   │   ├── schemas.py         # Shared Pydantic schemas
│   │   │   ├── logging.py         # Structured logging setup
│   │   │   │
│   │   │   ├── upload_routes.py   # POST /uploads (file validation, dedup, storage)
│   │   │   ├── upload_service.py  # PDF validation helpers
│   │   │   ├── extraction_routes.py # GET /uploads/{id}/inspection
│   │   │   ├── transaction_routes.py # Preview, commit, manual income/expense
│   │   │   ├── review_routes.py   # GET/PATCH /transactions, bulk actions
│   │   │   ├── analytics_routes.py # GET /analytics
│   │   │   ├── analytics.py       # Deterministic financial computations
│   │   │   ├── categorization_routes.py # Categories + rules CRUD
│   │   │   ├── categorization.py  # Rule-based categorization engine
│   │   │   ├── recommendation_routes.py # GET /recommendations
│   │   │   ├── recommendations.py # 13 deterministic recommendation rules
│   │   │   ├── reconciliation_routes.py # Balance reconciliation
│   │   │   ├── reconciliation.py  # Reconciliation logic
│   │   │   ├── ai_routes.py       # POST /ai/* endpoints
│   │   │   ├── export_routes.py   # CSV, XLSX, HTML exports
│   │   │   │
│   │   │   ├── document_analysis.py  # PDF inspection (pages, OCR, currency)
│   │   │   ├── transaction_parsing.py # Regex-based transaction extraction
│   │   │   ├── parser_adapters.py     # Parser adapter layer
│   │   │   ├── default_categories.py  # Seed data for categories + rules
│   │   │   │
│   │   │   └── services/ai/       # AI provider abstraction layer
│   │   │       ├── __init__.py    # Public API: AiService, get_ai_service
│   │   │       ├── provider.py    # Protocol + 3 implementations + factory
│   │   │       ├── service.py     # High-level AI workflows
│   │   │       ├── prompts.py     # System prompts for each AI task
│   │   │       └── aggregation.py # Financial context builder for prompts
│   │   │
│   │   └── migrations/            # Alembic database migrations
│   │
│   └── frontend/                   # React SPA (Vite + TypeScript)
│       └── src/
│           ├── App.tsx            # Root: tabs, upload, manual entry forms
│           ├── Dashboard.tsx      # Analytics visualization + charts
│           ├── TransactionReview.tsx # Transaction list, edit, bulk actions
│           ├── AiAssistant.tsx    # AI classification, insights, chat
│           ├── main.tsx           # Entry point
│           └── styles.css         # Application styles
│
├── data/                          # SQLite database file
├── uploads/                       # Stored PDF files
├── docs/                          # Documentation
├── tests/                         # Backend test suite (pytest)
├── scripts/                       # Utility scripts
└── .env.example                   # Environment variable template
```

---

## End-to-End Data Flow

```mermaid
flowchart LR
    PDF[PDF File] -->|Upload| Store[File Storage]
    Store -->|Inspect| Inspect[Document Analysis]
    Inspect -->|Parse| Parse[Transaction Extraction]
    Parse -->|Commit| DB[(Database)]
    DB -->|Categorize| Cat[Rule Engine]
    Cat -->|Classify| AI[AI Provider]
    DB -->|Analyze| Analytics[Analytics Engine]
    Analytics -->|Display| Dashboard[Dashboard UI]
    DB -->|Review| Review[Transaction Review UI]
```

**Data lifecycle:**
1. PDF uploaded → validated → stored on disk → metadata in DB
2. PDF inspected → pages analyzed for text, currency, bank identifier
3. Transactions extracted via regex parsing → previewed in UI
4. User confirms → transactions committed to DB → auto-categorized by rules
5. AI classification enriches uncategorized merchants (cached per merchant)
6. Analytics computed on demand from active transactions
7. Dashboard renders charts, recommendations, and AI insights

---

## PDF Upload Sequence

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as Backend API
    participant FS as File System
    participant DB as Database

    U->>FE: Select PDF file(s)
    FE->>API: POST /uploads (multipart/form-data)
    
    loop Each file
        API->>API: Validate MIME type (application/pdf)
        API->>FS: Stream to temp file (1MB chunks)
        API->>API: Calculate SHA256 digest
        API->>API: Check size ≤ 10MB
        API->>API: inspect_pdf() — empty? encrypted? has pages?
        API->>DB: Check duplicate (SHA256)
        alt New file
            API->>FS: Move to uploads/{uuid}.pdf
            API->>DB: Create UploadedFile + ProcessingJob
        else Duplicate
            API->>DB: Return existing UploadedFile reference
        end
    end
    
    API-->>FE: Upload results [{status, file_id, errors}]

    FE->>API: GET /uploads/{id}/inspection
    API->>FS: Read PDF pages (pypdf)
    API->>API: Detect currency, period, bank
    API-->>FE: DocumentInspection

    FE->>API: GET /uploads/{id}/transactions/preview
    API->>API: Parse text → regex extraction
    API-->>FE: TransactionPreview [{date, desc, debit, credit, confidence}]

    FE->>API: GET /uploads/{id}/reconciliation
    API->>API: Compare parsed totals vs statement amounts
    API-->>FE: Reconciliation {verified, issues[]}

    FE->>API: POST /uploads/{id}/transactions/commit
    API->>DB: Create Account (if needed)
    API->>DB: Create Statement (period from dates)
    API->>DB: Bulk insert Transactions
    API->>API: Auto-categorize (rule engine)
    API->>DB: Update category assignments
    API-->>FE: CommitResponse {committed_count}
```

---

## Manual Expense Sequence

```mermaid
sequenceDiagram
    participant U as User
    participant FE as Frontend
    participant API as Backend API
    participant DB as Database
    participant Cat as Categorization Engine

    U->>FE: Fill expense form (date, amount, description)
    FE->>API: POST /expenses {date, amount, description, category_id?}
    
    API->>DB: Get or create default User
    API->>DB: Get or create "Manual Entry" Account
    API->>DB: Get or create Statement (status="manual")
    
    alt Category provided
        API->>DB: Validate category exists
        API->>DB: Insert Transaction (debit=amount, amount=-amount, category_id)
    else No category
        API->>DB: Insert Transaction (debit=amount, amount=-amount, category_id=null)
        API->>Cat: categorize_transactions([txn])
        Cat->>DB: Load rules (priority order)
        Cat->>Cat: Match description against rules
        alt Rule matches
            Cat-->>API: CategorizationResult {category_id, source="rule"}
            API->>DB: Update txn category
        else No match
            Cat-->>API: CategorizationResult {source="uncategorized"}
        end
    end
    
    API->>DB: Commit
    API-->>FE: ExpenseResponse {id, amount, category_name}
    FE->>U: Show confirmation with assigned category
```

The manual income flow (`POST /income`) follows the same pattern but stores the amount as a positive `credit_amount` and auto-assigns the "Salary" category.

---

## AI Analysis Sequence

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as AI Routes
    participant Svc as AiService
    participant Agg as Aggregation
    participant Cache as AiMerchantClassification
    participant Provider as AI Provider

    FE->>API: POST /ai/classify-transactions {filters}
    API->>Svc: classify_transactions(session, filters)
    Svc->>Agg: load_ai_transactions(session, filters)
    Agg-->>Svc: Transaction list
    
    Svc->>Svc: Extract unique merchants (normalized)
    Svc->>Cache: Check cached classifications
    Cache-->>Svc: Cached results (skip these)
    
    loop Each batch of uncached merchants (batch_size=20)
        Svc->>Provider: generate_json(CLASSIFY_MERCHANTS, {merchants}, schema)
        Provider-->>Svc: {classifications: [{merchant, category, confidence}]}
        Svc->>Cache: Store new classifications
    end
    
    Svc-->>API: ClassificationRun {total, cached, ai_requests, results[]}
    API-->>FE: Classification summary
```

---

## AI Provider Selection Flow

```mermaid
flowchart TD
    Start[Application Startup] --> ReadEnv[Read BANK_ANALYZER_AI_PROVIDER]
    ReadEnv --> Switch{Provider value?}
    
    Switch -->|"openai"| OpenAI[OpenAiProvider]
    Switch -->|"gemini"| Gemini[GeminiProvider]
    Switch -->|"ollama"| Ollama[OllamaProvider]
    Switch -->|other| Error[AiProviderError:<br/>'Unsupported provider']
    
    OpenAI --> CheckKey1{OPENAI_API_KEY set?}
    CheckKey1 -->|Yes| Ready1[Provider Ready]
    CheckKey1 -->|No| Fail1[Error on first call:<br/>'API key not configured']
    
    Gemini --> CheckKey2{GEMINI_API_KEY set?}
    CheckKey2 -->|Yes| Ready2[Provider Ready]
    CheckKey2 -->|No| Fail2[Error on first call:<br/>'API key not configured']
    
    Ollama --> Ready3[Provider Ready<br/>No key needed]
    
    Ready1 & Ready2 & Ready3 --> Protocol[AiProvider Protocol]
    
    Protocol --> Method["generate_json(<br/>  system_prompt,<br/>  user_payload,<br/>  schema<br/>)"]
    
    Method --> Response[Parsed JSON dict]

    style Error fill:#f96,stroke:#c00
    style Fail1 fill:#f96,stroke:#c00
    style Fail2 fill:#f96,stroke:#c00
```

All providers implement the same `AiProvider` protocol. The `AiService` and all business logic never interact with provider-specific APIs. Switching provider requires only changing the `BANK_ANALYZER_AI_PROVIDER` environment variable (and providing the appropriate credentials).

**Provider-specific details:**

| Provider | API Endpoint | Auth | JSON Mode |
|----------|-------------|------|-----------|
| OpenAI | `{base_url}/responses` | Bearer token | `json_schema` (strict) |
| Gemini | `generativelanguage.googleapis.com/v1beta` | API key in URL | `responseMimeType` + `responseSchema` |
| Ollama | `{base_url}/api/chat` | None | `format: json` |

---

## Database Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ accounts : has
    users ||--o{ user_corrections : makes
    accounts ||--o{ statements : contains
    accounts ||--o{ transactions : holds
    statements ||--o{ transactions : groups
    statements ||--o{ uploaded_files : "parsed from"
    statements ||--o{ validation_results : has
    statements ||--o{ generated_reports : produces
    statements ||--o{ processing_jobs : tracks
    uploaded_files ||--o{ processing_jobs : triggers
    categories ||--o{ transactions : categorizes
    categories ||--o{ categorization_rules : defines
    merchant_mappings ||--o{ transactions : "maps to"
    transactions ||--o{ transaction_splits : "split into"
    transactions ||--o{ user_corrections : "edited via"

    users {
        string id PK
        string display_name
        datetime created_at
        datetime updated_at
    }

    accounts {
        string id PK
        string user_id FK
        string institution_name
        string account_name
        string masked_account_number
        string currency
    }

    statements {
        string id PK
        string account_id FK
        date period_start
        date period_end
        decimal opening_balance
        decimal closing_balance
        string currency
        string status
    }

    uploaded_files {
        string id PK
        string statement_id FK
        string original_filename
        string stored_filename
        string content_type
        string sha256
        int size_bytes
        string status
    }

    transactions {
        string id PK
        string statement_id FK
        string account_id FK
        string category_id FK
        string merchant_mapping_id FK
        date transaction_date
        date posting_date
        string description
        string original_description
        decimal debit_amount
        decimal credit_amount
        decimal amount
        decimal running_balance
        string currency
        string reference
        int source_page
        decimal extraction_confidence
        string categorization_source
        decimal categorization_confidence
        string status
        bool user_confirmed
    }

    categories {
        string id PK
        string name
        string kind
        string parent_id FK
    }

    categorization_rules {
        string id PK
        string category_id FK
        string name
        string rule_type
        string pattern
        int priority
        bool enabled
    }

    merchant_mappings {
        string id PK
        string normalized_name
        string display_name
    }

    ai_merchant_classifications {
        string id PK
        string normalized_merchant
        string merchant
        string category
        string subcategory
        decimal confidence
        string ai_provider
        string ai_model
        string ai_version
        string prompt_version
        string raw_response
    }

    transaction_splits {
        string id PK
        string transaction_id FK
        string category_id FK
        decimal amount
        string note
    }

    user_corrections {
        string id PK
        string user_id FK
        string transaction_id FK
        string field_name
        string original_value
        string corrected_value
    }

    validation_results {
        string id PK
        string statement_id FK
        string check_name
        string severity
        string status
        string message
        decimal difference_amount
    }

    generated_reports {
        string id PK
        string statement_id FK
        string report_type
        string filename
        string sha256
    }

    processing_jobs {
        string id PK
        string statement_id FK
        string uploaded_file_id FK
        string job_type
        string status
        string error_code
        string error_message
        datetime started_at
        datetime completed_at
    }
```

---

## Main API Endpoints

### Upload & Processing

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/uploads` | Upload PDF file(s), validate, deduplicate, store |
| `GET` | `/uploads/{id}/status` | Check processing job status |
| `GET` | `/uploads/{id}/inspection` | PDF page analysis (text, OCR, currency) |
| `GET` | `/uploads/{id}/transactions/preview` | Parse & preview transactions |
| `POST` | `/uploads/{id}/transactions/commit` | Persist transactions to database |
| `GET` | `/uploads/{id}/reconciliation` | Validate balances against parsed data |

### Transactions

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/transactions` | List with pagination, search, filter, sort |
| `PATCH` | `/transactions/{id}` | Edit fields (description, amount, category, status) |
| `POST` | `/transactions/{id}/split` | Split across multiple categories |
| `POST` | `/transactions/bulk/{action}` | Bulk exclude/include/confirm |

### Manual Entry

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/income` | Add manual income transaction |
| `POST` | `/expenses` | Add manual expense transaction |

### Analytics & Recommendations

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/analytics` | Financial summary with breakdowns |
| `GET` | `/recommendations` | Deterministic rule-based recommendations |

### Categories & Rules

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/categories` | List categories (filter by kind) |
| `POST` | `/categories` | Create category |
| `POST` | `/categories/seed` | Seed default categories and rules |
| `GET` | `/categorization-rules` | List categorization rules |
| `POST` | `/categorization-rules` | Create rule |

### AI Features

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/ai/classify-transactions` | Batch AI merchant classification |
| `POST` | `/ai/insights/monthly` | Monthly financial insights |
| `POST` | `/ai/chat` | Ask questions about finances |
| `POST` | `/ai/recommendations` | AI-enhanced recommendations |
| `POST` | `/ai/reports/monthly.html` | Generate HTML executive report |

### Exports

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/exports/transactions.csv` | Download transactions CSV |
| `GET` | `/exports/report.xlsx` | Download multi-sheet Excel report |
| `GET` | `/exports/report.html` | Download standalone HTML report |

### System

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/health` | Health check |

---

## Environment Variables

All backend variables use the `BANK_ANALYZER_` prefix (configured via Pydantic Settings).

### Core

| Variable | Default | Description |
|----------|---------|-------------|
| `BANK_ANALYZER_ENVIRONMENT` | `development` | Runtime environment |
| `BANK_ANALYZER_HOST` | `127.0.0.1` | Server bind address |
| `BANK_ANALYZER_PORT` | `8000` | Server port |
| `BANK_ANALYZER_LOG_LEVEL` | `INFO` | Logging level |
| `BANK_ANALYZER_RELOAD` | `false` | Hot reload (dev only) |
| `BANK_ANALYZER_DATABASE_URL` | `sqlite:///./data/bank_analyzer.db` | Database connection |
| `BANK_ANALYZER_UPLOAD_DIR` | `./uploads` | PDF storage directory |
| `BANK_ANALYZER_MAX_UPLOAD_BYTES` | `10485760` | Max upload size (10MB) |

### AI Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `BANK_ANALYZER_AI_ENABLED` | `true` | Enable/disable AI features |
| `BANK_ANALYZER_AI_PROVIDER` | `openai` | Active provider: `openai`, `gemini`, `ollama` |
| `BANK_ANALYZER_AI_PROMPT_VERSION` | `ai-mvp-v1` | Prompt version tag (for cache invalidation) |
| `BANK_ANALYZER_AI_MAX_OUTPUT_TOKENS` | `1200` | Max tokens in AI response |
| `BANK_ANALYZER_OPENAI_API_KEY` | — | OpenAI API key |
| `BANK_ANALYZER_OPENAI_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible endpoint |
| `BANK_ANALYZER_OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `BANK_ANALYZER_GEMINI_API_KEY` | — | Google Gemini API key |
| `BANK_ANALYZER_GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model name |
| `BANK_ANALYZER_OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `BANK_ANALYZER_OLLAMA_MODEL` | `qwen2.5:7b` | Ollama model name |

### Recommendation Thresholds

| Variable | Default | Description |
|----------|---------|-------------|
| `BANK_ANALYZER_RECOMMENDATION_HIGH_CATEGORY_PERCENT` | `50` | Single category concentration alert |
| `BANK_ANALYZER_RECOMMENDATION_SPENDING_INCREASE_PERCENT` | `25` | Month-over-month increase alert |
| `BANK_ANALYZER_RECOMMENDATION_HIGH_BANK_FEE_PERCENT` | `2` | Bank fees as % of income |
| `BANK_ANALYZER_RECOMMENDATION_HIGH_BANK_FEE_AMOUNT` | `50000` | Absolute bank fee threshold (COP) |
| `BANK_ANALYZER_RECOMMENDATION_CASH_WITHDRAWAL_COUNT` | `4` | Cash withdrawal frequency alert |
| `BANK_ANALYZER_RECOMMENDATION_DEBT_RATIO_PERCENT` | `30` | Debt-to-income ratio alert |
| `BANK_ANALYZER_RECOMMENDATION_UNCATEGORIZED_PERCENT` | `20` | Uncategorized transaction % alert |
| `BANK_ANALYZER_RECOMMENDATION_UNUSUAL_MERCHANT_PERCENT` | `40` | Single merchant concentration |
| `BANK_ANALYZER_RECOMMENDATION_LOW_QUALITY_PERCENT` | `20` | Low confidence extraction alert |

### Frontend

| Variable | Default | Description |
|----------|---------|-------------|
| `VITE_API_BASE_URL` | `http://localhost:8000` | Backend API URL |

---

## Local Run Instructions

### Prerequisites

- Python 3.12+
- Node.js 18+
- (Optional) Ollama for local AI

### Setup

```bash
# Clone and enter project
cd bank

# Backend setup
python3 -m venv .venv
source .venv/bin/activate
pip install -e apps/backend[dev]

# Frontend setup
cd apps/frontend
npm install
cd ../..

# Configuration
cp .env.example .env
# Edit .env with your API keys (or use ollama for local AI)

# Initialize database
python -m alembic -c apps/backend/alembic.ini upgrade head

# Seed default categories
curl -X POST http://localhost:8000/categories/seed
```

### Running

```bash
# Backend (from project root, venv activated)
python -m bank_analyzer_backend

# Frontend (separate terminal)
cd apps/frontend
npm run dev
```

The backend runs at `http://localhost:8000`, frontend at `http://localhost:5173`.

### Running Tests

```bash
source .venv/bin/activate
python -m pytest tests/ -q
```

---

## Known Limitations

1. **OCR not implemented** — Image-based or scanned PDFs cannot be parsed. Only PDFs with selectable text are supported.
2. **Single-user only** — No authentication or multi-tenant support. The app creates a default "Local user" automatically.
3. **SQLite only** — No PostgreSQL or other database support. Fine for single-user local use.
4. **Colombian bank focus** — Transaction parsing regex patterns are tuned for Colombian bank statements (Bancolombia, Davivienda, BBVA, Scotiabank). Other formats may not parse correctly.
5. **No background processing** — PDF processing is synchronous (blocking the request). Large PDFs may time out.
6. **AI classification caching** — Cached per `normalized_merchant`. If prompt version changes, old cache entries are not automatically invalidated.
7. **Currency hardcoded** — Manual entries default to COP. Multi-currency support is partial (stored per transaction but UI is COP-focused).
8. **No transaction deletion** — Transactions can be excluded (status change) but not permanently deleted.
9. **Ollama JSON reliability** — Local models may occasionally produce malformed JSON despite `format: json` setting. The provider strips markdown fences but may still fail on complex schemas.

---

## Future Improvements

- **OCR integration** (Tesseract/Google Vision) for scanned PDFs
- **Multi-user authentication** (OAuth2/session-based)
- **Background job queue** (Celery/ARQ) for async PDF processing
- **PostgreSQL support** for production deployments
- **Budget tracking** with monthly limits per category
- **Recurring transaction detection** and subscription management
- **Bank API integration** (Open Banking/Plaid) for automatic imports
- **Mobile-responsive UI** improvements
- **Multi-currency** with exchange rate conversion
- **Webhook notifications** for spending alerts
- **Data export** to accounting software formats (QIF, OFX)
- **AI fine-tuning** on user corrections to improve categorization over time
