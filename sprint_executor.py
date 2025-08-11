#!/usr/bin/env python3
"""
Tool 4: Sprint Executor
Creates new GitHub issues and adds all selected issues to the project board.
Checks for duplicates before creating and assigns to sprint.
"""

import yaml
import sys
import argparse
import os
import subprocess
import json
import requests
import re
import shutil
import time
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

def get_github_token():
    """Get GitHub token."""
    token = os.getenv('GITHUB_TOKEN')
    if not token:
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

def check_duplicate_issue(repo, title, token):
    """Check if an issue with the same title already exists in the repo."""
    headers = {
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github.v3+json',
    }
    
    # Search for issues with similar title
    search_query = f'repo:{repo} is:issue in:title "{title}"'
    url = f"https://api.github.com/search/issues"
    params = {"q": search_query, "per_page": 10}
    
    try:
        response = requests.get(url, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        
        # Check for exact title match
        for issue in data.get('items', []):
            if issue['title'].lower() == title.lower():
                return {
                    'exists': True,
                    'url': issue['html_url'],
                    'number': issue['number'],
                    'state': issue['state']
                }
        
        return {'exists': False}
    except Exception as e:
        print(f"Warning: Could not check for duplicates: {e}")
        return {'exists': False}  # Proceed with caution

def create_github_issue(issue, token, dry_run=False):
    """Create a GitHub issue using gh CLI, checking for duplicates first."""
    repo = issue.get('repo', 'konveyor/kai')
    title = issue.get('title', 'Untitled Issue')
    
    # Check for existing issue with same title (even in dry-run)
    duplicate = check_duplicate_issue(repo, title, token)
    
    if duplicate['exists']:
        if duplicate['state'] == 'open':
            if dry_run:
                print(f"  [DRY RUN] Would skip (already exists): {title}")
            else:
                print(f"  ⚠️  Skipping (already exists): {title}")
            print(f"     Existing issue: {duplicate['url']}")
            return duplicate['url'] if not dry_run else 'exists'  # Return existing URL or marker
        else:
            print(f"  ℹ️  Note: Closed issue with same title exists: {duplicate['url']}")
            # Continue to create new one if the existing is closed
    
    # Build issue body
    body = issue.get('description', '')
    
    if issue.get('acceptance_criteria'):
        body += "\n\n### Acceptance Criteria\n"
        for criterion in issue['acceptance_criteria']:
            body += f"- [ ] {criterion}\n"
    
    # Build gh command
    cmd = [
        'gh', 'issue', 'create',
        '--repo', repo,
        '--title', title,
        '--body', body
    ]
    
    # Add labels
    for label in issue.get('labels', []):
        cmd.extend(['--label', label])
    
    if dry_run:
        if not duplicate['exists']:
            print(f"  [DRY RUN] Would create: {title}")
        print(f"    Repo: {repo}")
        print(f"    Labels: {', '.join(issue.get('labels', []))}")
        return None
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            url = result.stdout.strip()
            print(f"  ✅ Created: {title}")
            print(f"     {url}")
            return url
        else:
            print(f"  ❌ Failed: {title}")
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

def get_project_item_id(issue_url, project_id):
    """Get the project item ID for an issue URL in a project."""
    # Extract issue number and repo from URL
    # Format: https://github.com/owner/repo/issues/number
    match = re.match(r'https://github.com/([^/]+)/([^/]+)/issues/(\d+)', issue_url)
    if not match:
        return None
    
    owner, repo, number = match.groups()
    
    # First try the newer projectV2Items query
    query = f'''
    {{
      repository(owner: "{owner}", name: "{repo}") {{
        issue(number: {number}) {{
          projectV2Items(first: 100) {{
            nodes {{
              id
              project {{
                id
              }}
            }}
          }}
        }}
      }}
    }}
    '''
    
    cmd = ['gh', 'api', 'graphql', '-f', f'query={query}']
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            items = data.get('data', {}).get('repository', {}).get('issue', {}).get('projectV2Items', {}).get('nodes', [])
            
            # Find the item that belongs to our project
            for item in items:
                if item.get('project', {}).get('id') == project_id:
                    return item['id']
    except Exception:
        pass
    
    # Fallback to older API
    query = f'''
    {{
      repository(owner: "{owner}", name: "{repo}") {{
        issue(number: {number}) {{
          projectItems(first: 100) {{
            nodes {{
              id
              project {{
                id
              }}
            }}
          }}
        }}
      }}
    }}
    '''
    
    cmd = ['gh', 'api', 'graphql', '-f', f'query={query}']
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            items = data.get('data', {}).get('repository', {}).get('issue', {}).get('projectItems', {}).get('nodes', [])
            
            # Find the item that belongs to our project
            for item in items:
                if item.get('project', {}).get('id') == project_id:
                    return item['id']
    except Exception:
        pass
    
    return None

def get_project_sprint_info(project_number='67', owner='konveyor', token=None):
    """Get sprint field and current/next sprint information from project."""
    if not token:
        token = get_github_token()
    
    # Get project ID first
    cmd = f"gh api graphql -f query='{{organization(login:\"{owner}\"){{projectV2(number:{project_number}){{id}}}}}}'"
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"Warning: Could not get project info: {result.stderr}")
        return None
    
    try:
        data = json.loads(result.stdout)
        project_id = data['data']['organization']['projectV2']['id']
        
        # Get sprint field info
        query = f'''
        {{
          node(id: "{project_id}") {{
            ... on ProjectV2 {{
              field(name: "Sprint") {{
                ... on ProjectV2IterationField {{
                  id
                  configuration {{
                    iterations {{
                      id
                      title
                      startDate
                      duration
                    }}
                  }}
                }}
              }}
            }}
          }}
        }}
        '''
        
        cmd = ['gh', 'api', 'graphql', '-f', f'query={query}']
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            data = json.loads(result.stdout)
            field_data = data['data']['node']['field']
            
            if field_data:
                # Find current or next sprint
                from datetime import datetime
                today = datetime.now().date()
                
                iterations = field_data['configuration']['iterations']
                next_sprint = None
                
                for sprint in iterations:
                    start_date = datetime.strptime(sprint['startDate'], '%Y-%m-%d').date()
                    if start_date >= today:
                        next_sprint = sprint
                        break
                
                return {
                    'project_id': project_id,
                    'sprint_field_id': field_data['id'],
                    'next_sprint': next_sprint
                }
        
    except Exception as e:
        print(f"Warning: Could not parse project info: {e}")
    
    return None

