# Repository Manager - Sprint Planning Tools

A suite of Unix-philosophy tools for managing GitHub issues and sprint planning with AI assistance. Each tool does one thing well and can be chained together for a complete workflow.

## Tools Overview

1. **`sprint_goals.py`** - Manage sprint goals
2. **`issue_scanner.py`** - Find relevant existing issues using AI
3. **`issue_creator.py`** - Create new issues with AI assistance  
4. **`sprint_executor.py`** - Execute the plan (create issues, add to project)
5. **`migrate_boards.py`** - Migrate issues between project boards

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
export GITHUB_TOKEN="your-github-token"  # or use `gh auth login`
export OPENAI_API_KEY="your-openai-api-key"  # Optional but recommended

# Make scripts executable
chmod +x *.py
```

## Sprint Planning Workflow

### 1. Define Sprint Goals

```bash
./sprint_goals.py
```

This creates or updates `sprint_plan.yaml` with your sprint goals. If the file exists, it will show existing goals and let you reuse or edit them.

**Options:**
- `-f FILE` - Use a different plan file (default: sprint_plan.yaml)
- `-s/--show` - Just display current goals

### 2. Scan for Relevant Issues

```bash
./issue_scanner.py
```

Uses AI to scan repositories and identify issues relevant to your goals. Uses a two-pass approach:
1. First pass: Filters by titles only (processes many issues efficiently)
2. Second pass: Detailed analysis of filtered issues

Issues are categorized as:
- **direct** - Clearly aligns with sprint goals
- **possible** - Might be relevant, needs review
- **blocker** - Critical issues that could block sprint work
- **unrelated** - Not relevant to current sprint

**Options:**
- `-r/--repos REPO1 REPO2` - Specify repositories to scan
- `--no-llm` - Skip AI analysis (marks all as 'possible')
- `--all-issues` - Include all issues in output, not just relevant ones

### 3. Review and Select Issues

Edit `sprint_plan.yaml` and mark issues you want to include:

```yaml
existing_issues:
  - number: 123
    title: "Fix authentication bug"
    repo: konveyor/kai
    selected: true  # <-- Add this line to select the issue
```

### 4. Create New Issues

```bash
./issue_creator.py
```

Interactively create new issues with AI assistance:
1. Describe the issue in plain language
2. AI generates a complete issue with title, description, acceptance criteria
3. Review and edit before accepting
4. Repeat for each new issue needed

**Options:**
- `--no-llm` - Create issues without AI assistance

### 5. Execute the Sprint Plan

```bash
./sprint_executor.py
```

This will:
- Create all new issues on GitHub
- Add selected existing issues to the project board
- Add newly created issues to the project board

**Options:**
- `--dry-run` - Preview what would be done without making changes
- `--project NUMBER` - Specify project board (default: 67)
- `--owner ORG` - Specify organization (default: konveyor)
- `--skip-existing` - Don't add existing issues to project
- `--skip-new` - Don't create new issues

## File Format

All data is stored in `sprint_plan.yaml`:

```yaml
goals:
  - Closing testing gaps using playwright tests
  - Supporting auth flow for solution server
  - General bugfixing

existing_issues:
  - number: 658
    title: Implement Keycloak OAuth authentication
    repo: konveyor/editor-extensions
    relevance: direct
    selected: true  # User marks this for inclusion

new_issues:
  - title: Add integration tests for auth flow
    repo: konveyor/editor-extensions
    description: |
      We need comprehensive tests...
    acceptance_criteria:
      - Test login flow
      - Test token refresh
    labels:
      - test
      - enhancement
    selected: true
```

## Example Complete Workflow

```bash
# 1. Set up environment
export GITHUB_TOKEN=$(gh auth token)
export OPENAI_API_KEY="sk-..."

# 2. Define goals
./sprint_goals.py
# Enter your 3 sprint goals

# 3. Find relevant issues
./issue_scanner.py --repos konveyor/kai konveyor/editor-extensions

# 4. Review and edit sprint_plan.yaml
# Mark issues with 'selected: true'
vim sprint_plan.yaml

# 5. Create new issues for gaps
./issue_creator.py
# Describe each new issue needed

# 6. Preview the execution
./sprint_executor.py --dry-run

# 7. Execute the plan
./sprint_executor.py

# 8. Visit the project board to assign sprint iteration
```

## Migration Tools

### Migrate Issues Between Boards

For migrating issues from one project board to another:

```bash
# With AI assistance (using PyGithub)
python3 migrate_with_pygithub.py --dry-run

# Or using shell scripts
./migrate_boards.sh --dry-run
```

## Tips

1. **Start with dry runs**: Use `--dry-run` to preview actions before executing
2. **Save different plans**: Use `-f` to maintain multiple sprint plans
3. **Skip AI when needed**: Use `--no-llm` flags to work without OpenAI
4. **Review AI suggestions**: Always review and edit AI-generated content
5. **Incremental workflow**: You can run tools multiple times - they update the plan file

## Philosophy

Each tool follows Unix philosophy:
- **Do one thing well**: Each tool has a single, clear purpose
- **Work together**: Output of one tool feeds into the next
- **Text streams**: YAML files for data interchange
- **Human-readable**: All intermediate files are editable
- **Fail gracefully**: Tools work with or without AI assistance

## Requirements

- Python 3.8+
- GitHub CLI (`gh`) authenticated
- OpenAI API key (optional but recommended)
- GitHub personal access token with `repo` and `project` scopes

## Troubleshooting

**No GitHub token found**
```bash
gh auth login
# or
export GITHUB_TOKEN="ghp_..."
```

**OpenAI API errors**
- Check your API key is valid
- Use `--no-llm` flag to skip AI features
- API rate limits: Wait and retry

**Permission errors**
- Ensure your GitHub token has `repo` and `project` scopes
- Check you have write access to the repositories

## License

MIT