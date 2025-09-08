#!/usr/bin/env python3
"""
Rate Limit Testing Script for Listen Labs Berghain Challenge API
Tests API endpoints to determine rate limits and response patterns.
"""

import requests
import time
import json
import statistics
from datetime import datetime
from typing import Dict, List, Optional

API_BASE = "https://berghain.challenges.listenlabs.ai"
PLAYER_ID = "519edc16-a19f-4ec2-98a5-5a07486d802e"
SCENARIO = 1

def test_game_creation_rate_limit(num_requests: int = 20, delay: float = 0.5) -> Dict:
    """Test how many game creation requests we can make and how fast."""
    print(f"\n=== Testing Game Creation Rate Limit ===")
    print(f"Making {num_requests} requests with {delay}s delay between them")
    
    results = {
        'successful': 0,
        'rate_limited': 0,
        'errors': 0,
        'response_times': [],
        'rate_limit_responses': [],
        'error_responses': []
    }
    
    url = f"{API_BASE}/new-game"
    params = {"scenario": SCENARIO, "playerId": PLAYER_ID}
    
    for i in range(num_requests):
        start_time = time.time()
        try:
            response = requests.get(url, params=params, timeout=10)
            response_time = time.time() - start_time
            results['response_times'].append(response_time)
            
            if response.status_code == 200:
                results['successful'] += 1
                print(f"Request {i+1}: SUCCESS ({response_time:.2f}s)")
            elif response.status_code == 429:
                results['rate_limited'] += 1
                results['rate_limit_responses'].append({
                    'request_num': i+1,
                    'status_code': response.status_code,
                    'response_text': response.text[:200],
                    'headers': dict(response.headers)
                })
                print(f"Request {i+1}: RATE LIMITED 429 ({response_time:.2f}s)")
            else:
                results['errors'] += 1
                results['error_responses'].append({
                    'request_num': i+1,
                    'status_code': response.status_code,
                    'response_text': response.text[:200]
                })
                print(f"Request {i+1}: ERROR {response.status_code} ({response_time:.2f}s)")
                
        except requests.RequestException as e:
            results['errors'] += 1
            print(f"Request {i+1}: EXCEPTION {e}")
        
        if i < num_requests - 1:  # Don't sleep after last request
            time.sleep(delay)
    
    # Calculate statistics
    if results['response_times']:
        results['avg_response_time'] = statistics.mean(results['response_times'])
        results['min_response_time'] = min(results['response_times'])
        results['max_response_time'] = max(results['response_times'])
    
    return results

def test_decide_and_next_rate_limit() -> Dict:
    """Test the decide-and-next endpoint rate limiting by creating a game and making rapid decisions."""
    print(f"\n=== Testing Decide-and-Next Rate Limit ===")
    
    # First create a game
    url = f"{API_BASE}/new-game"
    params = {"scenario": SCENARIO, "playerId": PLAYER_ID}
    
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code != 200:
            return {"error": f"Could not create game: {response.status_code}"}
        
        game_data = response.json()
        game_id = game_data["gameId"]
        print(f"Created test game: {game_id}")
        
    except Exception as e:
        return {"error": f"Game creation failed: {e}"}
    
    # Now test rapid decide-and-next calls
    results = {
        'successful': 0,
        'rate_limited': 0,
        'errors': 0,
        'response_times': [],
        'no_next_person': 0,
        'responses': []
    }
    
    url = f"{API_BASE}/decide-and-next"
    person_index = 0
    
    # Make rapid requests until rate limited or game ends
    for i in range(100):  # Max 100 requests to avoid infinite loop
        start_time = time.time()
        params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
        
        try:
            response = requests.get(url, params=params, timeout=10)
            response_time = time.time() - start_time
            results['response_times'].append(response_time)
            
            if response.status_code == 200:
                data = response.json()
                results['responses'].append({
                    'request_num': i+1,
                    'person_index': person_index,
                    'status': data.get('status'),
                    'has_next_person': data.get('nextPerson') is not None,
                    'response_time': response_time
                })
                
                if data.get('nextPerson'):
                    results['successful'] += 1
                    person_index = data['nextPerson']['personIndex']
                    print(f"Request {i+1}: SUCCESS, next person {person_index} ({response_time:.2f}s)")
                else:
                    results['no_next_person'] += 1
                    print(f"Request {i+1}: NO NEXT PERSON ({response_time:.2f}s)")
                    if data.get('status') == 'running':
                        print("  → Game still running but no nextPerson provided!")
                        break
                    
                if data.get('status') == 'completed':
                    print(f"Request {i+1}: GAME COMPLETED")
                    break
                    
            elif response.status_code == 429:
                results['rate_limited'] += 1
                print(f"Request {i+1}: RATE LIMITED 429 ({response_time:.2f}s)")
                break
            else:
                results['errors'] += 1
                print(f"Request {i+1}: ERROR {response.status_code} ({response_time:.2f}s)")
                
        except requests.RequestException as e:
            results['errors'] += 1
            print(f"Request {i+1}: EXCEPTION {e}")
            break
        
        # Small delay to avoid overwhelming the API
        time.sleep(0.1)
    
    return results

