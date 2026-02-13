#!/bin/bash
# Start Political Prism Backend API

echo "🚀 Starting Backend API..."
echo ""

# Check if Redis is running
if ! redis-cli ping > /dev/null 2>&1; then
    echo "⚠️  Redis is not running!"
    echo "   Start it with: redis-server"
    echo ""
    exit 1
fi

cd backend

# Check for .env file
if [ ! -f .env ]; then
    echo "⚠️  .env file not found!"
    echo "   Copy .env.example to .env and add your GEMINI_API_KEY"
    exit 1
fi

# Check for pipeline file
if [ ! -f integrated_news_pipeline.py ]; then
    echo "⚠️  integrated_news_pipeline.py not found!"
    echo "   Copy your pipeline file to the backend/ directory"
    exit 1
fi

# Activate conda environment and run
eval "$(conda shell.bash hook)"
conda activate prism-backend

echo "✓ Conda environment activated: prism-backend"
echo "✓ Starting FastAPI server on http://localhost:8001"
echo "✓ API docs available at http://localhost:8001/docs"
echo ""

python api.py
