# Contributing to Intelligent Trading System

Thank you for your interest in contributing! We appreciate your help in making this project better.

## Code of Conduct

We are committed to providing a welcoming and inclusive environment for all contributors. Please be respectful and constructive in all interactions.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/yourname/intelligent-trading-system.git
   cd intelligent-trading-system
   ```
3. **Create a virtual environment** and install dependencies:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   make install-dev
   ```
4. **Create a feature branch**:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Development Workflow

### Code Standards

- **Python**: PEP 8 compliant, Python 3.10+
- **Formatting**: Black (line length: 100)
- **Imports**: isort (organized and sorted)
- **Linting**: flake8 and pylint
- **Type Hints**: MyPy for type checking

### Before Committing

1. **Format your code**:
   ```bash
   make format
   ```

2. **Run linters**:
   ```bash
   make lint
   ```

3. **Run tests**:
   ```bash
   make test-cov
   ```

4. **Type checking**:
   ```bash
   make mypy
   ```

### Testing

- Write tests for all new features in `tests/unit/` or `tests/integration/`
- Maintain or improve code coverage (target: >90%)
- Use pytest markers: `@pytest.mark.unit`, `@pytest.mark.integration`

Example test:
```python
import pytest
from src.trading_system.data import alpaca_connector

@pytest.mark.unit
def test_alpaca_connection():
    """Test Alpaca connector initialization."""
    connector = alpaca_connector.AlpacaConnector()
    assert connector is not None
```

## Commit Messages

Use clear, descriptive commit messages:

- ✅ Good: `feat: Add LSTM prediction model for trend forecasting`
- ✅ Good: `fix: Resolve position tracking race condition`
- ❌ Bad: `fixed stuff`
- ❌ Bad: `update`

Use conventional commit format:
- `feat:` - New feature
- `fix:` - Bug fix
- `docs:` - Documentation
- `style:` - Code style (formatting, etc.)
- `refactor:` - Code refactoring
- `test:` - Test improvements
- `perf:` - Performance improvements

## Pull Requests

1. **Keep PRs focused** - One feature or fix per PR
2. **Write a descriptive title and description**
3. **Reference any related issues** - "Closes #123"
4. **Add tests** for new functionality
5. **Update documentation** if needed
6. **Request review** from maintainers

### PR Description Template

```markdown
## Description
Brief description of what this PR does.

## Type of Change
- [ ] Bug fix
- [ ] New feature
- [ ] Breaking change
- [ ] Documentation update

## Related Issue
Closes #(issue number)

## Testing Done
- [ ] Unit tests added/updated
- [ ] Integration tests pass
- [ ] Manual testing completed

## Checklist
- [ ] Code follows style guidelines
- [ ] Tests pass
- [ ] Documentation updated
- [ ] No new warnings generated
```

## Reporting Bugs

Use GitHub Issues with this template:

```markdown
## Description
Clear description of the bug.

## Steps to Reproduce
1. ...
2. ...
3. ...

## Expected Behavior
What should happen.

## Actual Behavior
What actually happens.

## Environment
- OS: [e.g., Windows, Linux]
- Python: [e.g., 3.10, 3.11]
- Version: [project version]
```

## Suggesting Enhancements

Use GitHub Issues to suggest improvements:

```markdown
## Description
What enhancement would you like to see?

## Use Case
Why would this be useful?

## Proposed Solution
How would you implement this?
```

## Questions?

- Check the [Documentation](docs/README.md)
- Review existing [Issues](https://github.com/yourorg/intelligent-trading-system/issues)
- Start a [Discussion](https://github.com/yourorg/intelligent-trading-system/discussions)

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

---

**Thank you for contributing to Intelligent Trading System! 🚀**
