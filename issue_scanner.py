#!/usr/bin/env python3
"""
Tool 2: Issue Scanner
Uses LLM to scan repositories and find issues relevant to sprint goals.
Two-pass approach: First filter by titles, then detailed analysis.
"""

import yaml
import json
import sys
import argparse
import os
import requests
from openai import OpenAI
from datetime import datetime

def load_sprint_plan(file_path='sprint_plan.yaml'):
    """Load sprint plan from file."""
    if not os.path.exists(file_path):
        print(f"Error: {file_path} not found. Run sprint_goals.py first.")
        sys.exit(1)
    
    with open(file_path, 'r') as f:
        return yaml.safe_load(f)

def get_github_token():
    """Get GitHub token from environment."""
    token = os.getenv('GITHUB_TOKEN')
    if not token:
        import subprocess
        try:
            result = subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True)
            if result.returncode == 0:
                token = result.stdout.strip()
        except:
            pass
    
    if not token:
        print("Error: No GitHub token found!")
        sys.exit(1)
    
    return token

def fetch_open_issues(repos, token):
    """Fetch all open issues from specified repositories."""
    headers = {
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github.v3+json',
    }
    
    all_issues = []
    
    for repo in repos:
        print(f"  Fetching from {repo}...")
        url = f"https://api.github.com/repos/{repo}/issues"
        params = {
            "state": "open",
            "per_page": 100,
            "sort": "updated",
            "direction": "desc"
        }
        
        try:
            response = requests.get(url, params=params, headers=headers)
            response.raise_for_status()
            issues = response.json()
            
            for issue in issues:
                # Skip pull requests
                if 'pull_request' in issue:
                    continue
                
                issue_info = {
                    'number': issue['number'],
                    'title': issue['title'],
                    'repo': repo,
                    'url': issue['html_url'],
                    'labels': [l['name'] for l in issue.get('labels', [])],
                    'body': (issue.get('body') or '')[:500],
                    'state': 'existing',
                    'selected': False  # Will be edited by user
                }
                all_issues.append(issue_info)
                
        except Exception as e:
            print(f"    Error: {e}")
    
    return all_issues

def first_pass_filter(goals, issues, api_key):
    """First pass: Filter by titles only to identify potentially relevant issues."""
    client = OpenAI(api_key=api_key)
    
    print("  Pass 1: Filtering by titles...")
    
    prompt = f"""You are helping filter GitHub issues for sprint planning. Based ONLY on issue titles, identify which ones might be relevant.

Sprint Goals:
{chr(10).join(f'{i+1}. {goal}' for i, goal in enumerate(goals))}

Review these issue titles and return a JSON object with a single key "relevant" containing a list of indices for issues that MIGHT be relevant to the sprint goals. Be inclusive in this first pass - if there's any chance it could be relevant, include it.

Issue Titles:
"""
    
    # Can process many more with just titles
    for i, issue in enumerate(issues):
        labels = f"[{', '.join(issue['labels'][:3])}]" if issue['labels'] else ""  # Include a few labels
        prompt += f"\n{i}: {issue['repo']}#{issue['number']}: {issue['title']} {labels}"
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are filtering issues by title. Be inclusive - include anything that might be relevant."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=2000
        )
        
        result = json.loads(response.choices[0].message.content)
        relevant_indices = result.get('relevant', [])
        
        print(f"    Found {len(relevant_indices)} potentially relevant issues")
        return relevant_indices
        
    except Exception as e:
        print(f"    LLM error in first pass: {e}")
        return list(range(len(issues)))  # Return all if error

def second_pass_analysis(goals, issues, relevant_indices, api_key):
    """Second pass: Detailed analysis of filtered issues."""
    client = OpenAI(api_key=api_key)
    
    print(f"  Pass 2: Detailed analysis of {len(relevant_indices)} issues...")
    
    # Get only relevant issues for detailed analysis
    relevant_issues = [issues[i] for i in relevant_indices if i < len(issues)]
    
    prompt = f"""Analyze these GitHub issues in detail against the sprint goals.

Sprint Goals:
{chr(10).join(f'{i+1}. {goal}' for i, goal in enumerate(goals))}

For each issue, categorize as:
- "direct": Directly aligns with a sprint goal (high confidence)
- "possible": Possibly relevant (needs human review)
- "blocker": Critical bug that could block sprint work
- "unrelated": Not relevant after detailed review

Return a JSON object with these keys, each containing a list of issue indices (0-based from the list below).

Issues for detailed analysis:
"""
    
    for i, issue in enumerate(relevant_issues):
        labels = f"[{', '.join(issue['labels'])}]" if issue['labels'] else ""
        prompt += f"\n{i}: {issue['repo']}#{issue['number']} - {issue['title']} {labels}"
        if issue['body']:
            preview = issue['body'][:150].replace('\n', ' ')
            prompt += f"\n   {preview}..."
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a software project manager doing detailed issue analysis. Be selective with 'direct' - only issues that clearly match goals."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.3
        )
        
        categorization = json.loads(response.choices[0].message.content)
        
        # Map back to original indices
        final_categorization = {
            'direct': [],
            'possible': [],
            'blocker': [],
            'unrelated': []
        }
        
        for category in ['direct', 'possible', 'blocker', 'unrelated']:
            for idx in categorization.get(category, []):
                if idx < len(relevant_indices):
                    original_idx = relevant_indices[idx]
                    final_categorization[category].append(original_idx)
        
        return final_categorization
        
    except Exception as e:
        print(f"    LLM error in second pass: {e}")
        # Fall back to marking all as possible
        return {
            'direct': [],
            'possible': relevant_indices,
            'blocker': [],
            'unrelated': []
        }

