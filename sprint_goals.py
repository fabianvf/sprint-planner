#!/usr/bin/env python3
"""
Tool 1: Sprint Goals Manager
Collects and manages sprint goals, storing them in a YAML file.
"""

import yaml
import sys
import argparse
from datetime import datetime
import os

def load_goals(file_path='sprint_plan.yaml'):
    """Load existing goals from file."""
    if os.path.exists(file_path):
        with open(file_path, 'r') as f:
            return yaml.safe_load(f) or {}
    return {}

def collect_goals():
    """Interactively collect sprint goals."""
    print("📋 Define your sprint goals")
    print("(Enter each goal, press Enter twice when done)\n")
    
    goals = []
    while True:
        goal = input(f"Goal {len(goals)+1}: ").strip()
        if not goal:
            if goals:
                break
            print("Please enter at least one goal")
        else:
            goals.append(goal)
    
    return goals

def save_goals(goals, file_path='sprint_plan.yaml'):
    """Save goals to YAML file."""
    data = load_goals(file_path)
    data['goals'] = goals
    data['updated_at'] = datetime.now().isoformat()
    
    if 'created_at' not in data:
        data['created_at'] = data['updated_at']
    
    with open(file_path, 'w') as f:
        yaml.dump(data, f, default_flow_style=False)
    
    return file_path

def main():
    parser = argparse.ArgumentParser(description='Manage sprint goals')
    parser.add_argument('-f', '--file', default='sprint_plan.yaml',
                       help='Sprint plan file (default: sprint_plan.yaml)')
    parser.add_argument('-s', '--show', action='store_true',
                       help='Show current goals and exit')
    
    args = parser.parse_args()
    
    # Show existing goals if requested
    if args.show:
        data = load_goals(args.file)
        if 'goals' in data:
            print("Current sprint goals:")
            for i, goal in enumerate(data['goals'], 1):
                print(f"{i}. {goal}")
        else:
            print("No goals defined yet")
        sys.exit(0)
    
    # Check for existing goals
    existing_data = load_goals(args.file)
    if 'goals' in existing_data:
        print("Found existing sprint goals:")
        for i, goal in enumerate(existing_data['goals'], 1):
            print(f"{i}. {goal}")
        
        use_existing = input("\nUse these goals? (y/n/edit): ").lower()
        if use_existing == 'y':
            print(f"Using existing goals from {args.file}")
            sys.exit(0)
        elif use_existing == 'edit':
            print("\nEditing goals...")
            goals = existing_data['goals']
            # Allow adding more goals
            while True:
                goal = input(f"Goal {len(goals)+1} (or 'd N' to delete goal N): ").strip()
                if not goal:
                    break
                elif goal.startswith('d '):
                    try:
                        idx = int(goal[2:]) - 1
                        if 0 <= idx < len(goals):
                            removed = goals.pop(idx)
                            print(f"Removed: {removed}")
                    except:
                        print("Invalid delete command")
                else:
                    goals.append(goal)
        else:
            goals = collect_goals()
    else:
        goals = collect_goals()
    
    # Save goals
    file_path = save_goals(goals, args.file)
    print(f"\n✅ Goals saved to {file_path}")
    
    print("\nNext step: Run issue_scanner.py to find relevant issues")

if __name__ == "__main__":
    main()