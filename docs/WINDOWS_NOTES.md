# Windows Notes

## PowerShell Here-Strings

When authoring multi-line content from PowerShell, prefer the following safe patterns:

```powershell
# Single-quoted here-string (no interpolation)
$script = @'
line one
line two
'@

# Double-quoted here-string (supports interpolation)
$name = "world"
$template = @"
hello $name
"@
```

Rules of thumb:

1. Place the opening token (`@'` or `@"`) at the end of the line with no trailing characters.
2. Ensure the closing token (`'@` or `"@`) is on its own line and left-aligned.
3. Avoid mixing double quotes inside single-quoted here-strings to prevent escaping issues.
4. Prefer single-quoted here-strings when embedding JSON, YAML, or Python content.

