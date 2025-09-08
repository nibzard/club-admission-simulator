#!/usr/bin/env python3
"""
Rate Limit Recovery Time Test
Tests how long we need to wait for rate limits to reset.
"""

import requests
import time
from datetime import datetime

API_BASE = "https://berghain.challenges.listenlabs.ai"
PLAYER_ID = "519edc16-a19f-4ec2-98a5-5a07486d802e"
SCENARIO = 1

def test_single_request():
    """Test a single game creation request"""
    url = f"{API_BASE}/new-game"
    params = {"scenario": SCENARIO, "playerId": PLAYER_ID}
    
    try:
        start_time = time.time()
        response = requests.get(url, params=params, timeout=10)
        response_time = time.time() - start_time
        
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        if response.status_code == 200:
            print(f"[{timestamp}] ✅ SUCCESS (rate limit recovered!) - {response_time:.3f}s")
            return True
        elif response.status_code == 429:
            print(f"[{timestamp}] 🚫 Still rate limited (429) - {response_time:.3f}s")
            # Print any rate limit headers
            headers = dict(response.headers)
            if 'retry-after' in headers:
                print(f"           Retry-After header: {headers['retry-after']}s")
            if 'x-ratelimit-reset' in headers:
                print(f"           X-RateLimit-Reset: {headers['x-ratelimit-reset']}")
            return False
        else:
            print(f"[{timestamp}] ❓ Other error: {response.status_code} - {response_time:.3f}s")
            return False
            
    except requests.RequestException as e:
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] 💥 Exception: {e}")
        return False

def main():
    print("🕐 Rate Limit Recovery Time Test")
    print(f"Testing every 30 seconds until rate limit recovers...")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 60)
    
    attempt = 1
    start_time = time.time()
    
    while True:
        elapsed = time.time() - start_time
        elapsed_minutes = elapsed / 60
        
        print(f"\nAttempt {attempt} (after {elapsed_minutes:.1f} minutes):")
        
        if test_single_request():
            print(f"\n🎉 Rate limit recovered after {elapsed_minutes:.1f} minutes!")
            print(f"Recovery time: ~{elapsed:.0f} seconds")
            break
            
        attempt += 1
        
        # Stop after 30 minutes to avoid infinite loop
        if elapsed > 1800:
            print(f"\n⏰ Stopping after 30 minutes - rate limit still active")
            break
            
        print("    Waiting 30 seconds for next attempt...")
        time.sleep(30)

if __name__ == "__main__":
    main()