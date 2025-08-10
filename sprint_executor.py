#!/usr/bin/env python3
"""
Tool 4: Sprint Executor
Creates new GitHub issues and adds all selected issues to the project board.
"""

import yaml
import sys
import argparse
import os
import subprocess
import json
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

def create_github_issue(issue, dry_run=False):
    """Create a GitHub issue using gh CLI."""
    # Build issue body
    body = issue.get('description', '')
    
    if issue.get('acceptance_criteria'):
        body += "\n\n### Acceptance Criteria\n"
        for criterion in issue['acceptance_criteria']:
            body += f"- [ ] {criterion}\n"
    
    # Build gh command
    cmd = [
        'gh', 'issue', 'create',
        '--repo', issue.get('repo', 'konveyor/kai'),
        '--title', issue.get('title', 'Untitled Issue'),
        '--body', body
    ]
    
    # Add labels
    for label in issue.get('labels', []):
        cmd.extend(['--label', label])
    
    if dry_run:
        print(f"  [DRY RUN] Would create: {issue['title']}")
        print(f"    Repo: {issue.get('repo')}")
        print(f"    Labels: {', '.join(issue.get('labels', []))}")
        return None
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            url = result.stdout.strip()
            print(f"  ✅ Created: {issue['title']}")
            print(f"     {url}")
            return url
        else:
            print(f"  ❌ Failed: {issue['title']}")
            print(f"     Error: {result.stderr}")
            return None
    except Exception as e:
        print(f"  ❌ Error creating issue: {e}")
        return None

def add_to_project(url, project_number='67', owner='konveyor', dry_run=False):
    """Add an issue to a project board."""
    cmd = [
        'gh', 'project', 'item-add',
        project_number, '--owner', owner,
        '--url', url
    ]
    
    if dry_run:
        print(f"  [DRY RUN] Would add to project: {url}")
        return True
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            return True
        else:
            # Check if already in project
            if 'already exists' in result.stderr.lower():
                return True
            print(f"     Failed to add to project: {result.stderr}")
            return False
    except Exception as e:
        print(f"     Error adding to project: {e}")
        return False

def assign_to_sprint(item_id, sprint_field_id, sprint_option_id, project_id, dry_run=False):
    """Assign an item to a sprint using GraphQL."""
    if dry_run:
        print(f"  [DRY RUN] Would assign to sprint")
        return True
    
    # This would require GraphQL mutation - for now, note it needs manual assignment
    print(f"     Note: Manual sprint assignment needed")
    return True

def main():
    parser = argparse.ArgumentParser(description='Execute sprint plan - create issues and add to project')
    parser.add_argument('-f', '--file', default='sprint_plan.yaml',
                       help='Sprint plan file')
    parser.add_argument('--dry-run', action='store_true',
                       help='Show what would be done without making changes')
    parser.add_argument('--project', default='67',
                       help='Project board number (default: 67)')
    parser.add_argument('--owner', default='konveyor',
                       help='Project owner (default: konveyor)')
    parser.add_argument('--skip-existing', action='store_true',
                       help='Skip adding existing issues to project')
    parser.add_argument('--skip-new', action='store_true',
                       help='Skip creating new issues')
    
    args = parser.parse_args()
    
    # Load sprint plan
    plan = load_sprint_plan(args.file)
    
    print("Sprint Plan Execution")
    print("=" * 50)
    
    # Summary
    selected_existing = [i for i in plan.get('existing_issues', []) if i.get('selected')]
    new_issues = plan.get('new_issues', [])
    
    print(f"Selected existing issues: {len(selected_existing)}")
    print(f"New issues to create: {len(new_issues)}")
    
    if args.dry_run:
        print("\n🔍 DRY RUN MODE - No changes will be made")
    
    # Confirm
    if not args.dry_run:
        response = input("\nProceed? (y/n): ")
        if response.lower() != 'y':
            print("Cancelled")
            sys.exit(0)
    
    # Create new issues
    if not args.skip_new and new_issues:
        print(f"\n📝 Creating {len(new_issues)} new issues...")
        
        for issue in new_issues:
            url = create_github_issue(issue, args.dry_run)
            if url and not args.dry_run:
                issue['url'] = url
                issue['state'] = 'created'
                
                # Add to project
                if add_to_project(url, args.project, args.owner, args.dry_run):
                    print(f"     Added to project board")
        
        # Save updated plan with URLs
        if not args.dry_run:
            save_sprint_plan(plan, args.file)
    
    # Add existing issues to project
    if not args.skip_existing and selected_existing:
        print(f"\n📌 Adding {len(selected_existing)} existing issues to project...")
        
        added = 0
        for issue in selected_existing:
            url = issue.get('url')
            if url:
                print(f"  Adding: {issue['repo']}#{issue['number']}")
                if add_to_project(url, args.project, args.owner, args.dry_run):
                    added += 1
        
        print(f"  Added {added} issues to project board")
    
    # Update execution metadata
    if not args.dry_run:
        plan['executed_at'] = datetime.now().isoformat()
        plan['execution_status'] = 'completed'
        save_sprint_plan(plan, args.file)
    
    print("\n✅ Sprint execution complete!")
    
    if not args.dry_run:
        print("\nNext steps:")
        print(f"1. Visit https://github.com/orgs/{args.owner}/projects/{args.project}")
        print("2. Assign issues to appropriate sprint iteration")
        print("3. Set priority and effort estimates")
        print("4. Begin sprint!")

if __name__ == "__main__":
    main()