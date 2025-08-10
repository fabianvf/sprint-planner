#!/usr/bin/env python3
"""
Tool 3: Issue Creator
Helps create new issues interactively with LLM assistance.
"""

import yaml
import json
import sys
import argparse
import os
from openai import OpenAI
from datetime import datetime

def load_sprint_plan(file_path='sprint_plan.yaml'):
    """Load sprint plan from file."""
    if not os.path.exists(file_path):
        print(f"Error: {file_path} not found.")
        sys.exit(1)
    
    with open(file_path, 'r') as f:
        return yaml.safe_load(f)

def save_sprint_plan(plan, file_path='sprint_plan.yaml'):
    """Save sprint plan to file."""
    with open(file_path, 'w') as f:
        yaml.dump(plan, f, default_flow_style=False, width=120)

def get_selected_issues(plan):
    """Get list of selected existing issues."""
    selected = []
    for issue in plan.get('existing_issues', []):
        if issue.get('selected', False):
            selected.append(f"{issue['repo']}#{issue['number']}: {issue['title']}")
    return selected

def create_issue_with_llm(description, goals, selected_issues, api_key):
    """Use LLM to help flesh out issue details."""
    client = OpenAI(api_key=api_key)
    
    prompt = f"""Help create a GitHub issue based on this description.

Sprint Goals:
{chr(10).join(f'- {goal}' for goal in goals)}

Issues already selected for this sprint:
{chr(10).join(f'- {issue}' for issue in selected_issues[:10])}

User's issue description:
{description}

Create a well-structured GitHub issue with:
1. A clear, actionable title
2. Detailed description explaining the problem/feature
3. Acceptance criteria (as checkbox items)
4. Suggested labels (choose from: bug, enhancement, documentation, test, refactor, priority/high, priority/medium, effort/S, effort/M, effort/L)
5. Suggested repository (konveyor/kai, konveyor/editor-extensions, or konveyor/kai-ci)

Return as JSON with keys: title, description, acceptance_criteria (list), labels (list), repo
"""
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a technical lead helping create clear, actionable GitHub issues."},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.7
        )
        
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"LLM error: {e}")
        return None

def create_issue_manually():
    """Create issue without LLM assistance."""
    issue = {}
    
    issue['title'] = input("Title: ").strip()
    
    print("Description (empty line to finish):")
    lines = []
    while True:
        line = input()
        if not line:
            break
        lines.append(line)
    issue['description'] = '\n'.join(lines)
    
    print("Acceptance criteria (empty line to finish):")
    criteria = []
    while True:
        criterion = input("- [ ] ").strip()
        if not criterion:
            break
        criteria.append(criterion)
    issue['acceptance_criteria'] = criteria
    
    labels = input("Labels (comma-separated): ").strip()
    issue['labels'] = [l.strip() for l in labels.split(',') if l.strip()]
    
    repos = ['konveyor/kai', 'konveyor/editor-extensions', 'konveyor/kai-ci']
    print("Repository:")
    for i, repo in enumerate(repos, 1):
        print(f"  {i}. {repo}")
    repo_idx = input("Choose (1-3): ").strip()
    try:
        issue['repo'] = repos[int(repo_idx) - 1]
    except:
        issue['repo'] = 'konveyor/kai'
    
    return issue

