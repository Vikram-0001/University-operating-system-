import os
import json
import time
from typing import Dict, List, Any

# Ensure we can import from parent directory
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from retrieval.search import retrieve_context

TEST_SET_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_set.json")

def evaluate_retrieval_system():
    """Evaluates the retrieval pipeline against the test dataset."""
    if not os.path.exists(TEST_SET_PATH):
        print(f"Error: Test set not found at {TEST_SET_PATH}")
        return
        
    with open(TEST_SET_PATH, "r") as f:
        test_cases = json.load(f)
        
    print(f"Starting retrieval evaluation on {len(test_cases)} test cases...\n")
    
    successful_cases = 0
    total_latency = 0.0
    failures = []
    
    # We will print out a detailed results table
    print(f"{'ID':<4} | {'Category':<10} | {'Query (Truncated)':<40} | {'Confidence':<10} | {'Status':<8} | {'Latency (s)':<12}")
    print("-" * 95)
    
    for tc in test_cases:
        tc_id = tc["id"]
        query = tc["query"]
        expected_kws = tc["expected_keywords"]
        category = tc["category"]
        
        start_time = time.time()
        res = retrieve_context(query)
        latency = time.time() - start_time
        total_latency += latency
        
        # Check if any retrieved document contains expected keywords
        retrieved_texts = [doc["content"].lower() for doc in res["documents"]]
        fused_text = " ".join(retrieved_texts)
        
        # Match keywords
        matched_kws = [kw for kw in expected_kws if kw.lower() in fused_text]
        is_success = len(matched_kws) == len(expected_kws)
        
        if is_success:
            successful_cases += 1
            status_str = "PASS"
        else:
            status_str = "FAIL"
            failures.append({
                "id": tc_id,
                "query": query,
                "expected": expected_kws,
                "matched": matched_kws,
                "retrieved_count": len(res["documents"])
            })
            
        truncated_query = query[:37] + "..." if len(query) > 37 else query
        print(f"{tc_id:<4} | {category:<10} | {truncated_query:<40} | {res['confidence_score']:<10.3f} | {status_str:<8} | {latency:<12.3f}")
        
    accuracy = (successful_cases / len(test_cases)) * 100
    avg_latency = total_latency / len(test_cases)
    
    print("-" * 95)
    print("\n--- Evaluation Summary ---")
    print(f"Total Test Cases      : {len(test_cases)}")
    print(f"Successful Retrievals : {successful_cases}")
    print(f"Failed Retrievals     : {len(failures)}")
    print(f"Overall Accuracy      : {accuracy:.2f}%")
    print(f"Average Latency       : {avg_latency:.3f} seconds")
    
    if failures:
        print("\n--- Detailed Failures ---")
        for f in failures:
            print(f"ID {f['id']}: '{f['query']}'")
            print(f"  Missing keywords: {set(f['expected']) - set(f['matched'])}")
            print(f"  Retrieved count : {f['retrieved_count']}")
            print()

if __name__ == "__main__":
    evaluate_retrieval_system()
