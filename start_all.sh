#!/bin/bash
# Start all Political Prism services

echo "🚀 Starting Political Prism Services"
echo "====================================="
echo ""

# Check Redis
if ! pgrep -x "redis-server" > /dev/null; then
    echo "Starting Redis..."
    redis-server --daemonize yes
    sleep 2
fi

# Start backend in background
echo "Starting Backend API..."
./start_backend.sh &
BACKEND_PID=$!

# Wait for backend to be ready
echo "Waiting for backend to start..."
for i in {1..30}; do
    if curl -s http://localhost:8001/ > /dev/null 2>&1; then
        echo "✓ Backend ready!"
        break
    fi
    sleep 1
done

# Start frontend
echo ""
echo "Starting Frontend..."
./start_frontend.sh &
FRONTEND_PID=$!

echo ""
echo "======================================"
echo "✅ Political Prism is running!"
echo "======================================"
echo ""
echo "🌐 Frontend: http://localhost:8000"
echo "🔧 Backend API: http://localhost:8001"
echo "📚 API Docs: http://localhost:8001/docs"
echo ""
echo "Press Ctrl+C to stop all services"
echo ""

# Wait for Ctrl+C
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null" EXIT
wait