def interactive_edit_issue(issue):
    """Allow user to edit issue details."""
    print("\nProposed issue:")
    print(f"Title: {issue.get('title', 'N/A')}")
    print(f"Repository: {issue.get('repo', 'N/A')}")
    print(f"Labels: {', '.join(issue.get('labels', []))}")
    print(f"\nDescription:\n{issue.get('description', 'N/A')}")
    
    if issue.get('acceptance_criteria'):
        print("\nAcceptance Criteria:")
        for criterion in issue['acceptance_criteria']:
            print(f"- [ ] {criterion}")
    
    while True:
        print("\nOptions:")
        print("  1. Accept as-is")
        print("  2. Edit title")
        print("  3. Edit description")
        print("  4. Edit acceptance criteria")
        print("  5. Edit labels")
        print("  6. Change repository")
        print("  7. Discard issue")
        
        choice = input("Choose (1-7): ").strip()
        
        if choice == '1':
            return issue
        elif choice == '2':
            issue['title'] = input("New title: ").strip()
        elif choice == '3':
            print("New description (empty line to finish):")
            lines = []
            while True:
                line = input()
                if not line:
                    break
                lines.append(line)
            issue['description'] = '\n'.join(lines)
        elif choice == '4':
            print("New acceptance criteria (empty line to finish):")
            criteria = []
            while True:
                criterion = input("- [ ] ").strip()
                if not criterion:
                    break
                criteria.append(criterion)
            issue['acceptance_criteria'] = criteria
        elif choice == '5':
            labels = input("New labels (comma-separated): ").strip()
            issue['labels'] = [l.strip() for l in labels.split(',') if l.strip()]
        elif choice == '6':
            repos = ['konveyor/kai', 'konveyor/editor-extensions', 'konveyor/kai-ci']
            for i, repo in enumerate(repos, 1):
                print(f"  {i}. {repo}")
            repo_idx = input("Choose (1-3): ").strip()
            try:
                issue['repo'] = repos[int(repo_idx) - 1]
            except:
                pass
        elif choice == '7':
            return None

def main():
    parser = argparse.ArgumentParser(description='Create new issues for sprint')
    parser.add_argument('-f', '--file', default='sprint_plan.yaml',
                       help='Sprint plan file')
    parser.add_argument('--no-llm', action='store_true',
                       help='Create issues without LLM assistance')
    
    args = parser.parse_args()
    
    # Load sprint plan
    plan = load_sprint_plan(args.file)
    
    print("Sprint Goals:")
    for i, goal in enumerate(plan.get('goals', []), 1):
        print(f"{i}. {goal}")
    
    # Show selected existing issues
    selected_issues = get_selected_issues(plan)
    if selected_issues:
        print(f"\n{len(selected_issues)} existing issues selected for sprint")
    
    # Initialize new issues list
    if 'new_issues' not in plan:
        plan['new_issues'] = []
    
    # Get OpenAI API key
    api_key = None
    if not args.no_llm:
        api_key = os.getenv('OPENAI_API_KEY')
        if not api_key:
            print("\n⚠️  No OpenAI API key found. Creating issues manually.")
    
    # Create new issues
    print("\n📝 Create new issues for the sprint")
    print("(Describe each issue, or 'done' to finish)")
    
    while True:
        print(f"\nIssue {len(plan['new_issues']) + 1}:")
        description = input("Describe the issue (or 'done'): ").strip()
        
        if description.lower() == 'done':
            break
        
        if not description:
            continue
        
        # Create issue with or without LLM
        if api_key:
            print("Generating issue with AI assistance...")
            issue = create_issue_with_llm(
                description, 
                plan.get('goals', []),
                selected_issues,
                api_key
            )
            
            if issue:
                issue = interactive_edit_issue(issue)
            else:
                print("Failed to generate with AI, falling back to manual...")
                issue = create_issue_manually()
        else:
            issue = create_issue_manually()
        
        if issue:
            issue['state'] = 'new'
            issue['selected'] = True
            plan['new_issues'].append(issue)
            print(f"✅ Added: {issue['title']}")
            
            # Save after each issue
            save_sprint_plan(plan, args.file)
    
    # Final save
    save_sprint_plan(plan, args.file)
    
    print(f"\n✅ Created {len(plan.get('new_issues', []))} new issues")
    print(f"Total issues for sprint: {len(selected_issues) + len(plan.get('new_issues', []))}")
    print(f"\nNext step: Run sprint_executor.py to create issues and add to project")

if __name__ == "__main__":
    main()