def assign_to_sprint(url, project_number='67', owner='konveyor', sprint_info=None, dry_run=False):
    """Assign an item to the next sprint."""
    if dry_run:
        print(f"     [DRY RUN] Would assign to next sprint")
        return True
    
    if not sprint_info or not sprint_info.get('next_sprint'):
        print(f"     Note: No upcoming sprint found, manual assignment needed")
        return False
    
    sprint_title = sprint_info['next_sprint']['title']
    sprint_id = sprint_info['next_sprint']['id']
    sprint_field_id = sprint_info['sprint_field_id']
    project_id = sprint_info['project_id']
    
    # Wait a moment for the project item to be available
    time.sleep(1)
    
    # Try to get the item ID with retries
    item_id = None
    for attempt in range(3):
        item_id = get_project_item_id(url, project_id)
        if item_id:
            break
        if attempt < 2:
            print(f"     Waiting for item to appear in project (attempt {attempt + 1}/3)...")
            time.sleep(2)  # Wait before retry
    
    if not item_id:
        print(f"     ⚠️  Could not find item in project after retries")
        print(f"     Note: Issue may need manual sprint assignment")
        return False
    
    # Now update the sprint field
    mutation = f'''
    mutation {{
      updateProjectV2ItemFieldValue(input: {{
        projectId: "{project_id}"
        itemId: "{item_id}"
        fieldId: "{sprint_field_id}"
        value: {{
          iterationId: "{sprint_id}"
        }}
      }}) {{
        projectV2Item {{
          id
        }}
      }}
    }}
    '''
    
    cmd = ['gh', 'api', 'graphql', '-f', f'query={mutation}']
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            # Check if the mutation was successful
            try:
                response_data = json.loads(result.stdout)
                if 'errors' in response_data:
                    print(f"     ⚠️  Sprint assignment error: {response_data['errors']}")
                    print(f"     Note: Please manually assign to {sprint_title} in project board")
                    return False
                else:
                    print(f"     ✅ Assigned to {sprint_title}")
                    return True
            except:
                print(f"     ✅ Assigned to {sprint_title}")
                return True
        else:
            print(f"     Warning: Could not assign to sprint")
            if result.stderr:
                print(f"     Error details: {result.stderr}")
            print(f"     Note: Please manually assign to {sprint_title} in project board")
            return False
    except Exception as e:
        print(f"     Warning: Could not assign to sprint: {e}")
        print(f"     Note: Please manually assign to {sprint_title} in project board")
        return False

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
    
    # Get GitHub token for duplicate checking
    token = get_github_token()
    
    # Get sprint info if we're adding to project
    sprint_info = None
    if not args.skip_existing or not args.skip_new:
        print("\n🔍 Getting project sprint information...")
        sprint_info = get_project_sprint_info(args.project, args.owner, token)
        if sprint_info and sprint_info.get('next_sprint'):
            print(f"   Next sprint: {sprint_info['next_sprint']['title']}")
            if args.dry_run:
                print(f"   [DEBUG] Project ID: {sprint_info['project_id'][:10]}...")
                print(f"   [DEBUG] Sprint Field ID: {sprint_info['sprint_field_id'][:10]}...")
                print(f"   [DEBUG] Sprint ID: {sprint_info['next_sprint']['id'][:10]}...")
    
    # Create new issues
    if not args.skip_new and new_issues:
        print(f"\n📝 Creating {len(new_issues)} new issues...")
        
        failed_issues = []
        for issue in new_issues:
            # Check if already created (has URL)
            if issue.get('url') and issue.get('state') == 'created':
                print(f"  ⚠️  Already created: {issue['title']}")
                print(f"     URL: {issue['url']}")
                # Still need to add to project and sprint!
                url = issue['url']
                if not args.dry_run:
                    # Add to project if not already there
                    if add_to_project(url, args.project, args.owner, args.dry_run):
                        print(f"     Added to project board")
                        # Assign to sprint
                        assign_to_sprint(url, args.project, args.owner, sprint_info, args.dry_run)
                else:
                    print(f"     [DRY RUN] Would add to project board")
                    print(f"     [DRY RUN] Would assign to sprint")
                continue
            
            url = create_github_issue(issue, token, args.dry_run)
            
            if args.dry_run:
                # In dry-run mode, simulate adding to project and sprint
                if url == 'exists':
                    print(f"     [DRY RUN] Issue already exists, would add to project/sprint")
                elif url is None:
                    print(f"     [DRY RUN] Would add to project board")
                    print(f"     [DRY RUN] Would assign to sprint")
            elif url:
                # URL could be a new issue or an existing one that was found as duplicate
                issue['url'] = url
                issue['state'] = 'created'  # Mark as created even if it was a duplicate
                
                # Add to project (works for both new and existing issues)
                if add_to_project(url, args.project, args.owner, args.dry_run):
                    print(f"     Added to project board")
                    # Assign to sprint
                    assign_to_sprint(url, args.project, args.owner, sprint_info, args.dry_run)
                else:
                    issue['state'] = 'created_not_in_project'
                    print(f"     ⚠️  Issue exists but not added to project")
                
                # Save after each successful creation
                save_sprint_plan(plan, args.file)
            elif not args.dry_run:
                # Creation failed
                issue['state'] = 'failed'
                failed_issues.append(issue['title'])
                save_sprint_plan(plan, args.file)
        
        if failed_issues:
            print(f"\n⚠️  Failed to create {len(failed_issues)} issues:")
            for title in failed_issues:
                print(f"  - {title}")
    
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
                    # Also assign to sprint
                    assign_to_sprint(url, args.project, args.owner, sprint_info, args.dry_run)
        
        print(f"  Added {added} issues to project board")
    
    # Update execution metadata
    if not args.dry_run:
        plan['executed_at'] = datetime.now().isoformat()
        
        # Determine execution status
        has_failures = any(issue.get('state') == 'failed' for issue in new_issues)
        has_partial = any(issue.get('state') == 'created_not_in_project' for issue in new_issues)
        
        if has_failures:
            plan['execution_status'] = 'completed_with_errors'
        elif has_partial:
            plan['execution_status'] = 'completed_with_warnings'
        else:
            plan['execution_status'] = 'completed'
        
        save_sprint_plan(plan, args.file)
        
        # Archive successful sprint plans
        if plan['execution_status'] == 'completed' and sprint_info and sprint_info.get('next_sprint'):
            sprint_name = sprint_info['next_sprint']['title']
            # Clean sprint name for filename (remove spaces, special chars)
            safe_sprint_name = re.sub(r'[^\w\-_]', '_', sprint_name.lower())
            archive_file = f"sprint_archive/{safe_sprint_name}.yaml"
            
            # Create archive directory if it doesn't exist
            os.makedirs('sprint_archive', exist_ok=True)
            
            # Move the file
            import shutil
            shutil.copy2(args.file, archive_file)
            print(f"\n📦 Archived successful sprint plan to: {archive_file}")
            
            # Clear the main file for next sprint
            if args.file == 'sprint_plan.yaml':
                # Start fresh sprint plan with empty goals
                new_plan = {
                    'goals': [],
                    'created_at': datetime.now().isoformat(),
                    'previous_sprint': sprint_name
                }
                save_sprint_plan(new_plan, args.file)
                print(f"✨ Cleared {args.file} for next sprint planning")
    
    print("\n✅ Sprint execution complete!")
    
    if not args.dry_run:
        # Count successes and failures
        created_count = sum(1 for i in new_issues if i.get('state') == 'created')
        failed_count = sum(1 for i in new_issues if i.get('state') == 'failed')
        not_in_project = sum(1 for i in new_issues if i.get('state') == 'created_not_in_project')
        
        if created_count > 0:
            print(f"\n📊 Results:")
            print(f"  ✅ Successfully created: {created_count} issues")
            if not_in_project > 0:
                print(f"  ⚠️  Created but not in project: {not_in_project} issues")
            if failed_count > 0:
                print(f"  ❌ Failed to create: {failed_count} issues")
        
        print("\nNext steps:")
        print(f"1. Visit https://github.com/orgs/{args.owner}/projects/{args.project}")
        
        if sprint_info and not sprint_info.get('next_sprint'):
            print("2. Create a new sprint iteration in the project")
            print("3. Assign issues to the sprint")
        else:
            print("2. Review sprint assignments")
        
        print("3. Set priority and effort estimates")
        print("4. Begin sprint!")
        
        if failed_count > 0:
            print("\n⚠️  Note: Some issues failed to create. Review sprint_plan.yaml and run again.")

if __name__ == "__main__":
    main()