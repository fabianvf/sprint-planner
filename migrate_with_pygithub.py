#!/usr/bin/env python3
"""
Migrate open issues from Kai MVP Release board to Planning board using GitHub API
Project IDs:
- Kai MVP Release: 72
- Planning: 67
"""

import os
import sys
import time
from typing import Dict, List, Optional, Set
from github import Github
from github.GithubException import GithubException
import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class ProjectBoardMigrator:
    def __init__(self, token: str):
        self.github = Github(token)
        self.token = token
        self.headers = {
            'Authorization': f'Bearer {token}',
            'Accept': 'application/vnd.github.v3+json',
            'X-GitHub-Api-Version': '2022-11-28'
        }
        
    def graphql_query(self, query: str) -> dict:
        """Execute a GraphQL query against GitHub API."""
        url = 'https://api.github.com/graphql'
        response = requests.post(url, json={'query': query}, headers=self.headers)
        response.raise_for_status()
        return response.json()
    
    def get_project_items(self, project_id: str, limit: int = 500) -> List[Dict]:
        """Get all items from a project using GraphQL API with pagination."""
        all_items = []
        has_next_page = True
        cursor = None
        
        while has_next_page and len(all_items) < limit:
            after_clause = f', after: "{cursor}"' if cursor else ''
            query = f'''
            {{
              node(id: "{project_id}") {{
                ... on ProjectV2 {{
                  items(first: 100{after_clause}) {{
                    totalCount
                    pageInfo {{
                      hasNextPage
                      endCursor
                    }}
                    nodes {{
                      id
                      content {{
                        ... on Issue {{
                          id
                          number
                          title
                          state
                          url
                          repository {{
                            name
                            owner {{
                              login
                            }}
                          }}
                          projectItems(first: 50) {{
                            nodes {{
                              project {{
                                id
                                title
                                number
                              }}
                            }}
                          }}
                        }}
                        ... on PullRequest {{
                          id
                          number
                          title
                          state
                          url
                          repository {{
                            name
                            owner {{
                              login
                            }}
                          }}
                          projectItems(first: 50) {{
                            nodes {{
                              project {{
                                id
                                title
                                number
                              }}
                            }}
                          }}
                        }}
                      }}
                      fieldValueByName(name: "Sprint") {{
                        ... on ProjectV2ItemFieldIterationValue {{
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
            
            result = self.graphql_query(query)
            
            if 'errors' in result:
                print(f"GraphQL errors: {result['errors']}")
                break
                
            items_data = result.get('data', {}).get('node', {}).get('items', {})
            nodes = items_data.get('nodes', [])
            all_items.extend(nodes)
            
            page_info = items_data.get('pageInfo', {})
            has_next_page = page_info.get('hasNextPage', False)
            cursor = page_info.get('endCursor')
            
            total = items_data.get('totalCount', 0)
            print(f"  Fetched {len(all_items)} of {total} items...")
            
            if not has_next_page:
                break
                
        return all_items
    
    def add_item_to_project(self, project_id: str, content_id: str) -> str:
        """Add an item to a project using GraphQL mutation."""
        mutation = f'''
        mutation {{
          addProjectV2ItemById(input: {{
            projectId: "{project_id}"
            contentId: "{content_id}"
          }}) {{
            item {{
              id
            }}
          }}
        }}
        '''
        
        try:
            result = self.graphql_query(mutation)
            if 'errors' in result:
                error_msg = result['errors'][0].get('message', 'Unknown error')
                if 'already exists' in error_msg.lower():
                    return 'exists'
                return f'failed: {error_msg}'
            return 'success'
        except Exception as e:
            return f'failed: {str(e)}'
    
    def migrate_boards(self, source_project_id: str, target_project_id: str, dry_run: bool = False):
        """Migrate open issues from source project to target project."""
        print(f"Migration from project {source_project_id} to project {target_project_id}")
        if dry_run:
            print("🔍 DRY RUN MODE - No changes will be made")
        print("=" * 60)
        print()
        
        # Get all items from source project
        print("Fetching items from source project...")
        items = self.get_project_items(source_project_id)
        
        # Statistics
        stats = {
            'total': len(items),
            'open_issues': 0,
            'skipped_prs': 0,
            'skipped_closed': 0,
            'skipped_no_content': 0,
            'skipped_already_in_target': 0,
            'migrated': 0,
            'already_exists': 0,
            'failed': 0
        }
        
        sprint_10_items = []
        
        print(f"\nFound {stats['total']} total items")
        print("\nProcessing items...")
        print("-" * 60)
        
        for item in items:
            content = item.get('content')
            
            # Skip items without content
            if not content:
                stats['skipped_no_content'] += 1
                continue
            
            # Get basic info
            content_id = content.get('id')
            title = content.get('title', 'Unknown')
            state = content.get('state', 'UNKNOWN')
            url = content.get('url', '')
            number = content.get('number', '')
            repo_info = content.get('repository', {})
            repo_name = repo_info.get('name', '')
            repo_owner = repo_info.get('owner', {}).get('login', '')
            
            sprint_info = item.get('fieldValueByName')
            sprint_title = sprint_info.get('title', 'No Sprint') if sprint_info else 'No Sprint'
            
            # Skip PRs
            if '/pull/' in url:
                print(f"⏭️  Skipping PR: {title}")
                stats['skipped_prs'] += 1
                continue
            
            # Skip closed/merged items
            if state in ['CLOSED', 'MERGED']:
                print(f"⏭️  Skipping {state.lower()} issue: {title}")
                stats['skipped_closed'] += 1
                continue
            
            # Check if already in target project
            project_items = content.get('projectItems', {}).get('nodes', [])
            already_in_target = False
            for proj_item in project_items:
                project = proj_item.get('project', {})
                if project.get('id') == target_project_id:
                    already_in_target = True
                    break
            
            if already_in_target:
                print(f"⏭️  Skipping issue already in target project: {title}")
                stats['skipped_already_in_target'] += 1
                continue
            
            # This is an open issue not in target project
            stats['open_issues'] += 1
            
            print(f"📋 Open Issue: {title}")
            print(f"   Repo: {repo_owner}/{repo_name} #{number}")
            print(f"   Sprint: {sprint_title}")
            print(f"   URL: {url}")
            
            if sprint_title == "Sprint 10":
                sprint_10_items.append(f"{title} ({repo_owner}/{repo_name}#{number})")
            
            if dry_run:
                print(f"   [DRY RUN] Would add to target project")
            else:
                print("   Adding to target project... ", end="")
                result = self.add_item_to_project(target_project_id, content_id)
                
                if result == "success":
                    print("✅ Added")
                    stats['migrated'] += 1
                elif result == "exists":
                    print("⚠️  Already exists")
                    stats['already_exists'] += 1
                else:
                    print(f"❌ {result}")
                    stats['failed'] += 1
                
                # Rate limiting
                time.sleep(0.2)
            
            print()
        
        # Print summary
        print("=" * 60)
        print("Summary:")
        print(f"  Total items in source project: {stats['total']}")
        print(f"  Open issues to migrate: {stats['open_issues']}")
        print(f"  Skipped PRs: {stats['skipped_prs']}")
        print(f"  Skipped closed issues: {stats['skipped_closed']}")
        print(f"  Skipped (already in target): {stats['skipped_already_in_target']}")
        print(f"  Skipped (no content): {stats['skipped_no_content']}")
        
        if not dry_run:
            print(f"  Successfully migrated: {stats['migrated']}")
            print(f"  Already in target project: {stats['already_exists']}")
            print(f"  Failed: {stats['failed']}")
        
        if sprint_10_items:
            print(f"\n⚠️  Items in Sprint 10 that need sprint reassignment ({len(sprint_10_items)}):")
            for item in sprint_10_items[:10]:  # Show first 10
                print(f"  - {item}")
            if len(sprint_10_items) > 10:
                print(f"  ... and {len(sprint_10_items) - 10} more")
        
        print()
        if dry_run:
            print("Dry run complete! Review the output above.")
            print("To execute the migration, run without --dry-run flag")
        else:
            print("✅ Migration complete!")

def main():
    # Get token from environment or use gh auth token
    token = os.getenv('GITHUB_TOKEN')
    if not token:
        # Try to get token from gh CLI
        import subprocess
        try:
            result = subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True)
            if result.returncode == 0:
                token = result.stdout.strip()
        except:
            pass
    
    if not token:
        print("Error: No GitHub token found!")
        print("Please set GITHUB_TOKEN environment variable or login with 'gh auth login'")
        sys.exit(1)
    
    # Project IDs (from the GraphQL node IDs we found earlier)
    KAI_MVP_PROJECT = "PVT_kwDOA21NfM4AnB_U"  # Project 72
    PLANNING_PROJECT = "PVT_kwDOA21NfM4AVXYA"  # Project 67
    
    dry_run = "--dry-run" in sys.argv or "-n" in sys.argv
    
    migrator = ProjectBoardMigrator(token)
    migrator.migrate_boards(KAI_MVP_PROJECT, PLANNING_PROJECT, dry_run)

if __name__ == "__main__":
    main()