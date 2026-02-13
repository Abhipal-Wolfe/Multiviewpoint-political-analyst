#!/bin/bash
# Start Political Prism Frontend

echo "🌐 Starting Frontend Server..."
echo ""

cd frontend

# Activate conda environment and run
eval "$(conda shell.bash hook)"
conda activate prism-frontend

echo "✓ Conda environment activated: prism-frontend"
echo "✓ Starting Django server on http://localhost:8000"
echo ""

python manage.py runserver
