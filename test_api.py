#!/usr/bin/env python3
"""
Simple test script to verify the FastAPI endpoints are working
"""
import requests
import json

def test_api():
    base_url = "http://localhost:8000"
    
    print("Testing API endpoints...")
    
    # Test 1: Check if server is running
    try:
        response = requests.get(f"{base_url}/test")
        print(f"✅ Test endpoint: {response.status_code} - {response.json()}")
    except requests.exceptions.ConnectionError:
        print("❌ Cannot connect to server. Make sure it's running with: python run.py")
        return False
    
    # Test 2: Check API info
    try:
        response = requests.get(f"{base_url}/api")
        print(f"✅ API info: {response.status_code} - {response.json()}")
    except Exception as e:
        print(f"❌ API info failed: {e}")
    
    # Test 3: Check history endpoint
    try:
        response = requests.get(f"{base_url}/history")
        print(f"✅ History endpoint: {response.status_code} - {response.json()}")
    except Exception as e:
        print(f"❌ History endpoint failed: {e}")
    
    print("\n🎉 API tests completed!")
    return True

if __name__ == "__main__":
    test_api() 