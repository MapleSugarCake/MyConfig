# Repository Guidelines

## Project Structure & Module Organization

This repository stores personal editor configuration. `Linux/.vimrc` is the only tracked configuration file; it contains Vim options, mappings, autocommands, commands, and helper functions. Keep Linux Vim changes in that file. There are currently no application sources, assets, dependency manifests, or test directories. Add new files only when they serve a clear configuration or documentation purpose.

## Development & Validation

There is no build step or package manager. From the repository root on a machine with Vim installed:

- `vim -Nu Linux/.vimrc -n` starts Vim with this configuration for interactive checks.
- `vim -Nu Linux/.vimrc -n -es -c 'qa!'` loads it in batch mode to catch startup errors; check the command's exit status.
- `git diff --check` detects whitespace errors before a commit.

After changing a mapping or option, verify the behavior in Vim. For example, use `:nmap ,w` to inspect the save mapping and `:set shiftwidth?` to confirm indentation.

## Coding Style & Naming Conventions

Follow the existing Vimscript style: four spaces for indentation, double-quote comments, and descriptive section headings. The file sets `expandtab`, `shiftwidth=4`, and `tabstop=4`; preserve those defaults unless a change specifically targets indentation. Keep related options and mappings in their current sections. Use Vim's existing naming patterns: `HasPaste()` and `VisualSelection()` for functions, `l:` for function-local variables, and `<leader>` for leader mappings. Preserve the upstream attribution block when editing inherited configuration.

## Testing Guidelines

No automated test framework or coverage target is configured. Run the batch startup check and manually exercise every changed mapping, command, or autocommand. Check relevant platform guards such as `has("win32")` or `has("gui_running")` when altering platform-specific behavior. Describe what you tested in the pull request.

## Commit & Pull Request Guidelines

The Git history contains only an `init` commit, so it does not establish a commit message convention. Use a short, imperative subject that names the change, such as `Adjust Vim search mappings`. Keep pull requests focused; include a summary, the affected settings or key bindings, and validation steps. Link an issue when one exists, and include screenshots only for visible interface changes.
