#!/usr/bin/env python3
"""
Conservative Rate Limit Test
Tests rate limits with much longer delays to find the actual sustainable rate.
"""

import requests
import time
from datetime import datetime
from typing import List, Dict, Optional

API_BASE = "https://berghain.challenges.listenlabs.ai"
PLAYER_ID = "519edc16-a19f-4ec2-98a5-5a07486d802e"
SCENARIO = 1

def create_game_with_logging() -> Optional[str]:
    """Create game and return game_id if successful"""
    url = f"{API_BASE}/new-game"
    params = {"scenario": SCENARIO, "playerId": PLAYER_ID}
    timestamp = datetime.now().strftime("%H:%M:%S")
    
    try:
        start_time = time.time()
        response = requests.get(url, params=params, timeout=15)
        response_time = time.time() - start_time
        
        if response.status_code == 200:
            data = response.json()
            game_id = data["gameId"]
            print(f"[{timestamp}] ✅ Game created: {game_id} ({response_time:.3f}s)")
            return game_id
        elif response.status_code == 429:
            print(f"[{timestamp}] 🚫 Rate limited (429) ({response_time:.3f}s)")
            return None
        else:
            print(f"[{timestamp}] ❓ Error {response.status_code} ({response_time:.3f}s)")
            return None
            
    except Exception as e:
        print(f"[{timestamp}] 💥 Exception: {e}")
        return None

def test_decide_requests(game_id: str, num_requests: int = 10) -> Dict:
    """Test decide-and-next requests on a game"""
    url = f"{API_BASE}/decide-and-next"
    person_index = 0
    results = {
        'successful': 0,
        'rate_limited': 0,
        'no_next_person': 0,
        'errors': 0
    }
    
    print(f"    Testing {num_requests} decide requests with 2s intervals...")
    
    for i in range(num_requests):
        params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        try:
            start_time = time.time()
            response = requests.get(url, params=params, timeout=15)
            response_time = time.time() - start_time
            
            if response.status_code == 200:
                data = response.json()
                if data.get('nextPerson'):
                    results['successful'] += 1
                    person_index = data['nextPerson'].get('personIndex', person_index + 1)
                    print(f"    [{timestamp}] ✅ Decision {i+1}: Got person {person_index} ({response_time:.3f}s)")
                else:
                    results['no_next_person'] += 1
                    print(f"    [{timestamp}] ⚠️  Decision {i+1}: No nextPerson ({response_time:.3f}s)")
                    if data.get('status') == 'running':
                        print(f"         Game still running but no nextPerson - possible soft rate limit")
                    break
                    
            elif response.status_code == 429:
                results['rate_limited'] += 1
                print(f"    [{timestamp}] 🚫 Decision {i+1}: Rate limited (429) ({response_time:.3f}s)")
                break
            else:
                results['errors'] += 1
                print(f"    [{timestamp}] ❓ Decision {i+1}: Error {response.status_code} ({response_time:.3f}s)")
                
        except Exception as e:
            results['errors'] += 1
            print(f"    [{timestamp}] 💥 Decision {i+1}: Exception {e}")
            break
            
        # Wait between requests
        if i < num_requests - 1:
            time.sleep(2.0)  # 2 second delay between decide requests
    
    return results

def main():
    print("🐌 Conservative Rate Limit Testing")
    print("Testing sustainable request rates with longer delays")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
    
    # Test 1: Spaced game creation (5 minute intervals)
    print("\n📊 TEST 1: Spaced Game Creation (5 min intervals)")
    print("-" * 50)
    
    for i in range(3):  # Try to create 3 games
        print(f"\nGame Creation Attempt {i+1}/3:")
        game_id = create_game_with_logging()
        
        if game_id:
            # Test some decide requests on this game
            decide_results = test_decide_requests(game_id, 5)
            
            print(f"    Decide Results: {decide_results['successful']} successful, "
                  f"{decide_results['rate_limited']} rate limited, "
                  f"{decide_results['no_next_person']} no-next-person")
        
        if i < 2:  # Don't wait after last attempt
            print(f"    Waiting 5 minutes before next game creation...")
            time.sleep(300)  # Wait 5 minutes
    
    # Test 2: Single game with slow decisions
    print(f"\n📊 TEST 2: Single Game with Slow Decisions")
    print("-" * 50)
    
    # Wait another 5 minutes first
    print("Waiting 5 minutes before single game test...")
    time.sleep(300)
    
    game_id = create_game_with_logging()
    if game_id:
        print("Testing sustained slow decisions (30 requests, 10s intervals)...")
        url = f"{API_BASE}/decide-and-next"
        person_index = 0
        
        for i in range(30):
            params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
            timestamp = datetime.now().strftime("%H:%M:%S")
            
            try:
                start_time = time.time()
                response = requests.get(url, params=params, timeout=15)
                response_time = time.time() - start_time
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get('nextPerson'):
                        person_index = data['nextPerson'].get('personIndex', person_index + 1)
                        if i % 5 == 0:  # Progress every 5 requests
                            print(f"[{timestamp}] Progress: Decision {i+1}/30, person {person_index} ({response_time:.3f}s)")
                    else:
                        print(f"[{timestamp}] ⚠️  No nextPerson at decision {i+1} ({response_time:.3f}s)")
                        break
                elif response.status_code == 429:
                    print(f"[{timestamp}] 🚫 Rate limited at decision {i+1} ({response_time:.3f}s)")
                    break
                else:
                    print(f"[{timestamp}] ❓ Error {response.status_code} at decision {i+1} ({response_time:.3f}s)")
                    break
                    
            except Exception as e:
                print(f"[{timestamp}] 💥 Exception at decision {i+1}: {e}")
                break
            
            if i < 29:  # Don't wait after last request
                time.sleep(10.0)  # 10 second delay
    
    print(f"\n{'='*60}")
    print("Conservative testing complete!")
    print("This should reveal the sustainable request rate limits.")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()