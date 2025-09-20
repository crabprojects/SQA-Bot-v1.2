#!/usr/bin/env python3
"""
Backend API Testing Suite for Telegram Bot Admin Dashboard
Tests all authentication, user management, admin management, and webhook endpoints
"""

import requests
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional

class TelegramBotAPITester:
    def __init__(self, base_url: str = "https://telegram-mgmt.preview.emergentagent.com"):
        self.base_url = base_url
        self.session = requests.Session()
        self.auth_token = None
        self.test_results = []
        
    def log_test(self, test_name: str, success: bool, details: str = "", response_data: Any = None):
        """Log test results"""
        result = {
            "test": test_name,
            "success": success,
            "details": details,
            "timestamp": datetime.now().isoformat(),
            "response_data": response_data
        }
        self.test_results.append(result)
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name}: {details}")
        
    def test_login_valid_credentials(self):
        """Test login with valid credentials"""
        try:
            url = f"{self.base_url}/api/auth/login"
            payload = {
                "username": "superadmin",
                "password": "admin123"
            }
            
            response = self.session.post(url, json=payload, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if "access_token" in data and "user" in data:
                    self.auth_token = data["access_token"]
                    self.session.headers.update({"Authorization": f"Bearer {self.auth_token}"})
                    user_info = data["user"]
                    self.log_test(
                        "Login with valid credentials",
                        True,
                        f"Successfully logged in as {user_info.get('username')} with role {user_info.get('role')}",
                        data
                    )
                else:
                    self.log_test("Login with valid credentials", False, "Missing access_token or user in response", data)
            else:
                self.log_test("Login with valid credentials", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Login with valid credentials", False, f"Exception: {str(e)}")
    
    def test_login_invalid_credentials(self):
        """Test login with invalid credentials"""
        try:
            url = f"{self.base_url}/api/auth/login"
            payload = {
                "username": "wronguser",
                "password": "wrongpass"
            }
            
            response = self.session.post(url, json=payload, timeout=10)
            
            if response.status_code == 401:
                self.log_test("Login with invalid credentials", True, "Correctly rejected invalid credentials")
            else:
                self.log_test("Login with invalid credentials", False, f"Expected 401, got {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Login with invalid credentials", False, f"Exception: {str(e)}")
    
    def test_get_current_user(self):
        """Test GET /api/auth/me endpoint"""
        if not self.auth_token:
            self.log_test("Get current user info", False, "No auth token available")
            return
            
        try:
            url = f"{self.base_url}/api/auth/me"
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if "username" in data and "role" in data:
                    self.log_test(
                        "Get current user info",
                        True,
                        f"Retrieved user info for {data.get('username')} with role {data.get('role')}",
                        data
                    )
                else:
                    self.log_test("Get current user info", False, "Missing required fields in response", data)
            else:
                self.log_test("Get current user info", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Get current user info", False, f"Exception: {str(e)}")
    
    def test_get_users(self):
        """Test GET /api/users endpoint"""
        if not self.auth_token:
            self.log_test("Get users list", False, "No auth token available")
            return
            
        try:
            url = f"{self.base_url}/api/users"
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    self.log_test(
                        "Get users list",
                        True,
                        f"Retrieved {len(data)} users from database",
                        {"user_count": len(data)}
                    )
                else:
                    self.log_test("Get users list", False, "Response is not a list", data)
            else:
                self.log_test("Get users list", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Get users list", False, f"Exception: {str(e)}")
    
    def test_create_test_user(self):
        """Create a test user for testing user management operations"""
        try:
            # We'll simulate this by directly calling the webhook endpoint with a /start command
            webhook_data = {
                "message": {
                    "chat": {"id": 123456789},
                    "from": {
                        "id": 123456789,
                        "username": "testuser_api",
                        "first_name": "Test",
                        "last_name": "User"
                    },
                    "text": "/start"
                }
            }
            
            url = f"{self.base_url}/api/webhook"
            response = self.session.post(url, json=webhook_data, timeout=10)
            
            if response.status_code == 200:
                self.log_test("Create test user via webhook", True, "Test user created successfully")
                return True
            else:
                self.log_test("Create test user via webhook", False, f"HTTP {response.status_code}: {response.text}")
                return False
                
        except Exception as e:
            self.log_test("Create test user via webhook", False, f"Exception: {str(e)}")
            return False
    
    def test_update_user_status(self):
        """Test PUT /api/users/{user_id} endpoint"""
        if not self.auth_token:
            self.log_test("Update user status", False, "No auth token available")
            return
            
        try:
            # First get users to find a test user
            url = f"{self.base_url}/api/users"
            response = self.session.get(url, timeout=10)
            
            if response.status_code != 200:
                self.log_test("Update user status", False, "Could not retrieve users list")
                return
                
            users = response.json()
            if not users:
                self.log_test("Update user status", False, "No users available for testing")
                return
                
            # Use the first user for testing
            test_user = users[0]
            user_id = test_user["id"]
            
            # Test updating user status to approved
            update_url = f"{self.base_url}/api/users/{user_id}"
            update_payload = {"status": "approved"}
            
            update_response = self.session.put(update_url, json=update_payload, timeout=10)
            
            if update_response.status_code == 200:
                self.log_test(
                    "Update user status",
                    True,
                    f"Successfully updated user {user_id} status to approved"
                )
            else:
                self.log_test("Update user status", False, f"HTTP {update_response.status_code}: {update_response.text}")
                
        except Exception as e:
            self.log_test("Update user status", False, f"Exception: {str(e)}")
    
    def test_get_admins(self):
        """Test GET /api/admins endpoint (super admin only)"""
        if not self.auth_token:
            self.log_test("Get admins list", False, "No auth token available")
            return
            
        try:
            url = f"{self.base_url}/api/admins"
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, list):
                    self.log_test(
                        "Get admins list",
                        True,
                        f"Retrieved {len(data)} admins from database",
                        {"admin_count": len(data)}
                    )
                else:
                    self.log_test("Get admins list", False, "Response is not a list", data)
            elif response.status_code == 403:
                self.log_test("Get admins list", False, "Access denied - not super admin")
            else:
                self.log_test("Get admins list", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Get admins list", False, f"Exception: {str(e)}")
    
    def test_create_admin(self):
        """Test POST /api/admins endpoint (super admin only)"""
        if not self.auth_token:
            self.log_test("Create admin", False, "No auth token available")
            return
            
        try:
            url = f"{self.base_url}/api/admins"
            payload = {
                "username": f"testadmin_{int(time.time())}",
                "password": "testpass123",
                "role": "admin"
            }
            
            response = self.session.post(url, json=payload, timeout=10)
            
            if response.status_code == 200:
                self.log_test(
                    "Create admin",
                    True,
                    f"Successfully created admin {payload['username']}"
                )
                return payload["username"]
            elif response.status_code == 403:
                self.log_test("Create admin", False, "Access denied - not super admin")
            else:
                self.log_test("Create admin", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Create admin", False, f"Exception: {str(e)}")
        
        return None
    
    def test_get_stats(self):
        """Test GET /api/stats endpoint"""
        if not self.auth_token:
            self.log_test("Get dashboard stats", False, "No auth token available")
            return
            
        try:
            url = f"{self.base_url}/api/stats"
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                required_fields = ["total_users", "pending_users", "approved_users", "blocked_users", "total_payload_pb"]
                
                if all(field in data for field in required_fields):
                    self.log_test(
                        "Get dashboard stats",
                        True,
                        f"Retrieved stats: {data['total_users']} total users, {data['total_payload_pb']} PB payload",
                        data
                    )
                else:
                    missing_fields = [field for field in required_fields if field not in data]
                    self.log_test("Get dashboard stats", False, f"Missing fields: {missing_fields}", data)
            else:
                self.log_test("Get dashboard stats", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Get dashboard stats", False, f"Exception: {str(e)}")
    
    def test_webhook_endpoint(self):
        """Test POST /api/webhook endpoint with sample telegram update"""
        try:
            url = f"{self.base_url}/api/webhook"
            
            # Test with /start command
            webhook_data = {
                "message": {
                    "chat": {"id": 987654321},
                    "from": {
                        "id": 987654321,
                        "username": "webhook_test_user",
                        "first_name": "Webhook",
                        "last_name": "Test"
                    },
                    "text": "/start"
                }
            }
            
            response = self.session.post(url, json=webhook_data, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "ok":
                    self.log_test("Webhook /start command", True, "Webhook processed /start command successfully")
                else:
                    self.log_test("Webhook /start command", False, f"Unexpected response: {data}")
            else:
                self.log_test("Webhook /start command", False, f"HTTP {response.status_code}: {response.text}")
            
            # Test with protected command
            webhook_data["message"]["text"] = "/payload"
            response = self.session.post(url, json=webhook_data, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "ok":
                    self.log_test("Webhook protected command", True, "Webhook processed protected command successfully")
                else:
                    self.log_test("Webhook protected command", False, f"Unexpected response: {data}")
            else:
                self.log_test("Webhook protected command", False, f"HTTP {response.status_code}: {response.text}")
                
        except Exception as e:
            self.log_test("Webhook endpoint", False, f"Exception: {str(e)}")
    
    def test_unauthorized_access(self):
        """Test endpoints without authentication"""
        try:
            # Remove auth header temporarily
            original_headers = self.session.headers.copy()
            if "Authorization" in self.session.headers:
                del self.session.headers["Authorization"]
            
            # Test protected endpoint
            url = f"{self.base_url}/api/users"
            response = self.session.get(url, timeout=10)
            
            if response.status_code == 401:
                self.log_test("Unauthorized access protection", True, "Correctly rejected unauthorized request")
            else:
                self.log_test("Unauthorized access protection", False, f"Expected 401, got {response.status_code}")
            
            # Restore headers
            self.session.headers.update(original_headers)
            
        except Exception as e:
            self.log_test("Unauthorized access protection", False, f"Exception: {str(e)}")
    
    def test_cors_headers(self):
        """Test CORS configuration"""
        try:
            url = f"{self.base_url}/api/auth/login"
            response = self.session.options(url, timeout=10)
            
            cors_headers = [
                "Access-Control-Allow-Origin",
                "Access-Control-Allow-Methods",
                "Access-Control-Allow-Headers"
            ]
            
            present_headers = [header for header in cors_headers if header in response.headers]
            
            if len(present_headers) >= 2:  # At least origin and methods should be present
                self.log_test("CORS configuration", True, f"CORS headers present: {present_headers}")
            else:
                self.log_test("CORS configuration", False, f"Missing CORS headers. Present: {present_headers}")
                
        except Exception as e:
            self.log_test("CORS configuration", False, f"Exception: {str(e)}")
    
    def run_all_tests(self):
        """Run all backend API tests"""
        print("🚀 Starting Backend API Tests for Telegram Bot Admin Dashboard")
        print("=" * 70)
        
        # Authentication tests
        print("\n📋 AUTHENTICATION TESTS")
        print("-" * 30)
        self.test_login_valid_credentials()
        self.test_login_invalid_credentials()
        self.test_get_current_user()
        self.test_unauthorized_access()
        
        # User management tests
        print("\n👥 USER MANAGEMENT TESTS")
        print("-" * 30)
        self.test_get_users()
        self.test_create_test_user()
        self.test_update_user_status()
        
        # Admin management tests
        print("\n👨‍💼 ADMIN MANAGEMENT TESTS")
        print("-" * 30)
        self.test_get_admins()
        self.test_create_admin()
        
        # Dashboard and stats tests
        print("\n📊 DASHBOARD & STATS TESTS")
        print("-" * 30)
        self.test_get_stats()
        
        # Webhook tests
        print("\n🔗 WEBHOOK TESTS")
        print("-" * 30)
        self.test_webhook_endpoint()
        
        # Infrastructure tests
        print("\n🔧 INFRASTRUCTURE TESTS")
        print("-" * 30)
        self.test_cors_headers()
        
        # Summary
        self.print_summary()
    
    def print_summary(self):
        """Print test summary"""
        print("\n" + "=" * 70)
        print("📋 TEST SUMMARY")
        print("=" * 70)
        
        total_tests = len(self.test_results)
        passed_tests = sum(1 for result in self.test_results if result["success"])
        failed_tests = total_tests - passed_tests
        
        print(f"Total Tests: {total_tests}")
        print(f"✅ Passed: {passed_tests}")
        print(f"❌ Failed: {failed_tests}")
        print(f"Success Rate: {(passed_tests/total_tests)*100:.1f}%")
        
        if failed_tests > 0:
            print(f"\n❌ FAILED TESTS:")
            for result in self.test_results:
                if not result["success"]:
                    print(f"  • {result['test']}: {result['details']}")
        
        print("\n🔍 DETAILED RESULTS:")
        for result in self.test_results:
            status = "✅" if result["success"] else "❌"
            print(f"  {status} {result['test']}")
            if result["details"]:
                print(f"      {result['details']}")

if __name__ == "__main__":
    # Initialize tester with the production URL
    tester = TelegramBotAPITester("https://telegram-mgmt.preview.emergentagent.com")
    
    # Run all tests
    tester.run_all_tests()