def categorize_issues(issues, categorization):
    """Apply categorization to issues."""
    # First mark all as unrelated
    for issue in issues:
        issue['relevance'] = 'unrelated'
    
    # Then apply categorization
    for category, indices in categorization.items():
        for idx in indices:
            if idx < len(issues):
                if category == 'unrelated':
                    continue  # Already set
                issues[idx]['relevance'] = category
    
    return issues

def save_results(sprint_plan, issues, file_path='sprint_plan.yaml'):
    """Save scanned issues to sprint plan."""
    # Only include relevant issues (not unrelated)
    relevant_issues = [i for i in issues if i['relevance'] != 'unrelated']
    
    sprint_plan['existing_issues'] = relevant_issues
    sprint_plan['scan_date'] = datetime.now().isoformat()
    
    with open(file_path, 'w') as f:
        yaml.dump(sprint_plan, f, default_flow_style=False, width=120)
    
    return len(relevant_issues)

def main():
    parser = argparse.ArgumentParser(description='Scan for issues relevant to sprint goals')
    parser.add_argument('-f', '--file', default='sprint_plan.yaml',
                       help='Sprint plan file')
    parser.add_argument('-r', '--repos', nargs='+',
                       default=['konveyor/kai', 'konveyor/editor-extensions', 'konveyor/kai-ci'],
                       help='Repositories to scan')
    parser.add_argument('--no-llm', action='store_true',
                       help='Skip LLM analysis')
    parser.add_argument('--all-issues', action='store_true',
                       help='Include all issues, not just relevant ones')
    
    args = parser.parse_args()
    
    # Load sprint plan
    print("Loading sprint plan...")
    sprint_plan = load_sprint_plan(args.file)
    
    if 'goals' not in sprint_plan:
        print("No goals found in sprint plan. Run sprint_goals.py first.")
        sys.exit(1)
    
    print("\nSprint Goals:")
    for i, goal in enumerate(sprint_plan['goals'], 1):
        print(f"{i}. {goal}")
    
    # Fetch issues
    print(f"\nFetching issues from {len(args.repos)} repositories...")
    token = get_github_token()
    issues = fetch_open_issues(args.repos, token)
    print(f"Found {len(issues)} open issues")
    
    # Two-pass LLM analysis
    if not args.no_llm:
        api_key = os.getenv('OPENAI_API_KEY')
        if api_key:
            print("\nAnalyzing issues with LLM (two-pass approach)...")
            
            # First pass: title filtering
            relevant_indices = first_pass_filter(sprint_plan['goals'], issues, api_key)
            
            # Second pass: detailed analysis of filtered issues
            categorization = second_pass_analysis(sprint_plan['goals'], issues, relevant_indices, api_key)
            
            # Apply categorization
            issues = categorize_issues(issues, categorization)
            
            # Print summary
            stats = {}
            for issue in issues:
                rel = issue.get('relevance', 'unrelated')
                stats[rel] = stats.get(rel, 0) + 1
            
            print("\nAnalysis results:")
            print(f"  Direct matches: {stats.get('direct', 0)}")
            print(f"  Possible matches: {stats.get('possible', 0)}")
            print(f"  Blockers: {stats.get('blocker', 0)}")
            print(f"  Unrelated: {stats.get('unrelated', 0)}")
        else:
            print("\n⚠️  No OpenAI API key found, marking all as 'possible'")
            for issue in issues:
                issue['relevance'] = 'possible'
    else:
        print("\nSkipping LLM analysis, marking all as 'possible'")
        for issue in issues:
            issue['relevance'] = 'possible'
    
    # Save results
    if args.all_issues:
        relevant_count = len(issues)
        sprint_plan['existing_issues'] = issues
    else:
        relevant_count = save_results(sprint_plan, issues, args.file)
    
    print(f"\n✅ Saved {relevant_count} relevant issues to {args.file}")
    print("\nNext step: Edit sprint_plan.yaml to mark issues with 'selected: true'")
    print("Then run: issue_creator.py to interactively create new issues")

if __name__ == "__main__":
    main()