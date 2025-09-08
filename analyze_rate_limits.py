#!/usr/bin/env python3
"""
Rate Limit Analysis and Visualization Tool
Analyzes JSON results from advanced rate limit testing and provides insights.
"""

import json
import sys
import statistics
from typing import Dict, List, Any, Optional
from datetime import datetime
import argparse

def load_results(filename: str) -> Optional[Dict]:
    """Load test results from JSON file"""
    try:
        with open(filename, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: File {filename} not found")
        return None
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON in {filename}")
        return None

def analyze_burst_patterns(burst_data: Dict) -> Dict[str, Any]:
    """Analyze burst test results for rate limiting patterns"""
    analysis = {}
    
    print("\n🚀 BURST PATTERN ANALYSIS")
    print("-" * 50)
    
    for test_name, data in burst_data.items():
        if 'error' in data:
            print(f"❌ {test_name}: {data['error']}")
            continue
            
        total = data.get('total_requests', 0)
        successful = data.get('successful', 0)
        rate_limited = data.get('rate_limited_429', 0)
        no_next = data.get('no_next_person', 0)
        req_per_sec = data.get('requests_per_second', 0)
        avg_response = data.get('avg_response_time', 0)
        
        success_rate = successful / total * 100 if total > 0 else 0
        
        print(f"📊 {test_name.upper()}:")
        print(f"   Success Rate: {success_rate:.1f}% ({successful}/{total})")
        print(f"   Request Rate: {req_per_sec:.1f} req/s")
        print(f"   Avg Response: {avg_response:.3f}s")
        print(f"   Rate Limited: {rate_limited} (429 errors)")
        print(f"   No Next Person: {no_next} (soft limits)")
        
        # Detect patterns
        issues = []
        if success_rate < 90:
            issues.append(f"Low success rate ({success_rate:.1f}%)")
        if rate_limited > 0:
            issues.append(f"Hard rate limiting ({rate_limited} x 429)")
        if no_next > total * 0.2:
            issues.append(f"Soft rate limiting ({no_next} no-next-person)")
        if avg_response > 2.0:
            issues.append(f"Slow responses ({avg_response:.3f}s avg)")
            
        if issues:
            print(f"   ⚠️  Issues: {', '.join(issues)}")
        else:
            print(f"   ✅ No issues detected")
            
        analysis[test_name] = {
            'success_rate': success_rate,
            'request_rate': req_per_sec,
            'issues': issues,
            'rate_limited': rate_limited > 0,
            'soft_limited': no_next > total * 0.1
        }
        print()
    
    return analysis

def analyze_sliding_window(window_data: Dict) -> Dict[str, Any]:
    """Analyze sliding window test results"""
    analysis = {}
    
    print("\n📊 SLIDING WINDOW ANALYSIS") 
    print("-" * 50)
    
    for test_name, data in window_data.items():
        if 'error' in data:
            print(f"❌ {test_name}: {data['error']}")
            continue
            
        total = data.get('total_requests', 0)
        successful = data.get('successful', 0)
        pattern = data.get('pattern', 'unknown')
        window_size = data.get('window_size', 0)
        
        success_rate = successful / total * 100 if total > 0 else 0
        
        print(f"📈 {test_name.upper()} (Pattern: {pattern}, Window: {window_size}s):")
        print(f"   Success Rate: {success_rate:.1f}% ({successful}/{total})")
        
        analysis[test_name] = {
            'pattern': pattern,
            'window_size': window_size,
            'success_rate': success_rate
        }
        print()
    
    # Compare patterns
    pattern_comparison = {}
    for test_name, data in analysis.items():
        pattern = data['pattern']
        if pattern not in pattern_comparison:
            pattern_comparison[pattern] = []
        pattern_comparison[pattern].append(data['success_rate'])
    
    print("📋 Pattern Comparison:")
    for pattern, rates in pattern_comparison.items():
        avg_rate = statistics.mean(rates)
        print(f"   {pattern.capitalize()}: {avg_rate:.1f}% avg success rate")
    
    return analysis

def analyze_soft_rate_limiting(soft_data: Dict) -> Dict[str, Any]:
    """Analyze soft rate limiting detection results"""
    print("\n🔍 SOFT RATE LIMITING ANALYSIS")
    print("-" * 50)
    
    if 'error' in soft_data:
        print(f"❌ Error: {soft_data['error']}")
        return {}
    
    total = soft_data.get('total_requests', 0)
    successful = soft_data.get('successful_requests', 0)
    avg_response = soft_data.get('avg_response_time', 0)
    response_std = soft_data.get('response_time_std', 0)
    time_increase = soft_data.get('response_time_increase_ratio', 1)
    no_next = soft_data.get('no_next_person_count', 0)
    detected = soft_data.get('soft_rate_limiting_detected', False)
    
    print(f"📊 Sustained Request Analysis:")
    print(f"   Total Requests: {total}")
    print(f"   Successful: {successful}")
    print(f"   Avg Response Time: {avg_response:.3f}s")
    print(f"   Response Time Std: {response_std:.3f}s")
    print(f"   Response Time Increase: {time_increase:.2f}x")
    print(f"   No Next Person: {no_next}")
    print()
    
    if detected:
        print("🚨 SOFT RATE LIMITING DETECTED!")
        if time_increase > 1.5:
            print(f"   Response times increased by {time_increase:.1f}x")
        if no_next > 5:
            print(f"   Got {no_next} responses without nextPerson")
    else:
        print("✅ No clear soft rate limiting patterns detected")
    
    # Performance degradation analysis
    if 'response_times' in soft_data:
        response_times = soft_data['response_times']
        if len(response_times) >= 40:
            first_quarter = response_times[:len(response_times)//4]
            last_quarter = response_times[-len(response_times)//4:]
            
            first_avg = statistics.mean(first_quarter)
            last_avg = statistics.mean(last_quarter)
            
            print(f"\n📈 Performance Degradation:")
            print(f"   Early requests avg: {first_avg:.3f}s")
            print(f"   Later requests avg: {last_avg:.3f}s")
            if last_avg > first_avg * 1.2:
                print(f"   ⚠️  Performance degraded by {(last_avg/first_avg-1)*100:.1f}%")
    
    return {
        'detected': detected,
        'response_time_increase': time_increase,
        'no_next_person_count': no_next,
        'performance_degraded': time_increase > 1.3
    }

def analyze_concurrent_games(concurrent_data: Dict) -> Dict[str, Any]:
    """Analyze concurrent game testing results"""
    print("\n🎮 CONCURRENT GAMES ANALYSIS")
    print("-" * 50)
    
    if 'error' in concurrent_data:
        print(f"❌ Error: {concurrent_data['error']}")
        return {}
    
    games = concurrent_data.get('concurrent_games', 0)
    total = concurrent_data.get('total_requests', 0)
    successful = concurrent_data.get('successful', 0)
    rate_limited = concurrent_data.get('rate_limited_429', 0)
    no_next = concurrent_data.get('no_next_person', 0)
    completed = concurrent_data.get('games_completed', 0)
    avg_response = concurrent_data.get('avg_response_time', 0)
    
    success_rate = successful / total * 100 if total > 0 else 0
    completion_rate = completed / games * 100 if games > 0 else 0
    
    print(f"📊 Concurrent Testing Results:")
    print(f"   Concurrent Games: {games}")
    print(f"   Games Completed: {completed} ({completion_rate:.1f}%)")
    print(f"   Total Requests: {total}")
    print(f"   Success Rate: {success_rate:.1f}%")
    print(f"   Rate Limited (429): {rate_limited}")
    print(f"   No Next Person: {no_next}")
    print(f"   Avg Response Time: {avg_response:.3f}s")
    
    # Assess concurrent performance
    issues = []
    if completion_rate < 80:
        issues.append(f"Low completion rate ({completion_rate:.1f}%)")
    if success_rate < 80:
        issues.append(f"Low success rate ({success_rate:.1f}%)")
    if rate_limited > 0:
        issues.append(f"Hard rate limiting detected")
    if no_next > total * 0.2:
        issues.append(f"Soft rate limiting detected")
    
    if issues:
        print(f"   ⚠️  Issues: {', '.join(issues)}")
    else:
        print(f"   ✅ Concurrent games handled well")
    
    return {
        'completion_rate': completion_rate,
        'success_rate': success_rate,
        'concurrent_issues': len(issues) > 0,
        'issues': issues
    }

def generate_recommendations(analysis: Dict[str, Any]) -> List[str]:
    """Generate recommendations based on analysis results"""
    recommendations = []
    
    # Check burst analysis
    if 'burst_patterns' in analysis:
        burst_analysis = analysis['burst_patterns']
        has_rate_limiting = any(data.get('rate_limited', False) for data in burst_analysis.values())
        has_soft_limiting = any(data.get('soft_limited', False) for data in burst_analysis.values())
        
        if has_rate_limiting:
            recommendations.append("Use exponential backoff when receiving 429 errors")
        if has_soft_limiting:
            recommendations.append("Implement detection for missing nextPerson responses")
    
    # Check soft rate limiting
    if 'soft_rate_limiting' in analysis:
        soft_analysis = analysis['soft_rate_limiting']
        if soft_analysis.get('detected', False):
            recommendations.append("Add adaptive request delays based on response times")
            recommendations.append("Monitor for nextPerson availability patterns")
    
    # Check concurrent performance
    if 'concurrent_games' in analysis:
        concurrent_analysis = analysis['concurrent_games']
        if concurrent_analysis.get('concurrent_issues', False):
            recommendations.append("Limit concurrent games or add per-game rate limiting")
    
    # General recommendations
    if not recommendations:
        recommendations.append("Current rate limiting approach appears adequate")
        recommendations.append("Consider adding request monitoring for early detection")
    
    return recommendations

def main():
    parser = argparse.ArgumentParser(description="Analyze rate limit test results")
    parser.add_argument('filename', help='JSON results file to analyze')
    parser.add_argument('--detailed', '-d', action='store_true', help='Show detailed analysis')
    
    args = parser.parse_args()
    
    # Load results
    results = load_results(args.filename)
    if not results:
        return 1
    
    print("=" * 80)
    print("RATE LIMIT ANALYSIS REPORT")
    print(f"File: {args.filename}")
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    analysis = {}
    
    # Analyze each test type
    if 'burst_patterns' in results:
        analysis['burst_patterns'] = analyze_burst_patterns(results['burst_patterns'])
    
    if 'sliding_window' in results:
        analysis['sliding_window'] = analyze_sliding_window(results['sliding_window'])
    
    if 'soft_rate_limiting' in results:
        analysis['soft_rate_limiting'] = analyze_soft_rate_limiting(results['soft_rate_limiting'])
    
    if 'concurrent_games' in results:
        analysis['concurrent_games'] = analyze_concurrent_games(results['concurrent_games'])
    
    # Show comprehensive report if available
    if 'comprehensive_report' in results:
        report = results['comprehensive_report']
        print("\n📋 COMPREHENSIVE REPORT")
        print("-" * 50)
        
        if 'test_summary' in report:
            summary = report['test_summary']
            print(f"Total Tests: {summary.get('total_requests', 0)} requests")
            print(f"Overall Success Rate: {summary.get('success_rate', 0):.1%}")
            print(f"Games Created: {summary.get('games_created', 0)}")
        
        if 'rate_limiting_indicators' in report:
            indicators = report['rate_limiting_indicators']
            print(f"Rate Limiting Likely: {indicators.get('likely_rate_limited', False)}")
            print(f"429 Errors: {indicators.get('explicit_429_errors', 0)}")
            print(f"Soft Limit Signals: {indicators.get('soft_limiting_signals', 0)}")
    
    # Generate recommendations
    recommendations = generate_recommendations(analysis)
    print(f"\n💡 RECOMMENDATIONS")
    print("-" * 50)
    for i, rec in enumerate(recommendations, 1):
        print(f"{i}. {rec}")
    
    print(f"\n{'='*80}")
    print("Analysis complete. Use these insights to optimize your online client!")
    print(f"{'='*80}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())