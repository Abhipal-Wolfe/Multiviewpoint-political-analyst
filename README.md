# Political Prism 

Multi-viewpoint political news analysis with Django frontend, FastAPI backend, and Redis caching.

## Architecture

- **Frontend**: Django web interface (port 8000)
- **Backend**: FastAPI REST API (port 8001)
- **Cache**: Redis for performance optimization
- **Analysis**: RSS feeds + NLP + ML for viewpoint detection

## Features

- Multi-viewpoint analysis (Left/Center/Right)
- Redis caching for fast responses
- Semantic search with embeddings
- Bias detection
- Source diversity
- Interactive web interface

## Prerequisites

- Python 3.8+
- Conda (Anaconda or Miniconda)
- Redis (`brew install redis` on macOS, or see [Redis installation](https://redis.io/docs/getting-started/installation/))
- Gemini API key (for summarization)

## Project Structure

```
political_prism/
├── backend/
│   ├── api.py                          # FastAPI server
│   ├── integrated_news_pipeline.py     # Analysis engine
│   ├── pre_populate_cache.py           # Build cache
│   ├── run_tests.py                    # Test runner
│   ├── requirements.txt
│   ├── tests/
│   ├── ├── test_requirements.txt
│   ├── ├── test_api.py
│   ├── ├── test_unit.py
│   ├── ├── test_integration.py
│   ├── ├── pytest.ini
│   └── .env
├── frontend/
│   ├── manage.py
│   ├── config/                         # Django settings
│   ├── search/                         # Search app
│   └── requirements.txt
├── start_all.sh                        # Run all services
├── start_backend.sh                    # Run backend only
├── start_frontend.sh                   # Run frontend only
└── README.md
```

## Quick Start

### 1. Create Conda Environments

**Backend environment:**
```bash
cd backend
conda create -n political-prism-backend python=3.10
conda activate political-prism-backend
pip install -r requirements.txt
```

**Frontend environment:**
```bash
cd frontend
conda create -n political-prism-frontend python=3.10
conda activate political-prism-frontend
pip install -r requirements.txt
```

### 2. Configure Backend

```bash
cd backend
cat  .env
# Add your GROQ_API_KEY
```

### 3. Run Services

**Option A - Run Everything (Recommended):**
```bash
./start_all.sh
```

**Option B - Run Services Individually:**

Terminal 1 - Backend:
```bash
./start_backend.sh
```

Terminal 2 - Frontend:
```bash
./start_frontend.sh
```

**Services will be available at:**
- Web UI: http://localhost:8000
- API: http://localhost:8001
- API Docs: http://localhost:8001/docs

## API Usage

### Query News
```bash
# Basic query
curl "http://localhost:8001/api/query?q=immigration"

# Force refresh (bypass cache)
curl "http://localhost:8001/api/query?q=immigration&force_refresh=true"
```

### Cache Management
```bash
# Get cache statistics
curl "http://localhost:8001/api/cache/stats"

# Clear cache
curl -X DELETE "http://localhost:8001/api/cache/clear"
```

### Pre-populate Cache
```bash
cd backend
conda activate political-prism-backend
python pre_populate_cache.py
```

## 4. Testing

### Install Test dependencies
```bash
cd backend/tests
conda activate political-prism-backend
pip install -r test_requirements.txt
```

### Run Tests

```bash
cd backend
python run_tests.py
```

This will:
- Run all test suites
- Generate coverage reports
- Display test results with detailed output

## 5. Development Workflow

### Running Services

**Start everything:**
```bash
./start_all.sh
```

**Or run individually:**
```bash
# Backend only
./start_backend.sh

# Frontend only
./start_frontend.sh
```

## 6. Troubleshooting

### Redis Connection Issues
- Ensure Redis is running: `redis-cli ping` (should return `PONG`)
- Check Redis port: Default is 6379
- Check Redis logs: `redis-server --loglevel verbose`

### API Key Issues
- Verify `.env` file exists in `backend/` directory
- Check that `GROQ_API_KEY` is set correctly


### Script Permissions
If shell scripts aren't executable:
```bash
chmod +x start_all.sh start_backend.sh start_frontend.sh
```