def test_different_delays() -> Dict:
    """Test API behavior with different delays between requests."""
    print(f"\n=== Testing Different Request Delays ===")
    
    delays = [0.0, 0.1, 0.5, 1.0, 2.0]  # seconds
    results = {}
    
    for delay in delays:
        print(f"\nTesting with {delay}s delay...")
        result = test_game_creation_rate_limit(num_requests=10, delay=delay)
        results[f"delay_{delay}s"] = result
        
        success_rate = result['successful'] / 10 * 100
        rate_limit_rate = result['rate_limited'] / 10 * 100
        print(f"  Success: {success_rate}%, Rate Limited: {rate_limit_rate}%")
        
        # Wait a bit before next test to avoid affecting results
        time.sleep(5)
    
    return results

def main():
    """Run all rate limit tests."""
    print("=" * 60)
    print("Rate Limit Testing for Listen Labs Berghain Challenge API")
    print(f"Player ID: {PLAYER_ID}")
    print(f"Scenario: {SCENARIO}")
    print(f"API Base: {API_BASE}")
    print(f"Started at: {datetime.now()}")
    print("=" * 60)
    
    all_results = {}
    
    # Test 1: Game creation rate limits
    all_results['game_creation'] = test_game_creation_rate_limit()
    
    # Test 2: Decide-and-next rate limits
    all_results['decide_and_next'] = test_decide_and_next_rate_limit()
    
    # Test 3: Different delays
    all_results['delay_testing'] = test_different_delays()
    
    # Summary
    print(f"\n{'=' * 60}")
    print("SUMMARY")
    print(f"{'=' * 60}")
    
    game_creation = all_results['game_creation']
    if 'error' not in game_creation:
        print(f"Game Creation:")
        print(f"  Successful: {game_creation['successful']}")
        print(f"  Rate Limited: {game_creation['rate_limited']}")
        print(f"  Errors: {game_creation['errors']}")
        if game_creation.get('avg_response_time'):
            print(f"  Avg Response Time: {game_creation['avg_response_time']:.2f}s")
    
    decide_next = all_results['decide_and_next']
    if 'error' not in decide_next:
        print(f"\nDecide-and-Next:")
        print(f"  Successful: {decide_next['successful']}")
        print(f"  Rate Limited: {decide_next['rate_limited']}")
        print(f"  No Next Person: {decide_next['no_next_person']}")
        print(f"  Errors: {decide_next['errors']}")
    
    # Find optimal delay
    delay_results = all_results['delay_testing']
    best_delay = None
    best_success_rate = 0
    
    for delay_key, result in delay_results.items():
        if 'error' not in result:
            success_rate = result['successful'] / 10
            if success_rate > best_success_rate:
                best_success_rate = success_rate
                best_delay = delay_key
    
    if best_delay:
        print(f"\nRecommended delay between requests: {best_delay}")
        print(f"Success rate with this delay: {best_success_rate * 100}%")
    
    # Save results to file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"rate_limit_test_results_{timestamp}.json"
    
    with open(filename, 'w') as f:
        json.dump(all_results, f, indent=2, default=str)
    
    print(f"\nDetailed results saved to: {filename}")
    
    return all_results

if __name__ == "__main__":
    main()