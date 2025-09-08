#!/usr/bin/env python3
"""
Advanced Rate Limit Detection for Listen Labs Berghain Challenge API
Tests for sophisticated rate limiting strategies including token bucket, sliding window, 
and soft rate limiting patterns.
"""

import requests
import time
import json
import statistics
import threading
import concurrent.futures
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, asdict
import math

API_BASE = "https://berghain.challenges.listenlabs.ai"
PLAYER_ID = "519edc16-a19f-4ec2-98a5-5a07486d802e"
SCENARIO = 1

@dataclass
class RequestResult:
    """Single API request result with timing and response data"""
    timestamp: float
    response_time: float
    status_code: int
    success: bool
    has_next_person: Optional[bool] = None
    error_message: Optional[str] = None
    headers: Optional[Dict] = None
    person_index: Optional[int] = None
    
class RateLimitDetector:
    """Advanced rate limit detection and analysis"""
    
    def __init__(self):
        self.results: List[RequestResult] = []
        self.games_created = []
        
    def make_request(self, url: str, params: Dict, description: str = "") -> RequestResult:
        """Make a single API request and record detailed results"""
        start_time = time.time()
        timestamp = time.time()
        
        try:
            response = requests.get(url, params=params, timeout=15)
            response_time = time.time() - start_time
            
            # Extract response data
            success = response.status_code == 200
            has_next_person = None
            person_index = None
            
            if success and 'decide-and-next' in url:
                try:
                    data = response.json()
                    has_next_person = data.get('nextPerson') is not None
                    if has_next_person:
                        person_index = data['nextPerson'].get('personIndex')
                except:
                    pass
            
            result = RequestResult(
                timestamp=timestamp,
                response_time=response_time,
                status_code=response.status_code,
                success=success,
                has_next_person=has_next_person,
                headers=dict(response.headers),
                person_index=person_index
            )
            
            if not success:
                result.error_message = response.text[:200]
                
            print(f"[{datetime.fromtimestamp(timestamp).strftime('%H:%M:%S.%f')[:-3]}] "
                  f"{description}: {response.status_code} ({response_time:.3f}s)"
                  f"{' - nextPerson: ' + str(has_next_person) if has_next_person is not None else ''}")
                  
            return result
            
        except requests.RequestException as e:
            response_time = time.time() - start_time
            result = RequestResult(
                timestamp=timestamp,
                response_time=response_time,
                status_code=0,
                success=False,
                error_message=str(e)
            )
            print(f"[{datetime.fromtimestamp(timestamp).strftime('%H:%M:%S.%f')[:-3]}] "
                  f"{description}: EXCEPTION ({response_time:.3f}s) - {e}")
            return result
    
    def create_game(self) -> Optional[str]:
        """Create a new game and return game ID"""
        url = f"{API_BASE}/new-game"
        params = {"scenario": SCENARIO, "playerId": PLAYER_ID}
        
        result = self.make_request(url, params, "CREATE_GAME")
        self.results.append(result)
        
        if result.success:
            try:
                response = requests.get(url, params=params, timeout=10)
                game_data = response.json()
                game_id = game_data["gameId"]
                self.games_created.append(game_id)
                return game_id
            except:
                return None
        return None

    def test_burst_patterns(self) -> Dict[str, Any]:
        """Test various burst patterns to detect token bucket or burst limits"""
        print(f"\n{'='*60}")
        print("BURST PATTERN TESTING")
        print(f"{'='*60}")
        
        burst_tests = {
            'rapid_burst': {'requests': 20, 'interval': 0.05, 'pause': 30},
            'medium_burst': {'requests': 10, 'interval': 0.2, 'pause': 15}, 
            'sustained_burst': {'requests': 50, 'interval': 0.1, 'pause': 60},
            'micro_burst': {'requests': 5, 'interval': 0.01, 'pause': 5}
        }
        
        results = {}
        
        for test_name, config in burst_tests.items():
            print(f"\n--- {test_name.upper()} TEST ---")
            print(f"Requests: {config['requests']}, Interval: {config['interval']}s, Pause: {config['pause']}s")
            
            # Create game for this test
            game_id = self.create_game()
            if not game_id:
                results[test_name] = {"error": "Could not create game"}
                continue
                
            # Execute burst
            burst_results = []
            url = f"{API_BASE}/decide-and-next"
            person_index = 0
            
            start_burst_time = time.time()
            for i in range(config['requests']):
                params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
                
                result = self.make_request(url, params, f"BURST_{test_name}_{i+1}")
                burst_results.append(result)
                self.results.append(result)
                
                # Update person_index for next request if we got a next person
                if result.has_next_person and result.person_index is not None:
                    person_index = result.person_index
                elif result.success and not result.has_next_person:
                    print(f"  ⚠️  No nextPerson at request {i+1} - possible soft rate limit")
                    break
                    
                if i < config['requests'] - 1:
                    time.sleep(config['interval'])
            
            end_burst_time = time.time()
            burst_duration = end_burst_time - start_burst_time
            
            # Analyze burst results
            successful_requests = sum(1 for r in burst_results if r.success)
            rate_limited = sum(1 for r in burst_results if r.status_code == 429)
            no_next_person = sum(1 for r in burst_results if r.has_next_person is False)
            avg_response_time = statistics.mean([r.response_time for r in burst_results])
            
            results[test_name] = {
                'total_requests': len(burst_results),
                'successful': successful_requests,
                'rate_limited_429': rate_limited,
                'no_next_person': no_next_person,
                'burst_duration': burst_duration,
                'requests_per_second': len(burst_results) / burst_duration,
                'avg_response_time': avg_response_time,
                'response_times': [r.response_time for r in burst_results]
            }
            
            print(f"  Results: {successful_requests}/{len(burst_results)} successful, "
                  f"{rate_limited} rate limited (429), {no_next_person} no-next-person")
            print(f"  Burst rate: {results[test_name]['requests_per_second']:.1f} req/s")
            print(f"  Avg response time: {avg_response_time:.3f}s")
            
            # Pause between tests
            print(f"  Waiting {config['pause']}s before next test...")
            time.sleep(config['pause'])
            
        return results
    
    def test_sliding_window_detection(self) -> Dict[str, Any]:
        """Test for sliding window rate limits by varying request timing patterns"""
        print(f"\n{'='*60}")
        print("SLIDING WINDOW DETECTION")
        print(f"{'='*60}")
        
        # Test different window sizes
        window_tests = [
            {'window': 60, 'requests': 30, 'pattern': 'even'},      # 30 req/60s evenly
            {'window': 60, 'requests': 30, 'pattern': 'front'},     # 30 req in first 10s
            {'window': 60, 'requests': 30, 'pattern': 'back'},      # 30 req in last 10s
            {'window': 30, 'requests': 20, 'pattern': 'even'},      # 20 req/30s evenly
        ]
        
        results = {}
        
        for i, test in enumerate(window_tests):
            test_name = f"window_{test['window']}s_{test['pattern']}"
            print(f"\n--- {test_name.upper()} ---")
            
            game_id = self.create_game()
            if not game_id:
                results[test_name] = {"error": "Could not create game"}
                continue
            
            # Calculate timing pattern
            if test['pattern'] == 'even':
                intervals = [test['window'] / test['requests']] * test['requests']
            elif test['pattern'] == 'front':
                # All requests in first 1/6 of window
                front_duration = test['window'] / 6
                intervals = [front_duration / test['requests']] * test['requests']
                intervals.append(test['window'] - front_duration)  # Wait remainder
            elif test['pattern'] == 'back':
                # Wait most of window, then burst
                wait_time = test['window'] * 5 / 6
                intervals = [wait_time] + [test['window'] / 6 / test['requests']] * test['requests']
            
            # Execute pattern
            window_results = []
            url = f"{API_BASE}/decide-and-next"
            person_index = 0
            start_time = time.time()
            
            for j in range(test['requests']):
                if j < len(intervals):
                    time.sleep(intervals[j])
                
                params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
                result = self.make_request(url, params, f"WINDOW_{test_name}_{j+1}")
                window_results.append(result)
                self.results.append(result)
                
                if result.has_next_person and result.person_index is not None:
                    person_index = result.person_index
                elif result.success and not result.has_next_person:
                    print(f"  ⚠️  No nextPerson at request {j+1}")
                    break
            
            total_time = time.time() - start_time
            successful = sum(1 for r in window_results if r.success)
            rate_limited = sum(1 for r in window_results if r.status_code == 429)
            no_next_person = sum(1 for r in window_results if r.has_next_person is False)
            
            results[test_name] = {
                'total_requests': len(window_results),
                'successful': successful,
                'rate_limited_429': rate_limited,
                'no_next_person': no_next_person,
                'total_time': total_time,
                'pattern': test['pattern'],
                'window_size': test['window']
            }
            
            print(f"  Pattern: {test['pattern']}, Window: {test['window']}s")
            print(f"  Results: {successful}/{len(window_results)} successful, "
                  f"{rate_limited} rate limited, {no_next_person} no-next-person")
                  
            # Short pause between tests
            time.sleep(10)
            
        return results
    
    def test_soft_rate_limiting(self) -> Dict[str, Any]:
        """Detect soft rate limiting patterns like response time increases"""
        print(f"\n{'='*60}")
        print("SOFT RATE LIMITING DETECTION")
        print(f"{'='*60}")
        
        game_id = self.create_game()
        if not game_id:
            return {"error": "Could not create game"}
        
        # Make sustained requests and look for patterns
        url = f"{API_BASE}/decide-and-next"
        person_index = 0
        soft_limit_results = []
        
        print("Making sustained requests to detect soft rate limiting...")
        for i in range(100):  # 100 sustained requests
            params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
            
            result = self.make_request(url, params, f"SOFT_TEST_{i+1}")
            soft_limit_results.append(result)
            self.results.append(result)
            
            if result.has_next_person and result.person_index is not None:
                person_index = result.person_index
            elif result.success and not result.has_next_person:
                print(f"  ⚠️  No nextPerson at request {i+1} - stopping")
                break
            elif not result.success:
                print(f"  ❌ Request failed at {i+1} - stopping")
                break
                
            # Brief delay between requests
            time.sleep(0.1)
            
            # Print progress every 25 requests
            if (i + 1) % 25 == 0:
                recent_times = [r.response_time for r in soft_limit_results[-10:]]
                recent_avg = statistics.mean(recent_times)
                print(f"  Progress: {i+1}/100, Recent avg response time: {recent_avg:.3f}s")
        
        # Analyze for soft rate limiting patterns
        if len(soft_limit_results) > 10:
            response_times = [r.response_time for r in soft_limit_results]
            
            # Check for increasing response times
            first_quarter = response_times[:len(response_times)//4]
            last_quarter = response_times[-len(response_times)//4:]
            
            first_avg = statistics.mean(first_quarter)
            last_avg = statistics.mean(last_quarter)
            time_increase_ratio = last_avg / first_avg if first_avg > 0 else 1
            
            # Check for no-next-person pattern
            has_next_pattern = [r.has_next_person for r in soft_limit_results]
            none_count = sum(1 for x in has_next_pattern if x is None)
            false_count = sum(1 for x in has_next_pattern if x is False)
            
            analysis = {
                'total_requests': len(soft_limit_results),
                'successful_requests': sum(1 for r in soft_limit_results if r.success),
                'avg_response_time': statistics.mean(response_times),
                'response_time_std': statistics.stdev(response_times) if len(response_times) > 1 else 0,
                'first_quarter_avg_time': first_avg,
                'last_quarter_avg_time': last_avg,
                'response_time_increase_ratio': time_increase_ratio,
                'no_next_person_count': false_count,
                'response_times': response_times,
                'soft_rate_limiting_detected': time_increase_ratio > 1.5 or false_count > 5
            }
            
            if analysis['soft_rate_limiting_detected']:
                print(f"  🚨 SOFT RATE LIMITING DETECTED!")
                if time_increase_ratio > 1.5:
                    print(f"    Response times increased {time_increase_ratio:.1f}x")
                if false_count > 5:
                    print(f"    Got {false_count} responses without nextPerson")
            else:
                print(f"  ✅ No clear soft rate limiting detected")
                
            return analysis
        else:
            return {"error": "Not enough successful requests for analysis"}
    
    def test_concurrent_games(self) -> Dict[str, Any]:
        """Test rate limiting across concurrent games"""
        print(f"\n{'='*60}")
        print("CONCURRENT GAME TESTING")
        print(f"{'='*60}")
        
        num_concurrent = 3
        requests_per_game = 20
        
        def run_concurrent_game(game_num: int) -> List[RequestResult]:
            """Run requests for a single game"""
            game_results = []
            
            # Create game
            game_id = self.create_game()
            if not game_id:
                return []
            
            url = f"{API_BASE}/decide-and-next"
            person_index = 0
            
            for i in range(requests_per_game):
                params = {"gameId": game_id, "personIndex": person_index, "accept": "false"}
                result = self.make_request(url, params, f"CONCURRENT_G{game_num}_R{i+1}")
                game_results.append(result)
                
                if result.has_next_person and result.person_index is not None:
                    person_index = result.person_index
                elif result.success and not result.has_next_person:
                    break
                elif not result.success:
                    break
                    
                time.sleep(0.2)  # Small delay between requests
                
            return game_results
        
        # Run games concurrently
        print(f"Running {num_concurrent} concurrent games with {requests_per_game} requests each...")
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=num_concurrent) as executor:
            futures = [executor.submit(run_concurrent_game, i) for i in range(num_concurrent)]
            concurrent_results = [future.result() for future in concurrent.futures.as_completed(futures)]
        
        # Combine and analyze results
        all_concurrent_results = []
        for game_results in concurrent_results:
            all_concurrent_results.extend(game_results)
            self.results.extend(game_results)
        
        if all_concurrent_results:
            successful = sum(1 for r in all_concurrent_results if r.success)
            rate_limited = sum(1 for r in all_concurrent_results if r.status_code == 429)
            no_next_person = sum(1 for r in all_concurrent_results if r.has_next_person is False)
            
            analysis = {
                'concurrent_games': num_concurrent,
                'total_requests': len(all_concurrent_results),
                'successful': successful,
                'rate_limited_429': rate_limited,
                'no_next_person': no_next_person,
                'games_completed': len([results for results in concurrent_results if results]),
                'avg_response_time': statistics.mean([r.response_time for r in all_concurrent_results])
            }
            
            print(f"  Concurrent Results: {successful}/{len(all_concurrent_results)} successful")
            print(f"  Rate limited: {rate_limited}, No next person: {no_next_person}")
            print(f"  Games completed: {analysis['games_completed']}/{num_concurrent}")
            
            return analysis
        else:
            return {"error": "No concurrent results obtained"}

    def generate_comprehensive_report(self) -> Dict[str, Any]:
        """Generate comprehensive analysis report"""
        if not self.results:
            return {"error": "No results to analyze"}
        
        # Basic statistics
        total_requests = len(self.results)
        successful = sum(1 for r in self.results if r.success)
        rate_limited_429 = sum(1 for r in self.results if r.status_code == 429)
        no_next_person = sum(1 for r in self.results if r.has_next_person is False)
        
        response_times = [r.response_time for r in self.results if r.response_time > 0]
        avg_response_time = statistics.mean(response_times) if response_times else 0
        response_time_std = statistics.stdev(response_times) if len(response_times) > 1 else 0
        
        # Timeline analysis
        timestamps = [r.timestamp for r in self.results]
        total_duration = max(timestamps) - min(timestamps) if timestamps else 0
        overall_rate = total_requests / total_duration if total_duration > 0 else 0
        
        return {
            'test_summary': {
                'total_requests': total_requests,
                'successful_requests': successful,
                'rate_limited_429': rate_limited_429,
                'no_next_person': no_next_person,
                'success_rate': successful / total_requests if total_requests > 0 else 0,
                'games_created': len(self.games_created)
            },
            'timing_analysis': {
                'total_duration_seconds': total_duration,
                'overall_request_rate': overall_rate,
                'avg_response_time': avg_response_time,
                'response_time_std': response_time_std,
                'min_response_time': min(response_times) if response_times else 0,
                'max_response_time': max(response_times) if response_times else 0
            },
            'rate_limiting_indicators': {
                'explicit_429_errors': rate_limited_429,
                'soft_limiting_signals': no_next_person,
                'response_time_variance_high': response_time_std > 1.0,
                'likely_rate_limited': rate_limited_429 > 0 or no_next_person > 5
            }
        }

def main():
    """Run comprehensive rate limit detection tests"""
    print("=" * 80)
    print("ADVANCED RATE LIMIT DETECTION - Listen Labs Berghain Challenge API")
    print(f"Player ID: {PLAYER_ID}")
    print(f"API Base: {API_BASE}")
    print(f"Test Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    detector = RateLimitDetector()
    all_results = {}
    
    try:
        # Test 1: Burst patterns
        all_results['burst_patterns'] = detector.test_burst_patterns()
        
        # Test 2: Sliding window detection  
        all_results['sliding_window'] = detector.test_sliding_window_detection()
        
        # Test 3: Soft rate limiting
        all_results['soft_rate_limiting'] = detector.test_soft_rate_limiting()
        
        # Test 4: Concurrent games
        all_results['concurrent_games'] = detector.test_concurrent_games()
        
        # Generate comprehensive report
        all_results['comprehensive_report'] = detector.generate_comprehensive_report()
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Tests interrupted by user")
        all_results['interrupted'] = True
    except Exception as e:
        print(f"\n\n❌ Test error: {e}")
        all_results['error'] = str(e)
    
    # Print summary
    print(f"\n{'='*80}")
    print("TEST SUMMARY")
    print(f"{'='*80}")
    
    if 'comprehensive_report' in all_results:
        report = all_results['comprehensive_report']
        if 'test_summary' in report:
            summary = report['test_summary']
            print(f"Total Requests: {summary['total_requests']}")
            print(f"Successful: {summary['successful_requests']} ({summary['success_rate']:.1%})")
            print(f"Rate Limited (429): {summary['rate_limited_429']}")
            print(f"No Next Person: {summary['no_next_person']}")
            print(f"Games Created: {summary['games_created']}")
            
        if 'rate_limiting_indicators' in report:
            indicators = report['rate_limiting_indicators']
            print(f"\nRate Limiting Detected: {indicators['likely_rate_limited']}")
            print(f"Explicit 429 Errors: {indicators['explicit_429_errors']}")
            print(f"Soft Limiting Signals: {indicators['soft_limiting_signals']}")
            
    # Save results
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"advanced_rate_limit_results_{timestamp}.json"
    
    try:
        with open(filename, 'w') as f:
            json.dump(all_results, f, indent=2, default=str)
        print(f"\nDetailed results saved to: {filename}")
    except Exception as e:
        print(f"\nWarning: Could not save results file: {e}")
    
    return all_results

if __name__ == "__main__":
    main()