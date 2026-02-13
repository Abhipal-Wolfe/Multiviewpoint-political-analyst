#!/usr/bin/env python3
"""
Test Runner for News Pipeline
Runs all tests with comprehensive reporting and metrics
"""

import subprocess
import sys
import time
import os
from datetime import datetime


class TestRunner:
    """Orchestrates test execution with detailed reporting"""
    
    def __init__(self):
        self.results = {
            "unit": None,
            "integration": None,
            "api": None,
            "performance": None,
            "e2e": None
        }
        self.start_time = None
        self.total_time = 0
    
    def print_header(self, title):
        """Print formatted section header"""
        print(f"\n{'='*80}")
        print(f"  {title}")
        print(f"{'='*80}\n")
    
    def run_test_suite(self, name, command, description):
        """Run a test suite and capture results"""
        self.print_header(f"{name.upper()} TESTS - {description}")
        
        start = time.time()
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True
            )
            elapsed = time.time() - start
            
            success = result.returncode == 0
            
            # Print output
            if result.stdout:
                print(result.stdout)
            if result.stderr and not success:
                print("STDERR:", result.stderr)
            
            self.results[name] = {
                "success": success,
                "time": elapsed,
                "returncode": result.returncode
            }
            
            status = "✅ PASSED" if success else "❌ FAILED"
            print(f"\n{status} - Completed in {elapsed:.2f}s")
            
            return success
            
        except Exception as e:
            elapsed = time.time() - start
            print(f"❌ ERROR: {str(e)}")
            
            self.results[name] = {
                "success": False,
                "time": elapsed,
                "error": str(e)
            }
            
            return False
    
    def print_summary(self):
        """Print comprehensive test summary"""
        self.print_header("TEST SUMMARY")
        
        print("Test Suite Results:")
        print(f"{'─'*80}\n")
        
        total_passed = 0
        total_failed = 0
        
        for suite_name, result in self.results.items():
            if result is None:
                continue
            
            status = "✅ PASS" if result["success"] else "❌ FAIL"
            time_str = f"{result['time']:.2f}s"
            
            print(f"  {suite_name.upper():15} {status:10} {time_str:>10}")
            
            if result["success"]:
                total_passed += 1
            else:
                total_failed += 1
        
        print(f"\n{'─'*80}")
        print(f"  Total: {total_passed} passed, {total_failed} failed")
        print(f"  Time: {self.total_time:.2f}s")
        print(f"{'─'*80}\n")
        
        if total_failed == 0:
            print("🎉 ALL TESTS PASSED! 🎉\n")
            return True
        else:
            print(f"⚠️  {total_failed} TEST SUITE(S) FAILED\n")
            return False
    
    def run_all(self):
        """Run all test suites"""
        self.start_time = time.time()
        
        print(f"\n{'='*80}")
        print(f"  NEWS PIPELINE TEST SUITE")
        print(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*80}")
        
        # Check prerequisites
        print("\n🔍 Checking prerequisites...")
        
        has_groq_key = bool(os.environ.get("GROQ_API_KEY"))
        has_redis = self.check_redis()
        
        print(f"  GROQ_API_KEY: {'✅ Set' if has_groq_key else '⚠️  Not set'}")
        print(f"  Redis: {'✅ Available' if has_redis else '⚠️  Not available'}")
        
        if not has_groq_key:
            print("\n⚠️  WARNING: GROQ_API_KEY not set. Some tests will be skipped.")
            print("   Set it with: export GROQ_API_KEY=your_key")
        
        if not has_redis:
            print("\n⚠️  WARNING: Redis not available. Cache tests will be skipped.")
            print("   Start Redis with: redis-server")
        
        # Set environment flags for tests
        if has_redis:
            os.environ["REDIS_AVAILABLE"] = "1"
        
        # Run test suites
        all_passed = True
        
        # 1. Unit tests (fast, always run)
        all_passed &= self.run_test_suite(
            "unit",
            "pytest tests/test_unit.py -v -s --tb=short",
            "Core functionality tests"
        )
        
        # 2. Integration tests (moderate, skip if no API key)
        if has_groq_key:
            all_passed &= self.run_test_suite(
                "integration",
                "pytest tests/test_integration.py -v -s --tb=short -m 'not slow'",
                "Component interaction tests (fast subset)"
            )
        else:
            print("\n⚠️  Skipping integration tests (no GROQ_API_KEY)")
            self.results["integration"] = {"success": None, "time": 0, "skipped": True}
        
        # 3. API tests
        all_passed &= self.run_test_suite(
            "api",
            "pytest tests/test_api.py -v -s --tb=short -m 'not slow and not e2e'",
            "API endpoint tests (fast subset)"
        )
        
        # 4. Performance tests (optional, skip if no API key)
        if has_groq_key:
            print("\n❓ Run performance tests? (slow, ~5-10 minutes) [y/N]: ", end="")
            response = input().strip().lower()
            
            if response == 'y':
                all_passed &= self.run_test_suite(
                    "performance",
                    "pytest tests/test_integration.py::TestPipelinePerformance -v -s --tb=short",
                    "Performance benchmarks"
                )
            else:
                print("⏭️  Skipping performance tests")
                self.results["performance"] = {"success": None, "time": 0, "skipped": True}
        else:
            self.results["performance"] = {"success": None, "time": 0, "skipped": True}
        
        # 5. E2E tests (optional, skip if no API key)
        if has_groq_key:
            print("\n❓ Run E2E tests? (slow, ~3-5 minutes) [y/N]: ", end="")
            response = input().strip().lower()
            
            if response == 'y':
                all_passed &= self.run_test_suite(
                    "e2e",
                    "pytest tests/test_api.py::TestEndToEnd -v -s --tb=short",
                    "End-to-end user journey"
                )
            else:
                print("⏭️  Skipping E2E tests")
                self.results["e2e"] = {"success": None, "time": 0, "skipped": True}
        else:
            self.results["e2e"] = {"success": None, "time": 0, "skipped": True}
        
        self.total_time = time.time() - self.start_time
        
        # Print summary
        success = self.print_summary()
        
        return 0 if success else 1
    
    def check_redis(self):
        """Check if Redis is available"""
        try:
            import redis
            r = redis.Redis(host='localhost', port=6379, socket_connect_timeout=2)
            r.ping()
            return True
        except:
            return False


def main():
    """Main entry point"""
    runner = TestRunner()
    exit_code = runner.run_all()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()